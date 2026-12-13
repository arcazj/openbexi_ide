"""A direct Executor's bounded native StartProc protocol inside the same worker."""

from pathlib import Path
import re

if __package__:
    from .continuation import Continuation, digest, load, store
else:
    from continuation import Continuation, digest, load, store

OPERATIONS = {
    "REQ_INSTANCE_ID",
    "REQ_OPEN_EXEC",
    "REQ_EXEC_INFO",
    "REQ_CLOSE_EXEC",
    "REQ_KILL_EXEC",
}


def open_mode(text):
    if not re.fullmatch(
        r"\{(?:[A-Za-z]+:(?:True|False),){2}[A-Za-z]+:(?:True|False)\}", text
    ):
        raise ValueError("Invalid child options")
    fields = dict(item.split(":") for item in text[1:-1].split(","))
    if set(fields) != {"Automatic", "Visible", "Blocking"}:
        raise ValueError("Invalid child options")
    return {key: value == "True" for key, value in fields.items()}


class ChildSessions:
    """One live child at a time. No nested opens or arbitrary filesystem paths."""

    def __init__(self, parent, job, port, exchange, validate, files=None):
        self.parent, self.job, self.port = parent, job, port
        self.exchange, self.validate = exchange, validate
        self.child = self.reservation = None
        self.count = 0
        self.reports = []
        self.prompt = {}
        self.active = False
        self.last = None
        self.files = files
        self.child_files = None
        self.rejoin = None
        if files:
            history = files.root / "children"
            if history.exists():
                saved = load(history)
                self.count, self.reports = saved["count"], saved["reports"]
            if files.child_record.exists():
                self.rejoin = load(files.child_record)
                self.count = self.rejoin["count"] - 1
        # The native procedure manager discovers names at parent startup,
        # before requesting an instance. Stage only names, never draft sources.
        locations = {}
        for key in job.get("children", {}):
            folder, separator, name = key.partition("/")
            if (
                not separator
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", folder)
                or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", name)
            ):
                continue
            # Qualified paths have their own pinned revisions. A local
            # override of the short name must not hide an approved path.
            directory = parent.project / folder
            locations.setdefault(name, []).append(folder)
            directory.mkdir(exist_ok=True)
            (directory / (name + ".py")).write_text(
                "raise ImportError('Use StartProc')\n", encoding="utf8"
            )
        # Native lookup otherwise chooses the first folder alphabetically,
        # before CTX sees the requested identifier. Give duplicate leaves a
        # virtual first-priority folder. Resolve its entries against the bare
        # dispatch pin (absent for ambiguous names), preserving explicit paths.
        self.aliases = {}
        self.priority = "PinnedChildren"
        folders = {folder for names in locations.values() for folder in names}
        while self.priority in folders:
            self.priority += "_"
        for name, names in locations.items():
            if len(names) > 1:
                directory = parent.project / self.priority
                directory.mkdir(exist_ok=True)
                (directory / (name + ".py")).write_text(
                    "raise ImportError('Use StartProc')\n", encoding="utf8"
                )
                self.aliases[self.priority + "/" + name] = name

    def handle(self, msg):
        op = msg["Id"]
        if op not in OPERATIONS:
            return False
        if (
            msg.get("SenderId") != self.parent.instance
            or msg.get("ReceiverId") != "CTX"
        ):
            raise ValueError("Invalid child request owner")
        try:
            data = self.resolve(op, msg)
            kind = "response"
        except (ValueError, KeyError, PermissionError) as exc:
            data = dict(ErrorMsg="Child request rejected", ErrorReason=str(exc)[:180])
            kind = "error"
        self.parent._send("RSP_" + op[4:], data, kind, "CTX", msg["IpcSeq"])
        return True

    def resolve(self, op, msg):
        if op == "REQ_INSTANCE_ID":
            key = self.aliases.get(msg["ProcId"], msg["ProcId"])
            if self.rejoin and self.rejoin["key"] != key:
                raise RuntimeError("Restored child differs")
            revision = self.job.get("children", {}).get(key)
            if self.child or not revision or self.count >= 16:
                raise ValueError(
                    "Child unavailable, busy, or not approved for this satellite"
                )
            self.count += 1
            instance = key.rsplit("/", 1)[-1] + "#" + str(self.count)
            self.reservation = (key, revision, instance)
            return dict(InstanceId=instance)
        if op == "REQ_OPEN_EXEC":
            if (
                self.child
                or not self.reservation
                or msg.get("ProcId") != self.parent.instance
            ):
                raise ValueError("Missing child reservation")
            key, revision, instance = self.reservation
            self.reservation = None
            if msg.get("SprocId") != instance:
                raise ValueError("Unexpected child identity")
            options = open_mode(msg["OpenMode"])
            record = self.exchange(child=key)
            name = record.get("name", "")
            if (
                record.get("revision") != revision
                or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
                or name != key.rsplit("/", 1)[-1]
                or name == self.job["name"]
                or name in {"openbexi_sim", "_slot_protocol"}
            ):
                raise ValueError("Child revision no longer available")
            if record["mode"] == "manual" and options["Automatic"]:
                raise ValueError("Child requires manual start")
            project = (
                self.parent.project.parent
                if self.files
                else Path(self.parent.directory.name)
            ) / ("child-" + str(self.count))
            project.mkdir()
            script = project / (name + ".py")
            script.write_text(self.validate(record["source"]), encoding="utf8")
            child = type(self.parent)(project, script)
            child.instance = instance
            child.shared = self.parent.shared
            self.child, self.options, self.revision = child, options, revision
            self.last, self.prompt, self.active = None, {}, False
            try:
                if self.files:
                    self.prepare_child(key, record, instance, msg, options, script)
                # The private endpoint always requests a controlled initial
                # pause. The parent owns visibility and the one initial RUN.
                child.start(
                    self.port,
                    satellite=self.job.get("satellite"),
                    parent=self.parent.instance,
                    arguments=msg.get("Arguments", "{}"),
                    mode=msg["OpenMode"].replace("Visible:False", "Visible:True"),
                    continuation=self.child_files,
                )
                if self.child_files:
                    self.child_files.activate()
                self.rejoin = None
            except BaseException:
                self.close()
                raise
            return dict(ProcId=instance, InstanceId=instance, ExecutorStatus="PAUSED")
        if (
            not self.child
            or msg.get("ProcId" if op == "REQ_EXEC_INFO" else "SprocId")
            != self.child.instance
        ):
            raise ValueError("Unowned child")
        if op == "REQ_EXEC_INFO":
            self.active = True
            return dict(
                ProcId=self.child.instance,
                AsRunName=self.child.instance + ".ASRUN",
                ParentId=self.parent.instance,
                ExecutorStatus="PAUSED",
            )
        if not self.child.terminal and op == "REQ_KILL_EXEC":
            self.child.request("CMD_ABORT", send=True)
        if self.child.terminal:
            self.finish()
        return {}

    def prepare_child(self, key, record, instance, msg, options, script):
        # Only blocking children have a quiescent parent call site. The
        # child's native checkpoint and the pinned parent are one unit.
        files = self.files
        if not options["Blocking"] or (files.root / "blocked").exists():
            files.block()
            return
        child_state = dict(
            key=key,
            instance=instance,
            revision=record["revision"],
            count=self.count,
            arguments=msg.get("Arguments", "{}"),
            mode=msg["OpenMode"],
            blocking=True,
        )
        if self.rejoin and any(self.rejoin[k] != v for k, v in child_state.items()):
            raise RuntimeError("Restored child identity or arguments changed")
        frame = digest(files.current())
        if (
            not self.rejoin
            and (files.root / "fence").exists()
            and load(files.root / "fence") == frame
        ):
            files.block()
            return
        child = Continuation(files.root / "child")
        pin = dict(
            self.job,
            name=record["name"],
            source=record["source"],
            revision=record["revision"],
            mode=record["mode"],
            driver=None,
            restore=bool(self.rejoin),
        )
        if not (child.root / "command").exists():
            pin["last_command"] = None
        if not child.prepare(pin, script.read_text(encoding="utf8")):
            files.block()
            return
        store(files.child_record, dict(child_state, frame=frame))
        self.child_files = child

    def service(self):
        child = self.child
        if not child or not self.active:
            return None
        if self.last is None:
            self.last = "OPEN"
            if self.options["Automatic"]:
                child.request("CMD_RUN", send=True)
        child.pump(0.02)
        status = child.request("REQ_EXEC_STATUS")
        while not child.events.empty():
            ev = child.events.get()["message"]
            if ev["id"] == "MSG_PROMPT":
                self.prompt = ev["fields"]
        phase = status["ExecutorStatus"]
        if phase != self.last:
            self.last = phase
            if not self.parent.terminal:
                self.parent._send(
                    "MSG_EXEC_OP",
                    dict(
                        ProcId=child.instance,
                        ParentId=self.parent.instance,
                        ExecOp="STATUS",
                        ExecutorStatus=phase,
                        ErrorMsg=status.get("ErrorMsg", ""),
                        ErrorReason=status.get("ErrorReason", ""),
                    ),
                    "command",
                    "CTX",
                )
        if child.terminal:
            self.finish()
            return None
        if not self.options["Visible"]:
            status = dict(ExecutorStatus=phase, Csp="Hidden child")
        if phase == "PROMPT":
            status = {**status, **self.prompt}
        return status

    def finish(self):
        child = self.child
        child.shutdown()
        root = (
            self.child_files.reports if self.child_files else Path(child.directory.name)
        )
        report = "\n".join(
            p.read_bytes()[:400000].decode("utf8", "replace")
            for p in sorted(root.rglob("*.ASRUN"))
        )
        self.reports.append(
            f"Child {child.instance} @ {self.revision} {self.last}\n" + report
        )
        if self.files and self.child_files:
            self.files.fence()
            store(
                self.files.root / "children",
                dict(count=self.count, reports=self.reports),
            )
            self.files.child_record.unlink()
            self.child_files = None
        self.close()

    def close(self):
        child, self.child = self.child, None
        if child:
            child.close()
