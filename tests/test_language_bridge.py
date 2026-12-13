"""Native session and Context tests independent of the Linux driver wheel."""

import json
import sqlite3
import uuid
from types import SimpleNamespace

import pytest

from openbexi_portal import blackboard as board
from openbexi_portal.executor_session import ExecutorSession


@pytest.fixture
def context():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE blackboards(target TEXT PRIMARY KEY,data TEXT NOT NULL)")

    def send(op, *, sat="A:test", worker="one", request=None, **fields):
        with db:
            return board.exchange(
                db,
                sat,
                worker,
                dict(
                    id=request or str(uuid.uuid4()),
                    shared=dict(Id="REQ_" + op, **fields),
                ),
            )

    yield send
    db.close()


def test_context_compare_and_set_and_repeated_delivery(context):
    def change(v, expect=board.GLOBAL, **kwargs):
        return context(
            "SET_SHARED_DATA",
            SharedVar="seq",
            SharedValue=str(v),
            SharedExpected=expect,
            **kwargs,
        )["data"]["SharedSuccess"]

    assert change(1) == "True"
    assert change(2, "1", request="increment") == "True"
    assert change(3, "2", worker="other") == "True"
    assert change(2, "1", request="increment") == "True"
    assert change(4, "2") == "False"
    assert context("GET_SHARED_DATA", SharedVar="seq")["data"]["SharedValue"] == "3"
    for target in ("B:test", "A:simulation"):
        assert "error" in context("GET_SHARED_DATA", SharedVar="seq", sat=target)


def test_named_scope_removal_preserves_global_data(context):
    assert "data" in context("ADD_SHARED_DATA_SCOPE", SharedScope="alpha")
    assert "error" in context("ADD_SHARED_DATA_SCOPE", SharedScope="alpha")
    context(
        "SET_SHARED_DATA",
        SharedVar="ok",
        SharedValue="False",
        SharedExpected=board.GLOBAL,
    )
    context("DEL_SHARED_DATA_SCOPE", SharedScope=board.GLOBAL)
    assert context("GET_SHARED_DATA_SCOPES")["data"]["SharedScope"] == "alpha"
    context("DEL_SHARED_DATA_SCOPE")
    assert context("GET_SHARED_DATA_SCOPES")["data"]["SharedScope"] == ""
    assert context("GET_SHARED_DATA", SharedVar="ok")["data"]["SharedValue"] == "False"


@pytest.mark.parametrize(
    "value",
    [
        "None",
        "(1,2)",
        "1e999",
        "{'a': [None]}",
        "[0]*3",
        "'x'*1000",
        "name",
        "1+2j",
        "[" * 30 + "1" + "]" * 30,
    ],
)
def test_reject_non_primitive_values_without_partial_write(context, value):
    reply = context(
        "SET_SHARED_DATA",
        SharedVar="a\x03b",
        SharedValue="7\x03" + value,
        SharedExpected=board.GLOBAL + "\x03" + board.GLOBAL,
    )
    assert "error" in reply
    assert context("GET_SHARED_DATA_KEYS")["data"] == dict(SharedVar="")


def test_shared_data_size_and_type_limits(context):
    assert (
        board.literal("{'key': ['value', -12, 0.25, True]}")
        == "{'key': ['value', -12, 0.25, True]}"
    )
    assert "error" in context("ADD_SHARED_DATA_SCOPE", SharedScope="x" * 257)
    assert "error" in context("OPEN_EXEC")
    with pytest.raises(ValueError):
        board.literal(repr("x" * 16384))


def test_matched_error_status_before_notification_and_ipc_request(
    tmp_path, monkeypatch
):
    script = tmp_path / "case.py"
    script.write_text("pass")
    session = ExecutorSession(tmp_path, script)
    sent = []
    monkeypatch.setattr(session, "_send", lambda *args: sent.append(args))
    try:
        response = dict(
            root="response",
            Id="RSP_EXEC_STATUS",
            IpcSeq="1",
            ProcId=session.instance,
            ExecutorStatus="ERROR",
        )
        monkeypatch.setattr(session, "_receive", lambda _: response)
        assert (
            session.request("REQ_EXEC_STATUS") == response
            and session.terminal == response
        )
        session.shared = board.REQUESTS, lambda **_kw: dict(data={"SharedVar": "x"})
        request = dict(
            root="request",
            Id="REQ_GET_SHARED_DATA_KEYS",
            SenderId=session.instance,
            ReceiverId="CTX",
            IpcSeq="7",
        )
        session._event(request)
        assert sent[-1] == (
            "RSP_GET_SHARED_DATA_KEYS",
            {"SharedVar": "x"},
            "response",
            "CTX",
            "7",
        )
        for bad in (
            dict(ReceiverId="OTHER"),
            dict(ProcId="other"),
            dict(Id="REQ_OPEN_EXEC"),
        ):
            with pytest.raises(RuntimeError):
                session._event(request | bad)
    finally:
        session.close()


def test_command_oracle_rejects_missing_wrong_or_duplicate_receipts(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from qualify_language_244 import STAGES, verify_effects

    case = SimpleNamespace(commands=("CMD1",), markers=("evidence",))
    base = dict(
        operation_id="id",
        command_name="CMD1",
        scenario_id="sc",
        satellite_epoch="e",
        satellite_id="GENERIC",
        command_digest="hash",
        database_digest="database",
    )
    stages = [dict(base, stage=s, outcome=o) for s, o in STAGES]

    def detail(chain):
        receipt = dict(base, outcome="SUCCEEDED", receipts=chain)
        row = dict(
            id="id",
            command="CMD1",
            sat="SAT-A",
            dss="test-dss-a",
            result="SUCCEEDED",
            execution="e",
            booking="b",
            receipt=json.dumps(receipt),
        )
        return dict(
            commands=[row], report="evidence", booking={"id": "b", "execution_id": "e"}
        )

    verify_effects(case, detail(stages))
    for bad in (
        stages[:-1],
        stages[::-1],
        stages + [stages[-1]],
        [dict(stages[0], operation_id="other")] + stages[1:],
        stages[:4] + [dict(stages[-1], outcome="REJECTED")],
    ):
        with pytest.raises(ValueError):
            verify_effects(case, detail(bad))
    for field in (dict(report=""), dict(commands=[]), dict(booking={"id": "other"})):
        with pytest.raises(ValueError):
            verify_effects(case, detail(stages) | field)
