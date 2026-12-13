"""Private native warm starts. Only the isolated worker opens checkpoint files."""

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil

if __package__:
    from .recovery_copy import Standby, sync_directory
else:
    from recovery_copy import Standby, sync_directory


ROOT = Path("/out/continuation")


def supported(source):
    # The native graph codec refuses live file handles, sockets and threads.
    # Keep these procedures runnable, without promising a cold restore.
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name in {"open", "socket", "Thread", "Popen"}:
                return False
        if isinstance(
            node, (ast.Yield, ast.YieldFrom, ast.GeneratorExp, ast.AsyncFunctionDef)
        ):
            return False
    return True


def identity(job):
    # The capability, worker identity and control epoch MUST change on recovery.
    pins = {
        key: job.get(key)
        for key in (
            "id",
            "name",
            "revision",
            "source",
            "test",
            "driver",
            "children",
            "mode",
            "dictionary_digest",
            "dictionary_version",
            "aliases",
            "satellite",
            "destination",
        )
    }
    return hashlib.sha256(json.dumps(pins, sort_keys=True).encode()).hexdigest()


def command_key(request):
    """Semantic identity across worker boots. The deadline belongs to one RPC."""
    fields = {
        k: v
        for k, v in request.items()
        if k not in {"id", "incarnation", "driver_deadline"}
    }
    return hashlib.sha256(
        json.dumps(fields, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def store(path, value):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf8") as f:
        json.dump(value, f)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    sync_directory(path.parent)


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    if (
        path.is_symlink()
        or not path.is_file()
        or not 0 < path.stat().st_size < 16 * 1024**2
    ):
        raise ValueError("Native checkpoint missing or invalid")
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Continuation:
    def __init__(self, root=ROOT):
        self.root = root
        self.data = root / "data"
        self.warm = self.data / "OutputFiles/Warmstart"
        self.reports = self.data / "OutputFiles/AsRun"
        self.restore = None
        volume = (
            Path("/recovery")
            if root == ROOT and Path("/recovery").is_dir()
            else root.parent / "standby"
        )
        self.standby = Standby(root, volume)
        self.repaired = False
        self.child_record = root / "child.json"

    def seal(self):
        if (self.root / "blocked").exists():
            return
        self.standby.seal(load(self.root / "identity"), store)

    def active_stack(self):
        if self.child_record.exists():
            return Continuation(self.root / "child")
        return self

    def current(self):
        name = load(self.root / "active")
        if not isinstance(name, str) or not re.fullmatch(r"[\w#-]+", name):
            raise ValueError("Invalid checkpoint name")
        return self.warm / (name + ".wsp")

    def prepare(self, job, source):
        if not job.get("restore"):
            self.standby.clear()
            if self.root.exists():
                shutil.rmtree(self.root)
            self.root.mkdir(mode=0o700)
            if not supported(source):
                return False
            store(self.root / "identity", identity(job))
            return True
        # Never fall back to the first line or an older generation.
        self.repaired = self.standby.repair(identity(job))
        if (self.root / "blocked").exists() or load(self.root / "identity") != identity(
            job
        ):
            raise ValueError("No compatible continuation for this execution")
        checkpoint = self.current()
        latest = digest(checkpoint)
        active_child = self.child_record.exists()
        if active_child:
            child = load(self.child_record)
            if child["frame"] != latest or not child["blocking"]:
                raise ValueError("Parent moved past the saved child")
        if job.get("last_command") and (
            load(self.root / "command") != job["last_command"]
            or not active_child
            and not (self.root / "fence").exists()
        ):
            raise ValueError("Last command does not match the checkpoint journal")
        if (self.root / "fence").exists() and latest == load(self.root / "fence"):
            effect = self.root / "effect"
            saved = load(effect) if effect.exists() else {}
            proof = job.get("confirmed")
            if (
                not proof
                or saved != dict(proof, frame=latest)
                or proof["id"] != job.get("last_command")
            ):
                raise ValueError("No checkpoint after the last effect. No replay.")
            # The next matching call will consume the SAME operation ID. The
            # Context can only return its durable receipt, never submit it again.
            store(self.root / "return_receipt", proof)
        if job["driver"] and not (self.root / "driver.sqlite").is_file():
            raise ValueError("Driver journal missing")
        self.restore = checkpoint.stem
        report = self.report(self.restore)
        if not report.is_file() or report.is_symlink() or not report.stat().st_size:
            raise ValueError("Missing matching ASRUN")
        # A second warm start reads the prior ASRUN under its checkpoint stem.
        paired = self.reports / (self.restore + ".ASRUN")
        if report != paired:
            shutil.copyfile(report, paired)
        observation = self.root / "observation"
        if observation.exists():
            old = load(observation)
            if old["digest"] == latest:
                store(self.root / "rebind", old["request"])
        return True

    def report(self, stem):
        return self.reports / (re.sub(r"_resume_\d+$", "", stem) + ".ASRUN")

    def attach(self, local):
        if not self.restore:
            shutil.copytree(local, self.data)
        shutil.rmtree(local)
        local.symlink_to(self.data, target_is_directory=True)
        self.prior = set(self.warm.glob("*.wsp"))

    def activate(self):
        created = set(self.warm.glob("*.wsp")) - self.prior
        if len(created) != 1:
            raise RuntimeError("Missing unique native checkpoint")
        checkpoint = created.pop()
        digest(checkpoint)
        store(self.root / "active", checkpoint.stem)
        if self.child_record.exists():
            store(
                self.child_record,
                dict(load(self.child_record), frame=digest(checkpoint)),
            )
        if (self.root / "return_receipt").exists():
            store(self.root / "fence", digest(checkpoint))
            store(
                self.root / "effect",
                dict(load(self.root / "return_receipt"), frame=digest(checkpoint)),
            )
        if self.restore:
            for old in self.prior:
                old.unlink()
            # The native ASRUN already contains the prior history.
            for old in self.reports.glob("*.ASRUN"):
                if old != self.report(checkpoint.stem):
                    old.unlink()

    def block(self):
        self.standby.invalidate()
        store(self.root / "blocked", True)

    def fence(self):
        # A crash inside the current statement must not repeat an effect, even
        # if it died between the DSS receipt and the next native line callback.
        self.standby.invalidate()
        if (self.root / "active").exists():
            (self.root / "effect").unlink(missing_ok=True)
            store(self.root / "fence", digest(self.current()))

    def before_request(self, payload):
        if not (self.root / "active").exists():
            return
        if "child" in payload:
            return
        if self.child_record.exists():
            self.active_stack().before_request(payload)
            if "command" in payload or "driver_plan" in payload:
                store(self.root / "command", payload["id"])
            return
        elif "observe" in payload:
            rebind = self.root / "rebind"
            if rebind.exists():
                old = load(rebind)
                if dict(payload, id=old["id"]) != old:
                    raise RuntimeError("Recovered telemetry request differs")
                payload["id"] = old["id"]
                rebind.unlink()
            store(
                self.root / "observation",
                dict(digest=digest(self.current()), request=payload),
            )
        elif "driver_read" not in payload:
            restore = self.root / "return_receipt"
            previous = self.root / "fence"
            frame = digest(self.current())
            repeated = previous.exists() and load(previous) == frame
            if restore.exists():
                proof = load(restore)
                if "command" not in payload or proof["key"] != command_key(payload):
                    raise ValueError("Refusing a different command after recovery")
                payload["id"] = proof["id"]
                restore.unlink()
                repeated = False
            self.fence()
            if "command" in payload or "driver_plan" in payload:
                store(self.root / "command", payload["id"])
                if "command" in payload and not repeated:
                    store(
                        self.root / "effect",
                        dict(id=payload["id"], frame=frame, key=command_key(payload)),
                    )
