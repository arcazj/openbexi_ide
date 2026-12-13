"""Job-local original SPELL driver bridge for the GENERIC simulator.

Only the Context resolves the simulator and records external commands. This
listener is on the single-use worker's private loopback interface. The driver
journal holds per-procedure ground state, never shared controller authority.
"""

import hashlib
from pathlib import Path
import threading
import time
import uuid


from dss.catalog import SatelliteDatabase
from google.protobuf.wrappers_pb2 import BoolValue
from openbexi_spell_dss.command_execution import CommandExecution, plan
from openbexi_spell_dss.command_results import KEY, Results
from openbexi_spell_dss.rpc import Dispatcher, config, unpack
from openbexi_spell_dss.transport import Telemetry, Transport


class ContextTransport:
    """Only the packet decoder and argument encoder run inside this worker."""

    arguments = Transport.arguments
    sample = Transport.sample
    kafka = error = None
    url = "simulation://assigned"

    def __init__(self, exchange):
        self.exchange = exchange
        self.stop = threading.Event()
        self.database = SatelliteDatabase.load()
        self.epoch = None

    def get(self, route):
        if route not in ("state", "telemetry") or self.stop.is_set():
            raise ValueError("Unsupported driver read")
        reply = self.exchange(driver_read=route)
        if "error" in reply:
            raise RuntimeError(reply["error"])
        data = reply["data"]
        if (
            data["database_digest"] != self.database.digest
            or data["database_revision"] != self.database.revision
        ):
            raise ValueError("The simulator database changed")
        if self.epoch is not None and (
            data["epoch"] != self.epoch
            or (route == "state" and data["scenario_id"] != self.scenario)
        ):
            raise ValueError("The simulator changed during execution")
        return data

    def bind(self):
        state = self.get("state")
        self.epoch = state["epoch"]
        self.scenario = state["scenario_id"]
        self.telemetry = Telemetry(self.database, self.epoch)


class ContextDispatcher(Dispatcher):
    """Admit only commands that the Context can journal and issue exactly once."""

    def prepare(self, family, method, request, identity, request_id, check):
        names = getattr(self.transport, "aliases", {})
        if family in ("TC", "TM"):
            group = "commands" if family == "TC" else "telemetry"
            if method in ("CreateTcItem", "CreateTmItem"):
                request.mnemonic = names.get(group, {}).get(
                    request.mnemonic, request.mnemonic
                )
            elif family == "TM" and method == "DatabaseLookup":
                section = "commands" if request.type == "TC" else "telemetry"
                request.name = names.get(section, {}).get(request.name, request.name)
            elif (
                family == "TM"
                and hasattr(request, "item")
                and hasattr(request.item, "mnemonic")
            ):
                request.item.mnemonic = names.get(group, {}).get(
                    request.item.mnemonic, request.item.mnemonic
                )
        if family != "TC" or method not in {"SendCommand", "SendList", "SendBlock"}:
            return super().prepare(family, method, request, identity, request_id, check)
        common = config(request.config)
        blocked = method == "SendBlock" or common.get("Block", False)
        grouped = blocked or common.get("Group", False)
        token = common.get(KEY)
        store = (
            Results(self.journal, self.ground.namespace)
            if grouped and token is not None
            else None
        )
        if store:
            store.validate(identity, token, request_id)
        rows = [request] if method == "SendCommand" else list(request.commands)
        if not 1 <= len(rows) <= 16:
            raise ValueError("Invalid command count")
        commands = []
        for row in rows:
            name = names.get("commands", {}).get(
                row.command.mnemonic, row.command.mnemonic
            )
            definition = self.transport.database.command(name)
            if (
                definition["critical"]
                or definition.get("role") == "REFERENCE_ADAPTATION"
            ):
                raise PermissionError("Unsupported simulator operation")
            settings = {**common, **config(row.config)}
            if settings.pop(KEY, None) != token or (token is not None and not grouped):
                raise ValueError("Mismatched group identity")
            for key, active in (("Block", blocked), ("Group", grouped)):
                flag = settings.pop(key, False)
                if type(flag) is not bool or (flag and not active):
                    raise ValueError("Invalid command grouping")
            if type(settings.pop("ConfirmCritical", True)) is not bool:
                raise ValueError("Unsupported command configuration")
            args = unpack(row.args) if row.args.type_url else []
            built = plan(self.transport, name, args, settings)
            commands.append((built, settings))

        def send():
            clock = CommandExecution(self.transport)
            clock.validate([item[0] for item in commands])
            for batch in [commands] if grouped else [[item] for item in commands]:
                command, settings = batch[0]
                # A single delayed ground release can wait without holding a
                # Context thread or a DSS connection. Never advance a paused DSS.
                if not grouped:
                    settings = settings.copy()
                    if command.release_time is not None:
                        due = round(command.release_time * 1e9)
                        wait = max(0, due - clock.utc_ns(clock.state())) / 1e9
                        clock.wait_until(
                            due, time.monotonic() + wait + command.timeout, check
                        )
                        settings.pop("ReleaseTime")
                    if command.send_delay and self.transport.stop.wait(
                        command.send_delay
                    ):
                        raise PermissionError("Execution stopped")
                    settings.pop("SendDelay", None)
                    batch = [(command, settings)]
                check()
                if not self.ground.state()["links"]["TC"]:
                    raise PermissionError("Simulator TC link disabled")
                advanced = dict(command=command.name)
                if (
                    grouped
                    or settings.keys() - {"Timeout"}
                    or any(arg["radix"] != "DEC" for arg in command.arguments)
                ):
                    advanced = dict(
                        driver_plan=[
                            dict(name=c.name, arguments=c.arguments, settings=s)
                            for c, s in batch
                        ],
                        driver_mode="block"
                        if blocked
                        else "group"
                        if grouped
                        else "single",
                        driver_token=token,
                    )
                result = self.transport.exchange(
                    stopped=self.transport.stop.is_set,
                    arguments=[
                        {
                            k: a[k]
                            for k in ("name", "value", "value_type", "value_format")
                        }
                        for a in command.arguments
                    ],
                    driver_epoch=self.transport.epoch,
                    driver_scenario=self.transport.scenario,
                    driver_deadline=time.time() + command.timeout,
                    **advanced,
                )
                if store and result.get("observation"):
                    store.save(identity, token, request_id, result["observation"])
                if result.get("outcome") == "Rejected":
                    return BoolValue(value=False)
                if result.get("outcome") != "SUCCEEDED":
                    raise RuntimeError("Unknown simulator command outcome")
            return BoolValue(value=True)

        return send


