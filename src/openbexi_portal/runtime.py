"""Per-satellite dispatch and reconciliation. No container control socket is exposed."""

import json
import logging
import os
import secrets
import sqlite3
from pathlib import Path
import stat
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
from urllib.parse import urlencode

from openbexi_spell_server.contracts import Fault
from openbexi_spell_server.portal_dss import SimulatorConsole
from openbexi_spell_server.portal_schedule import Calendar, now_ms

from .storage import (
    LIVE,
    allows,
    bookings,
    booking,
    check,
    effective_user,
    event,
    get,
    records,
    save,
    scoped,
    transaction,
    uid,
)
from .operations import Schedule
from . import blackboard, command_plan, dss_database, telemetry, witness
from .spool import sign, verify
from .continuation import command_key

LOG = logging.getLogger(__name__)
TERMINAL = {"FINISHED", "ERROR", "ABORTED"}


def simulator(db, targets, dest):
    row = get(db, "simulator", dest)
    check(row["enabled"] and row["endpoint"] in targets, "DSS unavailable", 503)
    return SimulatorConsole(targets[row["endpoint"]])


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


def read(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd, "rb") as f:
        check(stat.S_ISREG(os.fstat(fd).st_mode), "Invalid worker message")
        obj = json.loads(f.read(2_000_000))
        check(isinstance(obj, dict), "Invalid worker message")
        return obj


def slot_dir(slot):
    return Path(os.environ.get("SPELL_SLOTS", "/slots")) / str(slot)


def poll_workers(path, slots):
    candidates = []
    workers = witness.boots()
    for slot in range(slots):
        folder = slot_dir(slot)
        try:
            info = read(folder / "out" / "ready")
            if not info or abs(time.time() - info["time"]) > 6:
                continue
            incarnation = str(uuid.UUID(info["incarnation"]))
            if workers is not None:
                identity = workers.get(str(slot))
                if (
                    not identity
                    or identity["observed"] < info.get("born", 0)
                    or info["time"] < identity["start"]
                ):
                    continue
            if (
                not info.get("job")
                and read(folder / "in" / "job").get("incarnation") != incarnation
            ):
                candidates.append((slot, int(info["time"] * 1000), incarnation))
        except (OSError, ValueError, KeyError, Fault):
            LOG.exception("Invalid heartbeat on slot %s", slot)
    if candidates:
        with transaction(path) as db:
            db.executemany(
                "INSERT INTO slots VALUES(?,?,?,NULL) ON CONFLICT(slot) DO UPDATE SET "
                "heartbeat=excluded.heartbeat,incarnation=excluded.incarnation "
                "WHERE slots.job IS NULL AND (slots.heartbeat!=0 OR slots.incarnation!=excluded.incarnation)",
                candidates,
            )


def dispatch_due(db, sat, r, clock, available=True):
    if r["start"] > clock:
        return
    user = records(db, "user").get(r["owner"])
    if user:
        user = effective_user(db, user)
    source = get(db, "revision", r["source_revision"])
    permission = (
        allows(user, "developer", "engineer")
        if r["test"] and user
        else user and allows(user, "controller")
    )
    if (
        not user
        or not user["enabled"]
        or not permission
        or not scoped(user, sat["id"])
        or (not r["test"] and source["status"] != "Approved")
        or not Schedule.allows_mode(source["mode"], r["execution_mode"])
        or (sat["test" if r["test"] else "dss"] != r["destination"])
    ):
        r.update(state="Revoked")
        Calendar.save(db, r, "Authorization or target changed")
        event(db, r, "Revoked", "Dispatch authorization no longer valid")
        return
    if clock > min(r["latest"], r["latest_end"] - r["duration"]) + 1000:
        r.update(
            state="Missed",
            reason=r.get("reason")
            or ("Window expired" if available else "DSS unavailable"),
        )
        Calendar.save(db, r, "Start window expired")
        event(db, r, "Missed", r.get("reason", "Window expired"))
        return
    workers = witness.boots()
    slot = next(
        (
            row
            for row in db.execute(
                "SELECT * FROM slots WHERE heartbeat>? AND job IS NULL ORDER BY slot",
                (clock - 5000,),
            )
            if witness.available(workers, row)
        ),
        None,
    )
    if not available or not slot or not Schedule(db, sat, r["test"]).due(db, r, clock):
        reason = (
            "No healthy worker"
            if not slot
            else "Resource held or predecessor incomplete"
        )
        if not available:
            reason = "DSS unavailable"
        if r.get("reason") != reason:
            r.update(state="Waiting for resource", reason=reason)
            Calendar.save(db, r, reason)
            event(db, r, "Waiting", reason)
        return
    r.update(
        state="Preparing",
        phase="PREPARING",
        execution_id=uid(),
        dispatched=clock,
        serial=0,
        epoch=0,
        slot=slot["slot"],
        worker=slot["incarnation"],
        worker_boot=workers[str(slot["slot"])]["boot"] if workers is not None else None,
        cursor=0,
        reason="",
        last_seen=clock,
    )
    db.execute("UPDATE slots SET job=? WHERE slot=?", (r["id"], r["slot"]))
    Calendar.save(db, r, "Dispatched")
    event(db, r, "Dispatched", r["execution_id"])


