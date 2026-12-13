"""Exercise scheduling concurrency and recovery on a disposable simulator deployment."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

from qualify_spell_portal import BROWSERS, docker


RPC = """async ([sat, endpoint, method, payload]) => {
  const response = await fetch('/workspace/v1/contexts/' + sat + '/' + endpoint, {
    method: 'POST', headers: {'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},
    body: JSON.stringify({method,payload})});
  const data = await response.json();
  return [response.status, data.result ?? data.error];
}"""


class Probe:
    def __init__(self, page, sat):
        self.page, self.sat = page, sat
        self.root = "/workspace/v1/contexts/" + sat
        self.session = self.call("session.open", {}, "authority")
        self.connection = self.session["connection_id"]
        self.next_beat = 0
        self.catalog = {
            row["procedure_id"]: row["source_revision"]
            for row in page.evaluate(
                "async p => (await (await fetch(p)).json()).result.procedures",
                self.root + "/procedures",
            )
        }

    def response(self, method, payload, endpoint="portal"):
        return self.page.evaluate(RPC, [self.sat, endpoint, method, payload])

    def call(self, method, payload, endpoint="portal"):
        status, row = self.response(method, payload, endpoint)
        assert status == 200, (method, status, row)
        return row

    def heartbeat(self):
        if self.next_beat <= time.monotonic() and "heartbeat_nonce" in self.session:
            self.session = self.call(
                "session.heartbeat",
                dict(
                    connection_id=self.connection,
                    heartbeat_nonce=self.session["heartbeat_nonce"],
                ),
                "authority",
            )
            self.next_beat = time.monotonic() + self.session["lease_seconds"] / 3

    def booking(self, name, mode, when=0, tolerance=0, **changes):
        plan = dict(
            procedure=name,
            source_revision=self.catalog[name],
            mode=mode,
            time=when,
            duration=30000,
            tolerance=tolerance,
            latest_end=None,
            priority=20,
            type="INFO",
            service="Antenna-2",
            resource="Receiver-B",
            exclusive=False,
        )
        plan.update(changes)
        return dict(plan=plan, connection=self.connection, pickup="f" * 64)

    def rows(self):
        cursor, rows = 0, []
        while cursor is not None:
            page = self.call("schedule.list", {"cursor": cursor})
            rows.extend(page["bookings"])
            cursor = page["next"]
        return rows

    def history(self, key):
        return self.call("schedule.history", {"id": key})

    def until(self, read, *, limit=85):
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            self.heartbeat()
            result = read()
            if result:
                return result
            self.page.wait_for_timeout(375)
        raise TimeoutError("Timed out waiting for observed simulator state")


def capacity(probe, report):
    starts = int(time.time() * 1000) + 12000
    keys = []
    for n in range(1, 11):
        row = probe.call(
            "schedule.create",
            probe.booking(f"qualification_{n:02d}", "at", starts, 90000),
        )
        assert row["state"] == "Booked" and row["start"] == starts, row
        keys.append(row["id"])
    report["booking_ids"] = keys
    peak = 0

    def observe():
        nonlocal peak
        rows = [r for r in probe.rows() if r["id"] in keys]
        running = [r["execution_id"] for r in rows if r["state"] == "Running"]
        if len(running) > peak:
            peak = len(running)
            report["peak"] = {
                "count": peak,
                "at_ms": int(time.time() * 1000),
                "executions": running,
            }
        report["last_states"] = {r["procedure"]: r["state"] for r in rows}
        return len(rows) == 10 and all(r["state"] == "FINISHED" for r in rows)

    try:
        probe.until(observe, limit=125)
    finally:
        report["histories"] = [probe.history(key) for key in keys]
    assert peak == 10 and len(set(report["peak"]["executions"])) == 10, report[
        "last_states"
    ]
    for item in report["histories"]:
        row = item["booking"]
        assert row["actual_start"] >= starts and row["actual_end"] > row["actual_start"]
        assert [e["note"] for e in item["changes"]].count(
            "single-use start claimed"
        ) == 1


def race(probe, report):
    payload = probe.booking("qualification_01", "now", duration=60000, exclusive=True)
    statuses = probe.page.evaluate(
        "async ([sat, payload]) => {const rpc="
        + RPC
        + ";return await Promise.all(Array.from("
        "{length:100},()=>rpc([sat,'portal','schedule.create',payload])));}",
        [probe.sat, payload],
    )
    report["responses"] = [
        dict(http=code, state=row.get("state"), id=row.get("id"))
        if isinstance(row, dict)
        else dict(http=code, error=row)
        for code, row in statuses
    ]
    counts = Counter(
        item.get("state", item.get("error")) for item in report["responses"]
    )
    report["counts"] = dict(counts)
    assert counts == {"Booked": 1, "Conflict": 99}, counts
    key = next(row["id"] for code, row in statuses if row["state"] == "Booked")
    probe.until(lambda: probe.history(key)["booking"]["state"] == "FINISHED")
    report["winner"] = probe.history(key)


def contention(probe, report):
    at = int(time.time() * 1000) + 4500
    due = probe.call(
        "schedule.create",
        probe.booking("qualification_04", "at", at, duration=1000, exclusive=True),
    )
    assert due["state"] == "Booked"
    probe.page.wait_for_function("(at) => Date.now() >= at", arg=at, polling=10)
    competitor = probe.booking(
        "qualification_05", "now", duration=30000, exclusive=True
    )
    simultaneous = probe.call("schedule.create", competitor)
    assert simultaneous["state"] == "Conflict", simultaneous
    probe.until(lambda: probe.history(due["id"])["booking"]["state"] == "Running")
    probe.page.wait_for_timeout(1200)
    overrun = probe.call("schedule.create", competitor)
    assert overrun["state"] == "Conflict" and overrun["execution_id"] is None
    independent = probe.call(
        "schedule.create",
        probe.booking(
            "qualification_06",
            "now",
            service="Antenna-1",
            resource="Receiver-A",
            exclusive=True,
        ),
    )
    assert independent["state"] == "Booked"
    probe.until(
        lambda: all(
            probe.history(row["id"])["booking"]["state"] == "FINISHED"
            for row in (due, independent)
        )
    )
    first, second = (probe.history(row["id"])["booking"] for row in (due, independent))
    report.update(
        due=first, independent=second, simultaneous=simultaneous, overrun=overrun
    )
    assert (
        first["actual_end"] > first["end"]
        and first["actual_start"] <= second["actual_start"] < first["actual_end"]
    )


def recovery(probe, report, project):
    payload = probe.booking("status_check", "delay", 6500, 2500, duration=2000)
    booking = probe.call("schedule.create", payload)
    entry = dict(payload, id=booking["id"], revision=booking["revision"])
    entry["plan"] = dict(payload["plan"], priority=5)
    edited = probe.call("schedule.edit", entry)
    assert edited["priority"] == 5 and probe.response("schedule.edit", entry)[0] == 409
    probe.call("session.close", {"connection_id": probe.connection}, "authority")
    probe.session = {}
    probe.until(
        lambda: probe.history(booking["id"])["booking"]["state"] == "Missed", limit=25
    )
    history = probe.history(booking["id"])
    assert history["booking"]["execution_id"] is None
    assert "Waiting for controller" in [e["state"] for e in history["changes"]]
    report["absent_controller"] = history
    before = probe.call("dss.state", {})
    container = project + "-dss-a-1"
    docker("stop", "--timeout", "2", container)
    try:
        missing = probe.response("dss.state", {})
        command = probe.response(
            "dss.control",
            dict(
                action="STEP",
                expected_epoch=before["epoch"],
                expected_revision=before["revision"],
            ),
        )
        report["outage"] = dict(
            read=missing,
            step=command,
            before={k: before[k] for k in ("epoch", "revision", "tick")},
        )
        assert missing == [503, "dss_unavailable"] and command == [
            503,
            "dss_outcome_uncertain",
        ]
    finally:
        docker("start", container)

    def available():
        code, state = probe.response("dss.state", {})
        return state if code == 200 else None

    after = probe.until(available, limit=25)
    report["outage"]["after"] = {k: after[k] for k in ("epoch", "revision", "tick")}
    assert (after["tick"], after["revision"]) == (before["tick"], before["revision"])


def faults(pw, alice, args, report):
    container = args.project + "-context-a-1"
    chrome = pw.chromium.launch(executable_path=BROWSERS["chrome"], headless=True)
    report["chrome"] = chrome.version
    directory = args.credentials / "bob"
    bob_context = chrome.new_context(
        ignore_https_errors=True,
        client_certificates=[
            dict(
                origin=args.origin,
                certPath=directory / "tls.pem",
                keyPath=directory / "tls.key",
            )
        ],
    )
    page = bob_context.new_page()
    page.goto(args.origin + "/workspace/")
    bob = Probe(page, "SAT-A")
    grant = bob.call(
        "schedule.create", bob.booking("status_check", "delay", 4500, 12000)
    )
    assert grant["state"] == "Booked"
    docker("exec", container, "touch", "/tmp/revoke-bob-scheduling")
    bob.until(lambda: bob.history(grant["id"])["booking"]["state"] == "Revoked")
    report["revoked"] = bob.history(grant["id"])
    assert report["revoked"]["booking"]["execution_id"] is None
    chrome.close()
    docker("exec", container, "touch", "/tmp/drop-launch-ack")
    row = alice.call("schedule.create", alice.booking("commissioning", "now"))
    alice.until(lambda: alice.history(row["id"])["booking"]["state"] == "Uncertain")
    grant = json.loads(docker("exec", container, "cat", "/tmp/observed-launch.json"))
    assert grant["state"] == "ADMITTED"
    alice.page.locator("#to-timeline").click()
    alice.page.locator("#bookings").get_by_text(
        "Uncertain", exact=False
    ).first.wait_for()
    alice.page.screenshot(path=args.output / "uncertain.png", full_page=True)
    docker("restart", container)
    alice.page.wait_for_function(
        """async () => (await fetch('/workspace/v1/contexts/SAT-A/health')).ok""",
        timeout=20000,
        polling=400,
    )
    alice.page.wait_for_timeout(3000)
    report["uncertain"] = alice.history(row["id"])
    assert report["uncertain"]["booking"]["execution_id"] == grant["execution_id"]
    assert report["uncertain"]["booking"]["state"] == "Uncertain"
    assert [c["note"] for c in report["uncertain"]["changes"]].count(
        "single-use start claimed"
    ) == 1
    inventory = json.loads(
        docker(
            "exec",
            container,
            "python",
            "-c",
            "import json,sqlite3; c=sqlite3.connect('file:/state/context.sqlite3?mode=ro',uri=True); "
            "print(json.dumps(c.execute('SELECT id FROM executions ORDER BY rowid').fetchall()))",
        )
    )
    assert inventory == [[grant["execution_id"]]], inventory
    report.update(native_grant=grant, executions_after_restart=inventory)


def main():
    if sys.argv[1:2] == ["--redesign"]:
        from qualify_redesign import run_cases

        del sys.argv[1]
        raise SystemExit(run_cases())
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        choices=("capacity", "race", "contention", "recovery", "faults"),
        required=True,
    )
    parser.add_argument("--origin", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--credentials", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.check == "faults" and args.project != "spell-portal-fault-lab":
        parser.error(
            "The acknowledgment and role injections require the dedicated fault lab"
        )
    if args.check == "recovery" and args.project == "openbexi-spell-operations":
        parser.error("Run DSS outage injection in a dedicated qualification project")
    args.output.mkdir(parents=True, exist_ok=True)
    report = dict(
        check=args.check,
        project=args.project,
        image=docker("inspect", "-f", "{{.Image}}", args.project + "-gateway-1"),
    )
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=BROWSERS["edge"], headless=True
            )
            report["browser"] = browser.version
            cred = args.credentials / "alice"
            context = browser.new_context(
                ignore_https_errors=True,
                client_certificates=[
                    dict(
                        origin=args.origin,
                        certPath=cred / "tls.pem",
                        keyPath=cred / "tls.key",
                    )
                ],
            )
            page = context.new_page()
            page.goto(args.origin + "/workspace/")
            probe = Probe(page, "SAT-B" if args.check == "capacity" else "SAT-A")
            if args.check == "capacity":
                capacity(probe, report)
            elif args.check == "race":
                race(probe, report)
            elif args.check == "contention":
                contention(probe, report)
            elif args.check == "faults":
                faults(pw, probe, args, report)
            else:
                recovery(probe, report, args.project)
            browser.close()
        report["verdict"] = "PASS"
    except Exception as error:
        report.update(verdict="FAIL", error=repr(error))
        raise
    finally:
        (args.output / "receipt.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        print(args.check, report.get("verdict"), flush=True)


if __name__ == "__main__":
    main()