class SimulatorDriver:
    def __init__(self, job, directory):
        from openbexi_spell_dss.server import Server
        from openbexi_spell_dss.journal import Journal
        from sim_driver import _exchange

        self.transport = ContextTransport(_exchange)
        self.transport.aliases = job.get("aliases", {})
        if (
            job.get("dictionary_digest")
            and job["dictionary_digest"] != self.transport.database.digest
        ):
            raise ValueError("Simulator dictionary targets another database")
        self.lock = threading.Lock()
        self.closed = False
        self.dispatcher = None
        execution = uuid.UUID(job["id"]).hex
        self.identity = dict(
            session=execution,
            procedure=execution,
            definition=job["name"],
            version=job["revision"],
            controller_epoch=1,
            procedure_fence=1,
            mode="Development" if job["test"] else "Execution",
            release=None
            if job["test"]
            else hashlib.sha256(job["source"].encode()).hexdigest(),
        )
        self.journal = Journal(Path(directory) / "driver.sqlite")
        self.server = Server(self.dispatch)
        self.port = self.server.port

    def check(self):
        if self.closed:
            raise PermissionError("The native session is closed")

    def dispatch(self, path, raw):
        with self.lock:
            self.check()
            if path.endswith(("/StartTask", "/StopTask")):
                raise PermissionError("Only the Context may change the simulator clock")
            if self.dispatcher is None:
                self.transport.bind()
                with self.journal.transaction():
                    db = self.journal.db
                    db.execute(
                        "CREATE TABLE IF NOT EXISTS simulator (epoch TEXT, scenario TEXT)"
                    )
                    prior = db.execute(
                        "SELECT epoch,scenario FROM simulator"
                    ).fetchone()
                    target = (self.transport.epoch, self.transport.scenario)
                    if prior and tuple(prior) != target:
                        raise RuntimeError(
                            "The original simulator scenario is unavailable"
                        )
                    if not prior:
                        db.execute("INSERT INTO simulator VALUES (?,?)", target)
                self.dispatcher = ContextDispatcher(self.transport, self.journal)
                # SPELL SetResource first reads a declared ground resource.
                if not prior:
                    self.dispatcher.ground.update(
                        lambda state: state["resources"].update(
                            value=21, mode="STANDBY"
                        )
                    )
            return self.dispatcher.dispatch(
                path, raw, self.identity, uuid.uuid4().hex, self.check
            )

    def close(self):
        self.closed = True
        self.transport.stop.set()
        self.server.close()
        self.journal.close()