def recover_receipts(target, operation, command, scenario, epoch):
    """Read persisted acknowledgments for this operation, never retry command ingress."""
    if not scenario or not epoch:
        return None
    found = {}
    # Bound recovery cost. Search the tail first, where the latest operation resides.
    offset = 0
    for page_number in range(10):
        page = target.request(
            "/api/v1/evidence?"
            + urlencode(dict(scenario_id=scenario, offset=offset, limit=6))
        )
        if page["scenario_id"] != scenario or page["epoch"] != epoch:
            return None
        for item in page["operations"]:
            ack = item["acknowledgement"]
            if (
                item["operation_id"] == operation
                and ack["operation_id"] == operation
                and ack["command_name"] == command
                and ack["scenario_id"] == scenario
                and ack["satellite_epoch"] == page["epoch"]
            ):
                found[ack["stage"]] = ack
        stages = (
            "TRANSPORT",
            "LOADING",
            "RELEASE",
            "ACKNOWLEDGEMENT",
            "ONBOARD_EXECUTION",
        )
        if all(stage in found for stage in stages):
            ordered = [found[stage] for stage in stages]
            seq = [x["ack_sequence"] for x in ordered]
            if (
                [x["outcome"] for x in ordered]
                == [
                    "ACCEPTED",
                    "LOADED",
                    "RELEASED",
                    "ACKNOWLEDGED",
                    "SUCCEEDED",
                ]
                and len({x["command_digest"] for x in ordered}) == 1
                and all(a < b for a, b in zip(seq, seq[1:]))
            ):
                return dict(
                    operation_id=operation,
                    command_name=command,
                    outcome="SUCCEEDED",
                    receipts=ordered,
                    recovered=True,
                )
            return None
        if not page_number:
            offset = max(0, page["pagination"]["counts"]["operations"] - 6)
        else:
            offset = max(0, offset - 6)
        if offset == 0:
            break
    return None


def late_receipts(target, operation, command, state):
    """Read only. The DSS may still be committing the final stage at HTTP timeout."""
    if not state.get("scenario_id") or not state.get("epoch"):
        return None
    deadline = time.monotonic() + 1
    for delay in (0, 0.1, 0.25):
        if time.monotonic() + delay > deadline:
            break
        if delay:
            time.sleep(delay)
        try:
            proof = recover_receipts(
                target, operation, command, state["scenario_id"], state["epoch"]
            )
            if proof:
                return proof
        except Fault:
            continue
        except (KeyError, ValueError, TypeError):
            break
    return None


def driver_read(path, r, targets, request):
    """Expose only the assigned simulator's read APIs to a job's private driver."""
    route = request.get("driver_read")
    if route not in ("state", "telemetry"):
        return dict(id=request["id"], error="Unsupported driver read")
    try:
        with transaction(path, write=False) as db:
            current = booking(db, r["id"])
            if (
                current["execution_id"] != request["job"]
                or current["state"] not in LIVE
            ):
                return dict(id=request["id"], error="Execution closed")
            target = simulator(db, targets, current["destination"])
        result = target.request("/api/v1/" + route)
        return dict(id=request["id"], data=result)
    except Fault:
        return dict(id=request["id"], error="Simulator unavailable")


