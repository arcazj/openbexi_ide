"""Synthetic pointing exercise for the isolated GENERIC DSS only."""

import threading
import time
import uuid

from dss.engine import DssConflict, DssEngine
from dss import local


def attitude(motion, now):
    """Quintic interpolation, followed by a two-second acquisition check."""
    if motion is None:
        return 0.0, 0.0, 0.0, 0.0, "STANDBY"
    elapsed = max(0, (now - motion["start_ns"]) / 1e9)
    duration = motion["seconds"]
    u = min(1, elapsed / duration)
    delta = motion["target"] - motion["origin"]
    angle = motion["origin"] + delta * u**3 * (10 + u * (-15 + 6 * u))
    rate = delta * 30 * u**2 * (1 - u) ** 2 / duration
    progress = min(100.0, 100 * elapsed / (duration + 2))
    phase = "SLEWING" if u < 1 else "SETTLING" if progress < 100 else "LOCKED"
    return angle, rate, abs(motion["target"] - angle), progress, phase


class MissionEngine(DssEngine):
    # Reserve a small subset of GENERIC's typed TCNAME argument pairs. Keep
    # the original packet catalog, effect, receipt chain and database digest.
    def _effect(self, state, definition, arguments):
        values = {arg["name"]: arg["value"] for arg in arguments}
        if definition["name"] == "TCNAME" and 64002 <= values["ARG2"] <= 64060:
            now = time.time_ns()
            angle, _, _, _, phase = attitude(state.get("exercise"), now)
            if state["bus"]["safe_mode"] or phase in ("SLEWING", "SETTLING"):
                raise DssConflict("Pointing exercise unavailable")
            if not -180 <= values["ARG1"] <= 180:
                raise DssConflict("Pointing exercise outside range")
            state["exercise"] = dict(
                origin=angle,
                target=values["ARG1"],
                start_ns=now,
                seconds=values["ARG2"] - 64000,
            )
        super()._effect(state, definition, arguments)
        if definition["effect"] == "RESET_SUBSYSTEMS":
            state.pop("exercise", None)

    def telemetry(self):
        # This supplemental HTTP view advances on elapsed exercise time even
        # when the GENERIC packet clock is in manual mode. No writes on read.
        with self._lock:
            packet = super().telemetry()
            motion = self.state().get("exercise")
            now = time.time_ns()
            angle, rate, error, progress, phase = attitude(motion, now)
            for key, value, unit in (
                ("ANGLE", angle, "deg"),
                ("RATE", rate, "deg/s"),
                ("ERROR", error, "deg"),
                ("PROGRESS", progress, "%"),
                ("STATUS", phase, ""),
                ("TARGET", motion["target"] if motion else 0.0, "deg"),
            ):
                eng = (
                    dict(type="STRING", value=value)
                    if isinstance(value, str)
                    else dict(type="FINITE_DOUBLE", value=round(value, 5))
                )
                packet["samples"].append(
                    dict(
                        item_id="TM.AOCS." + key,
                        engineering=eng,
                        unit=unit,
                        quality="GOOD",
                        validity="VALID",
                        quality_reason="SIMULATED_POINTING",
                        acquired_at_unix_ns=now,
                        derived=True,
                        progress=round(progress, 2),
                        angle=round(angle, 3),
                        rate=round(rate, 3),
                        phase=phase,
                        target=motion["target"] if motion else 0.0,
                    )
                )
            return packet


