"""Check every DSS channel in one snapshot and report its current value in ASRUN."""

import math
import time

from openbexi_sim import ReadAllTLM
from spell.lang.functions import Display

# Minimum GENERIC catalog including the six pointing channels. Additional
# channels in the packet are checked and printed as well. Names are case sensitive.
required = {
    "TM.POWER.BUS_VOLTAGE",
    "TM.POWER.SAFE_MODE",
    "TM.POWER.BATTERY_ENERGY",
    "TM.POWER.LOAD",
    "TM.POWER.GENERATION",
    "TM.POWER.HEATER",
    "TM.THERMAL.MODE",
    "TM.CORE.COMMAND_COUNT",
    "TM.CORE.LAST_COMMAND",
    "TM.CORE.TICK",
    "TM.CORE.MODE",
    "TM.PAYLOAD.ENABLED",
    "TM.PAYLOAD.SETPOINT",
    "TM.PAYLOAD.TEMPERATURE",
    "TM.PAYLOAD.DATA_COUNT",
    "TMparam",
    "TMparam1",
    "TMparam2",
    "TMparam3",
    "tm1",
    "tm2",
    "TM1",
    "TM.AOCS.ANGLE",
    "TM.AOCS.RATE",
    "TM.AOCS.ERROR",
    "TM.AOCS.PROGRESS",
    "TM.AOCS.STATUS",
    "TM.AOCS.TARGET",
}


def valid_value(kind, value):
    if kind == "BOOLEAN":
        return type(value) is bool
    if kind == "STRING":
        return type(value) is str
    if kind == "UINT64":
        return type(value) is int and 0 <= value < 2**64
    if kind == "INT64":
        return type(value) is int and -(2**63) <= value < 2**63
    return (
        kind == "FINITE_DOUBLE" and type(value) in (int, float) and math.isfinite(value)
    )


def utc(ns):
    if type(ns) is not int or ns <= 0:
        return "unknown"
    seconds, nanos = divmod(ns, 1000000000)
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(seconds)) + ".%03dZ" % (
        nanos // 1000000
    )


packet = ReadAllTLM()
Display(
    "Telemetry snapshot %s | revision %s | sequence %s"
    % (packet["database_revision"], packet["revision"], packet["sequence"])
)
seen = set()
failures = 0
for sample in packet["samples"]:
    name = sample.get("item_id", "")
    engineering = sample.get("engineering") or {}
    value = engineering.get("value")
    quality = sample.get("quality", "UNKNOWN")
    validity = sample.get("validity", "UNKNOWN")
    acquired = utc(sample.get("acquired_at_unix_ns"))
    issues = []
    if not name or name in seen:
        issues.append("duplicate or unnamed channel")
    seen.add(name)
    if quality != "GOOD" or validity != "VALID":
        issues.append(sample.get("quality_reason") or "unusable sample")
    if not valid_value(engineering.get("type"), value):
        issues.append("invalid engineering value")
    if acquired == "unknown":
        issues.append("missing acquisition time")
    unit = sample.get("unit") or ""
    reading = (repr(value) + " " + unit).rstrip()
    if "raw" in sample:
        reading += " (raw %r)" % sample["raw"]["value"]
    status = "PASS"
    if issues:
        status = "FAIL " + ", ".join(issues)
        failures += 1
    Display(
        "TLM %s = %s | %s/%s | %s | %s"
        % (name, reading, quality, validity, acquired, status)
    )

missing = required - seen
for name in sorted(missing):
    Display("TLM %s = MISSING | FAIL" % name)

Display(
    "Telemetry checkout: %d samples, %d failed, %d missing"
    % (len(packet["samples"]), failures, len(missing))
)
if failures or missing:
    raise RuntimeError("Telemetry checkout failed. Review FAIL entries in ASRUN.")
