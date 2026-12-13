"""Run the installed native SPELL Executor directly in a single-use, networkless slot.

The Context owns the authenticated job spool. This endpoint only adapts the
Executor's loopback protocol inside that slot. It has no calendar, user session,
control ledger, routing service, database or cross-satellite connection.
"""

from contextlib import redirect_stdout, suppress
from io import StringIO
import json
import os
from pathlib import Path
import queue
import re
import select
import signal
import socket
import struct
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
import zlib

MAX_FRAME = 2 * 1024 * 1024
TERMINAL = {"FINISHED", "ERROR", "ABORTED"}


def encode(fields):
    if not 1 <= len(fields) <= 256:
        raise ValueError("Invalid native field count")
    packet = bytearray(b"\x01")
    for key, value in fields.items():
        name, body = key.encode("utf-8"), value.encode("utf-8")
        if (
            not 0 < len(name) <= 255
            or len(packet) + len(name) + len(body) + 6 > MAX_FRAME
        ):
            raise ValueError("Native field exceeds bound")
        packet.extend(
            struct.pack("!H", len(name)) + name + struct.pack("!I", len(body)) + body
        )
    return struct.pack("!I", len(packet)) + packet


def decode(packet):
    if not 1 < len(packet) <= MAX_FRAME or packet[0] not in (1, 2):
        raise ValueError("Invalid native packet")
    body = packet[1:]
    if packet[0] == 2:
        stream = zlib.decompressobj(31)
        body = stream.decompress(body, MAX_FRAME + 1)
        if not 0 < len(body) <= MAX_FRAME or not stream.eof or stream.unused_data:
            raise ValueError("Invalid native compression")
    offset = 0

    def take(prefix):
        nonlocal offset
        length = int.from_bytes(body[offset : offset + prefix], "big")
        offset += prefix
        end = offset + length
        if end > len(body):
            raise ValueError("Truncated native field")
        value = body[offset:end].decode("utf-8")
        offset = end
        return value

    fields = {}
    while offset < len(body):
        key = take(2)
        if (
            not key
            or len(key.encode("utf8")) > 255
            or key in fields
            or len(fields) >= 256
        ):
            raise ValueError("Invalid native field")
        fields[key] = take(4)
    return fields


def install_spacecraft(data, satellite):
    """Seed only an empty example database. Never overwrite a restored SCDB."""
    if satellite is None:
        return
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", satellite):
        raise ValueError("Invalid spacecraft identifier")
    target = data / "SpacecraftDB" / "SCDB.DB"
    template = target.read_text(encoding="utf8") if target.is_file() else ""
    if any(
        line.strip() and not line.lstrip().startswith("#")
        for line in template.splitlines()
    ):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        template.rstrip() + "\n" + f"SC '{satellite}'\nSpacecraft_Name '{satellite}'\n",
        encoding="utf8",
    )


