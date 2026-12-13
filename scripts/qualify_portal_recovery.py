"""Crash probes for the disposable two-slot local SPELL simulation only."""

from pathlib import Path
import argparse
import re
import secrets
import subprocess
import time

import qualify_redesign as q


PROJECT = "spell-redesign-check-continuation"
PORT = 19491
PORTAL = PROJECT + "-portal-1"
NESTED = """from spell.lang.functions import *
def nested(arg):
    n=[arg, 9, 'hello']
    value=Prompt('CHECKPOINT_TEST',Type=ALPHA,HandleError=False)
    assert value=='continue' and n==[42,9,'hello']
    return n[0]+1
cfg={HandleError:False,Confirm:False,PromptUser:False}
assert Send(command=BuildTC("CMD1", config=cfg), config=cfg) is True
assert GetTM("TM.PAYLOAD.ENABLED", Wait=False,HandleError=False) is True
k=nested(42)
assert k==43
assert Send(command=BuildTC("CMD2", config=cfg), config=cfg) is True
assert GetTM("TM.PAYLOAD.ENABLED", Wait=False,HandleError=False) is False
Display('Final value '+str(k))
"""
WAIT = """from openbexi_sim import WaitTLM
try:
    WaitTLM("TM.AOCS.ANGLE",">",9999,timeout=15)
    assert False
except TimeoutError:
    pass
"""
LOOP = """import time
items = []
for i in range(55):
    time.sleep(0.15)
    items.append(i)
assert items == list(range(55))
"""


def fixture(name, source):
    q.ready()
    return q.book(
        q.draft(name, source, mode="automatic"),
        test=True,
        mode="delay",
        time=0,
        tolerance=25000,
        duration=90000,
    )


def worker(r):
    return PROJECT + "-worker-" + str(r["slot"]) + "-1"


def kill_executor(r):
    q.docker(
        "exec",
        worker(r),
        "python",
        "-c",
        "import os,pathlib; p,=[p for p in pathlib.Path('/proc').glob('[0-9]*/cmdline') "
        "if p.parts[2]!='1' and p.with_name('exe').readlink().name=='SPELL-Executor_v3'];"
        "os.kill(int(p.parts[2]),9)",
    )


def kill_context():
    logs = subprocess.check_output(
        ["docker", "logs", "--tail", "1000", PORTAL],
        stderr=subprocess.STDOUT,
        text=True,
        timeout=15,
    )
    pid = int(re.findall(r"Context online satellite=SAT-A pid=(\d+)", logs)[-1])
    q.docker(
        "exec",
        PORTAL,
        "python",
        "-c",
        f"import os,pathlib; assert b'multiprocessing.spawn' in pathlib.Path('/proc/{pid}/cmdline').read_bytes(); os.kill({pid},9)",
    )


def kill_server():
    try:
        q.docker(
            "exec",
            PORTAL,
            "python",
            "-c",
            "import os,pathlib; p,=[p for p in pathlib.Path('/proc').glob('[0-9]*/cmdline') "
            "if p.read_bytes().split(bytes([0]))[:5]==[b'python',b'-B',b'-s',b'-m',b'openbexi_portal']]; "
            "os.kill(int(p.parts[2]),9)",
        )
    except subprocess.CalledProcessError as e:
        # Docker can reap the exec client with the crashed gateway.
        if e.returncode != 137:
            raise


def after_crash(prior, phase="PAUSED"):
    def read():
        v = q.row(prior)
        if v["state"] in ("ERROR", "Uncertain", "FINISHED"):
            return v
        if v["epoch"] > prior["epoch"] and v["phase"] == phase:
            return v

    v = q.eventually(read, 55)
    for key in (
        "execution_id",
        "actual_start",
        "source_revision",
        "controller",
        "slot",
        "destination",
    ):
        assert v[key] == prior[key], key
    assert v["state"] == "Running" and v["phase"] == phase, (
        v["state"],
        v.get("reason"),
    )
    q.denied(q.admin.op, prior, "run")
    return v


def server():
    r = fixture("survivor", LOOP)
    for crash in (kill_context, kill_server):
        owner = q.admin.op(q.wait(r, "RUNNING"), "bind")
        crash()
        paused = after_crash(owner)
        assert not paused.get("restores")
        q.resume(paused)
    detail = q.evidence(r)
    assert sum(e["kind"] == "Context recovered" for e in detail["events"]) == 2


