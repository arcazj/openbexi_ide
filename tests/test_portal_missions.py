"""Focused regressions for the paired v0.8 simulation profile."""

import ast
import json
import uuid
from types import SimpleNamespace

import pytest

pytest.importorskip("openbexi_spell_server.portal_schedule")
pytest.importorskip("dss.engine")
from openbexi_portal import context_rpc, mission_dss, spool, storage, telemetry, witness
from openbexi_portal.exercises import INITIAL
from openbexi_portal.language import executable_source


def test_late_dss_receipts_are_read_only_and_bound_to_epoch(monkeypatch):
    from openbexi_portal import runtime

    monkeypatch.setattr(
        runtime, "time", SimpleNamespace(monotonic=lambda: 0, sleep=lambda _: None)
    )
    state = dict(scenario_id="test", epoch="a")
    acks = [
        dict(
            operation_id="op",
            acknowledgement=dict(
                operation_id="op",
                command_name="CMD1",
                scenario_id="test",
                satellite_epoch="a",
                command_digest="same",
                ack_sequence=i,
                stage=stage,
                outcome=outcome,
            ),
        )
        for i, (stage, outcome) in enumerate(
            [
                ("TRANSPORT", "ACCEPTED"),
                ("LOADING", "LOADED"),
                ("RELEASE", "RELEASED"),
                ("ACKNOWLEDGEMENT", "ACKNOWLEDGED"),
                ("ONBOARD_EXECUTION", "SUCCEEDED"),
            ],
            1,
        )
    ]
    calls = []

    def evidence(url):
        assert url.startswith("/api/v1/evidence?")
        calls.append(url)
        rows = acks[:4] if len(calls) == 1 else acks
        return dict(
            **state, operations=rows, pagination=dict(counts=dict(operations=len(rows)))
        )

    dss = SimpleNamespace(request=evidence)
    assert (
        runtime.late_receipts(dss, "op", "CMD1", state)["receipts"][-1]["ack_sequence"]
        == 5
    )
    assert len(calls) == 2
    assert not runtime.late_receipts(dss, "op", "CMD1", dict(state, epoch="b"))
    assert len(calls) == 5
    acks[-1]["acknowledgement"]["ack_sequence"] = 3
    assert not runtime.late_receipts(dss, "op", "CMD1", state)
    assert len(calls) == 8


def test_pointing_progress_and_durable_restart(tmp_path, monkeypatch):
    clock = 1_800_000_000_000_000_000
    monkeypatch.setattr(mission_dss, "time", SimpleNamespace(time_ns=lambda: clock))
    path = tmp_path / "dss.sqlite"
    engine = mission_dss.MissionEngine(path)
    try:
        before = engine.telemetry()
        state = engine.state()
        definition = engine.catalog.command("TCNAME")
        args = [dict(name="ARG1", value=30.0), dict(name="ARG2", value=64010)]
        engine._effect(state, definition, args)
        with pytest.raises(mission_dss.DssConflict):
            engine._effect(state, definition, args)
        with engine.db:
            engine._save(state)
        clock += 5_000_000_000
        midway = engine.telemetry()
        assert midway["packet_sha256"] == before["packet_sha256"]
        engine.close()
        engine = mission_dss.MissionEngine(path)
        assert engine.telemetry() == midway
        values = {s["item_id"]: s["engineering"]["value"] for s in midway["samples"]}
        assert values["TM.AOCS.ANGLE"] == 15
        assert values["TM.AOCS.RATE"] > 0 and values["TM.AOCS.STATUS"] == "SLEWING"
        assert (
            mission_dss.attitude(state["exercise"], clock + 5_000_000_000)[-1]
            == "SETTLING"
        )
        assert mission_dss.attitude(state["exercise"], clock + 7_000_000_000) == (
            30,
            0,
            0,
            100,
            "LOCKED",
        )
    finally:
        engine.close()


def trace(**changes):
    return telemetry.start(
        dict(
            id=str(uuid.uuid4()),
            line=3,
            observe="TM.AOCS.STATUS",
            timeout=5,
            stable=2,
            comparison="==",
            expected="LOCKED",
        )
        | changes,
        100,
    )


