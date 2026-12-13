"""Context-owned telemetry checks. Browsers only replay persisted observations."""

import json
import math
import operator
import uuid

from .storage import LIVE, Fault, booking, event, now_ms, transaction

COMPARE = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    "<": operator.lt,
    ">=": operator.ge,
    "<=": operator.le,
}


def start(request, now):
    channel, op, value = request["observe"], request["comparison"], request["expected"]
    timeout, stable, line = request["timeout"], request["stable"], request["line"]
    if not (
        isinstance(channel, str)
        and 0 < len(channel) <= 120
        and type(line) is int
        and 1 <= line <= 32768
        and type(timeout) in (float, int)
        and 0.1 <= timeout <= 600
        and type(stable) is int
        and 1 <= stable <= 60
        and (
            op == "read"
            or (
                op in COMPARE
                and (
                    type(value) in (int, float)
                    and math.isfinite(value)
                    or type(value) is bool
                    or isinstance(value, str)
                    and len(value) <= 120
                )
            )
        )
    ):
        raise ValueError("Invalid observation")
    return dict(
        id=str(uuid.UUID(request["id"])),
        channel=channel,
        line=line,
        comparison=op,
        expected=value,
        started=now,
        deadline=now + round(timeout * 1000),
        status="Waiting",
        stable=stable,
        consecutive=0,
        samples=[],
        count=0,
    )


def observe(trace, packet, now):
    """A stable match requires consecutive distinct valid acquisitions."""
    if now >= trace["deadline"]:
        trace["status"] = "Timed out"
        return
    if (
        packet is not None
        and trace.setdefault("epoch", packet["epoch"]) != packet["epoch"]
    ):
        trace["status"] = "DSS changed"
        return
    item = (
        next((s for s in packet["samples"] if s["item_id"] == trace["channel"]), None)
        if packet
        else None
    )
    sample = dict(at=now, quality="Unavailable", value=None)
    if item:
        trace["unit"] = item.get("unit", "")
        sample.update(
            quality=item["quality"],
            value=item["engineering"]["value"],
            acquired=item["acquired_at_unix_ns"],
        )
        if item.get("validity") != "VALID":
            sample["quality"] = "Invalid"
        if item.get("derived"):
            sample.update(
                {k: item[k] for k in ("progress", "angle", "rate", "target", "phase")}
            )
    trace["samples"].append(sample)
    trace["count"] += 1
    # Retain the first sample and the most recent window for long waits.
    if len(trace["samples"]) > 160:
        del trace["samples"][1]
    if sample["quality"] != "GOOD":
        trace["consecutive"] = 0
        return
    op = trace["comparison"]
    if op == "read":
        trace["status"] = "Read"
        return
    a, b = sample["value"], trace["expected"]
    if type(a) is not type(b) and not (
        type(a) in (int, float) and type(b) in (int, float)
    ):
        trace["status"] = "Type mismatch"
        return
    if not COMPARE[op](a, b):
        trace["consecutive"] = 0
    elif sample["acquired"] > trace.get("last_match", -1):
        trace["consecutive"] += 1
        trace["last_match"] = sample["acquired"]
        if trace["consecutive"] >= trace["stable"]:
            trace["status"] = "Satisfied"


def advance(path, row, request, target):
    key = request.get("id")
    with transaction(path, write=False) as db:
        old = db.execute(
            "SELECT record FROM observations WHERE booking=? AND id=?", (row["id"], key)
        ).fetchone()
        if (
            not old
            and db.execute(
                "SELECT count(*) FROM observations WHERE booking=?", (row["id"],)
            ).fetchone()[0]
            >= 256
        ):
            return dict(id=key, status="Observation limit")
    try:
        trace = json.loads(old[0]) if old else start(request, now_ms())
    except (ValueError, KeyError, TypeError, OverflowError, AttributeError):
        return dict(id=key, status="Invalid observation")
    if trace["status"] == "Waiting":
        if trace["samples"] and now_ms() - trace["samples"][-1]["at"] < 320:
            return
        try:
            packet = target.request("/api/v1/telemetry")
        except Fault:
            packet = None
        observe(trace, packet, now_ms())
        if trace["status"] != "Waiting":
            trace["ended"] = now_ms()
        with transaction(path) as db:
            current = booking(db, row["id"])
            if (
                current["state"] not in LIVE
                or current["execution_id"] != request["job"]
            ):
                return
            db.execute(
                "INSERT INTO observations VALUES(?,?,?) ON CONFLICT(id) DO UPDATE "
                "SET record=excluded.record WHERE observations.booking=excluded.booking",
                (key, row["id"], json.dumps(trace)),
            )
            if not old and trace["comparison"] != "read":
                event(db, row, "TLM wait", trace["channel"])
            if trace["status"] != "Waiting":
                event(
                    db,
                    row,
                    "TLM " + trace["status"],
                    trace["channel"]
                    + " · "
                    + str(trace["samples"][-1]["value"] if trace["samples"] else "—"),
                )
    if trace["status"] != "Waiting":
        return dict(
            id=key,
            status=trace["status"],
            value=trace["samples"][-1]["value"] if trace["samples"] else None,
        )


def interrupt(db, row):
    for key, record in db.execute(
        "SELECT id,record FROM observations WHERE booking=?", (row["id"],)
    ).fetchall():
        trace = json.loads(record)
        if trace["status"] == "Waiting":
            trace.update(status="Interrupted", ended=now_ms())
            db.execute(
                "UPDATE observations SET record=? WHERE id=?", (json.dumps(trace), key)
            )
            event(db, row, "TLM interrupted", trace["channel"])
