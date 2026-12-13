"""Listener ↔ satellite Context. One authenticated JSON exchange per Unix socket."""

from hashlib import sha256
import hmac
import json
import logging
import os
from pathlib import Path
import secrets
import socket
import socketserver
import struct
import threading

from .storage import LIVE, Fault, authenticated, booking, check, records, transaction
from .operations import dispatch

LOG = logging.getLogger(__name__)
BY_RUN = {"operate", "detail", "recover", "settle", "changes"}
BY_TARGET = {"book", "preview", "cancel", "clock", "dss", "editor_catalog"}
BY_TARGET.update({"dss_database", "preview_database", "save_database"})


def route(db, action, data):
    if action in BY_RUN:
        return booking(db, data["id"])["satellite"]
    if action in BY_TARGET:
        return data["sat"]


def address(name):
    return "/tmp/spell-" + sha256(name.encode()).hexdigest()[:32] + ".sock"


def derive(key, name):
    return hmac.digest(key, name.encode(), "sha256")


def receive(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise EOFError
    return data


def send(sock, key, nonce, payload):
    raw = json.dumps(payload, separators=(",", ":")).encode()
    sock.sendall(
        struct.pack("!I", len(raw)) + hmac.digest(key, nonce + raw, "sha256") + raw
    )


def unpack(stream, key, nonce, maximum):
    size = struct.unpack("!I", receive(stream, 4))[0]
    check(0 < size <= maximum, "Invalid Context frame", 503)
    signature = receive(stream, 32)
    payload = receive(stream, size)
    check(
        hmac.compare_digest(signature, hmac.digest(key, nonce + payload, "sha256")),
        "Unauthenticated Context",
        503,
    )
    return json.loads(payload)


def invoke(server, token, action, p):
    """Authenticate at the edge. Resolve run authority from the ledger, never a client hint."""
    if action not in BY_RUN | BY_TARGET:
        return dispatch(server.db, token, action, p, server.targets, server.local)
    with transaction(server.db, write=False) as db:
        authenticated(db, token)
        sat = route(db, action, p)
        record = records(db, "satellite").get(sat)
        # Historical reports remain accessible after a Context drains or retires.
        archived = (
            action == "detail"
            and booking(db, p["id"])["state"] not in LIVE
            and (not record or not record["enabled"])
        )
        check(record or archived, "Unknown satellite", 404)
    if archived:
        return dispatch(server.db, token, action, p, server.targets, server.local)
    key = derive(server.rpc_key, sat)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(15)
            sock.connect(address(sat))
            with sock.makefile("rb") as stream:
                nonce = receive(stream, 32)
                proof = receive(stream, 32)
                check(
                    hmac.compare_digest(
                        proof, hmac.digest(key, b"hello" + nonce, "sha256")
                    ),
                    "Context identity mismatch",
                    503,
                )
                send(sock, key, b"request" + nonce, [token, action, p])
                result = unpack(stream, key, b"reply" + nonce, 64 * 1024 * 1024)
    except (OSError, EOFError, ValueError) as err:
        raise Fault(
            503, "Context unavailable. Check session state before retrying."
        ) from err
    if "error" in result:
        raise Fault(result["status"], result["error"])
    return result["result"]


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        srv = self.server
        self.connection.settimeout(15)
        nonce = secrets.token_bytes(32)
        self.connection.sendall(
            nonce + hmac.digest(srv.key, b"hello" + nonce, "sha256")
        )
        try:
            token, action, p = unpack(self.rfile, srv.key, b"request" + nonce, 262144)
            with transaction(srv.db, write=False) as db:
                authenticated(db, token)
                check(route(db, action, p) == srv.sat, "Wrong Context", 403)
                if action == "cancel":
                    check(
                        booking(db, p["id"])["satellite"] == srv.sat,
                        "Wrong Context",
                        403,
                    )
            result = dict(
                result=dispatch(srv.db, token, action, p, srv.targets, srv.local)
            )
        except Fault as exc:
            result = dict(error=exc.code, status=exc.status)
        except (
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            IndexError,
            RecursionError,
        ):
            result = dict(error="Check the submitted fields", status=400)
        except (OSError, EOFError):
            return
        except Exception:
            LOG.exception("Context request failed")
            result = dict(error="Check Context state before retrying", status=503)
        send(self.connection, srv.key, b"reply" + nonce, result)


class ContextServer(getattr(socketserver, "ThreadingUnixStreamServer", object)):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, db, sat, targets, key, local):
        if not hasattr(socketserver, "ThreadingUnixStreamServer"):
            raise RuntimeError(
                "Context RPC requires Unix-domain sockets. Run the Linux service in Docker."
            )
        self.db, self.sat, self.targets, self.key, self.local = (
            db,
            sat,
            targets,
            key,
            local,
        )
        name = address(sat)
        Path(name).unlink(missing_ok=True)
        super().__init__(name, Handler)
        os.chmod(name, 0o600)
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)
        self.thread.start()

    def server_close(self):
        if getattr(self, "thread", None):
            self.shutdown()
            self.thread.join()
            Path(self.server_address).unlink(missing_ok=True)
        super().server_close()
