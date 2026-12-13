"""Loopback browser UI for a local simulator deployment."""

import argparse
from contextlib import nullcontext
from collections import deque
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
import logging
import os
from pathlib import Path
import re
import secrets
import select
import ssl
import sqlite3
import threading
import time

from .storage import (
    Fault,
    audit,
    authenticated,
    check,
    init,
    login,
    now_ms,
    transaction,
)
from .context_rpc import invoke
from .runtime import supervise
from . import timeline_feed

LOG = logging.getLogger(__name__)
STATIC = {
    "spell-parser.js": "text/javascript",
    "editor.js": "text/javascript",
    "catalog.js": "text/javascript",
    "app.js": "text/javascript",
    "timeline.js": "text/javascript",
    "workspaces.js": "text/javascript",
    "support.js": "text/javascript",
    "app.css": "text/css",
    "index.html": "text/html",
}
ROUTES = re.compile(
    r"/workspace/(?:(?:timeline|admin|dss|development)/|(?:executor|monitor|test-timeline)/[a-zA-Z0-9_.-]+/)?"
)
FAILURES = deque(maxlen=30)
LOCK = threading.Lock()
BOOKING_QUEUE = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *args):
        pass

    def send(self, status, body, kind="application/json", cookie=None):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; object-src 'none'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        if cookie is not None:
            self.send_header(
                "Set-Cookie",
                f"spell_portal={cookie}; Path=/api/; HttpOnly; SameSite=Strict; Max-Age={28800 if cookie else 0}"
                + ("" if self.server.local else "; Secure"),
            )
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = self.path.split("?")[0]
        timeline = re.fullmatch(r"/api/timeline(?:/([a-zA-Z0-9_.-]+))?", self.path)
        if self.path == "/api/monitor" or timeline:
            return self.websocket(timeline)
        if path == "/":
            self.send_response(302)
            self.send_header("Location", "/workspace/")
            self.end_headers()
            return
        if path == "/api/health":
            return self.send(200, dict(clock=now_ms(), simulation=True))
        base, _, name = path.rpartition("/")
        asset = (
            "index.html"
            if ROUTES.fullmatch(path)
            else name
            if ROUTES.fullmatch(base + "/")
            else ""
        )
        if asset in STATIC:
            return self.send(
                200,
                files("openbexi_portal").joinpath("web", asset).read_bytes(),
                STATIC[asset],
            )
        self.send(404, {"error": "Unknown route"})

    def websocket(self, timeline):
        """Check the local origin and session before upgrading either read-only feed."""
        from wsproto import ConnectionType, WSConnection
        from wsproto.events import (
            AcceptConnection,
            CloseConnection,
            Ping,
            Request,
            TextMessage,
        )
        from wsproto.utilities import LocalProtocolError, RemoteProtocolError

        self.close_connection = True
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get("spell_portal")
        host = self.headers.get("Host")
        if (
            not cookie
            or host not in self.server.hosts
            or self.headers.get("Origin") != self.server.scheme + host
            or self.headers.get("Upgrade", "").lower() != "websocket"
        ):
            return self.send(403, {"error": "Sign in from the local portal"})
        try:
            with transaction(self.server.db, write=False) as db:
                authenticated(db, cookie.value)
        except Fault:
            return self.send(401, {"error": "Sign in required"})
        ws = WSConnection(ConnectionType.SERVER)
        try:
            ws.initiate_upgrade_connection(
                [
                    (k.lower().encode(), v.encode("latin1"))
                    for k, v in self.headers.items()
                ],
                self.path,
            )
            if not isinstance(next(ws.events(), None), Request):
                return
            self.wfile.write(ws.send(AcceptConnection()))
            if timeline:
                return timeline_feed.stream(self, ws, cookie.value, timeline.group(1))
            text = ""
            while chunk := self.rfile.read1(4096):
                ws.receive_data(chunk)
                for msg in ws.events():
                    if isinstance(msg, (Ping, CloseConnection)):
                        self.wfile.write(ws.send(msg.response()))
                        if isinstance(msg, CloseConnection):
                            return
                        continue
                    if (
                        not isinstance(msg, TextMessage)
                        or len(text) + len(msg.data) > 1024
                    ):
                        return
                    text += msg.data
                    if not msg.message_finished:
                        continue
                    try:
                        req = json.loads(text)
                        text = ""
                        check(
                            type(req) is dict
                            and set(req) == {"id", "tab", "op"}
                            and req["op"] in ("monitor", "leave", "watch"),
                            "Read-only channel",
                            403,
                        )
                        if req["op"] == "watch":
                            previous = None
                            while True:
                                marker = invoke(
                                    self.server,
                                    cookie.value,
                                    "changes",
                                    {"id": req["id"]},
                                )
                                if marker != previous:
                                    self.wfile.write(
                                        ws.send(TextMessage(data=json.dumps(marker)))
                                    )
                                    previous = marker
                                if marker["closed"]:
                                    self.wfile.write(
                                        ws.send(CloseConnection(code=1000))
                                    )
                                    return
                                if select.select([self.connection], [], [], 0.65)[0]:
                                    break
                            continue
                        row = invoke(self.server, cookie.value, "operate", req)
                        result = {"booking": row}
                        if req["op"] == "monitor":
                            detail = invoke(
                                self.server, cookie.value, "detail", {"id": req["id"]}
                            )
                            result["events"] = detail["events"][-50:]
                            result["telemetry"] = detail["observations"][-1:]
                    except Fault as exc:
                        result = {"error": exc.code, "status": exc.status}
                    self.wfile.write(ws.send(TextMessage(data=json.dumps(result))))
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            RemoteProtocolError,
            LocalProtocolError,
            sqlite3.Error,
        ):
            return

    def do_POST(self):
        try:
            host = self.headers.get("Host")
            check(
                host in self.server.hosts
                and self.headers.get("Origin") == (self.server.scheme + host),
                "Invalid local origin",
                403,
            )
            check(
                self.headers.get_content_type() == "application/json"
                and self.path.startswith("/api/"),
                "Invalid request",
                400,
            )
            size = int(self.headers.get("Content-Length", "0"))
            check(0 < size <= 65536, "Invalid request size", 413)
            payload = json.loads(self.rfile.read(size))
            check(type(payload) is dict, "Invalid request", 400)
            action = self.path[5:]
            if action == "login":
                with LOCK:
                    check(
                        len(FAILURES) < 30 or time.monotonic() - FAILURES[0] > 60,
                        "Wait a minute before retrying",
                        429,
                    )
                try:
                    token = login(self.server.db, payload["login"], payload["password"])
                except Fault:
                    with LOCK:
                        FAILURES.append(time.monotonic())
                    raise
                return self.send(200, dict(signed_in=True), cookie=token)
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get("spell_portal")
            check(cookie, "Sign in required", 401)
            try:
                # Do not make every concurrent booking compete with the due
                # scheduler for SQLite's single writer. Authority, eligibility
                # and conflicts are still checked inside the database transaction.
                with BOOKING_QUEUE if action == "book" else nullcontext():
                    result = invoke(self.server, cookie.value, action, payload)
            except Fault as denied:
                if (
                    action in {"admin", "review", "submit", "recover"}
                    and denied.status != 401
                ):
                    with transaction(self.server.db) as db:
                        actor = authenticated(db, cookie.value)
                        audit(
                            db,
                            actor["id"],
                            "Denied " + action,
                            str(payload.get("id") or payload.get("revision"))[:100],
                            denied.code,
                        )
                raise
            self.send(200, result, cookie="" if action == "logout" else None)
        except Fault as exc:
            self.send(exc.status, dict(error=exc.code))
        except (
            TypeError,
            KeyError,
            ValueError,
            IndexError,
            AttributeError,
            RecursionError,
        ):
            self.send(400, dict(error="Check the submitted fields"))
        except Exception:
            LOG.exception("Portal request failed")
            self.send(
                503, dict(error="Service unavailable. Check state before retrying.")
            )