def send_once(path, r, targets, request, *, fingerprint=None):
    """Commit the command identity before the side effect. A lost result is never replayed."""
    operation = str(uuid.UUID(request["id"]))
    with transaction(path) as db:
        current = booking(db, r["id"])
        if request["job"] != current["execution_id"] or current["state"] not in LIVE:
            return
        existing = db.execute(
            "SELECT * FROM commands WHERE id=?", (operation,)
        ).fetchone()
        command = (
            request["driver_plan"][0]["name"]
            if "driver_plan" in request
            else request["command"]
        )
        check(
            isinstance(command, str) and 1 <= len(command) <= 128,
            "Invalid simulator command",
        )
        target = simulator(db, targets, current["destination"])
        if existing:
            if existing["booking"] != r["id"] or existing["result"] != "Pending":
                return
        else:
            db.execute(
                "INSERT INTO commands VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    operation,
                    r["id"],
                    r["satellite"],
                    r["destination"],
                    r["procedure"],
                    r["execution_id"],
                    command,
                    now_ms(),
                    "Pending",
                    None,
                    "",
                ),
            )
            event(db, r, "Issued", command + " · " + operation)
    start = time.monotonic()
    state = {}
    try:
        state = target.request("/api/v1/state")
        if "driver_epoch" in request and (
            state["epoch"] != request["driver_epoch"]
            or state["scenario_id"] != request.get("driver_scenario")
            or time.time() >= request.get("driver_deadline", 0)
        ):
            raise Fault(409, "dss_stale")
        if existing:
            raise Fault(503, "Interrupted after recording intent")
        if fingerprint and "command" in request:
            with transaction(path) as db:
                intent = booking(db, r["id"])
                check(
                    intent["execution_id"] == request["job"]
                    and intent["state"] in LIVE,
                    "Execution closed before simulator command",
                )
                intent["pending_effect"] = dict(
                    id=operation,
                    key=fingerprint,
                    command=command,
                    scenario=state["scenario_id"],
                    epoch=state["epoch"],
                )
                save(db, intent)
        response = (
            command_plan.submit(target, request, current, state, operation)
            if "driver_plan" in request
            else target.request(
                "/api/v1/commands",
                dict(
                    command_name=command,
                    confirmed=True,
                    arguments=request["arguments"],
                    expected_epoch=state["epoch"],
                    expected_revision=state["revision"],
                    operation_id=operation,
                ),
            )
        )
        outcome = {"UNCERTAIN": "Uncertain", "REJECTED": "Rejected"}.get(
            response["outcome"], response["outcome"]
        )
        if (
            response.get("operation_id") != operation
            or response.get("command_name") != command
        ):
            outcome = "Uncertain"
    except (Fault, KeyError) as err:
        outcome = (
            "Rejected"
            if isinstance(err, Fault) and err.status in (400, 409)
            else "Uncertain"
        )
        response = {"error": str(err)}
    recovered = False
    # A single matching receipt chain cannot prove a whole plan.
    if outcome == "Uncertain" and "driver_plan" not in request:
        proof = late_receipts(target, operation, command, state)
        if proof:
            recovered = True
            response, outcome = proof, proof["outcome"]
    elapsed = round(1000 * (time.monotonic() - start))
    with transaction(path) as db:
        db.execute(
            "UPDATE commands SET result=?,latency=?,receipt=? WHERE id=?",
            (outcome, elapsed, json.dumps(response), operation),
        )
        current = booking(db, r["id"])
        event(db, r, "Command " + outcome, command + " · " + operation)
        current.update(
            last_command=operation, command_result=outcome, release_failure=False
        )
        intent = current.get("pending_effect")
        current["confirmed"] = None
        if intent and intent["id"] == operation and outcome == "SUCCEEDED":
            current["confirmed"] = dict(id=operation, key=intent["key"])
        if outcome != "Uncertain":
            current.pop("pending_effect", None)
        current.pop("command_observation", None)
        if response.get("observation"):
            current["command_observation"] = response["observation"]
        if outcome != "SUCCEEDED" or recovered:
            if recovered:
                event(
                    db,
                    r,
                    "Reconciled",
                    "Confirmed simulator effect after reply loss. No retry.",
                )
            current.update(
                phase="FAULT",
                alert="Acknowledge required",
                uncertain=outcome == "Uncertain",
                serial=current["serial"] + 1,
                pending=None,
            )
        save(db, current)


