"""Direct native Executor adapter contracts independent of the Linux image."""

import gzip
import io
import socket
import time
from types import SimpleNamespace

import pytest

from openbexi_portal.executor_session import MAX_FRAME, ExecutorSession, decode, encode


@pytest.fixture
def session(tmp_path):
    script = tmp_path / "example.py"
    script.write_text("pass\n")
    item = ExecutorSession(tmp_path, script)
    try:
        yield item
    finally:
        item.close()


def test_bound_local_source(tmp_path):
    elsewhere = tmp_path / "nested"
    elsewhere.mkdir()
    other = elsewhere / "example.py"
    other.write_text("pass\n")
    with pytest.raises(ValueError):
        ExecutorSession(tmp_path, other)


def test_wire_roundtrip_and_gzip():
    message = {
        "Id": "MSG_PROMPT",
        "Text": "À vérifier",
        "OptionValues": "yes\x04no",
        "SenderId": "",
    }
    packet = encode(message)
    assert int.from_bytes(packet[:4], "big") == len(packet) - 4
    assert decode(packet[4:]) == message
    assert decode(b"\x02" + gzip.compress(packet[5:])) == message


def test_invalid_native_fields():
    for fields in [
        {},
        {"": "bad"},
        {"é" * 128: "x"},
        {"x": "a" * MAX_FRAME},
        {str(i): "" for i in range(257)},
    ]:
        with pytest.raises(ValueError):
            encode(fields)
    wire = encode({"x": "test"})[4:]
    for packet in [
        b"",
        b"\x03bad",
        wire[:-1],
        wire + wire[1:],
        b"\x01\x00\x00\x00\x00\x00\x00",
        b"\x02" + gzip.compress(b""),
        b"\x02" + gzip.compress(wire[1:]) + b"suffix",
        b"\x02" + gzip.compress(b"x" * (MAX_FRAME + 1)),
    ]:
        with pytest.raises(ValueError):
            decode(packet)


def test_truncated_and_unrelated_responses(session):
    client, server = socket.socketpair()
    with client, server:
        session.conn = client
        for fields in [
            {"IpcKey": "2", "SenderId": session.instance},
            {"IpcKey": "1", "SenderId": "other#1"},
        ]:
            server.sendall(encode(fields))
            with pytest.raises(ValueError, match="sender"):
                session._receive(time.monotonic() + 1)
        server.sendall(encode({"x": "y"})[:-1])
        server.shutdown(socket.SHUT_WR)
        with pytest.raises(ConnectionError):
            session._receive(time.monotonic() + 1)


def test_status_correlation_and_command_allowlist(session, monkeypatch):
    monkeypatch.setattr(session, "_send", lambda *a, **kw: None)
    monkeypatch.setattr(
        session,
        "_receive",
        lambda _: {
            "root": "response",
            "Id": "RSP_EXEC_STATUS",
            "IpcSeq": "1",
            "ProcId": "other#1",
        },
    )
    with pytest.raises(ValueError, match="different procedure"):
        session.request("REQ_EXEC_STATUS")
    with pytest.raises(ValueError):
        session.request("CMD_RUN", send=True, procedure="other#1")
    with pytest.raises(ValueError):
        session.request("unsupported", send=True)
    with pytest.raises(ValueError):
        session.request("CMD_RUN")


def test_prompt_ack_and_matched_failure_only(session, monkeypatch):
    sent = []
    monkeypatch.setattr(session, "_send", lambda *args: sent.append(args))
    prompt = dict(
        root="notify", Id="MSG_PROMPT", Sequence="73", ProcId=session.instance
    )
    session._event(prompt)
    assert sent == [("ACKNOWLEDGE", {"Sequence": "73"})]
    assert session.events.get_nowait()["message"]["fields"] == prompt
    failed = dict(
        root="error",
        Id="MSG_ERROR",
        ProcId=session.instance,
        DataType="STATUS",
        ExecutorStatus="ERROR",
    )
    for change in [
        dict(ProcId="other#1"),
        dict(ExecutorStatus="FINISHED"),
        dict(DataType="OTHER"),
    ]:
        with pytest.raises(RuntimeError):
            session._event(failed | change)
        assert session.terminal is None and session.events.empty()
    session._event(failed)
    assert session.terminal == failed
    assert session.request("REQ_EXEC_STATUS") == failed


@pytest.mark.parametrize(
    "terminal,code,log,accepted",
    [
        ("FINISHED", 0, "", True),
        ("FINISHED", 1, "", False),
        ("ERROR", 1, "", True),
        ("ABORTED", 1, "", True),
        ("ABORTED", -9, "", False),
        (None, 1, "", False),
        ("FINISHED", 0, "AddressSanitizer: ERROR", False),
        ("ERROR", 1, "runtime error: check", False),
    ],
)
def test_shutdown_checks_native_result_and_sanitizers(
    session, terminal, code, log, accepted
):
    session.terminal = {"ExecutorStatus": terminal} if terminal else None
    session.process = SimpleNamespace(returncode=code, wait=lambda timeout: code)
    session.log = io.StringIO(log)
    if accepted:
        session.shutdown()
    else:
        with pytest.raises(RuntimeError):
            session.shutdown()
    assert session.process is None
