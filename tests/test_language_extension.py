"""Negative controls for the extra SPELL probes and the installed report comparison."""

from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import uuid

import pytest

from openbexi_portal.child_sessions import ChildSessions
from openbexi_portal.executor_session import install_spacecraft


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_language_244 as checks

    return checks


def test_extension_covers_only_remaining_inventory(audit):
    if not (audit.SPELL / "conformance/inventory.json").exists():
        pytest.skip("Needs the paired SPELL reference")
    original = {**audit.CASES, **audit.EXTRA}
    extension = {}
    for name, case in audit.build_suites(audit.SPELL).items():
        if name.startswith("lrm_probe_"):
            assert case.items and case.markers
            compile(audit.validate_source(case.source), name, "exec")
            extension[name] = case
        else:
            original[name] = case

    def items(cases):
        return {"CMP-LRM244-" + key for case in cases.values() for key in case.items}

    previous, added = items(original), items(extension)
    assert (len(original), len(extension)) == (70, 71)
    assert len(previous) == 392 and len(added) == 371
    assert not previous & added
    assert previous | added == audit.inventory()


def test_controller_evidence_requires_the_correct_phase_and_order(audit):
    from language_244_extension import PortalProbe, verify_interactions

    case = PortalProbe(
        "4.6",
        "58",
        "example",
        "pass",
        (),
        actions=(
            ("WAITING", "interrupt"),
            ("INTERRUPTED", "skip_wait"),
            ("PAUSED", "run"),
        ),
    )
    events = []
    for phase, action in case.actions:
        events.extend(
            [{"kind": phase}, {"kind": "Controller action", "detail": action}]
        )
    detail = {"report": "ok", "events": events}
    verify_interactions(case, detail)
    for field, change in [("kind", "PAUSED"), ("detail", "step")]:
        index = 2 if field == "kind" else 3
        original = events[index][field]
        events[index][field] = change
        with pytest.raises(ValueError, match="controller trace"):
            verify_interactions(case, detail)
        events[index][field] = original
    events.pop()
    with pytest.raises(ValueError, match="controller trace"):
        verify_interactions(case, detail)


def test_child_approval_requires_the_tested_revision(tmp_path, audit):
    pins = dict(test_booking=str(uuid.uuid4()), test_run="run", local="approved")
    (tmp_path / "test-library.json").write_text(json.dumps(pins))
    trial = dict(
        booking=dict(
            id=pins["test_booking"],
            execution_id="run",
            source_revision="approved",
            procedure="pass_report",
            test=True,
            destination="test-dss-a",
            state="FINISHED",
        ),
        commands=[],
        source=audit.TEST_CHILD,
        report="standalone validation",
        events=[dict(kind="Dispatched")],
    )
    file = tmp_path / (pins["test_booking"] + ".json")
    file.write_text(json.dumps(trial))
    audit.verify_library(tmp_path, pins)
    for key, value in (
        ("test", False),
        ("source_revision", "other"),
        ("state", "ABORTED"),
        ("destination", "dss-a"),
    ):
        altered = dict(trial, booking={**trial["booking"], key: value})
        file.write_text(json.dumps(altered))
        with pytest.raises(ValueError, match="no matching"):
            audit.verify_library(tmp_path, pins)
    with pytest.raises(ValueError, match="approval record"):
        audit.verify_library(tmp_path, dict(pins, test_run="other"))


def test_short_name_prefers_dispatch_pin_and_keeps_qualified_paths(tmp_path):
    catalog = {
        "Test/check": "shared",
        "Validation/check": "local",
        "check": "local",
        "PinnedChildren/other": "one",
        "Other/other": "two",
    }
    parent = SimpleNamespace(project=tmp_path)
    session = ChildSessions(parent, dict(children=catalog), None, None, None)
    assert session.priority not in ("PinnedChildren", "Test", "Validation", "Other")
    for name, expected in (
        (session.priority + "/check", "local"),
        ("Test/check", "shared"),
        ("Validation/check", "local"),
    ):
        assert (tmp_path / (name + ".py")).is_file()
        session.resolve("REQ_INSTANCE_ID", dict(ProcId=name))
        assert session.reservation[1] == expected
    with pytest.raises(ValueError, match="unavailable"):
        session.resolve("REQ_INSTANCE_ID", dict(ProcId=session.priority + "/other"))


def test_spacecraft_seed_respects_restored_values(tmp_path):
    path = tmp_path / "SpacecraftDB/SCDB.DB"
    path.parent.mkdir()
    path.write_text("# example only\n", encoding="utf8")
    install_spacecraft(tmp_path, "SAT-A")
    original = path.read_bytes()
    assert (
        b"# example" in original
        and b"SC 'SAT-A'" in original
        and b"Spacecraft_Name 'SAT-A'" in original
    )
    install_spacecraft(tmp_path, "SAT-B")
    assert path.read_bytes() == original
    with pytest.raises(ValueError):
        install_spacecraft(tmp_path, "SAT-A'\nSC 'SAT-B")


@pytest.mark.parametrize(
    "action,phase",
    [
        ("interrupt", "WAITING"),
        ("step", "INTERRUPTED"),
        ("skip_wait", "INTERRUPTED"),
        ("user_action", "PAUSED"),
    ],
)
def test_controller_actions_are_scoped_to_test_sessions(monkeypatch, action, phase):
    pytest.importorskip("openbexi_spell_server.portal_schedule")
    from openbexi_portal import operations as ops

    user = dict(id="controller", roles=["admin"])
    tab = "a6b719f8"
    record = dict(
        state="Running",
        id="abc",
        controller=user["id"],
        epoch=1,
        serial=3,
        binding=ops.token_hash("token:" + tab),
        satellite="SAT-A",
        lease=ops.now_ms() + 60000,
        test=False,
        phase=phase,
    )
    args = (None, user, dict(id="abc", op=action, epoch=1, serial=3, tab=tab), "token")
    monkeypatch.setattr(ops, "booking", lambda *a: record)
    monkeypatch.setattr(ops, "get", lambda *a: {"monitors": 2})
    monkeypatch.setattr(ops.witness, "require_current", lambda *a: None)
    for name in ("save", "present", "event"):
        monkeypatch.setattr(ops, name, lambda *a: None)
    with pytest.raises(ops.Fault, match="unavailable"):
        ops.operate(*args)
    record.update(test=True, phase="PROMPT")
    with pytest.raises(ops.Fault, match="unavailable"):
        ops.operate(*args)
    record.update(phase=phase)
    ops.operate(*args)
    assert record["pending"] == dict(op=action, answer="", serial=4)


def test_only_relocate_identical_command_report(audit):
    from revalidate_language_244 import relocated

    src = {"report": "staged/command.json", "sha256": "hash"}
    dst = {"report": "active/command.json", "sha256": "hash"}
    payload = {"inputs": {src["report"]: "hash"}, "checks": {"a": True}}
    expected = dict(payload, inputs={dst["report"]: "hash"})
    digest = hashlib.sha256(
        (json.dumps(expected, indent=2) + "\n").encode()
    ).hexdigest()
    assert relocated(payload, src, dst) == digest
    assert relocated(dict(payload, checks={"a": False}), src, dst) != digest
    with pytest.raises(ValueError):
        relocated(payload, src, dict(dst, sha256="changed"))
    with pytest.raises(ValueError):
        relocated(dict(payload, inputs={}), src, dst)