class MissionRuntime(local.LocalRuntime):
    """Apply an admitted command plan only on this GENERIC instance's loopback."""

    def execute_ui_command(self, request):
        if "plan" not in request:
            return super().execute_ui_command(request)
        from dss.catalog import validate_command
        from openbexi_spell_dss.command_blocks import BlockExecution
        from openbexi_spell_dss.command_execution import CommandExecution, plan
        from openbexi_spell_dss.command_groups import GroupExecution
        from openbexi_spell_dss.command_results import observation
        from openbexi_spell_dss.journal import UncertainEffect

        required = {
            "operation_id",
            "plan",
            "mode",
            "expected_epoch",
            "expected_revision",
            "expected_scenario",
            "confirmed",
            "definition",
            "procedure",
            "token",
        }
        if set(request) != required or request["confirmed"] is not True:
            raise ValueError("Incomplete plan confirmation")
        operation = request["operation_id"]
        if (
            type(operation) is not str
            or str(uuid.UUID(operation, version=4)) != operation
        ):
            raise ValueError("Invalid plan identity")
        mode, rows = request["mode"], request["plan"]
        kinds = {
            "single": CommandExecution,
            "group": GroupExecution,
            "block": BlockExecution,
        }
        if (
            mode not in kinds
            or type(rows) is not list
            or not 1 <= len(rows) <= 16
            or mode == "single"
            and len(rows) != 1
        ):
            raise ValueError("Invalid plan shape")
        identity = {k: request[k] for k in ("definition", "procedure")}
        if any(type(v) is not str or not 1 <= len(v) <= 256 for v in identity.values()):
            raise ValueError("Invalid plan owner")
        engine = self.engine

        class Loopback:
            def arguments(_, name, values):
                validate_command(name, values)
                return values

            def get(_, route):
                if route != "state":
                    raise ValueError("Expected simulator state")
                return engine.state()

        target = Loopback()
        target.tc_address, target.database = self.tc_address, self.database
        target.epoch, target.scenario = (
            request["expected_epoch"],
            request["expected_scenario"],
        )
        target.stop = threading.Event()
        commands = []
        for row in rows:
            if type(row) is not dict or set(row) != {"name", "arguments", "settings"}:
                raise ValueError("Incomplete command")
            definition = self.database.command(row["name"])
            if (
                definition["critical"]
                or definition.get("role") == "REFERENCE_ADAPTATION"
            ):
                raise ValueError("Unsupported simulator operation")
            commands.append(
                plan(target, row["name"], row["arguments"], row["settings"])
            )
        driver = kinds[mode](target)
        state = driver.state()
        if (
            type(request["expected_revision"]) is not int
            or state["revision"] != request["expected_revision"]
        ):
            raise DssConflict("DSS revision changed before plan admission")
        if mode == "single":
            driver.validate(commands)
        else:
            driver.preflight(commands, identity, operation)
        now = driver.utc_ns(state) / 1e9
        due = now
        for command in commands:
            release = command.release_time or now
            origin = now if mode == "block" else due
            due = max(due, max(origin, release) + command.send_delay)
            if due > now + 10 or (
                not command.load_only and (command.execution_time or now) > now + 10
            ):
                raise ValueError(
                    "Plan exceeds the private simulator's ten-second scheduling window"
                )
        # Keep an admitted frame inside the Context's response window. Long
        # ground holds take place before admission, in the cancellable worker.
        deadline = time.monotonic() + 12

        def permitted():
            if time.monotonic() >= deadline:
                raise TimeoutError("Plan exceeded simulator window")

        uncertain = False
        try:
            passed, receipts = driver.execute(
                commands[0] if mode == "single" else commands,
                identity,
                operation,
                permitted,
            )
        except UncertainEffect:
            passed, uncertain = False, True
            receipts = getattr(driver, "receipts", [])
        except TimeoutError as exc:
            raise DssConflict("Plan expired before transport") from exc
        result = dict(
            operation_id=operation,
            mode=mode,
            command_name=commands[0].name,
            outcome="UNCERTAIN" if uncertain else "SUCCEEDED" if passed else "REJECTED",
            receipts=receipts,
            members=[dict(name=c.name, load_only=c.load_only) for c in commands],
        )
        if mode != "single":
            result["observation"] = observation(
                driver, commands, request["token"], operation, passed, uncertain
            )
            result["control"] = driver.control_receipts
        return result


if __name__ == "__main__":
    # Reuse the installed local server lifecycle, TCP and HTTP protocols.
    local.DssEngine = MissionEngine
    local.LocalRuntime = MissionRuntime
    raise SystemExit(local.main())
