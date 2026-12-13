"""Exercise the three native training procedures, never on the operator stack."""

import argparse
import json
import re
from pathlib import Path
import uuid

import qualify_redesign as q


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--project", default="spell-redesign-check-mission")
    parser.add_argument("--port", type=int, default=19461)
    args = parser.parse_args()
    if (
        not __debug__
        or not re.fullmatch(
            "spell-redesign-((check|qa)[a-z0-9-]*|closure)", args.project
        )
        or args.port in (19443, 19444)
    ):
        parser.error("Use a dedicated simulation project")
    q.base = f"http://127.0.0.1:{args.port}"
    q.project = args.project
    q.current = "mission"
    assert f"127.0.0.1:{args.port}" in q.docker_port(q.project).split()
    q.seed = uuid.uuid4().hex[:6]
    q.output = args.output
    q.output.mkdir(parents=True)
    q.admin = q.Client()
    q.ready(2)
    a = q.book("maneuver_checkout", duration=90000)
    b = q.book(
        "survey_sweep",
        "SAT-B",
        duration=90000,
        resource="Receiver-B",
        service="Antenna-2",
    )
    q.wait(b, "PAUSED")
    assert not q.command_rows(b)
    q.resume(b)
    (q.output / "live.json").write_text(json.dumps({"a": a["id"], "b": b["id"]}))
    q.wait(a, "RUNNING")
    for r in [a, b]:
        row = q.row(r)
        name = q.project + "-worker-" + str(row["slot"]) + "-1"
        processes = q.docker("top", name, "-eo", "pid,ppid,args")
        assert processes.count("/bin/SPELL-Executor ") == 1, processes
        assert not any(
            extra in processes
            for extra in ("SPELL-Context", "SPELL-Listener", "spell-host-ipc")
        )
        assert (
            q.docker(
                "inspect",
                "-f",
                "{{.HostConfig.Memory}} {{.HostConfig.MemorySwap}}",
                name,
            ).strip()
            == "2147483648 2147483648"
        )
        assert (
            q.docker("inspect", "-f", "{{.HostConfig.NetworkMode}}", name).strip()
            == "none"
        )
    q.docker("top", q.project + "-portal-1", "-eo", "pid,ppid,args")
    prompt = q.wait(a, "PROMPT", timeout=75)
    q.answer(prompt)
    cases = []
    for proc, run, expected in [
        ("maneuver_checkout", a, 2),
        ("survey_sweep", b, None),
        ("lock_recovery", None, 1),
    ]:
        if not run:
            q.ready()
            run = q.book(proc, test=True, duration=40000)
        q.wait(run, "FINISHED", timeout=100)
        d = q.evidence(run)
        traces = d["observations"]
        cmds = d["commands"]
        if expected is None:
            expected = 4 if traces[0]["samples"][0]["value"] else 10
        assert len(cmds) == expected, (proc, len(cmds), expected)
        assert len({c["id"] for c in cmds}) == expected
        assert all(
            c["result"] == "SUCCEEDED"
            and len(json.loads(c["receipt"])["receipts"]) == 5
            and c["dss"] == run["destination"]
            for c in cmds
        )
        assert all(t["status"] in ("Read", "Satisfied", "Timed out") for t in traces)
        assert sum(t["status"] == "Timed out" for t in traces) == int(
            proc == "lock_recovery"
        )
        assert any(t["count"] > 5 for t in traces)
        assert any(t["samples"][-1].get("phase") == "LOCKED" for t in traces)
        assert all(
            t["channel"] in d["source"].splitlines()[t["line"] - 1] for t in traces
        )
        for t in traces:
            if t["status"] == "Satisfied":
                assert t["consecutive"] == t["stable"]
        cases.append(
            dict(
                id=run["id"],
                satellite=run["satellite"],
                name=proc,
                execution=d["booking"]["execution_id"],
                revision=run["source_revision"],
                endpoint=run["destination"],
                commands=len(cmds),
                status=d["booking"]["state"],
                samples=sum(t["count"] for t in traces),
                checks=[t["status"] for t in traces],
            )
        )
    q.restart()
    for c in cases:
        detail = q.admin("detail", id=c["id"])
        assert (
            detail["observations"]
            == json.loads(
                (args.output / (c["id"] + ".json")).read_text(encoding="utf8")
            )["observations"]
        )
    summary = {"time": q.utc(), "runs": cases, "replay_after_restart": True}
    (q.output / "mission.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))


if __name__ == "__main__":
    run()
