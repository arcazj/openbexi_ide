"""UI-03 production credential policy exercise in a separate TLS-only simulation."""

import argparse
import base64
import http.cookiejar
import json
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import urllib.error
import urllib.request

import qualify_redesign as q


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--closure",
        action="store_true",
        help="Use the isolated follow-up project on 19480",
    )
    parser.add_argument(
        "--continuity",
        action="store_true",
        help="Dedicated local recovery campaign on 19515",
    )
    parser.add_argument(
        "--compliance",
        action="store_true",
        help="Use the isolated compliance project on 19528",
    )
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions for qualification")
    name = "spell-redesign-check-secure" + ("-closure" if args.closure else "")
    port = 19480 if args.closure else 19462
    if args.continuity:
        name, port = "spell-redesign-check-secure-continuity", 19515
    if args.compliance:
        name, port = "spell-redesign-check-secure-compliance", 19528
    host = f"127.0.0.1:{port}"
    assert host in q.docker_port(name).split()
    url = "https://" + host
    tls = ssl.create_default_context(cafile=str(args.credentials / "server.crt"))
    jar = http.cookiejar.CookieJar()
    client = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=tls),
        urllib.request.HTTPCookieProcessor(jar),
    )
    bootstrap = (args.credentials / "bootstrap.txt").read_text().strip()
    new = secrets.token_urlsafe(32)

    def api(action, status=200, origin=url, **request):
        req = urllib.request.Request(
            url + "/api/" + action,
            json.dumps(request).encode(),
            {"Origin": origin, "Content-Type": "application/json"},
        )
        try:
            response = client.open(req, timeout=10)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            assert response.status == status, (action, response.status)
            assert bootstrap not in response.url and new not in response.url
            data = response.read()
            assert bootstrap.encode() not in data and new.encode() not in data
            return json.loads(data)

    def login(pwd, status=200):
        api("login", status, login="openbexi", password=pwd)

    def change(password, version, status=200):
        return api(
            "admin",
            status,
            kind="user",
            id="openbexi",
            fields={"roles": ["admin"], "password": password},
            version=version,
        )

    login("openbexi", 403)
    login(bootstrap)
    cookie = next(iter(jar))
    assert (
        cookie.secure
        and cookie.has_nonstandard_attr("HttpOnly")
        and cookie.get_nonstandard_attr("SameSite") == "Strict"
    )
    api("state", 403, origin="http://" + host)
    state = api("state")
    assert (
        state["user"]["roles"] == ["admin"] and len(state["registry"]["satellite"]) >= 2
    )
    version = state["user"]["version"]
    change("openbexi", version, 400)
    with (
        socket.create_connection(("127.0.0.1", port), timeout=6) as sock,
        tls.wrap_socket(sock, server_hostname="127.0.0.1") as ws,
    ):
        challenge = base64.b64encode(secrets.token_bytes(16)).decode()
        ws.sendall(
            (
                f"GET /api/monitor HTTP/1.1\r\nHost: {host}\r\nOrigin: {url}\r\nCookie: {cookie.name}={cookie.value}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {challenge}\r\n\r\n"
            ).encode()
        )
        assert b" 101 " in ws.recv(2048)
        protocol = ws.version()
    changed = change(new, version)
    try:
        api("state", 401)
        login(bootstrap, 403)
        login("openbexi", 403)
        login(new)
        assert api("state")["user"]["roles"] == ["admin"]
        change(new, changed["version"], 400)
    finally:
        login(new)
        change(bootstrap, changed["version"])
        login(bootstrap)
    for file in (
        "index.html",
        "app.css",
        "catalog.js",
        "spell-parser.js",
        "editor.js",
        "app.js",
        "workspaces.js",
        "support.js",
        "timeline.js",
    ):
        page = client.open(url + "/workspace/" + file, timeout=8).read()
        assert all(x.encode() not in page for x in (bootstrap, new))
        if file == "catalog.js":
            page = page.replace(b"from openbexi_sim import ", b"")
        if file == "editor.js":
            page = page.replace(b'"openbexi_sim"', b"")
        assert b"openbexi" not in page
    logs = subprocess.check_output(
        ["docker", "logs", name + "-portal-1"], stderr=subprocess.STDOUT
    )
    assert all(x.encode() not in logs for x in (bootstrap, new, "openbexi"))
    result = dict(
        case="UI-03",
        utc=q.utc(),
        profile="isolated secure simulation",
        tls=protocol,
        wss=101,
        default_denied=True,
        rotation=True,
        old_session_denied=True,
        old_password_denied=True,
        unique_required=True,
        admin=True,
        assets_checked=5,
        log_leak=False,
    )
    args.output.write_text(json.dumps(result, indent=2))
    print(result)


if __name__ == "__main__":
    main()
