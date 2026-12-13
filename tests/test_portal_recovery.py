"""Worker-private checkpoint guards and independent Context recovery decisions."""

import sqlite3
import time
import uuid

import pytest

from openbexi_portal.continuation import Continuation, store, supported


@pytest.fixture
def checkpoint(tmp_path):
    job = dict(
        id="one",
        name="example",
        source="value = 3",
        revision="v1",
        satellite="SAT-A",
        destination="test-dss-a",
        driver=None,
        test=True,
        dictionary_digest="dictionary",
        aliases={"commands": {"ON": "CMD1"}},
    )
    files = Continuation(tmp_path / "run")
    assert files.prepare(job, job["source"])
    files.warm.mkdir(parents=True)
    files.reports.mkdir(parents=True)
    store(files.root / "active", "test_Executor_example#1")
    files.current().write_bytes(b"frame before command")
    files.report(files.current().stem).write_bytes(b"report")
    return files, dict(job, restore=1, incarnation="next", capability="rotated")


@pytest.mark.parametrize(
    "key",
    [
        "id",
        "revision",
        "satellite",
        "source",
        "destination",
        "dictionary_digest",
        "aliases",
        "test",
    ],
)
def test_assignment_pinned(checkpoint, key):
    files, job = checkpoint
    with pytest.raises(ValueError, match="compatible"):
        files.prepare({**job, key: "changed"}, job["source"])


@pytest.mark.parametrize("request_type", ["command", "driver_plan", "shared", "answer"])
def test_same_instruction_is_never_replayed(checkpoint, request_type):
    files, job = checkpoint
    if request_type == "answer":
        files.fence()
    else:
        files.before_request({"id": "a", request_type: "value"})
        if request_type != "shared":
            job.update(last_command="a")
    with pytest.raises(ValueError, match="No replay"):
        files.prepare(job, job["source"])
    files.current().write_bytes(b"frame past command")
    assert files.prepare(job, job["source"])
    assert files.restore == files.current().stem
    files.block()
    with pytest.raises(ValueError):
        files.prepare(job, job["source"])


def test_missing_files_cannot_fall_back_to_older_generation(checkpoint):
    files, job = checkpoint
    (files.warm / "earlier.wsp").write_bytes(b"valid older frame")
    files.current().unlink()
    with pytest.raises(ValueError, match="missing"):
        files.prepare(job, job["source"])
    files.current().write_bytes(b"new")
    files.report(files.current().stem).write_bytes(b"")
    with pytest.raises(ValueError, match="ASRUN"):
        files.prepare(job, job["source"])


def test_telemetry_resumes_exact_request_only_once(checkpoint):
    files, job = checkpoint
    original = dict(id="initial", job="one", observe="TM.VALUE", line=6, stable=2)
    files.before_request(original)
    assert files.prepare(job, job["source"])
    with pytest.raises(RuntimeError, match="differs"):
        files.before_request(dict(original, id="new", line=7))
    new = dict(original, id="new")
    files.before_request(new)
    assert new == original
    third = dict(original, id="third")
    files.before_request(third)
    assert third["id"] == "third"


def test_single_use_worker_does_not_leak_prior_checkpoint(checkpoint):
    files, job = checkpoint
    assert not files.prepare(
        dict(job, id="other", restore=0), "with open('test') as f: pass"
    )
    assert not list(files.root.iterdir())
    assert supported("StartProc('child')")
    assert supported("from spell.lang.functions import *\nx=Prompt('Continue?')")


@pytest.fixture
def worker(monkeypatch):
    pytest.importorskip("openbexi_spell_server.portal_schedule")
    from openbexi_portal import runtime

    now = time.time()
    r = dict(
        id="booking",
        execution_id="run",
        source_revision="rev",
        slot=2,
        controller="owner",
        phase="RUNNING",
        state="Running",
        serial=3,
        epoch=4,
        lease=77,
        binding="tab",
        pending={"op": "run"},
        checkpointing=True,
        worker_boot="boot",
        worker=str(uuid.uuid4()),
        last_seen=int(now * 1000),
        dispatched=int((now - 60) * 1000),
        cursor=27,
    )
    ready = dict(incarnation=str(uuid.uuid4()), time=now, born=now - 1)
    host = {"2": dict(start=now - 2, boot="new", observed=now)}
    monkeypatch.setattr(runtime.witness, "boots", lambda: host)
    monkeypatch.setattr(runtime, "event", lambda *a: None)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE commands (booking TEXT,result TEXT)")
    yield runtime, db, r, ready, host
    db.close()


def test_suspended_generator_frame_never_enters_native_checkpoint_mode():
    assert not supported("seen = all(i >= 0 for i in range(3))")
    assert supported("seen = [i for i in range(3)]")