def reconcile_intent(path, r, targets):
    """Only observe DSS evidence after a process died between send and commit."""
    intent = r["pending_effect"]
    with transaction(path, write=False) as db:
        target = simulator(db, targets, r["destination"])
    proof = recover_receipts(
        target, intent["id"], intent["command"], intent["scenario"], intent["epoch"]
    )
    if not proof:
        return
    with transaction(path) as db:
        current = booking(db, r["id"])
        if (
            current["state"] not in LIVE
            or current["execution_id"] != r["execution_id"]
            or current.get("pending_effect") != intent
        ):
            return
        if (
            db.execute(
                "UPDATE commands SET result='SUCCEEDED', receipt=? WHERE id=? AND booking=? AND execution=? AND command=? AND result IN ('Pending','Uncertain')",
                (
                    json.dumps(proof),
                    intent["id"],
                    r["id"],
                    r["execution_id"],
                    intent["command"],
                ),
            ).rowcount
            != 1
        ):
            return
        current.pop("pending_effect")
        current.update(
            last_command=intent["id"],
            command_result="SUCCEEDED",
            confirmed=dict(id=intent["id"], key=intent["key"]),
            uncertain=False,
            phase="RECOVERING",
            failed_tc=False,
            release_failure=False,
        )
        event(
            db,
            current,
            "Receipt reconciled",
            intent["id"] + " · verified all five stages",
        )
        save(db, current)


def confirmed_command(db, r):
    proof = r.get("confirmed")
    if (
        not proof
        or r.get("last_command") != proof["id"]
        or r.get("command_result") != "SUCCEEDED"
    ):
        return None
    row = db.execute(
        "SELECT receipt,command FROM commands WHERE booking=? AND execution=? AND id=? AND result='SUCCEEDED'",
        (r["id"], r["execution_id"], proof["id"]),
    ).fetchone()
    if row:
        receipt = json.loads(row["receipt"])
        if (
            receipt.get("operation_id") == proof["id"]
            and receipt.get("command_name") == row["command"]
            and receipt.get("outcome") == "SUCCEEDED"
        ):
            return proof
    return None


def invalidate_controls(r):
    """Keep the owner, but require a new tab lease and never replay an input."""
    if (r.get("pending") or {}).get("op") == "abort":
        r["abort_requested"] = True
    r.update(
        binding=None,
        lease=0,
        claim=r.get("claim")
        if (r.get("claim") or {}).get("expires", 0) > now_ms()
        else None,
        pending=None,
        epoch=r["epoch"] + 1,
        serial=r["serial"] + 1,
    )


def recover_context(path, satellite):
    # A surviving native stack is more precise than any disk checkpoint.
    with transaction(path) as db:
        for r in bookings(db):
            if r["satellite"] != satellite or r["state"] not in LIVE:
                continue
            if r.get("restore_pending") or r["state"] == "Uncertain":
                continue
            if (r.get("pending") or {}).get("op") == "abort":
                continue
            invalidate_controls(r)
            if r.get("phase") != "FAULT" and not r.get("failed_tc"):
                r.update(generation=r.get("generation", 0) + 1, floor=r["serial"])
                if r.get("phase") not in ("PAUSED", "PROMPT"):
                    r["alert"] = "Reconnecting · pause requested"
            event(db, r, "Context recovered", "Reconnecting to the same execution")
            save(db, r)


def recover_worker(db, r, ready, failed, assigned):
    """Reserve the same slot until a witnessed replacement restores or an admin settles."""
    boot = witness.replacement(r, ready)
    retry = (
        r.get("restore_attempt") == 1
        and r.get("phase") == "RECOVERING"
        and (
            not failed
            or failed.get("reason") == "Native Executor exited with status -9"
        )
    )
    blocked = (
        not r.get("checkpointing")
        or (r.get("restore_pending") and not retry)
        or r.get("abort_requested")
        or (r.get("pending") or {}).get("op") == "abort"
        or r.get("failed_tc")
        or r.get("phase") == "FAULT"
        or r.get("uncertain")
        or assigned.get("id") != r["execution_id"]
        or assigned.get("revision") != r["source_revision"]
        or db.execute(
            "SELECT 1 FROM commands WHERE booking=? AND result NOT IN ('SUCCEEDED','Rejected')",
            (r["id"],),
        ).fetchone()
    )
    if not blocked and boot:
        invalidate_controls(r)
        r.update(
            worker=ready["incarnation"],
            worker_boot=boot,
            last_seen=now_ms(),
            state="Running",
            phase="RECOVERING",
            alert="Restoring native checkpoint",
            reason="",
            restore_pending=True,
            restore_attempt=r.get("restore_attempt", 0) + 1,
            restores=r.get("restores", 0) + 1,
        )
        event(db, r, "Worker replaced", "Restoring checkpoint on the reserved slot")
    elif blocked or now_ms() - r["last_seen"] > 35000:
        if r["state"] != "Uncertain":
            if (r.get("pending") or {}).get("op") == "abort":
                r["abort_requested"] = True
            r.update(
                state="Uncertain",
                reason=failed.get("reason") or "No verified recovery point",
                alert="Outcome uncertain",
                pending=None,
            )
            event(db, r, "Uncertain", r["reason"])
    elif r.get("phase") != "RECOVERING":
        r.update(phase="RECOVERING", alert="Waiting for verified worker restart")
        event(db, r, "Worker lost", "Waiting for independent restart evidence")


