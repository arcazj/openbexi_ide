"""Run the same storage and network probes as KinD in the disposable recovery project."""

import argparse
import json
from pathlib import Path
import subprocess

from qualify_portal_recovery import PROJECT, PORTAL, PORT
import qualify_redesign as q


def docker(*args, source=None):
    return subprocess.run(
        ["docker", *args],
        input=source,
        text=True,
        capture_output=False,
        stdout=subprocess.PIPE,
        check=True,
        timeout=100,
    ).stdout


def client(operation, booking=None):
    code = Path(__file__).with_name("portal_kind_client.py").read_text(encoding="utf8")
    code = code.split("if __name__")[0].replace("127.0.0.1:19461", f"127.0.0.1:{PORT}")
    output = docker(
        "exec",
        "-i",
        PORTAL,
        "python",
        "-B",
        "-s",
        "-",
        source=code + f"\nrun({operation!r},{booking!r})\n",
    )
    return json.loads(output) if output.strip() else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not __debug__ or f"127.0.0.1:{PORT}" not in q.docker_port(PROJECT).split():
        raise RuntimeError("Expected a dedicated local recovery test deployment")
    q.project, q.base = PROJECT, f"http://127.0.0.1:{PORT}"
    q.admin = q.Client()
    q.ready(2)
    state = q.state()
    if len(state["slots"]) != 2 or any(
        b["state"]
        not in {"FINISHED", "ERROR", "Cancelled", "Missed", "Revoked", "ABORTED"}
        for b in state["bookings"]
    ):
        raise RuntimeError("Recovery probes require an idle disposable deployment")
    args.output.mkdir(exist_ok=True, parents=True)
    net, target = PROJECT + "_test-dss-a", PROJECT + "-test-dss-a-1"
    info = json.loads(docker("inspect", target))[0]
    assert list(info["NetworkSettings"]["Networks"]) == [net]
    portal = json.loads(docker("inspect", PORTAL))[0]
    assert any(
        v.get("Name") == PROJECT + "_data" and v["Destination"] == "/state"
        for v in portal["Mounts"]
    )
    before = client("start")
    print(before, flush=True)
    docker("network", "disconnect", net, target)
    try:
        client("cut")
    finally:
        docker("network", "connect", "--alias", "test-dss-a", net, target)
    probe = (
        Path(__file__).with_name("portal_storage_probe.py").read_text(encoding="utf8")
    )
    storage = json.loads(
        docker(
            "run",
            "--rm",
            "-i",
            "--pull=never",
            "--network=none",
            "--read-only",
            "--user=10003:10003",
            "--cap-drop=ALL",
            "--tmpfs=/lab:rw,size=64m,mode=700,uid=10003,gid=10003",
            "-v",
            PROJECT + "_data:/state:ro",
            "--entrypoint=python",
            portal["Image"],
            "-B",
            "-s",
            "-",
            before["id"],
            source=probe,
        )
    )
    assert storage["execution"] == before["execution"]
    docker("restart", "--timeout", "1", PORTAL)
    q.eventually(
        lambda: q.state()["satellites"]
        and all(s["healthy"] for s in q.state()["satellites"] if s["enabled"]),
        45,
    )
    after = client("finish", before["id"])
    assert all(before[k] == after[k] for k in ("id", "execution", "command"))
    assert after["state"] == "FINISHED" and after["epoch"] > before["epoch"]
    report = dict(before=before, after=after, storage=storage, network_cut=True)
    (args.output / "restore.json").write_text(json.dumps(report, indent=2))
    print(after, flush=True)


if __name__ == "__main__":
    main()
