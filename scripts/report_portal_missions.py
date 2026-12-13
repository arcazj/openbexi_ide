"""Consolidate multiple local rehearsal receipts. Never change release eligibility."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import xml.etree.ElementTree as ET

from portal_compose import ROOT, GATEWAY, WORKER
from qualify_redesign import CASES


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pytest_result(path):
    suite = ET.parse(path).find("testsuite")
    return dict(
        tests=int(suite.get("tests")),
        failed=int(suite.get("failures")),
        errors=int(suite.get("errors")),
        skipped=int(suite.get("skipped")),
        seconds=float(suite.get("time")),
        sha256=sha(path),
        failures=[
            c.get("name")
            for c in suite.findall("testcase")
            if c.find("failure") is not None
        ],
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("evidence", type=Path)
    cli.add_argument(
        "--services",
        nargs="+",
        required=True,
        help="Service runs in chronological order",
    )
    cli.add_argument("--browser", required=True)
    cli.add_argument("--presence", required=True)
    cli.add_argument("--earlier-browsers", nargs="*", default=[])
    cli.add_argument("--zoom", required=True)
    cli.add_argument("--pins", required=True)
    cli.add_argument("--missions", required=True)
    cli.add_argument("--kind", required=True)
    args = cli.parse_args()
    base, out = args.root.resolve(), args.evidence
    out.mkdir(exist_ok=True, parents=True)
    receipts = {}

    def read(name):
        path = base / name
        receipts[name] = sha(path)
        return json.loads(path.read_text(encoding="utf8"))

    cases = {k: dict(v, services=[], browser={}) for k, v in CASES.items()}
    service_runs = {}
    for where in args.services:
        with (base / where / "events.jsonl").open(encoding="utf8") as trace:
            setup = json.loads(next(trace))
        assert setup["case"] == "setup"
        command = [
            "python",
            "-B",
            "scripts/qualify_redesign.py",
            "--project",
            setup["project"],
            "--port",
            setup["base"].rsplit(":", 1)[1],
            "--output",
            (args.root / where).as_posix(),
            "--cases",
            *setup["tests"],
        ]
        service_runs[where] = dict(setup, command=command)
        for key, run in read(where + "/results.json").items():
            assert key in setup["tests"] and run["seed"] == setup["seed"]
            cases[key]["services"].append(
                dict(
                    receipt=where,
                    **{
                        k: v
                        for k, v in run.items()
                        if k
                        in (
                            "status",
                            "actual",
                            "remaining",
                            "started",
                            "finished",
                            "seed",
                            "setup",
                            "cleanup",
                        )
                    },
                )
            )
        receipts[where + "/events.jsonl"] = sha(base / where / "events.jsonl")
    for c in cases.values():
        c["services"].sort(key=lambda x: x["started"])
    earlier_browser_failures = []
    for directory in args.earlier_browsers:
        for v in read(directory + "/browser.json"):
            if v["result"] == "FAIL":
                earlier_browser_failures.append(
                    dict(
                        receipt=directory,
                        case=v["id"],
                        browser=v["browser"],
                        error=v["error"].splitlines()[0],
                    )
                )
    for directory in (args.browser, args.presence):
        for v in read(directory + "/browser.json"):
            cases[v["id"]]["browser"][v["browser"]] = v
    for v in cases["RUN-01"]["browser"].values():
        if v["result"] == "PASS":
            assert len(v["observed"]) == 18
    zoom = read(args.zoom + "/accessibility.json")
    zoom_cases = []
    for r in zoom:
        pages = [
            r[k] for k in ("timeline", "catalog", "conflict", "dialog", "telemetry")
        ]
        assert r["keyboard"] and r["actual"][2] == r["zoom"]
        assert all(not p["violations"] and p["overflow"] == 0 for p in pages)
        zoom_cases.append(
            dict(
                browser=r["channel"],
                theme=r["theme"],
                viewport=r["actual"],
                keyboard=True,
                violations=0,
                modal_minimum_contrast=min(r["dialog"]["ratios"]),
                incomplete=sorted(set(v for page in pages for v in page["incomplete"])),
            )
        )
    assert (
        len({(v["browser"], v["theme"], tuple(v["viewport"])) for v in zoom_cases})
        == 16
    )
    secure = read("secure.json")
    assert secure["wss"] == 101 and all(
        secure[k]
        for k in (
            "default_denied",
            "rotation",
            "old_session_denied",
            "old_password_denied",
            "unique_required",
            "admin",
        )
    )
    assert not secure["log_leak"]
    cases["UI-03"]["tls"] = secure
    cases["UI-05"]["keyboard"] = zoom_cases
    cases["OPS-01"]["compose"] = read("storage1/storage.json")
    cases["OPS-01"]["kind"] = read(args.kind + "/restore.json")
    cases["OPS-03"]["kind"] = read(args.kind + "/trace.json")
    smoke = read("smoke.json")
    assert {v["channel"] for v in smoke} == {"msedge", "chrome"}
    for v in smoke:
        assert len(set(v["routes"])) == 8 and not v["errors"]
        assert all(
            any(name in row for row in v["liveCatalog"])
            for name in ("maneuver_checkout", "lock_recovery", "survey_sweep")
        )
    cases["UI-01"]["package"] = smoke
    for file in (
        "manifest.json",
        "pods.json",
        "portal.txt",
        "worker-0.txt",
        "worker-1.txt",
        "dss-a.txt",
        "dss-b.txt",
    ):
        receipts[args.kind + "/" + file] = sha(base / args.kind / file)
    reasons = {
        "OPS-01": "Single Docker host only. Independent machine loss, restore, drain and upgrade rollback are unverified.",
        "OPS-02": "The complete Linux run failed and exceeded 600 seconds. Other mandatory release groups remain open.",
        "OPS-03": "Both traces completed locally. Extra private native processes and shared namespaces differ from the target. No representative multi-host trace.",
    }
    audience = set(
        "UI-01 UI-02 UI-03 UI-04 UI-05 UI-06 UI-07 RUN-01 RUN-06 CTRL-03 CTRL-08 DSS-02".split()
    )
    browser_only = set("UI-01 UI-02 UI-05 UI-06 UI-07 CTRL-08".split())
    for key, c in cases.items():
        if key not in browser_only:
            assert c["services"], key
        if key in audience:
            assert set(c["browser"]) == {"msedge", "chrome"}, key
        statuses = [x["result"] for x in c["browser"].values()]
        if c["services"]:
            statuses.append(c["services"][-1]["status"])
        assert statuses
        assert set(statuses) <= {"PASS", "FAIL", "BLOCKED"}
        if "FAIL" in statuses:
            c["status"] = "FAIL"
        elif key in reasons:
            c.update(status="BLOCKED", remaining=reasons[key])
        elif "BLOCKED" in statuses and key not in ("UI-03", "UI-05"):
            c["status"] = "BLOCKED"
        else:
            c["status"] = "PASS"
    result = read(args.missions + "/mission.json")
    result["browser"] = read(args.pins + "/pins.json")
    receipts[args.missions + "/events.jsonl"] = sha(
        base / args.missions / "events.jsonl"
    )
    assert (
        result["replay_after_restart"]
        and len(result["runs"]) == 3
        and all(run["status"] == "FINISHED" for run in result["runs"])
        and len(result["browser"]["checks"]) == 7
        and min(result["browser"]["frames"]) > 0
        and not result["browser"]["errors"]
    )
    for run in result["runs"]:
        path = args.missions + "/" + run["id"] + ".json"
        receipts[path] = sha(base / path)
    for page in ("monitor", "executor"):
        shot = base / args.pins / (page + ".png")
        receipts[args.pins + "/" + shot.name] = sha(shot)
        (out / shot.name).write_bytes(shot.read_bytes())
    versions = {}
    plugin = ROOT.parent / "openbexi_spell_plugin"
    for repo in [ROOT, plugin]:
        versions[repo.name] = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
    versions.update(
        working_tree=True,
        service_image=GATEWAY,
        worker_image=WORKER,
        python=platform.python_version(),
        os=platform.platform(),
        docker=subprocess.check_output(
            ["docker", "version", "--format", "{{.Server.Version}}"], text=True
        ).strip(),
    )
    files = [
        f
        for f in (ROOT / "src/openbexi_portal").rglob("*")
        if f.is_file() and "__pycache__" not in f.parts
    ]
    files.extend(
        [
            ROOT / "scripts" / file
            for file in (
                "portal_compose.py",
                "report_portal_missions.py",
                "package_spell_offline.py",
                "qualify_redesign_reply.py",
                "probe_redesign_adapter.py",
                "portal_witness.py",
                "qualify_redesign.py",
                "qualify_redesign_browser.cjs",
                "qualify_maneuvers.py",
                "qualify_portal_accessibility.cjs",
                "qualify_portal_kind.py",
                "portal_storage_probe.py",
                "portal_kind_client.py",
                "qualify_portal_tls.py",
                "qualify_portal_recovery.py",
                "qualify_portal_telemetry.cjs",
                "qualify_portal_package.cjs",
                "qualify_redesign_foundation.ps1",
            )
        ]
    )
    files.extend(
        [
            ROOT / "pyproject.toml",
            ROOT / "dist/SPELL-portal-offline-v0.8.zip",
            *list((base / "wheels").glob("*.whl")),
        ]
    )
    files.extend(ROOT.glob("*.lock"))
    files.extend(ROOT.glob("tests/test_portal*.py"))
    files.extend(f for f in (ROOT / "src/openbexi_timeline_resolver").rglob("*.py"))
    assert len(cases) == 40
    for name in ("linux/local.log", "linux/drivers.log", "windows.log"):
        receipts[name] = sha(base / name)
    matrix = dict(
        release="SPELL v0.8",
        decision="HOLD",
        full_v08_qualified=False,
        collected=datetime.now(timezone.utc).isoformat(),
        scope="Local working tree. Focused reruns across incremental changes. No clean release claim.",
        versions=versions,
        paired_inputs={
            p.relative_to(plugin).as_posix(): sha(p)
            for p in sorted(
                [
                    *plugin.glob("*.lock"),
                    *plugin.glob("server/*.lock"),
                    *plugin.glob(".github/workflows/*.yml"),
                    plugin / "docs/v0.8/IDE_PAIR.json",
                    plugin / "docs/v0.8/RELEASE_GATES.json",
                ]
            )
        },
        files={p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(files)},
        tests={
            name: pytest_result(base / name)
            for name in (
                "linux/local.xml",
                "linux/drivers.xml",
                "windows.xml",
                "platform-skips.xml",
                "focused.xml",
                "compatibility.xml",
            )
        },
        preflight=read("release-preflight.json"),
        training=result,
        service_runs=service_runs,
        earlier_browser_failures=earlier_browser_failures,
        cases=cases,
        counts=dict(Counter(v["status"] for v in cases.values())),
        receipts_root=args.root.as_posix(),
        sha256=receipts,
    )
    (out / "ledger.json").write_text(
        json.dumps(matrix, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    notes = {
        "UI-01": "Eight direct routes in the extracted ZIP, including TLM pins, loaded with networking disabled in both browsers.",
        "UI-02": "Local drafts survived reopening. Another account could compare a conflicting change without uploading it.",
        "UI-03": "Local password rotation and separate TLS simulation passed. The default and previous password and old session were refused. WSS upgrade succeeded.",
        "UI-05": "16 keyboard, size, theme and native zoom combinations. Five surfaces per combination. No reported violations or overflow. Manual review items remain in the ledger.",
        "UI-06": "Checked synchronized time, timezone conversion and removal of inaccessible satellite scope in restored views.",
        "UI-07": "Independent tabs and direct session URLs worked in both browsers.",
        "CTRL-03": "Seat expiry and reuse passed over HTTP. Both browsers verified two distinct monitors and the full-capacity message.",
        "DSS-02": "DSS step, automatic clock, restart and stale-write checks passed. Both browsers followed SAT-B command and telemetry updates.",
        "RUN-06": "Notifications persisted and stayed distinct from answers and Resume. Both browsers retained warnings after pan, zoom, marking read and reloading.",
        "CTRL-08": "Both browsers opened past sessions and checked completed and aborted runs in history.",
        "RUN-01": "All 18 time, mode and presence combinations passed on the service and independently in each browser. Timing measures dispatch, excluding native startup.",
    }
    table = [
        "# Local scenario results",
        "",
        "See the [qualification report](README.md) for scope. The [ledger](ledger.json) includes the original expectations, earlier failures, browser results and hashes.",
        "",
        "| ID | Local result | Observation |",
        "| --- | --- | --- |",
    ]
    for key, c in cases.items():
        detail = c["services"][-1]["actual"] if c["services"] else ""
        if c["status"] == "PASS":
            detail = notes.get(key, detail)
        elif "remaining" in c:
            detail = c["remaining"]
        safe = str(detail).replace("|", "\\|").replace("\n", " ")
        table.append(f"| {key} | {c['status']} | {safe} |")
    (out / "cases.md").write_text("\n".join(table) + "\n", encoding="utf8")
    print(matrix["counts"])


if __name__ == "__main__":
    main()