def consume(db, r, msg):
    phase = msg["phase"]
    fields = msg.get("fields", {})
    if phase == "CHECKPOINT_READY" and not r.get("restore_pending"):
        r["checkpointing"] = True
        return
    if r.get("pending") and msg["serial"] >= r["pending"]["serial"]:
        r["pending"] = None
    # The native thread continues polling inside Send until the Context releases
    # the reply. Its line updates cannot clear an operator's acknowledgment hold.
    if (r.get("phase") == "FAULT" or r.get("failed_tc")) and phase not in TERMINAL:
        return
    r["checkpointing"] = bool(msg.get("checkpointing"))
    restored = r.get("restore_pending")
    if restored:
        check(phase == "PAUSED" and r["checkpointing"], "Expected a paused warm start")
        r["restore_pending"] = False
        r["restore_attempt"] = 0
        if msg.get("repaired"):
            event(
                db,
                r,
                "Checkpoint repaired",
                "Verified second copy of the same paused session",
            )
        event(db, r, "Checkpoint restored", fields.get("Csp", ""))
    if phase != r.get("phase"):
        event(
            db,
            r,
            phase,
            fields.get("ErrorMsg")
            or fields.get("Text")
            or fields.get("Prompt")
            or fields.get("Csp", ""),
        )
        r["serial"] += 1
    r.update(
        phase=phase,
        state="Running",
        alert={
            "PAUSED": "Resume required",
            "PROMPT": "Answer required",
            "INTERRUPTED": "Wait interrupted",
        }.get(phase),
        line=fields.get("Csp", ""),
        prompt=fields.get("Text") or fields.get("Prompt") or fields.get("Message"),
        choices=fields.get("OptionValues") or fields.get("ExpectedValues"),
    )
    if restored:
        r["alert"] = "Recovered · Resume required"
    if phase in ("RUNNING", "PROMPT", "FINISHED") and not r.get("actual_start"):
        r["actual_start"] = msg["at"]
    if phase in TERMINAL:
        telemetry.interrupt(db, r)
        r.update(
            state=phase,
            actual_end=msg["at"],
            alert=None,
            pending=None,
            binding=None,
            lease=0,
        )
        db.execute(
            "INSERT OR REPLACE INTO reports VALUES(?,?)",
            (r["id"], msg.get("report", "")),
        )
        db.execute("DELETE FROM seats WHERE booking=?", (r["id"],))
        db.execute(
            "UPDATE slots SET job=NULL, heartbeat=0 WHERE slot=? AND job=?",
            (r["slot"], r["id"]),
        )
        Calendar.save(db, r, "Native terminal status")


def child_catalog(revisions, satellite, parent):
    """Pin unambiguous approved names at dispatch, preferring a satellite's own library."""
    catalog = {}
    for scope in ("*", satellite):
        local = {}
        for child in revisions:
            if (
                child["sat"] != scope
                or not child["active"]
                or child["status"] != "Approved"
                or child["name"] == parent
            ):
                continue
            for name in (child["name"], child["folder"] + "/" + child["name"]):
                local[name] = child["id"] if name not in local else None
        catalog.update(local)
    return {name: rev for name, rev in catalog.items() if rev}


