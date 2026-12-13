"""Exercise the isolated redesign stack. Every operation goes through the HTTP listener."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import argparse
import http.cookiejar
import json
from pathlib import Path
import re
import secrets
import subprocess
import time
import urllib.error
import urllib.request
import uuid
import traceback

ROOT = Path(__file__).resolve().parents[1]
PROMPT = ROOT / "prompts/spell-v0.8-portal-redesign-and-qualification.md"
CASES = {
    parts[1].strip(): dict(trigger=parts[2].strip(), expected=parts[3].strip())
    for line in PROMPT.read_text(encoding="utf8").splitlines()
    if re.match(r"\| [A-Z]+-\d\d \|", line)
    for parts in [line.split("|")]
}
assert len(CASES) == 40
CHECKS = {}


def case(name, gap=""):
    def register(f):
        CHECKS[name] = (f, gap)
        return f

    return register


def utc():
    return datetime.now(timezone.utc).isoformat()


def record(**kw):
    with (output / "events.jsonl").open("a", encoding="utf8") as fp:
        fp.write(json.dumps({"case": current, "utc": utc(), **kw}) + "\n")


class Denial(Exception):
    pass


class Client:
    def __init__(self, name="openbexi", pwd="openbexi"):
        self.name = name
        self.tab = str(uuid.uuid4())
        self.http = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            urllib.request.ProxyHandler({}),
        )
        self("login", login=name, password=pwd)

    def __call__(self, action, **kw):
        req = urllib.request.Request(
            base + "/api/" + action,
            json.dumps(kw).encode(),
            {"Origin": base, "Content-Type": "application/json"},
        )
        try:
            with self.http.open(req, timeout=20) as res:
                return json.load(res)
        except urllib.error.HTTPError as exc:
            raise Denial(exc.code, exc.read()[:160].decode(errors="replace")) from None

    def op(self, row, op, **extra):
        result = self(
            "operate",
            id=row["id"],
            tab=self.tab,
            op=op,
            serial=row.get("serial"),
            epoch=row.get("epoch"),
            **extra,
        )
        record(
            actor=self.name,
            action=op,
            booking=row["id"],
            execution=row.get("execution_id"),
            phase=result.get("phase"),
            epoch=result.get("epoch"),
            monitors=result["monitors"],
        )
        return result


def denied(f, *args, **kw):
    try:
        f(*args, **kw)
    except Denial as e:
        record(denied=str(e))
        assert e.args[0] in (400, 401, 403, 404, 409, 503)
        return e.args[0]
    raise AssertionError("Denied operation succeeded")


def race(*fs):
    def call(f):
        try:
            return f()
        except Denial as e:
            return str(e)

    with ThreadPoolExecutor(max_workers=len(fs)) as pool:
        return list(pool.map(call, fs))


def eventually(f, timeout=24):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        try:
            last = f()
            if last:
                return last
        except (OSError, Denial) as exc:
            last = str(exc)
        time.sleep(0.22)
    raise AssertionError("Deadline exceeded " + str(last)[:200])


def state():
    return admin("state")


def now():
    return state()["clock"]


def find(rows, key):
    return next(x for x in rows if x["id"] == key)


def row(r):
    return find(state()["bookings"], r["id"])


def ready(n=1):
    return eventually(lambda: sum(not x["busy"] for x in state()["slots"]) >= n, 60)


def config(kind, key, fields=None, version=0, delete=False, actor=None):
    return (actor or admin)(
        "admin",
        kind=kind,
        id=key,
        fields=fields or {},
        delete=delete,
        version=version,
        reason="Qualification " + current,
    )


def limits(n):
    return config("settings", "limits", dict(monitors=n), state()["limits"]["version"])


def newuser(name, roles):
    pwd = secrets.token_urlsafe(24)
    user = config(
        "user",
        name + seed,
        dict(roles=roles, password=pwd, satellites=["SAT-A", "SAT-B"]),
    )
    return Client(user["id"], pwd)


def revision(name):
    return next(r for r in state()["revisions"] if r["name"] == name and r["active"])


def draft(
    name, source="import time\ntime.sleep(1)\n", mode=None, user=None, parent=None
):
    kw = {} if not mode else {"mode": mode}
    return (user or admin)(
        "save",
        name=name + seed,
        folder="Test",
        source=source,
        summary="Qualification " + current,
        sat="SAT-A",
        parent=parent,
        **kw,
    )


def payload(rev, sat="SAT-A", test=False, **changes):
    rev = revision(rev) if isinstance(rev, str) else rev
    plan = dict(
        mode="now",
        time=0,
        duration=15000,
        tolerance=0,
        latest_end=None,
        priority=20,
        type="CMD",
        service="Antenna-1",
        resource="Receiver-A",
        exclusive=True,
    )
    return dict(
        key=str(uuid.uuid4()),
        sat=sat,
        revision_id=rev["id"],
        test=test,
        plan=plan | changes,
    )


def book(rev, sat="SAT-A", test=False, user=None, **changes):
    actor = user or admin
    req = payload(rev, sat, test, **changes)
    r = actor("book", **req)
    record(
        booking=r.get("id"),
        actor=actor.name,
        request=req,
        accepted=r.get("start"),
        conflict=r.get("conflict"),
    )
    assert r.get("id"), r
    return r


def cancel(r, user=None):
    return (user or admin)(
        "cancel", id=r["id"], sat=r["satellite"], revision=r["revision"], test=r["test"]
    )


def wait(r, *phases, timeout=28):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        item = row(r)
        if item["state"] in phases or item.get("phase") in phases:
            record(
                id=item["id"],
                execution=item["execution_id"],
                status=item["state"],
                phase=item.get("phase"),
                alert=item.get("alert"),
                slot=item.get("slot"),
                start=item["start"],
                dispatch=item.get("dispatched"),
                actual_start=item["actual_start"],
                actual_end=item["actual_end"],
            )
            return item
        if item["state"] in (
            "ERROR",
            "ABORTED",
            "FINISHED",
            "Uncertain",
            "Missed",
            "Revoked",
            "Cancelled",
        ):
            break
        time.sleep(0.18)
    raise AssertionError(
        (r["id"], phases, item["state"], item.get("phase"), item.get("reason"))
    )


def evidence(r, expected="FINISHED"):
    r = wait(r, expected)
    detail = admin("detail", id=r["id"])
    (output / (r["id"] + ".json")).write_text(
        json.dumps(detail, indent=2), encoding="utf8"
    )
    assert sum(e["kind"] == "Dispatched" for e in detail["events"]) == 1
    assert expected in detail["report"], detail["report"][-420:]
    return detail


def resume(r, owner=None):
    ctl = owner or admin
    b = ctl.op(r, "bind")
    ctl.op(b, "run")
    return b


def answer(r, owner=None):
    ctl = owner or admin
    b = ctl.op(r, "bind")
    ctl.op(b, "answer", answer="0")
    return b


def command_rows(r):
    return [
        x
        for x in admin("dss", sat=r["satellite"], test=r["test"])["commands"]
        if x["booking"] == r["id"]
    ]


def docker(*args):
    out = subprocess.check_output(["docker", *args], text=True, timeout=45)
    record(docker=args, output=out[:2500])
    return out


def restart(service="portal"):
    docker("restart", "--timeout", "1", project + "-" + service + "-1")
    eventually(
        lambda: state()["satellites"]
        and all(s["healthy"] for s in state()["satellites"] if s["enabled"])
    )


CMD = 'from openbexi_sim import Send\nSend("CMD1")\n'
PROMPT_CODE = 'from spell.lang.constants import YES_NO\nfrom spell.lang.functions import Prompt\nfrom spell.lang.modifiers import Type\nassert Prompt("Confirm test?",{Type:YES_NO}) is True\n'


@case("RUN-01")
def matrix():
    for timing in ("now", "delay", "at"):
        ready(6)
        scenarios = [
            (
                m,
                who,
                draft(
                    "matrix" + timing + who + (m or "default"),
                    "import time\ntime.sleep(5)\n",
                    m,
                ),
            )
            for m in (None, "manual")
            for who in ("owner", "monitor", "absent")
        ]
        entries = []
        for mode, who, p in scenarios:
            start = {"now": 0, "delay": 2500, "at": now() + 2800}[timing]
            entries.append(
                (
                    mode,
                    who,
                    book(p, test=True, mode=timing, time=start, exclusive=False),
                )
            )
        for mode, who, r in entries:
            v = wait(r, "Preparing", "Running")
            if who == "owner":
                admin.op(v, "bind")
            if who == "monitor":
                monitors[0].op(v, "monitor")
            assert 0 <= v["dispatched"] - v["start"] <= 1000
            assert v["execution_mode"] == (mode or "automatic")
        for mode, who, r in entries:
            if mode:
                paused = wait(r, "PAUSED")
                assert (
                    not paused["actual_start"] and paused["alert"] == "Resume required"
                )
                resume(paused)
        for mode, who, r in entries:
            evidence(r)
    return "Service portion. All 18 timing, mode and observer combinations dispatched once. Verify actual waiting tabs and closure separately in the browser presence campaign."


@case("RUN-02")
def manual():
    r = book(draft("first", CMD, "manual"), test=True)
    paused = wait(r, "PAUSED")
    time.sleep(1)
    assert not command_rows(r) and not paused["actual_start"]
    bound = admin.op(paused, "bind")
    out = race(lambda: admin.op(bound, "run"), lambda: admin.op(bound, "run"))
    assert sum(isinstance(o, dict) for o in out) == 1
    audit = evidence(r)
    assert len(command_rows(r)) == 1 and command_rows(r)[0]["result"] == "SUCCEEDED"
    assert audit["report"].index("PAUSED") < audit["report"].index("RUNNING")
    return (
        "No effect before resume. One accepted resume, one DSS receipt and one ASRUN."
    )


@case("RUN-03")
def disconnect():
    evidence(book("pass_report"))
    for p in ("pass_report", "status_check"):
        r = book(p)
        if p == "status_check":
            resume(wait(r, "PAUSED"))
        b = admin.op(wait(r, "RUNNING"), "bind")
        admin.op(b, "disconnect")
        d = evidence(r)
        assert (
            b["execution_id"] == d["booking"]["execution_id"]
            and d["booking"]["controller"] == admin.name
        )
    return "Unattended, automatic disconnect and resumed manual disconnect completed."


@case("RUN-04")
def prompts():
    r = book("commissioning")
    v = admin.op(wait(r, "Preparing", "Running"), "bind")
    admin.op(v, "disconnect")
    v = admin.op(wait(r, "PROMPT"), "bind")
    assert v["alert"] == "Answer required" and v["prompt"]
    admin.op(v, "disconnect")
    ctl = Client()
    b = ctl.op(r, "bind")
    denied(ctl.op, b, "answer", answer="Y")
    got = race(
        lambda: ctl.op(b, "answer", answer="0"), lambda: ctl.op(b, "answer", answer="0")
    )
    assert sum(isinstance(x, dict) for x in got) == 1
    ctl.op(b, "disconnect")
    d = evidence(r)
    assert d["report"].count("\tANSWER\t") == 1
    return "Prompt preserved through reconnect, invalid and duplicate answers refused."


@case("RUN-05")
def rejected():
    r = book(
        draft(
            "rejected", 'from openbexi_sim import Send\nSend("UNKNOWN")\nSend("CMD1")\n'
        ),
        test=True,
    )
    v = admin.op(wait(r, "FAULT"), "bind")
    assert len(command_rows(r)) == 1
    denied(Client().op, v, "ack")
    admin.op(v, "ack")
    b = wait(r, "PAUSED")
    assert len(command_rows(r)) == 1
    admin.op(b, "run")
    failure = wait(r, "ERROR", "ABORTED")
    evidence(r, failure["state"])
    assert len(command_rows(r)) == 1
    if not project.startswith("spell-redesign-check-ack"):
        return (
            "Rejection, stale acknowledgment, authorized acknowledgment and separate resume.",
            "Use the dedicated --drop-ack project for the second scenario.",
        )
    channel = "TM.CORE.COMMAND_COUNT"
    before = telemetry(test=True)[channel]
    # A second, different instruction (a prompt) must remain unreachable until
    # the lost response has been reconciled, acknowledged and explicitly resumed.
    run = book(draft("reply", CMD + PROMPT_CODE), test=True)
    fault = wait(run, "FAULT")
    assert fault["alert"] == "Acknowledge required" and not fault.get("uncertain")
    [tc] = command_rows(run)
    proof = json.loads(tc["receipt"])
    assert proof["recovered"] and len(proof["receipts"]) == 5
    assert all(x["operation_id"] == tc["id"] for x in proof["receipts"])
    assert telemetry(test=True)[channel] == before + 1
    restart()
    current_run = wait(run, "FAULT")
    assert current_run["execution_id"] == fault["execution_id"]
    controller = admin.op(current_run, "bind")
    denied(Client().op, controller, "ack")
    denied(admin.op, controller, "run")
    admin.op(controller, "ack")
    paused = wait(run, "PAUSED")
    time.sleep(0.6)
    assert row(run)["phase"] == "PAUSED"
    assert not any(
        e["kind"] == "PROMPT" for e in admin("detail", id=run["id"])["events"]
    )
    admin.op(paused, "run")
    answer(wait(run, "PROMPT"))
    detail = evidence(run)
    kinds = [e["kind"] for e in detail["events"]]
    assert (
        kinds.index("Reconciled") < kinds.index("Acknowledged") < kinds.index("PROMPT")
    )
    assert detail["commands"] == [tc] and telemetry(test=True)[channel] == before + 1
    record(
        operation=tc["id"],
        before=before,
        after=telemetry(test=True)[channel],
        recovered=True,
    )
    return "Rejected command blocked progress. A lost HTTP reply after one DSS effect reconciled with five receipts. The fault survived restart. Stale and early actions were refused. Only separate acknowledgment and resume reached the next prompt."


@case("RUN-06")
def notifications():
    # Independently signed-in browsers for one identity share read receipts.
    # Acknowledging a notice must leave the native action untouched.
    mirror = Client()
    who = newuser("requester", ["controller"])
    start = now() + 3500
    run = book("status_check", mode="at", time=start, duration=1100)
    other = book("commissioning", mode="at", time=start + 2000, tolerance=6000)

    def notice(r, label):
        def find_one(c):
            entries = [
                n
                for n in c("state")["notices"]
                if n["booking"] == r["id"] and n["label"] == label
            ]
            assert len(entries) <= 1, entries
            return entries[0] if entries else None

        n = eventually(lambda: find_one(admin), 12)
        assert not n["read"] and n == find_one(mirror)
        for _ in range(2):
            admin("read_notice", id=n["id"], booking=r["id"])
        assert find_one(mirror) == dict(n, read=True)
        record(booking=r["id"], notice=n, read_from_new_session=True)

    notice(run, "Starting soon")
    paused = wait(run, "PAUSED")
    notice(run, "Resume required")
    owner = admin.op(paused, "bind")
    who.op(owner, "claim")
    notice(run, "Control requested")
    owner = admin.op(paused, "bind")
    admin.op(owner, "reject", claim=owner["claim"]["id"])
    notice(other, "Resource conflict or delay")
    assert row(run)["alert"] == "Resume required"
    wait(other, "Missed")
    notice(other, "Missed start")
    resume(run)
    evidence(run)
    r = wait(book("commissioning"), "PROMPT")
    notice(r, "Answer required")
    admin.op(admin.op(r, "bind"), "answer", answer="1")
    evidence(r, "ERROR")
    notice(r, "Execution failed")
    restart()
    original = [
        n
        for n in mirror("state")["notices"]
        if n["booking"] in (r["id"], run["id"], other["id"])
    ]
    assert len(original) >= 6 and len({n["id"] for n in original}) == len(original)
    assert all(n["read"] for n in original), original
    return "Approach, pause, claim, conflict, missed start, prompt and failure each produced one notice. Read status survived a second sign-in and Listener restart without resuming a job."


@case("RUN-07")
def restarts():
    ready(2)
    r = book("status_check", mode="at", time=now() + 7500)
    restart()
    b = wait(r, "Preparing")
    restart()
    paused = wait(r, "PAUSED")
    restart()
    same = wait(r, "PAUSED")
    assert (
        b["execution_id"] == same["execution_id"] == paused["execution_id"]
        and same["alert"]
    )
    resume(same)
    evidence(r)
    return "Same native job after three Listener/Context restarts before due, at preparing and paused."


@case("RUN-08")
def changed():
    who = newuser("temp", ["controller"])
    first = book("pass_report", mode="at", time=now() + 4500, user=who)
    second = book(
        "payload_enable", mode="at", time=now() + 4700, user=who, resource="Receiver-B"
    )
    denied(cancel, dict(first, revision=0), who)
    cancel(first, who)
    config("user", who.name, dict(roles=["monitor"], satellites=["SAT-A"]), 1)
    wait(second, "Revoked")
    assert (
        row(first)["state"] == "Cancelled"
        and not row(first)["execution_id"]
        and not row(second)["execution_id"]
    )
    for index, offset in enumerate((-600, 0, 600)):
        ready(3)
        who = newuser("due" + str(index), ["controller"])
        name = "pinned" + str(index)
        source = draft(name, "proof = 42\n")
        t = now() + 2400
        original = book("pass_report", mode="at", time=t)
        revocable = book(
            "status_check", mode="at", time=t, user=who, resource="Receiver-B"
        )
        pinned = book(source, test=True, mode="at", time=t)
        drag = dict(
            payload("pass_report", mode="at", time=t + 60000),
            id=original["id"],
            revision=0,
        )
        immediate = payload("pass_report")
        time.sleep(max(0, (t + offset - now()) / 1000))
        started = now()
        cancelled, revoked, stale, competitor, edited = race(
            lambda: cancel(original),
            lambda: config(
                "user", who.name, dict(roles=["monitor"], satellites=["SAT-A"]), 1
            ),
            lambda: admin("book", **drag),
            lambda: admin("book", **immediate),
            lambda: draft(
                name, "raise RuntimeError('wrong revision')\n", parent=source["id"]
            ),
        )
        assert isinstance(revoked, dict) and isinstance(stale, str) and "409" in stale
        assert isinstance(edited, dict) and edited["id"] != source["id"]
        assert isinstance(competitor, dict)
        new = competitor.get("id")
        a = wait(original, "Cancelled", "Preparing", "Running", "FINISHED")
        b = wait(revocable, "Revoked", "Preparing", "Running")
        record(
            offset_ms=offset,
            due=t,
            triggered=started,
            cancellation=a["state"],
            revocation=b["state"],
            stale_drag=stale,
            immediate=new,
            conflict=competitor.get("conflict"),
            old=source["id"],
            new_revision=edited["id"],
        )
        if offset < 0:
            assert a["state"] == "Cancelled" and b["state"] == "Revoked"
        if offset > 0:
            assert a["execution_id"] and b["execution_id"]
        assert (a["state"] == "Cancelled") == isinstance(cancelled, dict)
        if a["execution_id"]:
            assert not new and competitor["conflict"]
            evidence(original)
        elif new:
            evidence(competitor)
        else:
            assert competitor["conflict"]
        if b["execution_id"]:
            resume(wait(b, "PAUSED"))
            evidence(b)
        assert evidence(pinned)["booking"]["source_revision"] == source["id"]

    # Overrun on the same resource while the other requests reach the due boundary.
    t = now() + 2200
    hold = book("status_check", mode="at", time=t, duration=1000)
    due = book("pass_report", mode="at", time=t + 1400)
    waiting = wait(due, "Missed")
    assert not waiting["execution_id"] and "Resource" in waiting["reason"]
    owner = admin.op(wait(hold, "PAUSED"), "bind")
    admin.op(owner, "abort")
    evidence(hold, "ABORTED")
    return "Before, simultaneous and after-due trials raced cancellation, revocation, stale drag, new source and immediate admission. The committed revision ran once. A separate overrun held its resource through the competing window."


@case("RUN-09")
def scheduling():
    fixtures = {key: admin("scenarios", name=key) for key in admin("scenarios")}
    assert (
        len(fixtures) == 22 and sum(len(v["drafts"]) for v in fixtures.values()) == 107
    )
    assert all(fixtures["scenario_" + k]["conflicts"] for k in ("1.4", "7.2"))
    t = now() + 120000
    a = book(
        "pass_report",
        mode="at",
        time=t,
        duration=600000,
        service=["Antenna-1", "Antenna-2"],
    )
    try:
        request = payload("payload_enable", "SAT-B", mode="at", time=t, duration=600000)
        clash = admin("preview", **request)
        assert clash["conflict"]["resource"] == "Antenna-1"
        request["plan"]["tolerance"] = 600000
        p = admin("preview", **request)
        b = admin("book", **request, expected=p["proposed"])
        assert p["proposed"] == t + 600000 == b["start"]
        cancel(b)
        record(
            conflict=clash,
            adjustment=p,
            scenarios={k: len(x["drafts"]) for k, x in fixtures.items()},
        )
    finally:
        cancel(a)
    return "22 scenarios, 107 records and the 10-minute Antenna-1 shift."


@case("RUN-10")
def overrun():
    r = book("status_check", duration=1100)
    b = wait(r, "PAUSED")
    blocked = admin("preview", **payload("pass_report"))
    assert blocked["conflict"] and b["alert"]
    independent = book("payload_enable", resource="Receiver-B", service="Antenna-2")
    evidence(independent)
    assert row(r)["phase"] == "PAUSED"
    resume(r)
    evidence(r)
    evidence(book("pass_report"))
    return "Overrun retained the reservation. Independent work and later conflicting work completed."


def handoff(old, new, r):
    new.op(r, "claim")
    r = old.op(r, "bind")
    changed = old.op(r, "accept", claim=r["claim"]["id"])
    assert changed["controller"] == new.name and not changed["connected"]
    denied(old.op, r, "answer", answer="0")
    return new.op(r, "bind")


@case("CTRL-01")
def parallel_control():
    a = book("commissioning")
    b = book("commissioning", "SAT-B", service="Antenna-2")
    first = admin.op(wait(a, "PROMPT"), "bind")
    second_run = admin.op(wait(b, "PROMPT"), "bind")
    assert first["execution_id"] != second_run["execution_id"]
    admin.op(first, "answer", answer="0")
    evidence(a)
    assert row(b)["phase"] == "PROMPT"
    admin.op(second_run, "answer", answer="0")
    evidence(b)
    return "Two prompts across two satellite contexts, independently answered."


@case("CTRL-02")
def claim():
    r = wait(book("commissioning"), "PROMPT")
    clients = [admin, second]
    results = race(*[lambda c=c: c.op(r, "bind") for c in clients])
    assert sum(isinstance(v, dict) for v in results) == 1
    winner = next(i for i, v in enumerate(results) if isinstance(v, dict))
    owner, other = clients[winner], clients[1 - winner]
    other.op(r, "claim")
    old = owner.op(r, "bind")
    owner.op(old, "reject", claim=old["claim"]["id"])
    denied(other.op, r, "bind")
    other.op(r, "claim")
    old = owner.op(r, "bind")
    owner.op(old, "disconnect")
    denied(other.op, r, "bind")
    time.sleep(61)
    renewed = owner.op(r, "bind")
    denied(owner.op, renewed, "accept", claim=old["claim"]["id"])
    next_owner = handoff(owner, other, r)
    assert next_owner["execution_id"] == r["execution_id"]
    other.op(next_owner, "answer", answer="0")
    evidence(r)
    return "Atomic bind, occupied claim, rejection, disconnect, expiry and accepted paused handoff."


@case("CTRL-03")
def seats():
    limits(2)
    r = wait(book("commissioning"), "PROMPT")
    a, b, c = monitors[:3]
    a.op(r, "monitor")
    assert a.op(r, "monitor")["monitors"] == 1
    results = race(lambda: b.op(r, "monitor"), lambda: c.op(r, "monitor"))
    assert sum(isinstance(x, dict) for x in results) == 1 and "Monitoring full" in str(
        results
    )
    lost = c if isinstance(results[0], dict) else b
    denied(lost, "detail", id=r["id"])
    a.op(r, "leave")
    assert lost.op(r, "monitor")["monitors"] == 2
    time.sleep(31)
    assert row(r)["monitors"] == 0
    answer(r)
    evidence(r)
    return "HTTP portion. Two distinct monitor seats enforced during race and reuse, including lease expiry. WebSocket admission requires the browser companion."


@case("CTRL-04")
def capacity():
    r = wait(book("commissioning"), "PROMPT")
    try:
        limits(1)
        monitors[0].op(r, "monitor")
        denied(monitors[1].op, r, "monitor")
        limits(4)
        out = race(*[lambda m=m: m.op(r, "monitor") for m in monitors[1:]])
        assert sum(isinstance(v, dict) for v in out) == 3
        limits(1)
        restart()
        assert state()["limits"]["monitors"] == 1 and row(r)["monitors"] == 4
        admin.op(r, "bind")
        second.op(r, "claim")
        req = admin.op(r, "bind")
        lost = monitors[1 + next(i for i, v in enumerate(out) if isinstance(v, str))]
        outcome = race(
            lambda: admin.op(req, "accept", claim=req["claim"]["id"]),
            lambda: lost.op(r, "monitor"),
        )
        assert isinstance(outcome[0], dict) and "Monitoring full" in outcome[1]
        assert row(r)["monitors"] == 4 and row(r)["controller"] == second.name
        answer(r, second)
        evidence(r)
    finally:
        limits(2)
    return "Limit 1 → 4 → 1 persisted. Four seats grandfathered. Concurrent join denied during transfer."


@case("CTRL-05")
def lost_owner():
    r = wait(book("commissioning"), "PROMPT")
    v = admin.op(r, "bind")
    m = monitors[0].op(r, "monitor")
    denied(monitors[0].op, m, "answer", answer="0")
    time.sleep(16)
    denied(admin.op, v, "answer", answer="0")
    denied(second.op, v, "bind")
    assert row(r)["alert"] == "Answer required"
    answer(r, Client())
    evidence(r)
    another = wait(book("commissioning"), "PROMPT")
    owner = newuser("retired", ["controller"])
    b = owner.op(another, "bind")
    args = dict(
        id=b["id"], reason="Qualification recovery", epoch=b["epoch"], owner=owner.name
    )
    denied(admin, "recover", **args)
    u = find(state()["registry"]["user"], owner.name)
    config("user", u["id"], u | {"enabled": False}, u["version"])
    denied(admin, "recover", **args)
    time.sleep(16)
    released = admin("recover", **args)
    assert not released["controller"] and released["phase"] == "PROMPT"
    assert any(
        x["kind"] == "owner recovery" and x["target"] == b["id"]
        for x in state()["audit"]
    )
    answer(another)
    evidence(another)
    return "Expired binding and monitor answer refused. Reauthenticated owner answered. Separate audited disabled-owner recovery kept the native prompt."


@case("CTRL-06")
def load():
    for wave in range(2):
        procs = [
            draft(f"wave{wave}_{i}", "import time\ntime.sleep(1)\n", "manual")
            for i in range(10)
        ]
        ready(10)
        jobs = [book(r, test=True, exclusive=False) for r in procs]
        paused = [wait(r, "PAUSED", timeout=45) for r in jobs]
        denied_capacity = admin("preview", **payload("pass_report"))
        assert "No ready worker" in denied_capacity["conflict"]["rule"]
        assert (
            len({r["slot"] for r in paused}) == 10
            and len({r["execution_id"] for r in paused}) == 10
        )
        for r in paused:
            resume(r)
        for r in paused:
            evidence(r)
    ready(2)
    req = payload("pass_report")
    outcomes = race(
        *[
            lambda: admin("book", **(req | {"key": str(uuid.uuid4())}))
            for _ in range(100)
        ]
    )
    wins = [o for o in outcomes if isinstance(o, dict) and o.get("id")]
    record(
        winners=len(wins),
        conflicts=sum(
            isinstance(o, dict) and bool(o.get("conflict")) for o in outcomes
        ),
        trials=100,
    )
    for item in wins:
        evidence(item)
    assert (
        len(wins) == 1
        and sum(isinstance(o, dict) and bool(o.get("conflict")) for o in outcomes) == 99
    )
    return "Two waves of 10 concurrent native procedures. One native launch from 100 competing immediate requests."


@case("CTRL-07")
def worker_loss():
    import portal_witness

    # The previous case can have committed its ASRUN while the single-use
    # worker is still restarting. Wait for the entire witnessed pool.
    def complete_pool():
        snapshot = state()
        if not snapshot["unavailable"]:
            return snapshot["slots"]

    workers = eventually(complete_pool, 60)
    assert len(workers) >= 2 and not any(w["busy"] for w in workers)
    count = len(workers)
    assert sorted(w["slot"] for w in workers) == list(range(count))

    def slot(n):
        return project + "-worker-" + str(n) + "-1"

    # Exercise a live handoff while provisioning the remaining capacity fails.
    p = wait(book("commissioning"), "PROMPT")
    others = [slot(i) for i in range(count) if i != p["slot"]]
    try:
        docker("stop", "--timeout", "1", *others)
        eventually(lambda: state()["unavailable"] >= count - 1)
        conflict = admin("book", **payload("pass_report", "SAT-B", True))
        assert "worker" in conflict["conflict"]["rule"]
        record(no_capacity=conflict["conflict"])
        admin.op(p, "bind")
        second.op(p, "claim")
        owner = admin.op(p, "bind")
        portal_witness.manage(project, count, "stop")
        eventually(lambda: state()["unavailable"] == count)
        assert denied(admin.op, owner, "accept", claim=owner["claim"]["id"]) == 503
        assert row(p)["controller"] == admin.name
    finally:
        portal_witness.manage(project, count, "up")
        docker("start", *others)
    ready(count - 1)
    owner = admin.op(p, "bind")
    admin.op(owner, "accept", claim=owner["claim"]["id"])
    denied(admin.op, owner, "answer", answer="0")
    answer(p, second)
    evidence(p)
    ready(count)
    # This negative case also removes the command correlation record. A
    # verified successful receipt alone cannot prove the interrupted call.
    source = (
        'import time\nfrom openbexi_sim import Send\nSend("CMD1"); time.sleep(55)\n'
    )
    r = wait(book(draft("quarantine", source), test=True), "RUNNING")
    eventually(lambda: any(c["result"] == "SUCCEEDED" for c in command_rows(r)))
    request = dict(
        id=r["id"],
        execution=r["execution_id"],
        reason="Verified replacement and receipts",
    )
    denied(admin, "settle", **request)
    docker(
        "exec",
        slot(r["slot"]),
        "python",
        "-c",
        "from pathlib import Path; Path('/out/continuation/command').unlink()",
    )
    docker("restart", "--timeout", "1", slot(r["slot"]))
    v = wait(r, "Uncertain", timeout=48)
    assert v["execution_id"] == r["execution_id"] and len(command_rows(r)) == 1
    denied(second, "settle", **request)
    denied(admin, "settle", **(request | {"execution": str(uuid.uuid4())}))
    portal_witness.manage(project, count, "stop")
    try:
        eventually(lambda: state()["unavailable"] == count)
        denied(admin, "settle", **request)
    finally:
        portal_witness.manage(project, count, "up")
    closed = eventually(lambda: admin("settle", **request))
    assert closed["state"] == "ERROR" and not closed["actual_end"]
    denied(admin, "settle", **request)
    d = admin("detail", id=r["id"])
    assert len(d["commands"]) == 1 and not d["report"]
    assert sum(e["kind"] == "Worker loss reconciled" for e in d["events"]) == 1
    ready(count)
    next_run = book("pass_report", test=True)
    evidence(next_run)
    assert len(command_rows(r)) == 1
    record(settled=closed["id"], effects=1, workers=count, report_gap=True)
    return "Capacity exhausted and restored. Missing host witness blocked handoff and settlement. Replaced a running worker after one confirmed effect. Audited ERROR, no retry, successful next job."


@case("CTRL-09")
def transfer_race():
    r = wait(book("commissioning"), "PROMPT")
    a = admin.op(r, "bind")
    for m in monitors[:2]:
        m.op(r, "monitor")
    b = handoff(admin, second, r)
    assert b["monitors"] == 2
    a = handoff(second, admin, r)
    assert a["monitors"] == 2 and a["phase"] == "PROMPT"
    second.op(r, "claim")
    a = admin.op(r, "bind")
    res = race(
        lambda: admin.op(a, "accept", claim=a["claim"]["id"]),
        lambda: admin.op(a, "answer", answer="0"),
    )
    assert sum(isinstance(v, dict) for v in res) == 1
    if isinstance(res[0], dict):
        answer(r, second)
    d = evidence(r)
    assert (
        d["report"].count("\tANSWER\t") == 1
        and d["booking"]["execution_id"] == r["execution_id"]
    )
    return "Full monitor capacity, A → B → A, then transfer raced against outgoing answer. One response recorded."


def submit(actor, p):
    return actor(
        "submit", revision=p["id"], version=p["version"], note="Reviewed test ASRUN"
    )


def review(actor, p, approve):
    return actor(
        "review",
        revision=p["id"],
        version=p["version"],
        note="Independent review",
        approve=approve,
    )


def test_draft(p, user=None):
    r = book(p, test=True, user=user)
    if p["mode"] == "manual":
        resume(wait(r, "PAUSED"))
    return evidence(r)


@case("DEV-01")
def development():
    for actor in [admin, engineer]:
        d = draft("check" + actor.name, user=actor)
        denied(submit, actor, d)
        test_draft(d, actor)
        submitted = submit(actor, d)
        denied(review, actor, submitted, True)
        assert review(reviewer, submitted, False)["status"] == "Rejected"
    d2 = draft("check" + engineer.name, CMD, user=engineer, parent=d["id"])
    denied(book, d2)
    test_draft(d2, engineer)
    approved = review(reviewer, submit(engineer, d2), True)
    assert (
        approved["active"]
        and approved["reviewer"] == reviewer.name
        and approved["evidence"]
    )
    new = draft("check" + engineer.name, CMD, "manual", engineer, d2["id"])
    assert not new["active"] and new["status"] == "Draft"
    denied(book, new)
    return "Self-approval refused for engineer and administrator. Independent rejection then approval linked to a passing test."


@case("DEV-02")
def rollback():
    def approve(p):
        test_draft(p, engineer)
        return review(reviewer, submit(engineer, p), True)

    a = approve(draft("rollback", user=engineer))
    b = approve(draft("rollback", mode="manual", user=engineer, parent=a["id"]))
    booking = book(b, mode="at", time=now() + 120000)
    r = wait(book(b), "PAUSED")
    old = engineer("source", id=a["id"])
    c = approve(draft("rollback", old["source"], user=engineer, parent=b["id"]))
    assert (
        c["id"] != a["id"]
        and c["id"] != b["id"]
        and row(booking)["source_revision"] == b["id"]
    )
    resume(r)
    assert evidence(r)["booking"]["source_revision"] == b["id"]
    cancel(booking)
    return "Independent rollback created a new Git revision while the active and future bookings retained their pinned SHA."


@case("DEV-03")
def isolation():
    p = draft("routing", CMD, user=engineer)
    denied(book, p)
    before = admin("dss", sat="SAT-A")["commands"]
    d = test_draft(p, engineer)
    assert (
        d["commands"][0]["dss"] == "test-dss-a"
        and admin("dss", sat="SAT-A")["commands"] == before
    )
    unit = project + "-test-dss-a-1"
    try:
        docker("stop", "--timeout", "1", unit)
        denied(engineer, "dss", sat="SAT-A", test=True)
        blocked = wait(book(p, test=True, user=engineer), "Missed")
        assert not blocked["execution_id"] and blocked["reason"] == "DSS unavailable"
        assert admin("dss", sat="SAT-A")["commands"] == before
    finally:
        docker("start", unit)
        eventually(lambda: admin("dss", sat="SAT-A", test=True))
    return "Test receipt confined to test-dss-a. Outage reported unavailable, operational log unchanged."


@case("DEV-04")
def sharing():
    original = find(state()["satellites"], "SAT-A")
    same = original | {"test": original["dss"]}
    denied(config, "satellite", "SAT-A", same, original["version"])
    shared = config("satellite", "SAT-A", same | {"shared": True}, original["version"])
    try:
        assert shared["shared"] and shared["approved_by"] == admin.name
        for test in (True, False):
            d = evidence(book("payload_enable", test=test))
            assert d["commands"][0]["dss"] == "dss-a"
    finally:
        config("satellite", "SAT-A", original, shared["version"])
    restart()
    assert not find(state()["satellites"], "SAT-A")["shared"]
    assert admin("dss", sat="SAT-A", test=True)["destination"] == "test-dss-a"
    return "Named exception required, both simulators used the approved destination, revocation persisted."


def telemetry(sat="SAT-A", test=False):
    response = eventually(lambda: admin("dss", sat=sat, test=test))
    return {
        i["item_id"]: i["engineering"]["value"] for i in response["state"]["telemetry"]
    }


@case("DSS-01")
def dss_effect():
    key = "TM.CORE.COMMAND_COUNT"
    a, b = telemetry(), telemetry("SAT-B")
    r = book("payload_enable")
    d = evidence(r)
    commands = command_rows(r)
    assert len(commands) == 1 and d["commands"] == commands
    tc = commands[0]
    receipt = json.loads(tc["receipt"])
    assert (
        tc["execution"] == d["booking"]["execution_id"] and tc["result"] == "SUCCEEDED"
    )
    assert receipt["operation_id"] == tc["id"] and len(receipt["receipts"]) == 5
    # The simulator numbers acknowledgments across its entire scenario.
    first = receipt["receipts"][0]["ack_sequence"]
    assert first > 0 and [x["ack_sequence"] for x in receipt["receipts"]] == list(
        range(first, first + 5)
    )
    assert [x["stage"] for x in receipt["receipts"]] == [
        "TRANSPORT",
        "LOADING",
        "RELEASE",
        "ACKNOWLEDGEMENT",
        "ONBOARD_EXECUTION",
    ]
    assert all(x["operation_id"] == tc["id"] for x in receipt["receipts"])
    after = telemetry()
    record(
        before=a[key],
        after=after[key],
        other_before=b[key],
        other_after=telemetry("SAT-B")[key],
        operation=tc["id"],
    )
    assert (
        after[key] == a[key] + 1
        and telemetry("SAT-B")[key] == b[key]
        and after["TM.CORE.LAST_COMMAND"] == "CMD1"
    )
    assert "payload_enable:3" in d["report"] and tc["id"] in str(d["events"])
    return "Five ordered native driver receipts, exactly one command-count increment and none on SAT-B."


def control_request(sat, action, old=None, user=None):
    res = old or admin("dss", sat=sat)
    s = res["state"]
    return (user or admin)(
        "clock",
        sat=sat,
        destination=res["destination"],
        request=dict(
            action=action, expected_revision=s["revision"], expected_epoch=s["epoch"]
        ),
    )


@case("DSS-02")
def clocks():
    a = admin("dss", sat="SAT-A")
    control_request("SAT-A", "STEP", a)
    stepped = admin("dss", sat="SAT-A")["state"]
    assert stepped["tick"] > a["state"]["tick"]
    b = admin("dss", sat="SAT-B")
    if not b["state"]["running"]:
        control_request("SAT-B", "RESUME", b)
    time.sleep(0.4)
    eventually(lambda: control_request("SAT-B", "PAUSE"))
    restart("dss-a")
    fresh = eventually(lambda: admin("dss", sat="SAT-A"))
    assert fresh["state"]["tick"] >= stepped["tick"]
    denied(control_request, "SAT-A", "STEP", a)
    ids = [c["id"] for c in fresh["commands"]]
    assert len(ids) == len(set(ids))
    return "Service portion. Manual step and automatic resume/pause. Restart retained tick. Stale writes rejected. Browser replay is a separate required receipt."


@case("DSS-04")
def stale_clock():
    s = admin("dss", sat="SAT-A")
    before = admin("dss", sat="SAT-B")["state"]["revision"]
    denied(control_request, "SAT-A", "STEP", s, monitors[0])
    out = race(
        lambda: control_request("SAT-A", "STEP", s),
        lambda: control_request("SAT-A", "STEP", s),
    )
    assert sum(isinstance(x, dict) for x in out) == 1
    denied(control_request, "SAT-A", "RESUME")
    assert admin("dss", sat="SAT-B")["state"]["revision"] == before
    return "One of two same-revision clock writes succeeded. Monitor and manual-clock Resume denied."


@case("ADM-01")
def configuration():
    key = "admincheck" + seed
    u = config(
        "user",
        key,
        dict(
            password=secrets.token_urlsafe(22), roles=["monitor"], satellites=["SAT-A"]
        ),
    )
    denied(config, "user", key, u, 0)
    denied(config, "user", key, u, u["version"], False, monitors[0])
    u = config("user", key, u | {"enabled": False}, 1)
    config("user", key, version=u["version"], delete=True)
    root = find(state()["registry"]["user"], "openbexi")
    denied(config, "user", "openbexi", version=root["version"], delete=True)
    d = find(state()["registry"]["simulator"], "dss-c")
    config("simulator", "dss-c", version=d["version"], delete=True)
    d = config("simulator", "dss-c", dict(endpoint="dss-c"))
    config("simulator", "dss-c", d | {"label": "Qualification simulator"}, d["version"])
    fields = dict(dss="dss-c", test="test-dss-c")
    sat = config("satellite", "TEST-C", fields)
    denied(config, "simulator", "dss-c", version=2, delete=True)
    edited = config(
        "satellite", "TEST-C", fields | {"label": "Test satellite"}, sat["version"]
    )
    assert find(state()["satellites"], "TEST-C")["label"] == "Test satellite"
    config("satellite", "TEST-C", version=edited["version"], delete=True)
    assert key not in str([v["id"] for v in state()["registry"]["user"]])
    assert all(
        '"hash"' not in r["current"] and '"password"' not in r["current"]
        for r in state()["audit"]
    )
    assert any(
        r["kind"] == "Denied admin" and r["target"] == key for r in state()["audit"]
    )
    return "User, simulator and satellite CRUD and stale, unauthorized, assigned and built-in administrator guards."


@case("ADM-02")
def provision():
    a = wait(book("status_check"), "PAUSED")
    denied(config, "satellite", "SAT-C", dict(dss="dss-missing", test="test-dss-c"))
    assert not any(s["id"] == "SAT-C" for s in state()["satellites"])
    s = config("satellite", "SAT-C", dict(dss="dss-c", test="test-dss-c"))
    eventually(lambda: find(state()["satellites"], "SAT-C")["healthy"])
    assert all(v["id"] != "SAT-C" for v in second("state")["satellites"])
    b = book("payload_enable", "SAT-C", service="Antenna-2")
    denied(config, "satellite", "SAT-C", version=s["version"], delete=True)
    retired = config("satellite", "SAT-C", s | {"enabled": False}, s["version"])
    denied(book, "pass_report", "SAT-C")
    evidence(b)
    eventually(lambda: not find(state()["satellites"], "SAT-C")["healthy"])
    assert row(a)["execution_id"] == a["execution_id"]
    resume(a)
    evidence(a)
    assert admin("detail", id=b["id"])["report"] and not retired["enabled"]
    return "Failed provision left no record. SAT-C registered live, drained during a booking and preserved its ASRUN. SAT-A identity unchanged."


@case(
    "UI-03",
    "Combine local rotation with the separate production-policy run in qualify_portal_tls.py.",
)
def rotate():
    global admin
    original = find(state()["registry"]["user"], "openbexi")
    pwd = secrets.token_urlsafe(26)
    changed = config(
        "user", "openbexi", original | {"password": pwd}, original["version"]
    )
    admin = Client("openbexi", pwd)
    try:
        denied(Client)
        assert state()["user"]["roles"] == ["admin"]
    finally:
        config(
            "user", "openbexi", original | {"password": "openbexi"}, changed["version"]
        )
        admin = Client()
    return "Local initial password rotated, previous password denied, administrator restored in isolated test stack."


@case("UI-04")
def restricted():
    pwd = secrets.token_urlsafe(24)
    name = "limited" + seed
    u = config(
        "user", name, dict(password=pwd, roles=["monitor"], satellites=["SAT-A"])
    )
    a, b = Client(name, pwd), Client(name, pwd)
    assert "registry" not in a("state") and "audit" not in b("state")
    assert all(r["satellite"] == "SAT-A" for r in a("state")["bookings"])
    denied(a, "dss", sat="SAT-B")
    denied(a, "book", **payload("pass_report"))
    config("user", name, u | {"roles": ["dss"]}, 1)
    assert denied(a, "state") == 401 and denied(b, "state") == 401
    a = Client(name, pwd)
    a("logout")
    assert denied(a, "state") == 401
    return "Two independent sessions invalidated on role change. Out-of-scope reads and writes and signed-out requests rejected."


@case(
    "OPS-01",
    "Representative multi-host Compose/Kubernetes recovery, disk-full, network policy enforcement and platform rollback remain blocked.",
)
def recovery_probe():
    r = wait(book("commissioning"), "PROMPT")
    restart()
    again = wait(r, "PROMPT")
    assert again["execution_id"] == r["execution_id"]
    answer(r)
    evidence(r)
    return "Compose gateway and Context restart at a native prompt retained ownership state, job and report."


@case(
    "OPS-02",
    "Endurance, 763-ID compatibility, installed IDEs, representative cluster, hosted CI, independent security and package sign-off remain open.",
)
def gates():
    sources = ROOT.parent / "openbexi_spell_plugin" / "docs" / "v0.8"
    manifest = json.loads((sources / "RELEASE_GATES.json").read_text(encoding="utf8"))
    record(
        release_manifest=list(manifest),
        available=[f.name for f in output.parent.glob("*.xml")],
    )
    for f in (
        "CURRENT_STATUS.md",
        "ACCEPTANCE_PLAN.md",
        "QUALIFICATION_ENVIRONMENTS.json",
        "IDE_PAIR.json",
    ):
        assert (sources / f).is_file()
    return "Release manifest and local foundation receipts inventoried. See the eleven-group decision ledger."


@case(
    "OPS-03",
    "Combine the Compose trace with qualify_portal_kind.py and verify any differences from the target.",
)
def trace():
    docker("top", project + "-portal-1", "-eo", "pid,ppid,args")
    for suffix in ("a", "b"):
        sat = "SAT-" + suffix.upper()
        r = book("payload_enable", sat)
        d = evidence(r)
        assert d["commands"][0]["dss"] == "dss-" + suffix
        worker = project + "-worker-" + str(d["booking"]["slot"]) + "-1"
        assert (
            docker("inspect", "--format", "{{.HostConfig.NetworkMode}}", worker).strip()
            == "none"
        )
        docker(
            "inspect",
            "--format",
            "{{.Image}} {{range .Mounts}}{{.Destination}} {{end}}",
            worker,
        )
    return "Two satellite traces with distinct DSS destinations and native worker I/O mounts. Workers have no network."


@case("OPS-04")
def operator_flow():
    p = draft("fullpass", PROMPT_CODE + CMD, user=engineer)
    trial = book(p, test=True, user=engineer)
    answer(wait(trial, "PROMPT"))
    evidence(trial)
    approved = review(reviewer, submit(engineer, p), True)
    before = telemetry()["TM.CORE.COMMAND_COUNT"]
    r = book(approved, user=second, mode="delay", time=2000)
    prompt = wait(r, "PROMPT")
    assert prompt["alert"] == "Answer required" and not prompt["controller"]
    ctrl = admin.op(r, "bind")
    for m in monitors[:2]:
        m.op(r, "monitor")
        assert (
            m("detail", id=r["id"])["booking"]["execution_id"] == ctrl["execution_id"]
        )
    admin.op(ctrl, "answer", answer="0")
    d = evidence(r)
    for m in monitors[:2]:
        replay = m("detail", id=r["id"])
        assert (
            replay["report"] == d["report"]
            and replay["booking"]["source_revision"] == approved["id"]
        )
    assert (
        len(d["commands"]) == 1 and telemetry()["TM.CORE.COMMAND_COUNT"] == before + 1
    )
    return "Developer, independent reviewer, scheduler, controller and two monitors followed one pinned revision from DSS test to unattended dispatch, warning, answer and identical ASRUNs."


@case("DSS-03")
def adapter():
    code = Path(__file__).with_name("probe_redesign_adapter.py").read_bytes()
    worker = project + "-portal-1"
    result = subprocess.run(
        ["docker", "exec", "-i", worker, "python", "-B", "-"],
        input=code,
        timeout=40,
        capture_output=True,
    )
    record(adapter=result.stdout.decode()[:3000])
    assert result.returncode == 0, result.stderr.decode()[-1000:]
    assert len(result.stdout.splitlines()) == 5
    return "Loopback-only simulator profile. Connection loss, timeout, rejection, lost reply after effect and successful reconnect. No duplicate sends. Real vendor protocol deferred to v1.0."


def run_cases():
    global \
        base, \
        project, \
        current, \
        admin, \
        seed, \
        output, \
        monitors, \
        second, \
        engineer, \
        reviewer
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="spell-redesign-check")
    parser.add_argument("--port", default=19445, type=int)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cases", nargs="+", default=list(CHECKS))
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    project = args.project
    if not re.fullmatch(
        "spell-redesign-((check|qa)[a-z0-9-]*|closure)", project
    ) or args.port in (19443, 19444):
        parser.error("Requires an isolated redesign test project")
    current = "setup"
    assert "127.0.0.1:" + str(args.port) in docker_port(project).split()
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    seed = secrets.token_hex(3)
    results = {}
    admin = Client()
    record(seed=seed, project=project, base=base, tests=args.cases)
    if any(c.startswith(("CTRL", "DEV", "OPS", "ADM", "DSS")) for c in args.cases):
        second = newuser("operator", ["controller", "monitor"])
        engineer = newuser("author", ["engineer", "developer"])
        reviewer = newuser("reviewer", ["engineer"])
        monitors = [
            newuser(f"reader{n}", ["monitor", "engineer"] if n == 0 else ["monitor"])
            for n in range(5)
        ]
    else:
        monitors = [newuser("monitor", ["monitor", "engineer"])]
    limits(2)
    for current in args.cases:
        f, gap = CHECKS[current]
        info = results[current] = {
            **CASES[current],
            "started": utc(),
            "setup": project,
            "seed": seed,
            "evidence": "events.jsonl",
            "cleanup": "Dedicated project retained for inspection",
        }
        print(current, "starting", flush=True)
        try:
            if current.startswith(("RUN", "CTRL", "DEV", "OPS", "ADM")):
                ready(2)
            actual = f()
            if isinstance(actual, tuple):
                actual, gap = actual
            info.update(
                actual=actual, status="BLOCKED" if gap else "PASS", remaining=gap
            )
        except Exception as exc:
            info.update(
                status="FAIL",
                actual=repr(exc),
                traceback=traceback.format_exc(),
                remaining=gap,
            )
            print(info["traceback"], flush=True)
        info["finished"] = utc()
        print(
            current,
            info["status"],
            str(info["actual"])[:210].encode("ascii", "replace").decode(),
            flush=True,
        )
        (output / "results.json").write_text(
            json.dumps(results, indent=2), encoding="utf8"
        )
    return int(any(x["status"] != "PASS" for x in results.values()))


def docker_port(name):
    return subprocess.check_output(
        ["docker", "port", name + "-portal-1"], text=True, timeout=20
    )


if __name__ == "__main__":
    raise SystemExit(run_cases())
