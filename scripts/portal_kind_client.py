"""Internal REST probe for the isolated namespace created by qualify_portal_kind."""

import http.cookiejar
import json
import time
import urllib.request
import urllib.error
import uuid


def run(operation="trace", booking=None):
    url = "http://127.0.0.1:19461"
    client = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )

    def call(action, **body):
        req = urllib.request.Request(
            url + "/api/" + action,
            json.dumps(body).encode(),
            {"Origin": url, "Content-Type": "application/json"},
        )
        with client.open(req, timeout=12) as response:
            return json.load(response)

    call("login", login="openbexi", password="openbexi")
    if operation == "cut":
        try:
            call("dss", sat="SAT-A", test=True)
        except urllib.error.HTTPError as exc:
            assert exc.code == 503
        else:
            raise AssertionError("Network isolation missing")
        assert call("dss", sat="SAT-B", test=True)["destination"] == "test-dss-b"
        return
    if operation == "start":
        source = (
            "from openbexi_sim import Send\nfrom spell.lang.constants import YES_NO\n"
            "from spell.lang.functions import Prompt\nfrom spell.lang.modifiers import Type\n"
            'Send("CMD1")\nassert Prompt("Continue?",{Type:YES_NO}) is True\n'
        )
        rev = call(
            "save",
            sat="SAT-A",
            name="restart" + uuid.uuid4().hex[:6],
            folder="Test",
            source=source,
            summary="Lost Listener recovery",
        )
        r = call(
            "book",
            sat="SAT-A",
            test=True,
            key=str(uuid.uuid4()),
            revision_id=rev["id"],
            plan=dict(
                mode="now",
                time=0,
                priority=20,
                duration=90000,
                tolerance=0,
                latest_end=None,
                type="CMD",
                service="Antenna-1",
                resource="Receiver-A",
                exclusive=True,
            ),
        )
        booking = r["id"]
    if operation in ("start", "finish"):

        def wait(phase):
            end = time.monotonic() + 42
            while time.monotonic() < end:
                row = next(x for x in call("state")["bookings"] if x["id"] == booking)
                if row.get("phase") == phase:
                    return row
                time.sleep(0.4)
            raise AssertionError(row["state"])

        row = wait("PROMPT")
        assert row["alert"] == "Answer required"
        if operation == "finish":
            assert row["controller"] == "openbexi"
            time.sleep(
                max(0, (row.get("lease", 0) - int(time.time() * 1000)) / 1000) + 0.3
            )
        tab = str(uuid.uuid4())
        owner = call("operate", op="bind", tab=tab, id=booking)
        if operation == "finish":
            call(
                "operate",
                op="answer",
                tab=tab,
                id=booking,
                epoch=owner["epoch"],
                serial=owner["serial"],
                answer="0",
            )
            row = wait("FINISHED")
        detail = call("detail", id=booking)
        assert (
            len(detail["commands"]) == 1
            and detail["commands"][0]["result"] == "SUCCEEDED"
        )
        print(
            json.dumps(
                dict(
                    id=booking,
                    execution=row["execution_id"],
                    epoch=owner["epoch"],
                    command=detail["commands"][0]["id"],
                    state=row["phase"],
                )
            )
        )
        return
    s = call("state")
    assert len(s["slots"]) == 2 and all(not x["busy"] for x in s["slots"]), s["slots"]
    rev = next(r["id"] for r in s["revisions"] if r["name"] == "lock_recovery")
    ids = []
    for i, sat in enumerate(["SAT-A", "SAT-B"], 1):
        r = call(
            "book",
            key=str(uuid.uuid4()),
            sat=sat,
            revision_id=rev,
            plan=dict(
                mode="now",
                time=0,
                priority=20,
                duration=60000,
                tolerance=0,
                latest_end=None,
                type="CMD",
                service=f"Antenna-{i}",
                resource="Receiver-A",
                exclusive=False,
            ),
        )
        assert r.get("id"), r
        ids.append(r["id"])
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        runs = [v for v in call("state")["bookings"] if v["id"] in ids]
        if all(
            r["state"] in ("FINISHED", "ERROR", "Missed", "Uncertain") for r in runs
        ):
            break
        time.sleep(0.5)
    assert len({r["slot"] for r in runs}) == 2
    proof = []
    for r in runs:
        assert r["state"] == "FINISHED", (
            r["state"],
            r.get("reason"),
            r.get("phase"),
            r.get("alert"),
        )
        detail = call("detail", id=r["id"])
        (cmd,) = detail["commands"]
        assert (
            cmd["dss"] == "dss-" + r["satellite"][-1].lower()
            and cmd["result"] == "SUCCEEDED"
        )
        assert len(json.loads(cmd["receipt"])["receipts"]) == 5
        assert [v["status"] for v in detail["observations"]] == [
            "Read",
            "Timed out",
            "Satisfied",
            "Satisfied",
            "Read",
        ]
        assert "FINISHED" in detail["report"]
        proof.append(
            dict(
                satellite=r["satellite"],
                booking=r["id"],
                execution=r["execution_id"],
                slot=r["slot"],
                command=cmd["id"],
                result=cmd["result"],
                dss=cmd["dss"],
                revision=rev,
                samples=sum(t["count"] for t in detail["observations"]),
                terminal=r["state"],
            )
        )
    print(json.dumps(dict(runs=proof, at=call("state")["clock"])))


if __name__ == "__main__":
    run()
