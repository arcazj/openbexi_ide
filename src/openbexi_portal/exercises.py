"""Versioned, simulation-only SPELL training procedures."""

from importlib.resources import files

from .language_cases import CASES

EXERCISES = {
    **{
        name: (
            "Test",
            "automatic",
            files("openbexi_portal.procedures")
            .joinpath(name + ".py")
            .read_text(encoding="utf8"),
        )
        for name in ("prompt_checkout", "telemetry_checkout")
    },
    "maneuver_checkout": (
        "BUS",
        "automatic",
        '''"""Point off axis, verify stable lock, then ask about the return leg."""
from spell.lang.constants import YES_NO
from spell.lang.functions import Prompt
from spell.lang.modifiers import Type
from openbexi_sim import ReadTLM, Slew, WaitTLM

if ReadTLM("TM.POWER.SAFE_MODE"):
    raise RuntimeError("Safe mode active")
home = ReadTLM("TM.AOCS.ANGLE")
offset = 35 if home <= 140 else -35
Slew(home + offset, seconds=18)
WaitTLM("TM.AOCS.PROGRESS", ">=", 80, timeout=30)
WaitTLM("TM.AOCS.ERROR", "<=", 0.1, timeout=10, stable=2)
WaitTLM("TM.AOCS.STATUS", "==", "LOCKED", timeout=10, stable=3)

if Prompt("Return to the initial pointing angle?", {Type: YES_NO}):
    Slew(home, seconds=12)
    WaitTLM("TM.AOCS.STATUS", "==", "LOCKED", timeout=22, stable=3)
    if abs(ReadTLM("TM.AOCS.ANGLE") - home) > 0.1:
        raise RuntimeError("Return check failed")
''',
    ),
    "survey_sweep": (
        "Payload",
        "manual",
        '''"""Run a manual three-position survey and restore the original payload state."""
from openbexi_sim import ReadTLM, Send, Slew, WaitTLM

initial = ReadTLM("TM.PAYLOAD.ENABLED")
home = ReadTLM("TM.AOCS.ANGLE")
if ReadTLM("TM.POWER.BATTERY_ENERGY") < 40:
    raise RuntimeError("Insufficient simulated energy")
for target in (-20, 0, 20):
    Slew(target, seconds=7)
    WaitTLM("TM.AOCS.STATUS", "==", "LOCKED", timeout=18, stable=2)
    if not initial:
        Send("CMD1")
    WaitTLM("TM.PAYLOAD.ENABLED", "==", True, timeout=5)
    if not initial:
        Send("CMD2")
        WaitTLM("TM.PAYLOAD.ENABLED", "==", False, timeout=5)
Slew(home, seconds=8)
WaitTLM("TM.AOCS.PROGRESS", "==", 100, timeout=20)
''',
    ),
    "lock_recovery": (
        "Test",
        "automatic",
        '''"""Exercise a short timeout, then reacquire without repeating the command."""
from openbexi_sim import ReadTLM, Slew, WaitTLM

home = ReadTLM("TM.AOCS.ANGLE")
Slew(-15 if home >= 0 else 15, seconds=10)
try:
    WaitTLM("TM.AOCS.STATUS", "==", "LOCKED", timeout=3)
except TimeoutError:
    WaitTLM("TM.AOCS.PROGRESS", ">=", 95, timeout=18)
    WaitTLM("TM.AOCS.STATUS", "==", "LOCKED", timeout=8, stable=3)
if abs(ReadTLM("TM.AOCS.RATE")) > 0.01:
    raise RuntimeError("Unexpected residual motion")
''',
    ),
    **{
        name: ("Test", "automatic", case.source)
        for name, case in CASES.items()
        if case.publish
    },
}


# Only public distribution sources belong here. Custom revisions live in the registry.
INITIAL = {
    "commissioning": (
        "BUS",
        "automatic",
        'from spell.lang.constants import YES_NO\nfrom spell.lang.functions import Prompt\nfrom spell.lang.modifiers import Type\n\nanswer = Prompt("Complete the simulator checkout?", {Type: YES_NO})\nassert answer is True\n',
    ),
    "status_check": (
        "BUS",
        "manual",
        "import time\n\nfor tick in range(6):\n    time.sleep(1)\n",
    ),
    "payload_enable": (
        "Payload",
        "automatic",
        'from openbexi_sim import Send\n\nSend("CMD1")\n',
    ),
    "pass_report": ("Test", "automatic", "import time\n\ntime.sleep(5)\n"),
    **EXERCISES,
}