def packet(seq, value="LOCKED", epoch="current", quality="GOOD"):
    return dict(
        epoch=epoch,
        samples=[
            dict(
                item_id="TM.AOCS.STATUS",
                acquired_at_unix_ns=seq,
                validity="VALID",
                quality=quality,
                engineering=dict(value=value),
            )
        ],
    )


def test_wait_duplicate_invalid_disconnect_epoch_and_timeout():
    t = trace()
    for at, p in enumerate(
        [packet(1), packet(1), packet(2, quality="BAD"), packet(3), None, packet(4)]
    ):
        telemetry.observe(t, p, 200 + at)
        assert t["status"] == "Waiting"
    telemetry.observe(t, packet(5), 207)
    assert t["status"] == "Satisfied"
    t = trace()
    telemetry.observe(t, packet(1), 101)
    telemetry.observe(t, packet(2, epoch="new"), 102)
    assert t["status"] == "DSS changed"
    t = trace()
    telemetry.observe(t, packet(1), t["deadline"])
    assert t["status"] == "Timed out"
    t = trace(expected=1)
    telemetry.observe(t, packet(1, True), 102)
    assert t["status"] == "Type mismatch"
    t = trace()
    for now in range(200, 500):
        telemetry.observe(t, None, now)
    assert t["count"] == 300 and len(t["samples"]) == 160
    assert t["samples"][0]["at"] == 200 and t["samples"][-1]["at"] == 499


@pytest.mark.parametrize(
    "bad",
    [
        dict(timeout=-1),
        dict(timeout=601),
        dict(stable=0),
        dict(comparison="eval"),
        dict(expected=float("nan")),
        dict(line=False),
    ],
)
def test_bad_wait(bad):
    with pytest.raises(ValueError):
        trace(**bad)


def test_frame_integrity_and_stale_witness(tmp_path, monkeypatch):
    key = "01" * 32
    payload = {"serial": 1, "op": "run", "epoch": 6}
    signed = spool.sign(key, "command", payload)
    assert spool.verify(key, "command", signed) == payload
    for other, kind, record in [
        (key, "reply", signed),
        ("02" * 32, "command", signed),
        (key, "command", signed | {"epoch": 7}),
    ]:
        with pytest.raises(ValueError):
            spool.verify(other, kind, record)
    p = tmp_path / "witness"
    monkeypatch.setenv("SPELL_WITNESS", str(p))
    monkeypatch.setattr(witness, "time", SimpleNamespace(time=lambda: 100))
    for now, boot in [(100, "old"), (90, "current")]:
        p.write_text(
            json.dumps(dict(time=now, workers={"0": dict(boot=boot, start=10)}))
        )
        with pytest.raises(storage.Fault):
            witness.require_current(dict(slot=0, worker_boot="current"))
    assert context_rpc.derive(b"test", "SAT-A") != context_rpc.derive(b"test", "SAT-B")


def test_upgrade_keeps_original_shas_and_profile_boundary(tmp_path):
    path = tmp_path / "data.sqlite"
    storage.init(path, "local-test", {})
    with storage.transaction(path) as db:
        originals = storage.records(db, "revision")
        missing = {
            key
            for key, row in originals.items()
            if row["name"] in {"pass_report", "maneuver_checkout"}
        }
        assert len(missing) == 2
        db.executemany(
            "DELETE FROM registry WHERE kind='revision' AND name=?",
            [(key,) for key in missing],
        )
    storage.init(path, "local-test", {})
    storage.init(path, "local-test", {})
    with storage.transaction(path) as db:
        revisions = storage.records(db, "revision")
        assert len(revisions) == len(originals)
        assert originals.keys() - revisions.keys() == missing
        for name in INITIAL:
            (r,) = [v for v in revisions.values() if v["name"] == name]
            assert r["active"] and ast.parse(executable_source(r["source"]))
    with pytest.raises(storage.Fault):
        storage.init(path, "long production simulation key", {}, local=False)
    with pytest.raises(storage.Fault):
        storage.init(tmp_path / "secure.sqlite", "openbexi", {}, local=False)