class ExecutorSession:
    """One private native endpoint. The only request in flight is a status read."""

    def __init__(self, project, script):
        self.project = Path(project).resolve()
        script = Path(script).resolve()
        if (
            script.parent != self.project
            or not script.is_file()
            or script.suffix != ".py"
        ):
            raise ValueError("Expected a local procedure")
        self.instance = script.stem + "#1"
        self.directory = tempfile.TemporaryDirectory(prefix="spell-direct-")
        self.events = queue.Queue(maxsize=32)
        self.process = self.conn = self.log = None
        self.serial = 0
        self.shared = None
        self.children = None
        self.terminal = None

    def _read(self, count, deadline):
        buf = bytearray()
        while len(buf) < count:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Native response expired")
            self.conn.settimeout(remaining)
            part = self.conn.recv(count - len(buf))
            if not part:
                raise ConnectionError("Native executor disconnected")
            buf.extend(part)
        return bytes(buf)

    def _receive(self, deadline):
        length = int.from_bytes(self._read(4, deadline), "big")
        if not 1 < length <= MAX_FRAME:
            raise ValueError("Invalid native packet length")
        msg = decode(self._read(length, deadline))
        if msg.get("IpcKey") != "1" or msg.get("SenderId") not in (self.instance, ""):
            raise ValueError("Native sender differs")
        return msg

    def _send(self, name, fields, kind="command", sender="GUI", seq="-1"):
        msg = dict(
            SenderId=sender,
            ReceiverId=self.instance,
            IpcSeq=seq,
            Id=name,
            root=kind,
            IpcKey="1",
            ProcId=self.instance,
        )
        msg.update(fields)
        self.conn.settimeout(2)
        self.conn.sendall(encode(msg))

    def _event(self, msg):
        if msg["root"] == "ping":
            return
        if msg["root"] == "request" and self.children and self.children.handle(msg):
            return
        if msg["root"] == "request" and self.shared is not None:
            operations, exchange = self.shared
            if (
                msg["Id"] in operations
                and msg.get("SenderId") == self.instance
                and msg.get("ReceiverId") == "CTX"
                and msg.get("ProcId", self.instance) == self.instance
            ):
                fields = {
                    k: v for k, v in msg.items() if k == "Id" or k.startswith("Shared")
                }
                reply = exchange(shared=fields)
                kind = "response" if "data" in reply else "error"
                result = reply.get(
                    "data",
                    dict(
                        ErrorMsg="Shared data rejected",
                        ErrorReason=reply.get("error", ""),
                    ),
                )
                self._send("RSP_" + msg["Id"][4:], result, kind, "CTX", msg["IpcSeq"])
                return
        native_error = (
            msg["root"] == "error"
            and msg["Id"] == "MSG_ERROR"
            and msg.get("DataType") == "STATUS"
            and msg.get("ExecutorStatus") == "ERROR"
            and msg.get("ProcId") == self.instance
        )
        if not native_error and msg["root"] in ("request", "error", "eoc", "response"):
            raise RuntimeError("Unexpected native exchange: " + msg["Id"][:80])
        if msg.get("ProcId", self.instance) != self.instance:
            raise ValueError("Native procedure differs")
        if (
            msg["Id"] == "MSG_PROMPT"
            or msg.get("DataType") == "STATUS"
            and msg.get("ExecutorStatus") in TERMINAL
        ):
            self.events.put_nowait({"message": {"id": msg["Id"], "fields": msg}})
        if msg.get("DataType") == "STATUS" and msg.get("ExecutorStatus") in TERMINAL:
            self.terminal = msg
        if msg["root"] == "notify" and "Sequence" in msg:
            self._send("ACKNOWLEDGE", {"Sequence": msg["Sequence"]})

    def start(
        self,
        driver_port=None,
        *,
        parent="",
        arguments="{}",
        mode=None,
        continuation=None,
        satellite=None,
    ):
        from spell_native import launcher

        root = Path(self.directory.name)
        out = StringIO()
        with redirect_stdout(out):
            launcher.init_example(root / "session")
        example = json.loads(out.getvalue())
        server = ET.parse(example["config"])
        ET.SubElement(
            server.getroot().find("context"), "property", name="CheckSpacecraft"
        ).text = "false"
        server.write(example["config"], encoding="utf-8")
        conf = root / "session/config/contexts/context_example.xml"
        tree = ET.parse(conf)
        tree.find("procpath").text = "$OPENBEXI_SPELL_PROJECT"
        install_spacecraft(root / "session/data", satellite)
        if continuation:
            tree.find("./executor/property[@name='SaveStateMode']").text = "ON_LINE"
            continuation.attach(root / "session/data")
        # URI targets are scoped to one disposable native session.
        for name in ("User", "ManeuvreMessage", "mem"):
            (root / "session/data" / name).mkdir(parents=True, exist_ok=True)
        ET.SubElement(
            tree.find("databases"), "location", name="mem", type="file", ext=""
        ).text = str(root / "session/data/mem")
        if driver_port is not None:
            tree.find("driver").text = "openbexi_dss_proxy"
            config_file = root / "session/config/spell/driver_example.xml"
            driver = ET.parse(config_file)
            driver.getroot().set("id", "openbexi_dss_proxy")
            driver.find("interfaces").text = "TM,TC,EV,PCS,MEM,RSC,TASK,RNG,USER,TIME"
            driver.write(config_file, encoding="utf-8")
        tree.write(conf, encoding="utf-8")
        env = launcher.environment()
        env.update(example["environment"], OPENBEXI_SPELL_PROJECT=str(self.project))
        if self.children and self.children.aliases:
            env["OPENBEXI_SPELL_LIBRARY_PRIORITIES"] = self.children.priority
        if driver_port is not None:
            env["OPENBEXI_DRIVER_RELAY_PORT"] = str(driver_port)
        self.log = (root / "executor.log").open("w+")
        deadline = time.monotonic() + 15
        with socket.socket() as endpoint:
            endpoint.bind(("127.0.0.1", 0))
            endpoint.listen(1)
            endpoint.settimeout(0.2)
            command = [
                str(root / "session/bin/SPELL-Executor"),
                "-c",
                example["config"],
                "-n",
                "example",
                "-s",
                str(endpoint.getsockname()[1]),
                "-p",
                self.instance,
                "-w",
            ]
            if continuation and continuation.restore:
                command.extend(["-r", continuation.restore])
            self.process = subprocess.Popen(
                command,
                cwd=self.project,
                env=env,
                start_new_session=True,
                stdout=self.log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
            )
            while self.process.poll() is None and time.monotonic() < deadline:
                try:
                    self.conn, _ = endpoint.accept()
                    break
                except TimeoutError:
                    pass
            else:
                raise RuntimeError("Native Executor failed to connect")
        self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        if self._read(2, deadline) != b"\x00\x00":
            raise ValueError("Expected a fresh native channel")
        self.conn.sendall(b"\x00\x01")
        msg = self._receive(deadline)
        if (msg["Id"], msg["root"], msg.get("ProcId"), msg["ReceiverId"]) != (
            "REQ_NOTIF_EXEC_OPEN",
            "request",
            self.instance,
            "CTX",
        ):
            raise ValueError("Invalid native login")
        self._send(
            "RSP_NOTIF_EXEC_OPEN",
            dict(
                Arguments=arguments,
                OpenMode=mode or "{Automatic:True,Visible:True,Blocking:False}",
                GuiControl="1",
                GuiControlHost="localhost",
                ParentId=parent,
                GroupId=parent or self.instance,
                OriginId=parent or self.instance,
                Condition="",
            ),
            "response",
            "CTX",
            msg["IpcSeq"],
        )
        while time.monotonic() < deadline:
            msg = self._receive(deadline)
            self._event(msg)
            if (
                msg.get("DataType") == "STATUS"
                and msg.get("ExecutorStatus") == "PAUSED"
            ):
                return
            if self.terminal:
                raise RuntimeError("Native startup failed before initial pause")
        raise TimeoutError("Native startup did not pause")

    def pump(self, interval):
        """Acknowledge native notifications as they arrive between status reads."""
        until = time.monotonic() + interval
        while not self.terminal:
            remaining = until - time.monotonic()
            if remaining <= 0 or not select.select([self.conn], [], [], remaining)[0]:
                break
            self._event(self._receive(time.monotonic() + 2))

    def request(self, identifier, fields=None, *, send=False, procedure=None):
        if procedure is not None and procedure != self.instance:
            raise ValueError("Incorrect procedure")
        if send:
            if identifier not in (
                "MSG_ANSWER",
                "CMD_RUN",
                "CMD_STEP",
                "CMD_PAUSE",
                "CMD_INTERRUPT",
                "CMD_SKIP",
                "CMD_ACTION",
                "CMD_ABORT",
            ):
                raise ValueError("Unsupported command")
            self._send(identifier, fields or {})
            return
        if identifier != "REQ_EXEC_STATUS":
            raise ValueError("Only status reads are available")
        if self.terminal:
            return self.terminal
        self.serial += 1
        seq = str(self.serial)
        self._send(identifier, {}, "request", "GUI", seq)
        deadline = time.monotonic() + 5
        while True:
            msg = self._receive(deadline)
            if (
                msg["root"] == "response"
                and msg["Id"] == "RSP_EXEC_STATUS"
                and msg["IpcSeq"] == seq
            ):
                if msg.get("ProcId", self.instance) != self.instance:
                    raise ValueError("Native response belongs to a different procedure")
                if not self.terminal and msg.get("ExecutorStatus") in TERMINAL:
                    self.terminal = msg
                return self.terminal or msg
            self._event(msg)
            if self.terminal:
                return self.terminal

    def shutdown(self):
        if self.process is None:
            return
        process, self.process = self.process, None
        try:
            if self.conn:
                with suppress(OSError):
                    self._send("CMD_CLOSE", {}, sender="CTX")
                    deadline = time.monotonic() + 5
                    while True:
                        msg = self._receive(deadline)
                        if msg["Id"] == "MSG_NOTIF_EXEC_CLOSE" or msg["root"] == "eoc":
                            break
                        if msg["root"] == "notify" and "Sequence" in msg:
                            self._send("ACKNOWLEDGE", {"Sequence": msg["Sequence"]})
        finally:
            if self.conn:
                self.conn.close()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
                raise RuntimeError("Timed out stopping native Executor") from None
        self.log.seek(0)
        if any(
            "AddressSanitizer:" in line or "runtime error:" in line for line in self.log
        ):
            raise RuntimeError("Native sanitizer failure")
        # A native Abort or a procedure exception exits with code 1. Accept it
        # only when the matching terminal notification was received first.
        failed_procedure = (self.terminal or {}).get("ExecutorStatus") in {
            "ERROR",
            "ABORTED",
        }
        if process.returncode and not (process.returncode == 1 and failed_procedure):
            raise RuntimeError(
                f"Native Executor exited with status {process.returncode}"
            )

    def close(self):
        try:
            self.shutdown()
        finally:
            if self.log:
                self.log.close()
            self.directory.cleanup()
