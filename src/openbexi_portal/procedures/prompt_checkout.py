"""Test every SPELL 2.4.4 prompt type. Follow each instruction in the controller tab."""

from spell.lang.constants import (
    ALPHA,
    CANCEL,
    DATE,
    LIST,
    NO,
    NUM,
    OK,
    OK_CANCEL,
    YES,
    YES_NO,
)
from spell.lang.functions import Display, Prompt
from spell.lib.adapter.utctime import TIME

# Language Reference 4.12, examples 114-118. Test the value AND its type.
results = []


def check(label, actual, expected):
    matched = type(actual) is type(expected) and actual == expected
    results.append(matched)
    status = "PASS" if matched else "FAIL"
    Display(
        "%s %s returned %r (%s), expected %r"
        % (status, label, actual, type(actual).__name__, expected)
    )


Display("Prompt checkout started. Use the indicated test inputs only.")
check("P01 OK", Prompt("P01 OK - select OK", OK), True)
check("P02 CANCEL", Prompt("P02 CANCEL - select Cancel", Type=CANCEL), False)
check("P03 OK_CANCEL", Prompt("P03 OK_CANCEL - select OK", Type=OK_CANCEL), True)
check("P04 OK_CANCEL", Prompt("P04 OK_CANCEL - select Cancel", Type=OK_CANCEL), False)
check("P05 YES", Prompt("P05 YES - select Yes", Type=YES), True)
check("P06 NO", Prompt("P06 NO - select No", Type=NO), False)
check("P07 YES_NO", Prompt("P07 YES_NO - select Yes", Type=YES_NO), True)
check("P08 YES_NO", Prompt("P08 YES_NO - select No", Type=YES_NO), False)
check("P09 ALPHA", Prompt("P09 ALPHA - enter Orbit42", Type=ALPHA), "Orbit42")
check("P10 NUM integer", Prompt("P10 NUM - enter 42", Type=NUM), 42)
check("P11 NUM decimal", Prompt("P11 NUM - enter -3.25", Type=NUM), -3.25)
stamp = Prompt("P12 DATE - enter 2026/12/12 14:30:00", Type=DATE)
check("P12 DATE", stamp, TIME("2026/12/12 14:30:00"))

labels = ["Standby", "Survey"]
letters = ["A:Standby", "B:Survey"]
digits = ["1:Standby", "2:Survey"]
check("P13 LIST key", Prompt("P13 LIST - select Survey", letters, Type=LIST), "B")
check("P14 LIST digit key", Prompt("P14 LIST - select Survey", digits, Type=LIST), "2")
check(
    "P15 LIST|NUM", Prompt("P15 LIST|NUM - select Survey", labels, Type=LIST | NUM), 1
)
check(
    "P16 LIST|ALPHA",
    Prompt("P16 LIST|ALPHA - select Survey", labels, Type=LIST | ALPHA),
    "Survey",
)

# No time limit, then a reminder with no default, then a timed choice.
check("P17 Timeout=0", Prompt("P17 No deadline - select OK", Type=OK, Timeout=0), True)
check(
    "P18 Timeout",
    Prompt("P18 Wait at least 3 seconds, then select OK", Type=OK, Timeout=3),
    True,
)
choice = Prompt(
    "P19 Do not answer. Wait for the default Standby.",
    letters,
    Type=LIST,
    Timeout=5,
    Default="A",
)
check("P19 Default", choice, "A")
Display("Prompt checkout: %d/%d passed" % (sum(results), len(results)))
if not all(results):
    raise RuntimeError("Prompt checkout failed. Review FAIL entries in ASRUN.")