def combined():
    # Simultaneous loss of gateway, Contexts, worker and its test DSS, with
    # the original local volumes. The loop checks every index after restore.
    r = fixture("combined", q.CMD + LOOP)
    owner = q.admin.op(q.wait(r, "RUNNING"), "bind")
    q.eventually(lambda: any(c["result"] == "SUCCEEDED" for c in q.command_rows(r)))
    time.sleep(1.5)
    q.docker(
        "restart", "--timeout", "0", PORTAL, worker(owner), PROJECT + "-test-dss-a-1"
    )
    paused = after_crash(owner)
    assert paused["restores"] == 1 and paused["line"]
    q.resume(paused)
    detail = q.evidence(r)
    assert len(detail["commands"]) == len(q.command_rows(r)) == 1


def nested():
    r = fixture("nested", NESTED)
    owner = q.admin.op(q.wait(r, "PROMPT"), "bind")
    assert owner["checkpointing"] and len(q.command_rows(r)) == 1
    # The running stack and prompt survive a server crash without a cold start.
    kill_server()
    v = after_crash(owner, "PROMPT")
    assert v["prompt"] == owner["prompt"]
    for attempt in (1, 2):
        owner = q.admin.op(v, "bind")
        if attempt == 1:
            kill_executor(owner)
        else:
            q.docker("restart", "--timeout", "0", worker(owner))
        paused = after_crash(owner)
        assert paused["restores"] == attempt and "Resume" in paused["alert"]
        time.sleep(0.7)
        assert q.row(r)["phase"] == "PAUSED" and len(q.command_rows(r)) == 1
        q.resume(paused)
        v = q.wait(r, "PROMPT")
        assert v["prompt"] == owner["prompt"]
    q.admin.op(q.admin.op(v, "bind"), "answer", answer="continue")
    detail = q.evidence(r)
    assert "Final value 43" in detail["report"]
    assert sum(e["kind"] == "Checkpoint restored" for e in detail["events"]) == 2
    assert sorted((c["command"], c["result"]) for c in detail["commands"]) == [
        ("CMD1", "SUCCEEDED"),
        ("CMD2", "SUCCEEDED"),
    ]


def driver_exception():
    r = fixture(
        "drivererror",
        """from spell.lang.functions import GetTM,Prompt
from spell.lang.constants import YES_NO
from spell.lang.modifiers import Type
from spell.lib.exception import DriverException
try:
    GetTM("NO_SUCH_TM", Wait=False, HandleError=False)
    raise AssertionError("Expected a driver exception")
except DriverException as error:
    assert error.__cause__ is not None
    original = (str(error), str(error.__cause__), error.__cause__.details())
    assert Prompt("Continue after driver error?", {Type:YES_NO}) is True
    assert (str(error), str(error.__cause__), error.__cause__.details()) == original
""",
    )
    owner = q.admin.op(q.wait(r, "PROMPT"), "bind")
    kill_executor(owner)
    paused = after_crash(owner)
    q.resume(paused)
    q.answer(q.wait(r, "PROMPT"))
    assert not q.evidence(r)["commands"]


def telemetry():
    r = fixture("trace", WAIT)
    owner = q.admin.op(q.wait(r, "RUNNING"), "bind")
    (first,) = q.eventually(lambda: q.admin("detail", id=r["id"])["observations"])
    assert first["status"] == "Waiting"
    kill_executor(owner)
    paused = after_crash(owner)
    q.resume(paused)
    (final,) = q.evidence(r)["observations"]
    for key in ("id", "started", "deadline", "channel"):
        assert first[key] == final[key]
    assert final["status"] == "Timed out" and final["samples"][0] == first["samples"][0]


def child():
    r = fixture(
        "blocking",
        """from spell.lang.functions import StartProc,Display
from openbexi_sim import Send
before=[42, 3]
assert Send("CMD1")
assert StartProc("commissioning",Blocking=True,Automatic=True,Visible=True,HandleError=False) is True
assert before==[42,3]
Display("Restored parent completed")
""",
    )
    owner = q.admin.op(q.wait(r, "PROMPT"), "bind")
    assert len(q.command_rows(r)) == 1
    q.docker("restart", "--timeout", "0", worker(owner))
    paused = after_crash(owner)
    q.resume(paused)
    prompt = q.wait(r, "PROMPT")
    assert owner["prompt"] == prompt["prompt"]
    q.answer(prompt)
    detail = q.evidence(r)
    assert len(detail["commands"]) == 1
    assert (
        "Child commissioning#1" in detail["report"]
        and "Restored parent completed" in detail["report"]
    )