def reconcile(path, key, targets):
    with transaction(path, write=False) as db:
        r = booking(db, key)
        source = get(db, "revision", r["source_revision"])
    folder = slot_dir(r["slot"])
    inbox, out = folder / "in", folder / "out"
    job = r["execution_id"]
    write(
        inbox / "supervisor",
        dict(
            time=time.time(),
            job=job,
            generation=r.get("generation", 0),
            floor=r.get("floor", 0),
            held_command=r.get("last_command")
            if r.get("phase") == "FAULT" or r.get("failed_tc")
            else None,
        ),
    )
    assigned = read(inbox / "job")
    if r.get("pending_effect") and witness.replacement(r, read(out / "ready")):
        try:
            reconcile_intent(path, r, targets)
        except (Fault, KeyError, ValueError):
            LOG.warning("Unverified command on %s, holding reservation", key)
    # Only the original dispatch may issue a fresh job. A missing or
    # mismatched assignment on a live run is never reconstructed from HEAD.
    if r["state"] != "Preparing" and (
        assigned.get("id") != job
        or assigned.get("revision") != r["source_revision"]
        or assigned.get("source") != source["source"]
        or (
            r.get("restore_pending")
            and (
                assigned.get("satellite") != r["satellite"]
                or assigned.get("destination") != r["destination"]
            )
        )
    ):
        with transaction(path) as db:
            current = booking(db, key)
            if (
                current["state"] in LIVE
                and current["state"] != "Uncertain"
                and current["execution_id"] == job
            ):
                current.update(
                    state="Uncertain",
                    reason="Missing or inconsistent execution assignment",
                    alert="Outcome uncertain",
                    pending=None,
                    checkpointing=False,
                )
                event(db, current, "Uncertain", current["reason"])
                save(db, current)
        return
    if r.get("restore_pending") and assigned.get("incarnation") != r["worker"]:
        ready = read(out / "ready")
        if r["state"] == "Uncertain":
            return
        if ready.get("incarnation") != r["worker"] or now_ms() - r["last_seen"] > 35000:
            with transaction(path) as db:
                current = booking(db, key)
                if current.get("restore_pending") and current["state"] in LIVE:
                    recover_worker(db, current, ready, {}, assigned)
                    save(db, current)
            return
        try:
            witness.require_current(r)
        except Fault:
            return
        for name in ("command", "reply"):
            (inbox / name).unlink(missing_ok=True)
        with transaction(path, write=False) as db:
            confirmed = confirmed_command(db, r)
        assigned = dict(
            assigned,
            confirmed=confirmed,
            incarnation=r["worker"],
            capability=secrets.token_hex(32),
            restore=r["restores"],
            cursor=r["cursor"],
            serial=r["serial"],
            epoch=r["epoch"],
            generation=r.get("generation", 0),
            last_command=r.get("last_command"),
        )
        write(inbox / "job", assigned)
    if assigned.get("id") != job:
        # Keep the native ten-second IPC deadline. Bound simultaneous cold starts,
        # independently of the number of running or paused native sessions.
        with transaction(path, write=False) as db:
            waiting = sorted(
                (v["dispatched"], v["sequence"], v["id"])
                for v in bookings(db)
                if v["state"] == "Preparing"
            )
            if key not in {x[2] for x in waiting[:2]}:
                return
            children = child_catalog(
                records(db, "revision").values(), r["satellite"], source["name"]
            )
            dictionary = dss_database.saved(db, r["destination"])
        for name in ("command", "reply"):
            (inbox / name).unlink(missing_ok=True)
        assigned = dict(
            id=job,
            assigned_ms=now_ms(),
            satellite=r["satellite"],
            destination=r["destination"],
            generation=r.get("generation", 0),
            serial=r["serial"],
            epoch=r["epoch"],
            capability=secrets.token_hex(32),
            incarnation=r["worker"],
            name=source["name"],
            source=source["source"],
            mode=r["execution_mode"],
            driver="generic" if os.environ.get("SPELL_GENERIC_DRIVER") else None,
            revision=r["source_revision"],
            children=children,
            aliases=dss_database.aliases(dictionary),
            dictionary_version=dictionary.get("version", 0),
            dictionary_digest=dictionary.get("digest"),
            test=bool(r.get("test")),
        )
        write(inbox / "job", assigned)
    capability = assigned["capability"]
    ready = read(out / "ready")
    failed = read(out / "failed")
    if failed.get("job") != job or failed.get("incarnation") != r["worker"]:
        failed = {}
    msgs = []
    for pos in range(r["cursor"] + 1, r["cursor"] + 65):
        msg = read(out / (job + "." + str(pos)))
        if not msg:
            break
        msgs.append(verify(capability, job + "." + str(pos), msg))
    with transaction(path) as db:
        r = booking(db, key)
        if r["state"] not in LIVE or r["execution_id"] != job:
            return
        for msg in msgs:
            r["cursor"] += 1
            consume(db, r, msg)
            if r["state"] in TERMINAL:
                break
        if r["state"] in LIVE:
            if r["state"] == "Preparing" and assigned.get("incarnation") == r["worker"]:
                # Queue time belongs to the scheduler. The immutable assignment
                # is the first instant at which a slot can load this procedure.
                r["last_seen"] = max(r["last_seen"], assigned.get("assigned_ms", 0))
            if ready.get("job") == job and ready.get("incarnation") == r["worker"]:
                r["last_seen"] = int(ready["time"] * 1000)
            replaced = (
                ready.get("incarnation")
                and ready["incarnation"] != r["worker"]
                and ready.get("time", 0) * 1000 > r["dispatched"]
            )
            if failed or replaced or now_ms() - r["last_seen"] > 35000:
                if len(msgs) < 64:
                    recover_worker(db, r, ready, failed, assigned)
                save(db, r)
                return
            pending = r.get("pending")
            if r.get("failed_tc") and r["state"] == "Running":
                r.update(phase="PAUSED", alert="Resume required")
            if pending and pending["op"] == "ack":
                r.update(
                    phase="PAUSED",
                    pending=None,
                    alert="Resume required",
                    failed_tc=True,
                )
                event(db, r, "Acknowledged", "No retry")
            elif pending and r.get("failed_tc") and pending["op"] == "run":
                r.update(
                    failed_tc=False,
                    pending=None,
                    release_failure=True,
                    phase="RUNNING",
                    alert=None,
                )
                event(db, r, "Reply released", "Resume without command retry")
        save(db, r)
    if r["state"] in TERMINAL or r["state"] == "Uncertain":
        return
    if r.get("pending"):
        write(
            inbox / "command",
            sign(capability, "command", dict(r["pending"], id=job, epoch=r["epoch"])),
        )
    request = read(out / "request")
    if (
        request.get("job") == job
        and request.get("incarnation", r["worker"]) == r["worker"]
    ):
        request = verify(capability, "request", request)
        if "child" in request:
            if read(inbox / "reply").get("id") == request["id"]:
                return
            reply = dict(id=request["id"], error="Unavailable child procedure")
            revision = assigned.get("children", {}).get(request["child"])
            if revision:
                with transaction(path) as db:
                    current = booking(db, key)
                    child = get(db, "revision", revision)
                    if (
                        current["execution_id"] == job
                        and current["state"] in LIVE
                        and child["status"] == "Approved"
                        and child["active"]
                        and child["sat"] in ("*", current["satellite"])
                    ):
                        reply = dict(
                            id=request["id"],
                            revision=revision,
                            name=child["name"],
                            source=child["source"],
                            mode=child["mode"],
                        )
                        event(
                            db,
                            current,
                            "Child revision",
                            child["name"] + " @ " + revision,
                        )
            write(inbox / "reply", sign(capability, "reply", reply))
        elif "shared" in request:
            if read(inbox / "reply").get("id") != request["id"]:
                with transaction(path) as db:
                    current = booking(db, r["id"])
                    if current["execution_id"] != job or current["state"] not in LIVE:
                        return
                    target = json.dumps(
                        [current["satellite"], current["destination"], current["test"]]
                    )
                    reply = blackboard.exchange(db, target, job, request)
                write(inbox / "reply", sign(capability, "reply", reply))
        elif "driver_read" in request:
            if read(inbox / "reply").get("id") != request["id"]:
                reply = driver_read(path, r, targets, request)
                write(inbox / "reply", sign(capability, "reply", reply))
        elif "observe" in request:
            if read(inbox / "reply").get("id") == request["id"]:
                return
            with transaction(path, write=False) as db:
                target = simulator(db, targets, r["destination"])
            observed = request["observe"]
            if isinstance(observed, str):
                request = dict(
                    request,
                    observe=assigned.get("aliases", {})
                    .get("telemetry", {})
                    .get(observed, observed),
                )
            reply = telemetry.advance(path, r, request, target)
            if reply:
                write(inbox / "reply", sign(capability, "reply", reply))
        elif r.get("last_command") != request["id"]:
            fingerprint = command_key(request)
            if isinstance(request.get("command"), str):
                command = request["command"]
                request = dict(
                    request,
                    command=assigned.get("aliases", {})
                    .get("commands", {})
                    .get(command, command),
                )
            send_once(path, r, targets, request, fingerprint=fingerprint)
        elif (
            r["command_result"] == "SUCCEEDED"
            and r["phase"] != "FAULT"
            and not r.get("failed_tc")
        ) or r.get("release_failure"):
            write(
                inbox / "reply",
                sign(
                    capability,
                    "reply",
                    dict(
                        id=r["last_command"],
                        outcome=r["command_result"],
                        observation=r.get("command_observation"),
                    ),
                ),
            )


