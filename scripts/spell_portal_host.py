"""Attest single-use Compose workers for native handoff and terminal settlement."""

import argparse
import json
import queue
import re
import subprocess
import sys
import threading
import time


def docker(*args):
    return subprocess.check_output(
        ["docker", *args],
        text=True,
        encoding="utf-8",
        timeout=12,
        stderr=subprocess.DEVNULL,
    ).strip()


class Channel:
    def __init__(self, args):
        self.process = subprocess.Popen(
            ["docker", *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self.responses = queue.Queue()

        def read():
            for line in self.process.stdout:
                self.responses.put(line)
            self.responses.put("")

        threading.Thread(target=read, daemon=True).start()

    def receive(self):
        line = self.responses.get(timeout=10)
        if not line:
            raise RuntimeError("Witness connection closed")
        data = json.loads(line)
        if "error" in data:
            raise RuntimeError(data["error"])
        return data["result"]

    def call(self, action, **fields):
        self.process.stdin.write(json.dumps(dict(fields, action=action)) + "\n")
        self.process.stdin.flush()
        return self.receive()

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.terminate()


class Witness:
    def __init__(self, project, satellite):
        self.project, self.satellite = project, satellite
        self.image = docker(
            "inspect", "-f", "{{.Image}}", f"{project}-witness-{satellite}-1"
        )
        self.client = Channel(
            [
                "exec",
                "-i",
                f"{project}-witness-{satellite}-1",
                "python",
                "-I",
                "/opt/portal/witness_rpc.py",
            ]
        )
        self.handles = {}
        self.epochs = {}
        self.containers = {}
        self.errors = {}
        self.next_scan = 0

    def worker(self, slot):
        if not re.fullmatch(r"one|two|slot-(?:[3-9]|10)", slot):
            raise ValueError("Unknown worker slot")
        service = f"worker-{self.satellite}-{slot}"
        info = json.loads(docker("inspect", f"{self.project}-{service}-1"))[0]
        labels = info["Config"]["Labels"]
        if (
            labels.get("com.docker.compose.project"),
            labels.get("com.docker.compose.service"),
        ) != (self.project, service):
            raise ValueError("Worker label binding changed")
        return info

    def poll(self):
        while True:
            inventory = self.client.call("inventory")
            rows = inventory["executions"]
            if time.monotonic() >= self.next_scan:
                self.next_scan = time.monotonic() + 3
                stopped = set(
                    docker(
                        "ps",
                        "-a",
                        "--filter",
                        "status=exited",
                        "--filter",
                        "label=com.docker.compose.project=" + self.project,
                        "--format",
                        "{{.Names}}",
                    ).splitlines()
                )
                for slot in inventory.get("unused_slots", []):
                    name = f"{self.project}-worker-{self.satellite}-{slot}-1"
                    if name in stopped:
                        self.recover_before_assignment(self.worker(slot))
            for row in rows:
                try:
                    self.advance(row)
                    self.errors.pop(row["id"], None)
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    RuntimeError,
                    queue.Empty,
                    subprocess.SubprocessError,
                ) as err:
                    message = str(err)
                    if self.errors.get(row["id"]) != message:
                        print(
                            json.dumps(dict(execution=row["id"], error=message)),
                            flush=True,
                        )
                        self.errors[row["id"]] = message
            time.sleep(0.35)

    def recover_before_assignment(self, info):
        # Only a read-only poll for the initial assignment is safe to repeat.
        # A lost grant delivery or any later failure keeps the worker fenced.
        if (
            info["State"]["Status"] != "exited"
            or info["State"]["ExitCode"] != 1
            or info["State"]["OOMKilled"]
        ):
            return
        raw = docker("logs", "--tail", "1", info["Id"])
        try:
            observation = json.loads(raw)
        except ValueError:
            return
        causes = observation.get("causes", [])
        if (
            observation.get("event") == "native-worker-failed"
            and observation.get("error") == "context_unavailable"
            and causes
            and causes[0].get("rpc_provenance", {}).get("path")
            == "/v1/worker/assignment"
        ):
            docker("start", info["Id"])

    def advance(self, row):
        eid, slot = row["id"], row["slot"]
        info = self.worker(slot)
        cid = info["Id"]
        if (
            self.containers.setdefault(eid, cid) != cid
            or info["RestartCount"] != 0
            or info["State"]["OOMKilled"]
        ):
            raise ValueError("Bound worker was replaced, restarted or OOM-killed")

        def rpc(action, **fields):
            return self.client.call(
                action, id=eid, incarnation=row["incarnation"], fields=fields
            )

        state = info["State"]
        if row["settlement"] is None:
            if (
                row["lifecycle"] == "RESERVED"
                and not row["runtime_epoch"]
                and not state["Running"]
            ):
                self.recover_before_assignment(info)
                return
            if (
                row["lifecycle"] == "RESERVED"
                and state["Running"]
                and not state["Paused"]
            ):
                rpc("terminal/bind", container_id=cid, image=info["Image"])
            return
        if eid not in self.handles:
            if row["settlement"] != "BOUND" or not state["Running"] or row["handoff"]:
                raise ValueError("Original running worker observation unavailable")
            chan = Channel(
                [
                    "run",
                    "--rm",
                    "-i",
                    "--network",
                    "none",
                    "--pid",
                    "host",
                    "--cgroupns",
                    "host",
                    "--read-only",
                    "--user",
                    "10003:10003",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--entrypoint",
                    "python",
                    self.image,
                    "-I",
                    "/opt/portal/kernel_witness.py",
                    cid,
                    str(state["Pid"]),
                ]
            )
            try:
                if chan.receive() != "ready":
                    raise ValueError("Missing original kernel process handles")
            except Exception:
                chan.close()
                raise
            self.handles[eid] = chan
        witness = self.handles[eid]
        if row["runtime_epoch"] and eid not in self.epochs:
            self.client.call("epoch", slot=slot, value=row["runtime_epoch"])
            self.epochs[eid] = row["runtime_epoch"]
        if row["native_status"] and not state["Running"]:
            if state["ExitCode"] != 0 or state["Pid"] != 0:
                raise ValueError("Native exit unresolved")
            result = rpc(
                "terminal/begin", container_id=cid, native_status=row["native_status"]
            )
            if result["state"] == "FENCED":
                evidence = dict(
                    provider="docker-pidfd-terminal/1",
                    container_id=cid,
                    image=info["Image"],
                    running=False,
                    pid=state["Pid"],
                    exit_code=state["ExitCode"],
                    oom_killed=state["OOMKilled"],
                    restart_count=info["RestartCount"],
                    roster_hash=result["roster_hash"],
                    **witness.call("exit"),
                )
                result = rpc(
                    "terminal/complete",
                    challenge=result["challenge"],
                    evidence=evidence,
                )
            if result["state"] == "SETTLED":
                result = rpc(
                    "terminal/release",
                    challenge=result["challenge"],
                    report_hash=result["report_hash"],
                )
            print(
                json.dumps(dict(execution=eid, settlement=result["state"])), flush=True
            )
            witness.close()
            del self.handles[eid]
            return
        disconnected = row.get("control_state") == "CONTROLLER_DISCONNECTED"
        if not disconnected and row["handoff"] not in (
            "REQUESTED",
            "RESUME_REQUESTED",
            "RESUME_AUTHORIZED",
        ):
            return
        status = {"state": "DISCONNECTED"} if disconnected else rpc("handoff/status")
        if status["state"] in ("REQUESTED", "DISCONNECTED") and not state["Paused"]:
            epoch = self.epochs[eid]
            self.client.call("drain", slot=slot, value=epoch)
            drained = False
            for line in docker("logs", "--tail", "256", cid).splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and (
                    event.get("event"),
                    event.get("runtime_epoch"),
                    event.get("active_calls"),
                ) == ("native-handoff-agent-drained", epoch, 0):
                    drained = True
            if not drained:
                return
            docker("pause", cid)
            info = self.worker(slot)
            state = info["State"]
        if disconnected:
            return
        if not state["Paused"] or not state["Running"] or info["Id"] != cid:
            raise ValueError("Full worker freeze unconfirmed")
        evidence = dict(
            provider="docker-cgroup-freezer-pidfd/1",
            container_id=cid,
            image=info["Image"],
            running=state["Running"],
            paused=state["Paused"],
            oom_killed=state["OOMKilled"],
            restart_count=info["RestartCount"],
            roster_hash=status["roster_hash"],
            **witness.call("freeze", members=status["members"]),
        )
        if status["state"] == "REQUESTED":
            completed = rpc(
                "handoff/complete", barrier_id=status["barrier_id"], evidence=evidence
            )
            print(
                json.dumps(dict(execution=eid, handoff=completed["state"])), flush=True
            )
        elif status["state"] in ("RESUME_REQUESTED", "RESUME_AUTHORIZED"):
            result = rpc(
                "handoff/resume",
                barrier_id=status["barrier_id"],
                resume_id=status["resume_id"],
                evidence=evidence,
            )
            epoch = result["runtime_epoch"]
            if epoch != status["resume_id"] or epoch == self.epochs[eid]:
                raise ValueError("Runtime epoch did not rotate")
            self.client.call("epoch", slot=slot, value=epoch)
            docker("unpause", cid)
            self.epochs[eid] = epoch
            print(
                json.dumps(dict(execution=eid, handoff="resume authorized")), flush=True
            )

    def close(self):
        for handle in self.handles.values():
            handle.close()
        self.client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="openbexi-spell-portal")
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,90}", args.project):
        parser.error("Invalid Compose project name")

    def watch(letter):
        while True:
            witness = None
            try:
                witness = Witness(args.project, letter)
                witness.poll()
            except (
                OSError,
                ValueError,
                RuntimeError,
                queue.Empty,
                subprocess.SubprocessError,
            ) as err:
                print(
                    json.dumps(dict(satellite=letter, error=str(err))),
                    file=sys.stderr,
                    flush=True,
                )
                time.sleep(2)
            finally:
                if witness:
                    witness.close()

    threads = [
        threading.Thread(target=watch, args=(letter,), daemon=True)
        for letter in ("a", "b")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


if __name__ == "__main__":
    main()