def test_driver_exception_reconstructs_a_completed_rpc_without_copying_its_lock():
    grpc = pytest.importorskip("grpc")
    from grpc._channel import _InactiveRpcError, _RPCState
    from openbexi_portal.rpc_recovery import reduce_error

    state = _RPCState(
        (), (("origin", "test"),), (), grpc.StatusCode.NOT_FOUND, "absent"
    )
    state.debug_error_string = "diagnostic"
    error = _InactiveRpcError(state)
    restore, args = reduce_error(error)
    import pickle

    copy = restore(*pickle.loads(pickle.dumps(args)))
    assert str(copy) == str(error) and copy.code() == error.code()
    assert copy.details() == "absent" and copy.debug_error_string() == "diagnostic"
    assert copy.initial_metadata() == error.initial_metadata()
    assert copy._state.condition is not error._state.condition
    error._state.due.add(1)
    with pytest.raises(TypeError, match="unfinished"):
        reduce_error(error)


def test_only_current_unanswered_command_counts_as_blocked():
    from openbexi_portal.worker import awaiting_command

    job = dict(id="run", incarnation="fresh")
    request = dict(job="run", incarnation="fresh", command="CMD1", id="receipt")
    assert awaiting_command(job, request, {}) == "receipt"
    assert not awaiting_command(job, request, dict(id="receipt"))
    assert not awaiting_command(job, dict(request, incarnation="previous"), {})
    assert not awaiting_command(job, dict(request, job="other"), {})
    assert not awaiting_command(
        job, dict(id="wait", job="run", incarnation="fresh", observe="TM"), {}
    )


@pytest.mark.parametrize(
    "state", ["confirmed", "missing", "changed_execution", "different_command"]
)
def test_reconcile_interrupted_commit_uses_only_the_pinned_intent(
    worker, monkeypatch, state
):
    runtime, db, r, _, _ = worker
    db.row_factory = sqlite3.Row
    db.execute("DROP TABLE commands")
    db.execute(
        "CREATE TABLE commands (id, booking, execution, command, result, receipt)"
    )
    intent = dict(
        id="op", key="request", command="CMD1", scenario="exercise", epoch="a"
    )
    r.update(destination="test-dss-a", pending_effect=intent, uncertain=True)
    current = r.copy()
    if state == "changed_execution":
        current["execution_id"] = "another"
    db.execute(
        "INSERT INTO commands VALUES ('op','booking','run',?,'Pending',NULL)",
        ("other" if state == "different_command" else "CMD1",),
    )
    monkeypatch.setattr(runtime, "transaction", lambda *a, **kw: db)
    monkeypatch.setattr(runtime, "booking", lambda *a: current)
    monkeypatch.setattr(runtime, "simulator", lambda db, targets, key: key)
    saved = []
    monkeypatch.setattr(runtime, "save", lambda db, row: saved.append(row.copy()))

    def receipts(target, operation, command, scenario, epoch):
        assert (target, operation, command, scenario, epoch) == (
            "test-dss-a",
            "op",
            "CMD1",
            "exercise",
            "a",
        )
        if state != "missing":
            return dict(
                operation_id=operation, command_name=command, outcome="SUCCEEDED"
            )

    monkeypatch.setattr(runtime, "recover_receipts", receipts)
    runtime.reconcile_intent("db", r, {})
    if state == "confirmed":
        assert (
            len(saved) == 1
            and "pending_effect" not in current
            and not current["uncertain"]
        )
        assert runtime.confirmed_command(db, current) == dict(id="op", key="request")
        runtime.reconcile_intent("db", r, {})
        assert len(saved) == 1
    else:
        assert not saved and current["uncertain"]
        assert db.execute("SELECT result FROM commands").fetchone()[0] == "Pending"


def test_reconnect_retains_only_a_live_request_to_the_same_owner(worker):
    from openbexi_portal import operations

    runtime, _, r, _, _ = worker
    request = dict(
        actor="other", tab="new", expires=runtime.now_ms() + 60000, id="request"
    )
    r.update(claim=request)
    runtime.invalidate_controls(r)
    assert r["claim"] == request and not r["binding"] and r["epoch"] == 5
    operations.bind(r, "owner", "fresh")
    assert r["claim"] == request and r["binding"] == "fresh" and r["epoch"] == 6
    operations.bind(r, "other", "new")
    assert r["claim"] is None
    r.update(claim=dict(request, expires=runtime.now_ms() - 1))
    operations.bind(r, "other", "fresh")
    assert r["claim"] is None