def tick(path, satellite, targets, enqueue=None):
    # Probe once per destination outside the writer transaction. A booking that
    # arrived during the probe gets a fresh observation on the next iteration.
    with transaction(path, write=False) as db:
        clock = now_ms()
        local = [r for r in bookings(db) if r["satellite"] == satellite]
        due = {
            r["destination"]
            for r in local
            if r["start"] + (150 if r["mode"] == "now" else 0) <= clock
            and r["state"] in ("Booked", "Waiting for resource")
        }
        if not due and not any(r["state"] in LIVE for r in local):
            heartbeat = db.execute(
                "SELECT heartbeat FROM instances WHERE sat=?", (satellite,)
            ).fetchone()
            if (
                heartbeat
                and clock - heartbeat[0] < 1000
                and records(db, "satellite").get(satellite, {}).get("enabled")
            ):
                return True
        available = {}
        for dest in due:
            try:
                available[dest] = bool(
                    simulator(db, targets, dest).request("/api/v1/state")["epoch"]
                )
            except (Fault, KeyError, ValueError):
                available[dest] = False
    with transaction(path) as db:
        sat = records(db, "satellite").get(satellite)
        if not sat:
            return False
        clock = now_ms()
        db.execute("INSERT OR REPLACE INTO instances VALUES(?,?)", (satellite, clock))
        local = [r for r in bookings(db) if r["satellite"] == satellite]
        for r in sorted(
            local, key=lambda x: (x["start"], x["priority"], x["sequence"])
        ):
            if (
                r["state"] in ("Booked", "Waiting for resource")
                and r["destination"] in available
            ):
                # Immediate acceptance and dispatch are separate commits.
                # Allow the booking response to reach the caller before
                # dispatch, even when the scheduler is already awake.
                if r["mode"] == "now" and clock - r["start"] < 150:
                    continue
                dispatch_due(db, sat, r, clock, available[r["destination"]])
        live = [r["id"] for r in local if r["state"] in LIVE]
        if (
            not sat["enabled"]
            and not live
            and not any(r["state"] in ("Booked", "Waiting for resource") for r in local)
        ):
            db.execute("DELETE FROM instances WHERE sat=?", (satellite,))
            return False
    for key in live:
        if enqueue is None:
            reconcile(path, key, targets)
        else:
            enqueue(key)
    return True


