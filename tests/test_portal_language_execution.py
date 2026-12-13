"""Child admission, private GENERIC wire effects and report renewal regressions."""

from concurrent.futures import ThreadPoolExecutor
import copy
import http.client
import json
import threading
import time
import uuid
from types import SimpleNamespace

import pytest

from openbexi_portal.child_sessions import ChildSessions, open_mode
from openbexi_portal.command_plan import verified


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "{}",
        "{Blocking:True,Blocking:True,Visible:False}",
        "{Automatic:False,Visible:True,Blocking:1}",
        "{Automatic:True,Blocking:True,Visible:True}x",
    ],
)
def test_reject_malformed_child_mode(bad):
    with pytest.raises(ValueError):
        open_mode(bad)


def test_revision_scope_and_ambiguous_names():
    pytest.importorskip("openbexi_spell_server.portal_schedule")
    from openbexi_portal.runtime import child_catalog

    def revision(
        number, name="checkout", sat="*", status="Approved", active=True, folder="Test"
    ):
        return dict(
            id=number, name=name, sat=sat, status=status, active=active, folder=folder
        )

    rows = [
        revision(1),
        revision(2, sat="SAT-A"),
        revision(3, sat="SAT-B"),
        revision(4, status="Draft"),
        revision(5, name="parent"),
        revision(6, name="disabled", active=False),
        revision(7, name="other", sat="SAT-C"),
    ]
    assert child_catalog(rows, "SAT-A", "parent") == {"checkout": 2, "Test/checkout": 2}
    rows.append(revision(8, sat="SAT-A", folder="Payload"))
    names = child_catalog(rows, "SAT-A", "parent")
    assert "checkout" not in names and names["Payload/checkout"] == 8


def test_child_lookup_stays_bound_to_parent_and_dispatch(tmp_path):
    parent = SimpleNamespace(project=tmp_path, instance="parent#1")
    catalog = {"child": "revision", "Test/child": "revision", "../outside": "stale"}
    session = ChildSessions(
        parent,
        dict(name="parent", children=catalog),
        None,
        lambda **_: dict(revision="changed", name="child"),
        lambda _: pytest.fail("stale source"),
    )
    assert not (tmp_path.parent / "outside.py").exists()
    with pytest.raises(ValueError, match="owner"):
        session.handle(
            dict(
                Id="REQ_INSTANCE_ID", SenderId="wrong", ReceiverId="CTX", ProcId="child"
            )
        )
    with pytest.raises(ValueError):
        session.resolve("REQ_INSTANCE_ID", dict(ProcId="draft"))
    assert (
        session.resolve("REQ_INSTANCE_ID", dict(ProcId="child"))["InstanceId"]
        == "child#1"
    )
    msg = dict(
        ProcId="parent#1",
        SprocId="child#1",
        OpenMode="{Automatic:True,Blocking:True,Visible:True}",
    )
    with pytest.raises(ValueError, match="revision"):
        session.resolve("REQ_OPEN_EXEC", msg)
    with pytest.raises(ValueError, match="reservation"):
        session.resolve("REQ_OPEN_EXEC", msg)


