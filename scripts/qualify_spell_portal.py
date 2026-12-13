"""Exercise the Compose portal with separately authenticated workstation browsers."""

import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import ssl
import subprocess
import sys
import time
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
BROWSERS = {
    "edge": Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
    "chrome": Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
}


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=30).strip()


def main():
    if sys.argv[1:2] == ["--redesign"]:
        parser = argparse.ArgumentParser(description="Run the isolated Edge and Chrome simulator journeys")
        parser.add_argument("--redesign", action="store_true")
        parser.add_argument("--presence", action="store_true", help="Run the browser dispatch matrix separately")
        parser.add_argument("--output", type=Path, required=True)
        args = parser.parse_args()
        if "127.0.0.1:19446" not in docker("port", "spell-redesign-qa-portal-1"):
            parser.error("The disposable browser QA project must be running on 19446")
        script = ROOT / "scripts" / "qualify_redesign_browser.cjs"
        command = ["node", str(script), str(args.output)]
        if args.presence:
            command.append("--presence")
        raise SystemExit(subprocess.call(command))
    from playwright.sync_api import expect, sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="https://127.0.0.1:19443")
    parser.add_argument("--project", default="openbexi-spell-portal")
    parser.add_argument("--credentials", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--check",
        choices=["portal", "immediate", "future", "planning"],
        default="portal",
    )
    parser.add_argument("--handoff", action="store_true")
    parser.add_argument("--restart-scheduler", action="store_true")
    parser.add_argument("--seat-race", action="store_true")
    parser.add_argument("--claim-decisions", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    report = {
        "check": args.check,
        "image": docker("inspect", "-f", "{{.Image}}", args.project + "-gateway-1"),
        "browsers": {},
        "checks": [],
        "requests": [],
        "script_errors": [],
    }
    pages = {}

    def passed(name, **facts):
        report["checks"].append({"check": name, **facts})

    def portal(page, method, payload, ctx="SAT-A"):
        return page.evaluate(
            """async ([method,payload,ctx,key])=>{
            const r=await fetch('/workspace/v1/contexts/'+ctx+'/portal',{
                method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':key},
                body:JSON.stringify({method,payload})});
            const data=await r.json();return [r.status,data.result||data.error];
        }""",
            [method, payload, ctx, str(uuid.uuid4())],
        )

    def capture(page, name):
        page.screenshot(path=args.output / (name + ".png"), full_page=True)

    try:
        tls = ssl.create_default_context(cafile=str(args.credentials / "alice/ca.pem"))
        tls.load_cert_chain(
            args.credentials / "alice/tls.pem", args.credentials / "alice/tls.key"
        )
        with urllib.request.urlopen(
            args.origin + "/workspace/", context=tls, timeout=5
        ) as reply:
            assert reply.status == 200
        passed(
            "Portal certificate chain and loopback address verified with the deployment CA"
        )
        with sync_playwright() as pw, ExitStack() as cleanup:
            browsers = {}
            for kind, path in BROWSERS.items():
                browsers[kind] = pw.chromium.launch(executable_path=path, headless=True)
                cleanup.callback(browsers[kind].close)
                report["browsers"][kind] = {
                    "version": browsers[kind].version,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            for who, kind in (
                ("alice", "edge"),
                ("bob", "chrome"),
                ("carol", "edge"),
                ("dana", "chrome"),
            ):
                directory = args.credentials / who
                context = browsers[kind].new_context(
                    viewport={"width": 1440, "height": 960},
                    ignore_https_errors=True,
                    client_certificates=[
                        {
                            "origin": args.origin,
                            "certPath": directory / "tls.pem",
                            "keyPath": directory / "tls.key",
                        }
                    ],
                )
                cleanup.callback(context.close)
                page = context.new_page()
                page.set_default_timeout(12000)
                pages[who] = page
                page.on(
                    "pageerror",
                    lambda error: report["script_errors"].append(str(error)),
                )
                page.on(
                    "response",
                    lambda r, who=who: report["requests"].append(
                        [
                            who,
                            r.request.method,
                            r.url.split("/workspace/")[-1],
                            r.status,
                        ]
                    ),
                )
                page.goto(args.origin + "/workspace/")
                deadline = time.monotonic() + 20
                while (
                    page.locator("#identity").inner_text() != who
                    and time.monotonic() < deadline
                ):
                    page.locator("#refresh").click()
                    page.wait_for_timeout(750)
                expect(page.locator("#identity")).to_have_text(who)
                expect(page.locator("#now")).to_be_visible()
            alice, bob, carol, dana = (
                pages[n] for n in ("alice", "bob", "carol", "dana")
            )
            assert alice.locator("#context option").all_text_contents() == [
                "SAT-A",
                "SAT-B",
            ]
            assert dana.locator("#context option").all_text_contents() == ["SAT-A"]
            expect(carol.locator("#schedule")).to_be_disabled()
            capture(alice, "portal")
            passed("Authenticated satellite scope and scheduling permissions")
            alice.locator("#to-dss").click()
            expect(alice.locator("#dss-status")).to_contain_text("Revision")
            expect(alice.locator("#telemetry tr").first).to_be_visible()
            status, before = portal(alice, "dss.state", {})
            assert status == 200
            alice.locator("#dss-pause").click()
            expect(alice.locator("#dss-status")).to_contain_text("Clock paused")
            alice.locator("#dss-step").click()
            expect(alice.locator("#dss-status")).to_contain_text("Revision")
            status, after = portal(alice, "dss.state", {})
            assert after["revision"] > before["revision"]
            stale = {
                "action": "STEP",
                "expected_epoch": before["epoch"],
                "expected_revision": before["revision"],
            }
            assert portal(alice, "dss.control", stale)[0] == 409
            assert portal(carol, "dss.control", stale)[0] == 403
            capture(alice, "dss")
            passed(
                "Independent DSS pause, step, stale revision and read-only role",
                from_revision=before["revision"],
                to_revision=after["revision"],
            )
            alice.locator("#context").select_option("SAT-B")
            alice.locator("#to-dss").click()
            expect(alice.locator("#dss-title")).to_have_text("SAT-B / DSS")
            expect(alice.locator("#dss-resume")).to_be_enabled()
            status, other = portal(alice, "dss.state", {}, "SAT-B")
            assert status == 200 and other["epoch"] != after["epoch"]
            alice.locator("#dss-resume").click()
            expect(alice.locator("#dss-status")).to_contain_text("Clock running")
            alice.wait_for_timeout(1250)
            status, advanced = portal(alice, "dss.state", {}, "SAT-B")
            assert status == 200 and advanced["tick"] > other["tick"]
            portal(
                alice,
                "dss.control",
                {
                    "action": "PAUSE",
                    "expected_epoch": advanced["epoch"],
                    "expected_revision": advanced["revision"],
                },
                "SAT-B",
            )
            passed(
                "Separate satellite DSS resumed and advanced its automatic clock",
                ticks=advanced["tick"] - other["tick"],
            )
            alice.locator("#context").select_option("SAT-A")
            alice.locator("#to-timeline").click()
            expect(alice.locator("#timeline-chart canvas")).to_be_visible()
            capture(alice, "timeline")
            passed("Bundled Three.js and DragControls rendered the timeline")
            if args.check == "planning":

                def auth(page, sat, method, payload):
                    return page.evaluate(
                        """async ([sat,method,payload])=>{const r=await fetch(
                      '/workspace/v1/contexts/'+sat+'/authority',{method:'POST',headers:{'Content-Type':'application/json',
                      'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({method,payload})});return (await r.json()).result;}""",
                        [sat, method, payload],
                    )

                def catalog(sat):
                    return alice.evaluate(
                        "async s=>(await (await fetch('/workspace/v1/contexts/'+s+'/procedures')).json()).result.procedures",
                        [sat][0],
                    )

                future = int((time.time() + 86400) // 3600 * 3600000)
                saved = []
                credentials = {}
                for sat, priority, tolerance in (
                    ("SAT-A", 80, 600000),
                    ("SAT-B", 1, 0),
                ):
                    entry = catalog(sat)[0]
                    connection = auth(alice, sat, "session.open", {})["connection_id"]
                    payload = dict(
                        connection=connection,
                        pickup="f" * 64,
                        plan=dict(
                            procedure=entry["procedure_id"],
                            source_revision=entry["source_revision"],
                            mode="at",
                            time=future,
                            duration=600000,
                            tolerance=tolerance,
                            latest_end=None,
                            priority=priority,
                            type="CMD",
                            service="Antenna-1",
                            resource="Receiver-A",
                            exclusive=True,
                        ),
                    )
                    credentials[sat] = payload
                    status, row = portal(alice, "schedule.create", payload, sat)
                    assert status == 200 and row["state"] == "Booked"
                    saved.append((sat, row["id"]))
                a = portal(alice, "schedule.list", {}, "SAT-A")[1]["bookings"][-1]
                assert a["start"] == future + 600000 and a["requested"] == future
                fixed = dict(credentials["SAT-A"]["plan"], tolerance=0)
                preview = portal(alice, "schedule.preview", {"plan": fixed}, "SAT-A")[1]
                assert (
                    preview["conflict"]["rule"] == "shared_service"
                    and preview["conflict"]["end"] == future + 600000
                )
                assert "SAT-B" not in json.dumps(preview["conflict"])
                assert portal(dana, "schedule.create", credentials["SAT-A"])[0] == 403
                passed(
                    "Absolute UTC priority, ten-minute adjustment, fixed conflict and satellite scope",
                    requested=future,
                    resolved=a["start"],
                    conflict=preview["conflict"],
                )
                for sat, key in saved:
                    history = portal(alice, "schedule.history", {"id": key}, sat)[1]
                    revision = history["booking"]["revision"]
                    assert (
                        portal(
                            alice,
                            "schedule.cancel",
                            {"id": key, "revision": revision},
                            sat,
                        )[1]["state"]
                        == "Cancelled"
                    )
                    assert (
                        portal(
                            alice,
                            "schedule.cancel",
                            {"id": key, "revision": revision},
                            sat,
                        )[0]
                        == 409
                    )
                passed("Durable cancellation and obsolete revision rejected")
                simulations = []
                for name in (
                    "1.1",
                    "1.2",
                    "1.3",
                    "1.4",
                    "1.5",
                    "1.6",
                    "1.7",
                    "2.1",
                    "2.2",
                    "2.3",
                    "2.4",
                    "3.1",
                    "3.2",
                    "3.3",
                    "4.1",
                    "4.2",
                    "4.3",
                    "5.1",
                    "5.2",
                    "6.1",
                    "7.1",
                    "7.2",
                ):
                    status, simulated = portal(
                        dana, "schedule.simulate", {"name": "scenario_" + name}
                    )
                    assert status == 200
                    simulations.append(len(simulated["drafts"]))
                assert sum(simulations) == 107
                passed(
                    "All 22 packaged scenarios replayed through the same server resolver",
                    session_records=sum(simulations),
                )
            if args.check in ("immediate", "future"):
                alice.locator("#to-portal").click()
                alice.locator("#procedures").select_option("commissioning")
                if args.check == "immediate":
                    alice.locator("#now").click()
                else:
                    alice.locator("#schedule").click()
                    alice.locator("#plan-mode").select_option("delay")
                    alice.locator("#plan-delay").fill(
                        "0.85" if args.restart_scheduler else "0.25"
                    )
                    alice.locator("#plan-tolerance").fill("1")
                    alice.locator("#booking-form button[type=submit]").click()
                    expect(alice.locator("#bookings")).to_contain_text("Booked")
                    if args.restart_scheduler:
                        replacement = alice.context.new_page()
                        replacement.goto(args.origin + "/workspace/")
                        expect(replacement.locator("#identity")).to_have_text("alice")
                        alice.close()
                        alice = replacement
                        docker("restart", args.project + "-context-a-1")
                        recovered = []
                        alice.on(
                            "response",
                            lambda r: recovered.append(
                                [r.url.split("/workspace/")[-1], r.status]
                            ),
                        )
                        report["recovery_requests"] = recovered
                        alice.wait_for_function(
                            """async () => {for (const endpoint of ['health','executions','procedures']) {
                              const response = await fetch('/workspace/v1/contexts/SAT-A/'+endpoint, {cache:'no-store'});
                              if (!response.ok) return false;
                            } return true;}""",
                            timeout=25000,
                            polling=450,
                        )
                        alice.reload()
                        until = time.monotonic() + 18
                        while (
                            alice.locator("#identity").inner_text() != "alice"
                            and time.monotonic() < until
                        ):
                            alice.locator("#refresh").click()
                            alice.wait_for_timeout(650)
                        expect(alice.locator("#identity")).to_have_text(
                            "alice", timeout=18000
                        )
                        alice.locator("#to-timeline").click()
                        alice.get_by_role(
                            "button", name="Bind controller", exact=True
                        ).last.click()
                        passed(
                            "Scheduling tab closed and Context scheduler restarted before due time"
                        )
                expect(alice.locator("#viewprompt")).to_be_enabled(timeout=55000)
                eid = alice.locator(
                    "#executions button[aria-pressed=true]"
                ).get_attribute("data-id")
                if args.seat_race:
                    assert portal(bob, "monitor.join", {"execution_id": eid})[0] == 200
                    target = int(time.time() * 1000) + 700
                    for page in (carol, dana):
                        page.evaluate(
                            """([at,id])=>{window.seatRace=new Promise(resolve=>setTimeout(async()=>{
                          const response=await fetch('/workspace/v1/contexts/SAT-A/portal',{method:'POST',
                          headers:{'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},
                          body:JSON.stringify({method:'monitor.join',payload:{execution_id:id}})});resolve(response.status);},
                          Math.max(at-Date.now(),0)));}""",
                            [target, eid],
                        )
                    outcomes = [p.evaluate("window.seatRace") for p in (carol, dana)]
                    assert sorted(outcomes) == [200, 409]
                    for page in (carol, dana):
                        portal(page, "monitor.leave", {"execution_id": eid})
                    tab = bob.context.new_page()
                    tab.goto(args.origin + "/workspace/")
                    assert (
                        portal(tab, "monitor.join", {"execution_id": eid})[1][
                            "monitors"
                        ]
                        == 1
                    )
                    tab.close()
                    # No browser has opened the MON workspace yet. The passive portal
                    # does not renew the abandoned identity's lease.
                    alice.wait_for_timeout(31000)
                    assert (
                        portal(bob, "execution.detail", {"execution_id": eid})[0] == 403
                    )
                    passed(
                        "One winner for the last seat, duplicate tab counts once, abandoned lease expires",
                        statuses=outcomes,
                    )
                for page in (bob, carol, dana):
                    page.locator('#executions button[data-id="' + eid + '"]').click()
                    page.locator("#open-monitor").click()
                expect(dana.locator("#notice")).to_contain_text("Monitoring full")
                for page in (bob, carol):
                    expect(page.locator("#monitor-prompt")).to_contain_text(
                        "simulator checkout"
                    )
                    expect(page.locator("#run")).to_be_disabled()

                def replay(page):
                    return page.evaluate("""()=>new Promise((resolve,reject)=>{const ws=new WebSocket(
                      'wss://'+location.host+'/workspace/contexts/SAT-A/events','openbexi.events.v1');
                      ws.onopen=()=>ws.send(JSON.stringify({after_sequence:0}));
                      ws.onmessage=e=>{ws.close();resolve(JSON.parse(e.data).events.map(x=>x.execution_id));};
                      ws.onerror=()=>reject(Error('WSS replay failed'));})""")

                assert eid in replay(carol) and eid not in replay(dana)
                assert portal(dana, "execution.detail", {"execution_id": eid})[0] == 403
                assert (
                    portal(bob, "monitor.join", {"execution_id": eid})[1]["monitors"]
                    == 2
                )
                capture(bob, "monitor")
                passed(
                    "Same execution, two distinct monitoring seats, third denied",
                    execution_id=eid,
                )
                old_proof = None
                if args.claim_decisions:
                    bob.locator("#claim").click()
                    expect(alice.locator("#reject")).to_be_enabled()
                    with alice.expect_request(
                        lambda req: req.method == "POST"
                        and req.url.endswith("/authority")
                        and req.post_data_json.get("method") == "execution.decide"
                    ) as decision:
                        alice.locator("#reject").click()
                    old_proof = dict(decision.value.post_data_json["payload"])
                    old_proof.pop("claim_id")
                    old_proof.pop("decision")
                    expect(bob.locator("#claim")).to_be_enabled()
                    bob.locator("#claim").click()
                    expect(alice.locator("#accept")).to_be_enabled()
                    alice.wait_for_timeout(61000)
                    alice.locator("#refresh").click()
                    expect(alice.locator("#accept")).to_be_disabled()
                    expect(alice.locator("#viewprompt")).to_be_enabled()
                    passed(
                        "Rejected and expired claims preserve the original controller",
                        execution_id=eid,
                    )
                if args.handoff:
                    for first, successor in ((alice, bob), (bob, alice)):
                        expect(successor.locator("#claim")).to_be_enabled()
                        successor.locator("#claim").click()
                        expect(first.locator("#accept")).to_be_enabled()
                        first.locator("#accept").click()
                        expect(successor.locator("#exec-role")).to_contain_text(
                            "CTRL", timeout=35000
                        )
                        expect(first.locator("#run")).to_be_disabled()
                        if old_proof and first is alice:
                            for page in (alice, carol):
                                code = page.evaluate(
                                    """async proof => (await fetch(
                                    '/workspace/v1/contexts/SAT-A/authority', {method:'POST',
                                    headers:{'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},
                                    body:JSON.stringify({method:'execution.prompt.view',payload:proof})})).status""",
                                    old_proof,
                                )
                                assert code in (403, 409), code
                            passed(
                                "Former owner proof and read-only identity denied interactive prompt access"
                            )
                        expect(successor.locator("#rebind")).to_be_enabled()
                        successor.locator("#rebind").click()
                        expect(successor.locator("#run")).to_be_enabled()
                        successor.locator("#run").click()
                        expect(successor.locator("#viewprompt")).to_be_enabled(
                            timeout=25000
                        )
                        assert (
                            portal(dana, "monitor.join", {"execution_id": eid})[1]
                            == "monitoring_full"
                        )
                    passed(
                        "A-to-B-to-A native handoff at full occupancy with explicit rebind and Continue",
                        execution_id=eid,
                    )
                bob.locator("#leave-monitor").click()
                dana.locator("#open-monitor").click()
                expect(dana.locator("#monitor-prompt")).to_contain_text(
                    "simulator checkout"
                )
                alice.locator("#viewprompt").click()
                capture(alice, "controller-prompt")
                alice.locator("#promptchoices").select_option(index=0)
                alice.locator("#answer").click()
                for page in (alice, carol, dana):
                    expect(page.locator("#asrun")).to_contain_text(
                        "FINISHED", timeout=35000
                    )
                passed(
                    "Seat replacement, native prompt and matching terminal ASRUN",
                    execution_id=eid,
                )
                capture(dana, "terminal-asrun")
                status, bookings = portal(alice, "schedule.list", {})
                rows = list(bookings["bookings"])
                while bookings.get("next") is not None:
                    status, bookings = portal(
                        alice, "schedule.list", {"cursor": bookings["next"]}
                    )
                    assert status == 200
                    rows.extend(bookings["bookings"])
                booking = next(b for b in rows if b["execution_id"] == eid)
                assert booking["actual_start"] >= booking["start"]
                full = portal(alice, "schedule.history", {"id": booking["id"]})[1]
                report["booking"] = full
                report["asrun_sha256"] = hashlib.sha256(
                    alice.locator("#asrun").inner_text().encode()
                ).hexdigest()
            assert not report["script_errors"], report["script_errors"]
            report["verdict"] = "PASS"
    except Exception as error:
        report.update(verdict="FAIL", error=str(error))
        raise
    finally:
        (args.output / "receipt.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        print(
            args.check,
            report.get("verdict"),
            [r["check"] for r in report["checks"]],
            flush=True,
        )


if __name__ == "__main__":
    main()