def context_loop(path, sat, targets, key, local):
    from .context_rpc import ContextServer

    # Keep deadline processing independent from slow receipt reads and
    # worker filesystem I/O. Only one reconciliation may touch a given run.
    recover_context(path, sat)
    pending = {}

    def poll(run):
        try:
            reconcile(path, run, targets)
        except Exception:
            LOG.exception("Reconciliation failed for %s", run)

    with (
        ContextServer(path, sat, targets, key, local) as rpc,
        ThreadPoolExecutor(max_workers=4, thread_name_prefix="reconcile") as pool,
    ):

        def enqueue(run):
            if run not in pending:
                pending[run] = pool.submit(poll, run)

        LOG.warning("Context online satellite=%s pid=%d", sat, os.getpid())
        while tick(path, sat, targets, enqueue):
            if not rpc.thread.is_alive():
                raise RuntimeError("Context RPC listener stopped")
            time.sleep(0.12)
            pending = {
                run: future for run, future in pending.items() if not future.done()
            }


def supervise(path, slots, targets, stop, rpc_key, local):
    from .context_rpc import derive

    processes = {}
    try:
        while not stop.wait(0.45):
            try:
                poll_workers(path, slots)
            except sqlite3.OperationalError:
                LOG.exception("Heartbeat write unavailable. Retrying on the next poll.")
                continue
            with transaction(path, write=False) as db:
                satellites = records(db, "satellite")
                draining = {
                    r["satellite"]
                    for r in bookings(db)
                    if r["state"] in LIVE + ("Booked", "Waiting for resource")
                }
            for name, child in list(processes.items()):
                if not child.is_alive():
                    child.join()
                    del processes[name]
            for name, sat in satellites.items():
                if name not in processes and (sat["enabled"] or name in draining):
                    child = get_context("spawn").Process(
                        target=context_loop,
                        args=(path, name, targets, derive(rpc_key, name), local),
                        daemon=True,
                    )
                    child.start()
                    processes[name] = child
    finally:
        for child in processes.values():
            child.terminate()
            child.join(3)