class PortalServer(ThreadingHTTPServer):
    request_queue_size = 128

    def service_actions(self):
        super().service_actions()
        # A dead dispatch supervisor must not leave a healthy-looking HTTP
        # gateway running indefinitely. Compose will restart this service.
        if not self.supervisor.is_alive():
            raise RuntimeError("SPELL dispatch supervisor stopped")


def main():
    parser = argparse.ArgumentParser()
    profile = parser.add_mutually_exclusive_group(required=True)
    profile.add_argument("--local-simulation", action="store_true")
    profile.add_argument(
        "--secure-simulation",
        type=Path,
        help="Directory with server.crt, server.key and bootstrap.txt",
    )
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--port", type=int, default=19444)
    parser.add_argument("--slots", type=int, default=10)
    args = parser.parse_args()
    db = args.data / "portal.sqlite"
    targets = {
        key: "http://" + key + ":8085"
        for key in ("dss-a", "dss-b", "test-dss-a", "test-dss-b", "dss-c", "test-dss-c")
    }
    secure = args.secure_simulation
    if secure:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(secure / "server.crt", secure / "server.key")
        password = (secure / "bootstrap.txt").read_text(encoding="utf8").rstrip("\r\n")
    else:
        password = "openbexi"
    init(db, password, targets, local=args.local_simulation)
    # Do not advertise an earlier Listener's Contexts during a fast restart.
    with transaction(db) as connection:
        connection.execute("DELETE FROM instances")
    del password
    server = PortalServer(
        (
            "0.0.0.0" if os.environ.get("SPELL_COMPOSE") == "yes" else "127.0.0.1",
            args.port,
        ),
        Handler,
    )
    server.hosts = {f"{name}:{args.port}" for name in ("127.0.0.1", "localhost")}
    if secure:
        server.socket = tls.wrap_socket(
            server.socket, server_side=True, do_handshake_on_connect=False
        )
    server.local = args.local_simulation
    server.scheme = "https://" if secure else "http://"
    server.rpc_key = secrets.token_bytes(32)
    server.db, server.targets = db, targets
    stop = threading.Event()
    supervisor = threading.Thread(
        target=supervise,
        args=(db, args.slots, targets, stop, server.rpc_key, server.local),
        daemon=True,
    )
    server.supervisor = supervisor
    supervisor.start()
    try:
        server.serve_forever()
    finally:
        stop.set()
        supervisor.join(8)
        server.server_close()


if __name__ == "__main__":
    main()
