"""Exercise the real simulator and inject adapter failures in an isolated process."""

from pathlib import Path
import json
import tempfile
import uuid

from openbexi_spell_server.contracts import Fault
from openbexi_spell_server.portal_dss import SimulatorConsole
from openbexi_spell_server.portal_schedule import Calendar
from openbexi_portal import runtime
from openbexi_portal.storage import init, transaction, booking


class AdapterProbe:
    def __init__(self, destination, fault):
        self.destination = destination
        self.fault = fault
        self.deliveries = 0

    def request(self, url, body=None):
        if self.fault == "disconnected":
            raise Fault(503, "unavailable")
        if url == "/api/v1/commands":
            if self.fault == "timeout":
                raise Fault(503, "timeout")
            if self.fault == "rejected":
                raise Fault(400, "rejected")
            self.deliveries += 1
            result = self.destination.request(url, body)
            if self.fault == "lost_ack":
                assert result["outcome"] == "SUCCEEDED"
                raise Fault(503, "reply lost after application")
            return result
        return self.destination.request(url, body)


def run():
    # Never attach a test double to the serving process or an operator database.
    target = SimulatorConsole("http://test-dss-c:8085")

    def count():
        return next(
            v["engineering"]["value"]
            for v in target.state()["telemetry"]
            if v["item_id"] == "TM.CORE.COMMAND_COUNT"
        )

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "fixture.db"
        init(db, "fixture-only", {})
        for fault, expected, delta in [
            ("disconnected", "Uncertain", 0),
            ("timeout", "Uncertain", 0),
            ("rejected", "Rejected", 0),
            ("lost_ack", "SUCCEEDED", 1),
            ("connected", "SUCCEEDED", 1),
        ]:
            before = count()
            probe = AdapterProbe(target, fault)
            runtime.simulator = lambda *_: probe
            run_id = str(uuid.uuid4())
            record = dict(
                id=run_id,
                satellite="SAT-C",
                execution_id=str(uuid.uuid4()),
                procedure="test_adapter",
                state="Running",
                phase="RUNNING",
                serial=0,
                revision=0,
                context="test:SAT-C",
                destination="test-dss-c",
            )
            command = dict(
                id=str(uuid.uuid4()),
                job=record["execution_id"],
                command="CMD1",
                arguments=[],
            )
            with transaction(db) as connection:
                Calendar.save(connection, record, "fixture")
            for _ in range(2):
                runtime.send_once(db, record, {}, command)
            with transaction(db, write=False) as connection:
                current = booking(connection, run_id)
                receipt = connection.execute(
                    "SELECT * FROM commands WHERE booking=?", (run_id,)
                ).fetchone()
                assert current["command_result"] == receipt["result"] == expected, dict(
                    receipt
                )
                assert probe.deliveries == delta and count() == before + delta
                if fault == "lost_ack":
                    assert json.loads(receipt["receipt"])["recovered"]
                    assert (
                        current["phase"] == "FAULT"
                        and current["alert"] == "Acknowledge required"
                    )
                print(
                    json.dumps(
                        dict(
                            fault=fault,
                            booking=run_id,
                            execution=record["execution_id"],
                            operation=command["id"],
                            at=receipt["at"],
                            status=expected,
                            effects=delta,
                            alert=current.get("alert"),
                        )
                    ),
                    flush=True,
                )


if __name__ == "__main__":
    run()