@pytest.fixture
def simulator(tmp_path, monkeypatch):
    local = pytest.importorskip("dss.local")
    pytest.importorskip("openbexi_spell_dss.command_blocks")
    from openbexi_portal.mission_dss import MissionRuntime, MissionEngine

    monkeypatch.setattr(local, "LocalRuntime", MissionRuntime)
    monkeypatch.setattr(local, "DssEngine", MissionEngine)
    runtime, tcp, api = local.create_servers(tmp_path / "test.sqlite", port=0)
    thread = threading.Thread(
        target=tcp.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    try:
        yield runtime
    finally:
        runtime.stop()
        tcp.shutdown()
        tcp.server_close()
        api.server_close()
        thread.join(timeout=3)
        runtime.engine.close()


def packet(simulator, mode, *names):
    s = simulator.engine.state()
    return dict(
        confirmed=True,
        expected_epoch=s["epoch"],
        expected_scenario=s["scenario_id"],
        expected_revision=s["revision"],
        definition="fixture",
        procedure="executor",
        operation_id=str(uuid.uuid4()),
        mode=mode,
        token=None,
        plan=[dict(name=n, arguments=[], settings={}) for n in names],
    )


def proof(request, reply):
    return verified(
        reply,
        request["operation_id"],
        request["mode"],
        [
            dict(name=r["name"], load_only=r["settings"].get("LoadOnly", False))
            for r in request["plan"]
        ],
        "executor",
        "fixture",
    )


@pytest.mark.parametrize("mode,count", [("block", 9), ("group", 10)])
def test_each_member_receipt_is_required_even_for_identical_commands(
    simulator, mode, count
):
    req = packet(simulator, mode, "CMD1", "CMD1")
    reply = simulator.execute_ui_command(req)
    assert len(reply["receipts"]) == count and proof(req, reply)
    for i in range(count):
        bad = copy.deepcopy(reply)
        bad["receipts"].pop(i)
        assert not proof(req, bad)
    for field in (
        "element_id",
        "command_digest",
        "satellite_epoch",
        "scenario_id",
        "execution_id",
        "operation_id",
        "outcome",
    ):
        bad = copy.deepcopy(reply)
        bad["receipts"][-1][field] = "unrelated"
        assert not proof(req, bad)
    if mode == "group":
        assert not proof(req, dict(reply, control=[]))
    else:
        assert [
            ack["element_id"]
            for ack in reply["receipts"]
            if ack["stage"] == "TRANSPORT"
        ] == ["block-frame"]


def test_block_preflight_fails_before_first_effect_then_recovers(simulator):
    before = simulator.engine.state()
    for size in [0, 17]:
        with pytest.raises(ValueError):
            simulator.execute_ui_command(packet(simulator, "block", *(["CMD1"] * size)))
    req = packet(simulator, "block", "CMD1", "CMD2")
    req["plan"][1]["settings"] = {"Timeout": 0}
    with pytest.raises(ValueError):
        simulator.execute_ui_command(req)
    assert simulator.engine.state() == before
    fresh = packet(simulator, "block", "CMD1", "CMD2")
    assert proof(fresh, simulator.execute_ui_command(fresh))


@pytest.mark.parametrize("mode", ["block", "group"])
def test_failed_second_execution_does_not_erase_first_effect(
    simulator, monkeypatch, mode
):
    from dss.engine import DssConflict

    engine = simulator.engine
    effect = engine._effect
    attempts = []

    def fail_once(*args):
        attempts.append(len(attempts) + 1)
        if len(attempts) == 2:
            raise DssConflict("second simulated effect rejected")
        return effect(*args)

    monkeypatch.setattr(engine, "_effect", fail_once)
    req = packet(simulator, mode, "CMD1", "CMD2")
    result = simulator.execute_ui_command(req)
    assert result["outcome"] == "REJECTED" and not proof(req, result)
    # The immediate simulator applies effects during release. It reports the
    # rejection there and persists the failed execution in the member journal.
    assert [
        (row["element_id"], row["stage"], row["outcome"])
        for row in result["receipts"]
        if row["stage"] == "ONBOARD_EXECUTION" or row["outcome"] == "FAILED"
    ] == [
        ("command-0", "ONBOARD_EXECUTION", "SUCCEEDED"),
        ("command-1", "RELEASE", "FAILED"),
    ]
    rows = engine.db.execute(
        "SELECT element_id,executed,results FROM commands ORDER BY element_id"
    ).fetchall()
    assert [(r[0], r[1], json.loads(r[2])["ONBOARD_EXECUTION"]) for r in rows] == [
        ("command-0", 1, "SUCCEEDED"),
        ("command-1", 0, "FAILED"),
    ]
    assert attempts == [1, 2]
    assert engine.state()["core"]["last_operation_id"] == req["operation_id"]
    fresh = packet(simulator, mode, "CMD2")
    assert proof(fresh, simulator.execute_ui_command(fresh))
    assert attempts == [1, 2, 3]
    assert engine.state()["core"]["last_operation_id"] == fresh["operation_id"]


def test_interrupted_block_after_one_effect_retains_both_loaded_elements(
    simulator, monkeypatch
):
    from openbexi_spell_dss.command_blocks import BlockExecution

    original = BlockExecution.wire

    def disconnect(driver, frame, *args, **kwargs):
        if frame.get("stage") == "LOADING" and frame.get("element_id") == "command-1":
            raise ConnectionResetError("connection closed before second release")
        return original(driver, frame, *args, **kwargs)

    monkeypatch.setattr(BlockExecution, "wire", disconnect)
    request = packet(simulator, "block", "CMD1", "CMD2")
    result = simulator.execute_ui_command(request)
    assert result["outcome"] == "UNCERTAIN" and not proof(request, result)
    assert [
        r["element_id"] for r in result["receipts"] if r["stage"] == "ONBOARD_EXECUTION"
    ] == ["command-0"]
    rows = simulator.engine.db.execute(
        "SELECT element_id,executed,results FROM commands ORDER BY element_id"
    ).fetchall()
    assert [(r[0], r[1]) for r in rows] == [("command-0", 1), ("command-1", 0)]
    assert json.loads(rows[1][2])["LOADING"] == "LOADED"


@pytest.mark.parametrize("mode", ["block", "group"])
@pytest.mark.parametrize("loss", ["disconnect", "missing_member", "context_exit"])
def test_no_replay_after_private_dss_commit(
    tmp_path, simulator, monkeypatch, mode, loss
):
    """Stop after genuine DSS effects and before the Context commits a result."""
    pytest.importorskip("openbexi_spell_server.portal_schedule")
    from dss.server import ApiServer
    from openbexi_portal import runtime, storage

    class ContextExit(BaseException):
        pass

    path = tmp_path / "context.sqlite"
    monkeypatch.setattr(storage, "INITIAL", {})
    storage.init(path, "simulation", ["test-dss-a"])
    req = packet(simulator, mode, "CMD1", "CMD2")
    run = dict(
        id=str(uuid.uuid4()),
        state="Running",
        satellite="SAT-A",
        destination="test-dss-a",
        execution_id=req["procedure"],
        procedure=req["definition"],
        serial=0,
        phase="RUNNING",
    )
    request = dict(
        job=run["execution_id"],
        id=req["operation_id"],
        driver_plan=req["plan"],
        driver_mode=mode,
        driver_token=None,
    )
    with storage.transaction(path) as db:
        db.execute(
            "INSERT INTO bookings(id,context,data) VALUES(?,?,?)",
            (run["id"], "SAT-A", json.dumps(run)),
        )
    deliveries = []

    class InterruptReply(http.client.HTTPConnection):
        def request(self, method, url, *args, **kwargs):
            self.drop = method == "POST" and url == "/api/v1/commands"
            return super().request(method, url, *args, **kwargs)

        def getresponse(self):
            response = super().getresponse()
            if not self.drop:
                return response
            data = json.loads(response.read())
            assert response.status == 200 and proof(req, data)
            deliveries.append(data)
            if loss == "disconnect":
                raise ConnectionResetError("drop reply after final effect")
            if loss == "context_exit":
                raise ContextExit()
            partial = dict(
                data,
                receipts=[
                    row for row in data["receipts"] if row["element_id"] != "command-1"
                ],
            )
            return SimpleNamespace(
                status=200, read=lambda _: json.dumps(partial).encode()
            )

    monkeypatch.setattr(http.client, "HTTPConnection", InterruptReply)
    with ApiServer(("127.0.0.1", 0), simulator) as api:
        targets = {"test-dss-a": f"http://127.0.0.1:{api.server_port}"}
        worker = threading.Thread(target=api.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        try:
            if loss == "context_exit":
                with pytest.raises(ContextExit):
                    runtime.send_once(path, run, targets, request)
                with storage.transaction(path) as db:
                    assert (
                        db.execute("SELECT result FROM commands").fetchone()[0]
                        == "Pending"
                    )
            else:
                runtime.send_once(path, run, targets, request)
            for _ in range(2):
                runtime.send_once(path, run, targets, request)
        finally:
            api.shutdown()
            worker.join(timeout=3)
    assert len(deliveries) == 1
    with storage.transaction(path) as db:
        saved = storage.booking(db, run["id"])
        rows = db.execute("SELECT id, result FROM commands").fetchall()
        assert [tuple(r) for r in rows] == [(request["id"], "Uncertain")]
        assert saved["uncertain"] and saved["phase"] == "FAULT"
        assert saved["serial"] == 1 and saved["pending"] is None
        assert not db.execute("SELECT 1 FROM events WHERE kind='Reconciled'").fetchone()


def test_time_tag_waits_for_the_simulator_clock(simulator):
    req = packet(simulator, "single", "CMD1")
    s = simulator.engine.state()
    at = s["clock_epoch_unix_ns"] + s["core"]["sim_time_ns"]
    req["plan"][0]["settings"] = {"Time": (at + 300_000_000) / 1e9}
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(simulator.execute_ui_command, req)
        deadline = time.monotonic() + 3
        while (
            simulator.engine.state()["ack_sequence"] < s["ack_sequence"] + 4
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        current = simulator.engine.state()
        assert current["ack_sequence"] == s["ack_sequence"] + 4
        assert not pending.done()
        assert current["core"]["sim_time_ns"] == s["core"]["sim_time_ns"]
        simulator.engine.control(
            "STEP", current["epoch"], current["revision"], ticks=10
        )
        assert proof(req, pending.result(timeout=4))


def test_load_only_and_invalid_future_plan(simulator):
    req = packet(simulator, "single", "CMD1")
    req["plan"][0]["settings"] = {"LoadOnly": True}
    reply = simulator.execute_ui_command(req)
    assert proof(req, reply) and len(reply["receipts"]) == 2
    before = simulator.engine.state()
    req = packet(simulator, "block", "CMD1", "CMD2")
    req["plan"][1]["settings"] = {
        "ReleaseTime": (before["clock_epoch_unix_ns"] / 1e9) + 120
    }
    with pytest.raises(ValueError):
        simulator.execute_ui_command(req)
    assert simulator.engine.state() == before
