"""Local Docker host observer. Only inspect the selected project's worker containers."""

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1] / ".session" / "spell-witness"


def sample(project, slots):
    names = [f"{project}-worker-{n}-1" for n in range(slots)]
    result = subprocess.run(
        [
            "docker",
            "inspect",
            "--type",
            "container",
            "--format",
            '{{.Name}} {{.Id}} {{.State.StartedAt}} {{.State.Status}} {{.State.Pid}} {{.HostConfig.NetworkMode}} {{index .Config.Labels "com.docker.compose.project"}}',
            *names,
        ],
        capture_output=True,
        text=True,
        timeout=4,
    )
    workers = {}
    for line in result.stdout.splitlines():
        name, cid, start, status, pid, network, owner = line.split()
        if (
            status != "running"
            or int(pid) <= 0
            or network != "none"
            or owner != project
            or name[1:] not in names
        ):
            continue
        workers[str(names.index(name[1:]))] = dict(
            boot=hashlib.sha256((cid + start).encode()).hexdigest(),
            start=datetime.fromisoformat(start).timestamp(),
            pid=int(pid),
        )
    return dict(time=time.time(), workers=workers)


def manage(project, slots, action):
    directory = ROOT / project
    directory.mkdir(exist_ok=True, parents=True)
    flag = directory / "ticket"
    if action == "stop":
        flag.unlink(missing_ok=True)
    if action == "up":
        token = secrets.token_hex(16)
        flag.write_text(token)
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with (directory / "log").open("a") as log:
            subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    str(Path(__file__).resolve()),
                    project,
                    str(slots),
                    token,
                ],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                creationflags=flags,
                close_fds=True,
                start_new_session=os.name != "nt",
            )


def watch(project, slots, token):
    directory = ROOT / project
    flag = directory / "ticket"
    empty_since = time.monotonic()
    while flag.exists() and flag.read_text() == token:
        try:
            data = sample(project, slots)
            if data["workers"]:
                empty_since = time.monotonic()
            elif time.monotonic() - empty_since > 300:
                return
            tmp = directory / (token + ".tmp")
            tmp.write_text(json.dumps(data))
            if flag.exists() and flag.read_text() == token:
                tmp.replace(directory / "snapshot")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        time.sleep(0.75)


if __name__ == "__main__":
    watch(sys.argv[1], int(sys.argv[2]), sys.argv[3])
