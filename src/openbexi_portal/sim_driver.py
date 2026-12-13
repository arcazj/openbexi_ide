"""Minimal GENERIC simulator command adapter loaded inside the isolated Executor."""

import json
import os
from pathlib import Path
import sys
import time
import uuid


def Send(command, arguments=None):
    """Submit once. Only the Context selects a target, authorizes and sends the TC."""
    value = _exchange(command=command, arguments=arguments or [])
    if value["outcome"] != "SUCCEEDED":
        raise RuntimeError("Simulator command rejected")
    return True


def Slew(angle, seconds=12):
    """Start a bounded pointing exercise on this session's simulator."""
    if type(seconds) is not int or not 2 <= seconds <= 60 or not -180 <= angle <= 180:
        raise ValueError("Invalid pointing exercise")
    return Send(
        "TCNAME",
        [
            dict(
                name="ARG1", value=float(angle), value_type="FLOAT", value_format="ENG"
            ),
            dict(
                name="ARG2",
                value=64000 + seconds,
                value_type="LONG",
                value_format="ENG",
            ),
        ],
    )


def ReadTLM(channel):
    return _observe(channel, sys._getframe(1).f_lineno, "read", None, 5, 1)


def ReadAllTLM():
    """Read one complete telemetry packet from the session's assigned simulator."""
    reply = _exchange(driver_read="telemetry")
    if "error" in reply:
        raise RuntimeError(reply["error"])
    packet = reply["data"]
    return {
        k: packet[k] for k in ("database_revision", "revision", "sequence", "samples")
    }


def WaitTLM(channel, comparison, expected, timeout=30, stable=1):
    return _observe(
        channel, sys._getframe(1).f_lineno, comparison, expected, timeout, stable
    )


def _observe(channel, line, comparison, expected, timeout, stable):
    result = _exchange(
        observe=channel,
        line=line,
        comparison=comparison,
        expected=expected,
        timeout=timeout,
        stable=stable,
    )
    if result["status"] == "Timed out":
        raise TimeoutError(channel)
    if result["status"] not in ("Satisfied", "Read"):
        raise RuntimeError(channel + " · " + result["status"])
    return result["value"]


def _exchange(**payload):
    import fcntl

    # Native driver and companion helper calls share a single signed mailbox.
    with open("/tmp/spell-mailbox.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _request(**payload)


def _request(*, stopped=None, **payload):
    if __name__ == "sim_driver":
        from spool import sign, verify
        from continuation import Continuation
    else:
        from _slot_protocol import sign, verify
        from _slot_continuation import Continuation

    assignment = json.loads(Path("/in/job").read_bytes())
    capability = assignment["capability"]
    payload.update(id=str(uuid.uuid4()), job=os.environ["SPELL_JOB"])
    files = Continuation()
    files.before_request(payload)
    protect = (
        payload.get("observe")
        and payload.get("comparison") != "read"
        and (files.root / "active").exists()
    )
    if protect:
        files.seal()
    try:
        return _wait_reply(assignment, capability, payload, stopped, sign, verify)
    finally:
        if protect:
            files.standby.invalidate()


def _wait_reply(assignment, capability, payload, stopped, sign, verify):
    key = payload["id"]
    payload["incarnation"] = assignment["incarnation"]
    temp = Path("/out/.request")
    temp.write_text(json.dumps(sign(capability, "request", payload)))
    temp.replace("/out/request")
    deadline = (
        time.monotonic() + 6
        if "driver_read" in payload or "shared" in payload or "child" in payload
        else None
    )
    while True:
        if stopped is not None and stopped():
            raise RuntimeError("Session ended while waiting for a command result")
        response = Path("/in/reply")
        if response.exists():
            value = json.loads(response.read_bytes())
            if value.get("id") == key:
                return verify(capability, "reply", value)
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError("No reply to simulator read")
        time.sleep(0.03)
