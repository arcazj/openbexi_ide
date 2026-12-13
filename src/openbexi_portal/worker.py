"""Single-use native worker. No network, database, authentication keys or Docker access."""

import json
import os
from pathlib import Path
import sys
import time
import uuid

INBOX = Path("/in")
OUT = Path("/out")


def write(name, value):
    temp = OUT / ("." + name)
    temp.write_text(json.dumps(value))
    temp.replace(OUT / name)


def read(name):
    path = INBOX / name
    return json.loads(path.read_bytes()) if path.exists() else {}


def awaiting_command(job, request, reply):
    """A matching, unanswered synchronous command already stops the caller."""
    if (
        request.get("job") == job["id"]
        and request.get("incarnation") == job["incarnation"]
        and ("command" in request or "driver_plan" in request)
        and request.get("id") != reply.get("id")
    ):
        return request["id"]
    return None


def status_info(s):
    return {
        key: s.get(key, "")
        for key in (
            "ExecutorStatus",
            "Csp",
            "Text",
            "Prompt",
            "TimeoutMicroseconds",
            "Message",
            "ExpectedValues",
            "OptionValues",
            "ErrorMsg",
            "ErrorReason",
        )
    }


def execute(job):
    sys.path.insert(0, str(Path(__file__).parent))
    from spool import sign, verify

    from executor_session import ExecutorSession
    from child_sessions import ChildSessions
    from language import validate_source
    from continuation import Continuation

    files = Continuation()

    # A new incarnation is assigned only after the previous terminal report
    # was committed. Remove the previous run's spool before loading any code.
    for message in OUT.iterdir():
        if message.name not in ("ready", "continuation", "standby"):
            if message.is_symlink() or message.is_file():
                message.unlink()
            else:
                raise RuntimeError("Unexpected worker spool entry")
    source = Path("/tmp/procedure")
    source.mkdir(exist_ok=True)
    script = source / (job["name"] + ".py")
    code = validate_source(job["source"])
    script.write_text(code, encoding="utf8")
    checkpointing = files.prepare(job, code)
    # Helpers are a driver library, not procedure frames. The Executor must
    # never checkpoint a mailbox lock or the middle of command submission.
    helpers = Path("/tmp/slot-library")
    helpers.mkdir(exist_ok=True)
    (helpers / "recovery_copy.py").write_bytes(
        Path(__file__).with_name("recovery_copy.py").read_bytes()
    )
    (helpers / "_slot_continuation.py").write_bytes(
        Path(__file__).with_name("continuation.py").read_bytes()
    )
    (helpers / "openbexi_sim.py").write_bytes(
        Path(__file__).with_name("sim_driver.py").read_bytes()
    )
    (helpers / "_slot_protocol.py").write_bytes(
        Path(__file__).with_name("spool.py").read_bytes()
    )
    (helpers / "_slot_rpc_recovery.py").write_bytes(
        Path(__file__).with_name("rpc_recovery.py").read_bytes()
    )
    os.environ["PYTHONPATH"] = os.pathsep.join((str(source), str(helpers)))
    os.environ["SPELL_JOB"] = job["id"]
    session = ExecutorSession(source, script)
    from blackboard import REQUESTS
    from sim_driver import _exchange

    session.shared = REQUESTS, _exchange
    seq = job.get("cursor", 0)
    last = None
    serial = job.get("serial", 0)
    epoch = job.get("epoch", 0)
    generation = job.get("generation", 0)
    restoring = bool(job.get("restore"))
    prompt = {}

    def emit(phase, fields=None, **other):
        nonlocal seq, last
        fields = fields or {}
        record = dict(
            phase=phase,
            fields=fields,
            serial=serial,
            checkpointing=checkpointing,
            repaired=files.repaired,
            **other,
        )
        if record != last:
            if checkpointing and (
                phase == "PAUSED"
                or (phase == "PROMPT" and fields.get("TimeoutMicroseconds") == "0")
            ):
                files.seal()
            seq += 1
            name = job["id"] + "." + str(seq)
            write(
                name,
                sign(
                    job["capability"], name, dict(record, at=time.time_ns() // 1000000)
                ),
            )
            last = record

    driver = None
    try:
        if job.get("driver") == "generic":
            from native_driver import SimulatorDriver

            driver = SimulatorDriver(job, files.root)
        port = driver.port if driver else None
        session.children = ChildSessions(
            session,
            job,
            port,
            _exchange,
            validate_source,
            files if checkpointing else None,
        )
        session.start(
            port,
            continuation=files if checkpointing else None,
            satellite=job.get("satellite"),
        )
        info = session.request("REQ_EXEC_STATUS")
        if info["ExecutorStatus"] != "PAUSED":
            raise RuntimeError("Native startup did not pause")
        if checkpointing:
            files.activate()
        supervisor = read("supervisor")
        starting = (
            job["mode"] == "automatic"
            and not restoring
            and not generation
            and supervisor.get("job") == job["id"]
            and not supervisor.get("generation")
            and time.time() - supervisor["time"] <= 4
        )
        if starting:
            if checkpointing:
                # A short first instruction may fail before the next IPC poll.
                emit("CHECKPOINT_READY")
            session.request("CMD_RUN", send=True)
            requested = time.monotonic()
        else:
            emit("PAUSED", status_info(info))
        pause_requested = False
        offline = False
        holding = False
        end = None
        while True:
            write(
                "ready",
                dict(job=job["id"], incarnation=job["incarnation"], time=time.time()),
            )
            supervisor = read("supervisor")
            disconnected = time.time() - supervisor.get("time", 0) > 4
            if (
                supervisor.get("job") == job["id"]
                and supervisor.get("generation", 0) > generation
            ):
                generation = supervisor["generation"]
                serial = max(serial, supervisor["floor"])
                holding = True
            if disconnected and not offline:
                holding = True
            offline = disconnected
            while not session.events.empty():
                ev = session.events.get()
                message = ev.get("message", {})
                fields = message.get("fields", {})
                if message.get("id") == "MSG_PROMPT":
                    prompt = fields
                if fields.get("DataType") == "STATUS" and fields.get(
                    "ExecutorStatus"
                ) in ("FINISHED", "ERROR", "ABORTED"):
                    end = fields
            status = end or session.request("REQ_EXEC_STATUS")
            control = session
            child_status = session.children.service()
            if child_status and status["ExecutorStatus"] not in ("ERROR", "ABORTED"):
                if (
                    session.children.options["Blocking"]
                    or status["ExecutorStatus"] == "FINISHED"
                    or child_status["ExecutorStatus"] in ("PAUSED", "PROMPT")
                ):
                    control = session.children.child
                    status = child_status
            phase = status["ExecutorStatus"]
            # CMD_RUN is asynchronous. An immediate status read can still
            # describe the loader's initial pause on the first line.
            if starting:
                if (
                    phase == "PAUSED"
                    and status.get("Csp") == info.get("Csp")
                    and time.monotonic() - requested < 2
                ):
                    session.pump(0.04)
                    continue
                starting = False
            if phase in ("FINISHED", "ERROR", "ABORTED"):
                files.block()
                session.shutdown()
                reports = sorted(
                    (
                        files.reports if checkpointing else Path(session.directory.name)
                    ).rglob("*.ASRUN")
                )
                audit = "\n".join(
                    f.read_bytes()[:400000].decode("utf8", "replace") for f in reports
                )
                emit(
                    phase,
                    status_info(status),
                    report="\n".join([audit, *session.children.reports])[:800000],
                )
                return
            if phase == "PROMPT" and control is session:
                status = {**status, **prompt}
            if holding:
                if phase in ("PAUSED", "PROMPT", "INTERRUPTED"):
                    holding = pause_requested = False
                elif not pause_requested and phase in ("RUNNING", "WAITING"):
                    # A queued native pause would fire *after* the controller
                    # acknowledged and released this fault, a second time.
                    # While offline the synchronous call cannot advance. Only
                    # the Context can confirm the same durable fault on return.
                    path = OUT / "request"
                    outstanding = awaiting_command(
                        job,
                        json.loads(path.read_bytes()) if path.exists() else {},
                        read("reply"),
                    )
                    if (
                        outstanding
                        and not disconnected
                        and supervisor.get("held_command") == outstanding
                    ):
                        holding = False
                    elif not (outstanding and disconnected):
                        control.request("CMD_PAUSE", send=True)
                        pause_requested = True
            cmd = {} if offline or holding else read("command")
            if cmd.get("id") == job["id"] and cmd["serial"] > serial:
                cmd = verify(job["capability"], "command", cmd)
                if cmd["epoch"] < epoch:
                    raise RuntimeError("Stale control epoch")
                epoch = cmd["epoch"]
                serial = cmd["serial"]
                op = cmd["op"]
                if op in ("run", "step", "answer", "abort", "skip_wait", "user_action"):
                    files.standby.invalidate()
                if op in ("interrupt", "skip_wait", "user_action"):
                    required, command = {
                        "interrupt": ("WAITING", "CMD_INTERRUPT"),
                        "skip_wait": ("INTERRUPTED", "CMD_SKIP"),
                        "user_action": ("PAUSED", "CMD_ACTION"),
                    }[op]
                    # A late skip must never skip a subsequent procedure line.
                    if job.get("test") and phase == required:
                        if op == "user_action":
                            files.active_stack().fence()
                        control.request(command, send=True)
                    last = None
                elif op == "answer" and phase == "PROMPT":
                    files.active_stack().fence()
                    control.request(
                        "MSG_ANSWER",
                        {"ReturnValue": cmd["answer"]},
                        send=True,
                        procedure=control.instance,
                    )
                    prompt = {}
                elif op in ("run", "pause", "step", "abort"):
                    if op == "abort":
                        files.block()
                    command = {
                        "run": "CMD_RUN",
                        "pause": "CMD_PAUSE",
                        "step": "CMD_STEP",
                        "abort": "CMD_ABORT",
                    }[op]
                    control.request(command, send=True)
                session.pump(0.08)
                continue
            emit(phase, status_info(status))
            if session.terminal and control is not session:
                control.pump(0.14)
            else:
                session.pump(0.14)
    finally:
        try:
            try:
                if session.children:
                    session.children.close()
            finally:
                session.close()
        finally:
            if driver:
                driver.close()


if __name__ == "__main__":
    if os.environ.get("SPELL_DIRECT_EXECUTOR") != "1":
        raise RuntimeError(
            "Recreate this worker with the matching direct Executor binding"
        )
    incarnation = str(uuid.uuid4())
    born = time.time()
    while True:
        write("ready", dict(incarnation=incarnation, time=time.time(), born=born))
        job = read("job")
        if job.get("incarnation") == incarnation:
            try:
                execute(job)
            except Exception as exc:
                write(
                    "failed",
                    dict(job=job["id"], incarnation=incarnation, reason=str(exc)[:350]),
                )
                raise
            break
        time.sleep(0.3)
