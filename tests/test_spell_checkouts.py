"""Fault injection for read-only simulator exercises. Native coverage uses Docker."""

import sys
from types import SimpleNamespace

import pytest

from openbexi_portal import sim_driver
from openbexi_portal.exercises import EXERCISES
from openbexi_portal.language import validate_source


@pytest.fixture
def report(monkeypatch):
    lines = []
    monkeypatch.setitem(sys.modules, "openbexi_sim", sim_driver)
    monkeypatch.setitem(
        sys.modules, "spell.lang.functions", SimpleNamespace(Display=lines.append)
    )
    return lines


def sample(name, value=0, kind="UINT64"):
    return dict(
        item_id=name,
        engineering={"type": kind, "value": value},
        quality="GOOD",
        validity="VALID",
        acquired_at_unix_ns=1780000000123456789,
    )


def run_snapshot(monkeypatch, rows):
    requests = []

    def exchange(**payload):
        requests.append(payload)
        return dict(
            data=dict(database_revision="test", revision=4, sequence=5, samples=rows)
        )

    monkeypatch.setattr(sim_driver, "_exchange", exchange)
    folder, mode, source = EXERCISES["telemetry_checkout"]
    assert (folder, mode) == ("Test", "automatic")
    try:
        exec(compile(validate_source(source), "telemetry_checkout.py", "exec"), {})
    finally:
        assert requests == [{"driver_read": "telemetry"}]


def test_missing_duplicate_and_bad_samples_do_not_hide_other_values(
    monkeypatch, report
):
    rows = [
        sample("TM.CORE.TICK"),
        sample("TM.CORE.TICK", 1),
        dict(sample("TM.POWER.LOAD"), quality="BAD", validity="INVALID"),
        sample("TM.AOCS.ANGLE", float("nan"), "FINITE_DOUBLE"),
        sample("TM.POWER.BUS_VOLTAGE", False),
        dict(sample("TM.THERMAL.MODE"), acquired_at_unix_ns=None),
        sample("TM.POWER.SAFE_MODE", False, "BOOLEAN"),
        sample("TM.CORE.LAST_COMMAND", "", "STRING"),
        sample("tm1", 2),
        sample("TM1", 3),
        sample("TM.EXTRA", 4),
    ]
    with pytest.raises(RuntimeError, match="Telemetry checkout failed"):
        run_snapshot(monkeypatch, rows)
    assert "TM.CORE.TICK = 0 " in report[1] and report[1].endswith("PASS")
    assert "duplicate" in report[2]
    assert "BAD/INVALID" in report[3] and "FAIL" in report[3]
    assert (
        "invalid engineering value" in report[4]
        and "invalid engineering value" in report[5]
    )
    assert "missing acquisition time" in report[6]
    assert "False" in report[7] and report[7].endswith("PASS")
    assert "''" in report[8] and report[8].endswith("PASS")
    assert "tm1 = 2" in report[9] and "TM1 = 3" in report[10]
    assert report[11].startswith("TLM TM.EXTRA = 4 ") and report[11].endswith("PASS")
    assert "TLM TM.AOCS.TARGET = MISSING | FAIL" in report
    assert report[-1] == "Telemetry checkout: 11 samples, 5 failed, 19 missing"


def test_empty_packet_reports_all_missing_channels(monkeypatch, report):
    with pytest.raises(RuntimeError, match="Telemetry checkout failed"):
        run_snapshot(monkeypatch, [])
    assert len([line for line in report if "MISSING" in line]) == 28
    assert report[-1] == "Telemetry checkout: 0 samples, 0 failed, 28 missing"


def test_dss_error_is_not_replaced_by_sample_data(monkeypatch):
    monkeypatch.setattr(
        sim_driver, "_exchange", lambda **kw: {"error": "DSS unavailable"}
    )
    with pytest.raises(RuntimeError, match="DSS unavailable"):
        sim_driver.ReadAllTLM()


def test_wrong_prompt_type_fails_after_all_checks(monkeypatch, report):
    # An integer 1 compares equal to True. It must still fail the boolean check.
    answers = [
        1,
        False,
        True,
        False,
        True,
        False,
        True,
        False,
        "Orbit42",
        42,
        -3.25,
        "2026/12/12 14:30:00",
        "B",
        "2",
        1,
        "Survey",
        True,
        True,
        "A",
    ]
    ids = []

    def prompt(message, *args, **kwargs):
        ids.append(message.split()[0])
        return answers[len(ids) - 1]

    names = "OK CANCEL OK_CANCEL YES NO YES_NO ALPHA NUM DATE LIST".split()
    constants = {name: 1 << i for i, name in enumerate(names)}
    monkeypatch.setitem(
        sys.modules, "spell.lang.constants", SimpleNamespace(**constants)
    )
    monkeypatch.setitem(
        sys.modules, "spell.lib.adapter.utctime", SimpleNamespace(TIME=str)
    )
    monkeypatch.setattr(
        sys.modules["spell.lang.functions"], "Prompt", prompt, raising=False
    )
    folder, mode, source = EXERCISES["prompt_checkout"]
    assert (folder, mode) == ("Test", "automatic")
    with pytest.raises(RuntimeError, match="Prompt checkout failed"):
        exec(compile(validate_source(source), "prompt_checkout.py", "exec"), {})
    assert ids == ["P%02d" % i for i in range(1, 20)]
    assert report[1].startswith("FAIL P01 OK")
    assert report[-1] == "Prompt checkout: 18/19 passed"