def test_only_witnessed_worker_restores_and_fences_owner(worker):
    runtime, db, r, ready, host = worker
    assigned = dict(id="run", revision="rev")
    host["2"]["boot"] = "boot"
    runtime.recover_worker(db, r, ready, {}, assigned)
    assert not r.get("restores") and r["phase"] == "RECOVERING"
    host["2"]["boot"] = "new"
    runtime.recover_worker(db, r, ready, {}, assigned)
    assert r["worker"] == ready["incarnation"] and r["worker_boot"] == "new"
    assert r["epoch"] == 5 and r["cursor"] == 27 and r["execution_id"] == "run"
    assert r["controller"] == "owner" and not r["binding"] and not r["pending"]
    runtime.consume(
        db,
        r,
        dict(serial=4, phase="PAUSED", checkpointing=True, fields={"Csp": "p:12"}),
    )
    assert r["phase"] == "PAUSED" and not r["restore_pending"]
    assert r["line"] == "p:12" and "Resume" in r["alert"]


@pytest.mark.parametrize(
    "reason", ["abort", "Pending", "Uncertain", "FAULT", "failed_tc", "restore_pending"]
)
def test_unresolved_run_cannot_start_again(worker, reason):
    runtime, db, r, ready, _ = worker
    if reason in ("Pending", "Uncertain"):
        db.execute("INSERT INTO commands VALUES('booking',?)", (reason,))
    elif reason == "abort":
        r["pending"] = {"op": "abort"}
    elif reason == "FAULT":
        r["phase"] = "FAULT"
    else:
        r[reason] = True
    for _ in range(2):
        runtime.recover_worker(db, r, ready, {}, dict(id="run", revision="rev"))
        assert r["state"] == "Uncertain" and r["worker_boot"] == "boot"


@pytest.mark.parametrize("failure", ["checkpoint", "report", "journal", "directory"])
def test_second_copy_restores_the_same_pause(checkpoint, failure):
    import shutil

    files, job = checkpoint
    report = files.report(files.current().stem)
    journal = files.root / "driver.sqlite"
    db = sqlite3.connect(journal)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE progress(value)")
    db.execute("INSERT INTO progress VALUES (42)")
    db.commit()
    files.seal()
    db.close()
    if failure == "checkpoint":
        files.current().write_bytes(b"damaged")
    elif failure == "report":
        report.unlink()
    elif failure == "journal":
        journal.write_bytes(b"damaged")
    else:
        shutil.rmtree(files.root)
    assert files.prepare(job, job["source"])
    assert files.repaired
    assert (
        files.current().read_bytes() == b"frame before command"
        and report.read_bytes() == b"report"
    )
    db = sqlite3.connect(journal)
    assert db.execute("SELECT value FROM progress").fetchone() == (42,)
    db.close()


def test_never_resurrect_unsealed_backup(checkpoint):
    files, job = checkpoint
    files.seal()
    files.fence()
    files.current().unlink()
    with pytest.raises(ValueError, match="missing"):
        files.prepare(job, job["source"])


def test_reject_corruption_of_both_copies(checkpoint):
    files, job = checkpoint
    files.seal()
    files.current().unlink()
    next(files.standby.data.rglob("*.wsp")).write_bytes(b"broken")
    with pytest.raises(ValueError, match="Both"):
        files.prepare(job, job["source"])


def test_only_exact_confirmed_command_gets_old_operation_id(checkpoint):
    from openbexi_portal.continuation import command_key

    files, job = checkpoint
    request = dict(command="CMD1", arguments=[], job="one", id="a", driver_deadline=1)
    files.before_request(request)
    job.update(last_command="a", confirmed=dict(id="a", key=command_key(request)))
    assert files.prepare(job, job["source"])
    with pytest.raises(ValueError, match="different command"):
        files.before_request(dict(request, id="b", arguments=[3]))
    new = dict(request, id="c", driver_deadline=2)
    files.before_request(new)
    assert new["id"] == "a"
    other = dict(request, id="d")
    files.before_request(other)
    assert other["id"] == "d"
    with pytest.raises(ValueError, match="No replay"):
        files.prepare(
            dict(job, last_command="d", confirmed=dict(id="d", key=command_key(other))),
            job["source"],
        )


def test_second_failure_while_restoring_has_bounded_retry(worker):
    runtime, db, r, ready, host = worker
    r.update(restore_attempt=1, restore_pending=True, phase="RECOVERING")
    assigned = dict(id="run", revision="rev")
    runtime.recover_worker(db, r, ready, {}, assigned)
    assert r["restore_attempt"] == 2 and r["state"] == "Running"
    host["2"]["boot"] = "third"
    ready["incarnation"] = str(uuid.uuid4())
    runtime.recover_worker(db, r, ready, {}, assigned)
    assert r["state"] == "Uncertain" and r["restore_attempt"] == 2