def repaired():
    r = fixture("mirror", NESTED)
    owner = q.admin.op(q.wait(r, "PROMPT"), "bind")
    q.docker(
        "exec",
        worker(owner),
        "python",
        "-c",
        "from pathlib import Path; p,=Path('/out/continuation/data/OutputFiles/Warmstart').glob('*.wsp'); "
        "assert Path('/recovery/sealed.json').is_file(); p.write_bytes(p.read_bytes()[:35]); "
        "a,=Path('/out/continuation/data/OutputFiles/AsRun').glob('*.ASRUN'); a.unlink()",
    )
    q.docker("restart", "--timeout", "0", worker(owner))
    paused = after_crash(owner)
    q.resume(paused)
    prompt = q.wait(r, "PROMPT")
    q.admin.op(q.admin.op(prompt, "bind"), "answer", answer="continue")
    d = q.evidence(r)
    assert any(e["kind"] == "Checkpoint repaired" for e in d["events"])
    assert [v["command"] for v in d["commands"]].count("CMD1") == 1 and len(
        d["commands"]
    ) == 2


def receipt():
    r = fixture(
        "confirmed",
        'import time\nfrom openbexi_sim import Send\nassert Send("CMD1"); time.sleep(6)\n',
    )
    owner = q.admin.op(q.wait(r, "RUNNING"), "bind")
    q.eventually(lambda: any(c["result"] == "SUCCEEDED" for c in q.command_rows(r)))
    q.docker("restart", "--timeout", "0", worker(owner))
    paused = after_crash(owner)
    q.resume(paused)
    assert len(q.evidence(r)["commands"]) == len(q.command_rows(r)) == 1


def held(damage):
    source = (
        'import time\nfrom openbexi_sim import Send\nSend("CMD1"); time.sleep(55)\n'
    )
    r = fixture("broken", NESTED) if damage else fixture("inflight", source)
    v = q.admin.op(q.wait(r, "PROMPT" if damage else "RUNNING"), "bind")
    q.eventually(lambda: any(c["result"] == "SUCCEEDED" for c in q.command_rows(r)))
    if damage:
        q.docker(
            "exec",
            worker(v),
            "python",
            "-c",
            "from pathlib import Path; p,=Path('/out/continuation/data/OutputFiles/Warmstart').glob('*.wsp'); "
            "p.write_bytes(p.read_bytes()[:35]); "
            "a,=Path('/recovery/session/data/OutputFiles/Warmstart').glob('*.wsp'); a.write_bytes(b'corrupt')",
        )
    else:
        q.docker(
            "exec",
            worker(v),
            "python",
            "-c",
            "from pathlib import Path; Path('/out/continuation/effect').unlink()",
        )
    q.docker("restart", "--timeout", "0", worker(v))
    uncertain = q.wait(r, "Uncertain", timeout=45)
    q.denied(q.admin.op, v, "run")
    if not damage:
        assert "No checkpoint after" in uncertain["reason"]
    settled = q.eventually(
        lambda: q.admin(
            "settle",
            id=r["id"],
            execution=v["execution_id"],
            reason="Isolated recovery probe, confirmed single effect",
        )
    )
    assert settled["state"] == "ERROR" and len(q.command_rows(v)) == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path(".qualification/continuation")
    )
    args = parser.parse_args()
    if not __debug__ or f"127.0.0.1:{PORT}" not in q.docker_port(PROJECT).split():
        raise RuntimeError("Expected a dedicated local recovery test deployment")
    q.project = PROJECT
    q.base = f"http://127.0.0.1:{PORT}"
    q.output = args.output
    q.output.mkdir(exist_ok=True, parents=True)
    q.current = "recovery"
    q.seed = secrets.token_hex(3)
    q.admin = q.Client()
    q.ready(2)
    state = q.state()
    if len(state["slots"]) != 2 or any(
        b["state"]
        not in ("FINISHED", "ERROR", "Cancelled", "Missed", "Revoked", "ABORTED")
        for b in state["bookings"]
    ):
        raise RuntimeError("Recovery probes require an idle disposable deployment")
    cases = {
        "live stack": server,
        "combined restart": combined,
        "nested restart": nested,
        "handled driver error": driver_exception,
        "blocking child": child,
        "restored receipt": receipt,
        "repaired pair": repaired,
        "telemetry wait": telemetry,
        "effect fence": lambda: held(False),
        "corrupt checkpoint": lambda: held(True),
    }
    for name, case in cases.items():
        q.current = name
        case()
        q.record(passed=True)
        print("PASS", name, flush=True)
    q.ready(2)


if __name__ == "__main__":
    main()
