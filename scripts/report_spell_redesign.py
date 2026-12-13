"""Collate the December portal campaign. Any absent, failed or partial phase stays open."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
from xml.etree import ElementTree

from qualify_redesign import CASES, CHECKS, ROOT

SPELL = ROOT.parent / "openbexi_spell_plugin"
REQUIRED_BROWSER = {
    "RUN-01",
    "UI-01",
    "UI-02",
    "UI-03",
    "UI-04",
    "UI-05",
    "UI-06",
    "UI-07",
    "RUN-06",
    "CTRL-03",
    "CTRL-08",
    "DSS-02",
}
GROUPS = {
    "services": (
        "NOT RUN",
        "ADM-02 RUN-07 CTRL-01 OPS-03",
        "Complete shared Listener partition, stale registration and alias races on the assembled pair.",
    ),
    "native_family": (
        "BLOCKED",
        "RUN-02 CTRL-06",
        "Restore installed native readiness. Pass both original 45 s and 300 s sanitizer checks, then both 3600 s runs with complete samples.",
    ),
    "compatibility": (
        "BLOCKED",
        "RUN-09 DEV-03",
        "Restore missing fixtures and resolve limits, ranging, memory and scheduled commands. Verify all four dimensions for all 763 IDs on the installed pair.",
    ),
    "driver_faults": (
        "BLOCKED",
        "DSS-01 DSS-03 RUN-05",
        "Repeat original concurrent 2 s and 3 s delivery, blocked writes, handoff and 1.5 s heartbeat checks on the delivered driver.",
    ),
    "ide_browser": (
        "BLOCKED",
        "UI-01 UI-05 CTRL-08",
        "Close browser gaps and platform skips. Verify installed desktop and IntelliJ IDEA and PyCharm project-level Run and Debug.",
    ),
    "compose": (
        "NOT RUN",
        "OPS-01 OPS-03 CTRL-07",
        "Complete witness loss, disk-full, egress, clean and retained restore, reconciliation and rollback trials.",
    ),
    "kubernetes": (
        "BLOCKED",
        "OPS-01 OPS-03",
        "Provision representative independent nodes, storage and enforced NetworkPolicy. Exercise node loss, drain, upgrade and rollback.",
    ),
    "recovery": (
        "BLOCKED",
        "RUN-07 CTRL-05 CTRL-07 OPS-01",
        "Restore on an independent host. Fence the old authority and reconcile native operations without duplicate execution.",
    ),
    "security": (
        "BLOCKED",
        "UI-03 UI-04 ADM-01",
        "Obtain independent security review and advisory decisions, including the browser, privilege boundaries and dependencies.",
    ),
    "ci": (
        "FAIL",
        "OPS-02",
        "Pass the full Linux foundation within 600 s, pin the final pair, and pass all required hosted jobs.",
    ),
    "packaging": (
        "BLOCKED",
        "UI-01 OPS-02",
        "Verify clean paired images, provenance, licenses, installations, upgrade and rollback and checksums of authorized downloads.",
    ),
}


def read(file):
    return json.loads(file.read_text(encoding="utf-8-sig"))


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def head(repo):
    return subprocess.check_output(
        [
            "git",
            "-c",
            "safe.directory=" + repo.as_posix(),
            "-C",
            str(repo),
            "rev-parse",
            "HEAD",
        ],
        text=True,
    ).strip()


def suites(root):
    records = {}
    for f in sorted(root.glob("*.xml")):
        suite = ElementTree.parse(f).find("testsuite")
        attrs = suite.attrib
        faults = {}
        for tc in suite.iter("testcase"):
            for reason in ("failure", "error", "skipped"):
                x = tc.find(reason)
                if x is not None:
                    faults[tc.get("classname") + "." + tc.get("name")] = [
                        reason,
                        x.get("message", "")[:160],
                    ]
        log = f.with_suffix(".log")
        tail = (
            log.read_text(encoding="utf8", errors="replace").splitlines()[-1]
            if log.exists()
            else None
        )
        records[f.name] = {
            **attrs,
            "sha256": sha(f),
            "pytest_summary": tail,
            "exceptions": faults,
        }
    return records


def extract(root, chosen, web):
    # Prefer the last *selected* phase, regardless of its status. Never search for passes.
    include = {key: dict(spec) for key, spec in CASES.items()}
    attempts = {}
    for f in sorted(root.glob("*/results.json")):
        suite = f.parent.name
        dataset = read(f)
        trace = f.with_name("events.jsonl")
        if not trace.exists():
            continue
        lines = [
            json.loads(line) for line in trace.read_text(encoding="utf8").splitlines()
        ]
        setup = lines[0]
        cmd = "python scripts/qualify_redesign.py --project {} --port {} --output .qualification/redesign-v08/{} --cases {}".format(
            setup.get("project"),
            setup.get("base", "").split(":")[-1],
            suite,
            " ".join(setup.get("tests", list(dataset))),
        )
        attempts[suite] = dict(
            setup=setup,
            command=cmd,
            results_sha256=sha(f),
            events_sha256=sha(trace),
            outcomes={k: v["status"] for k, v in dataset.items()},
            failures={
                k: str(v.get("actual", ""))[:175]
                for k, v in dataset.items()
                if v["status"] == "FAIL"
            },
        )
    for suite in chosen:
        folder = root / suite
        actions = [
            json.loads(x)
            for x in (folder / "events.jsonl").read_text(encoding="utf8").splitlines()
        ]
        for k, v in read(folder / "results.json").items():
            rows = [(i + 1, a) for i, a in enumerate(actions) if a["case"] == k]
            if k not in include:
                raise ValueError(k)
            refs = {}
            for n, a in rows:
                identifier = a.get("booking") or a.get("id")
                if not identifier or not isinstance(identifier, str):
                    continue
                rec = refs.setdefault(identifier, {})
                if a.get("execution"):
                    rec["execution"] = a["execution"]
                if a.get("request"):
                    rec["revision"] = a["request"].get("revision_id")
                if a.get("actor") and a["actor"] not in rec.setdefault("actors", []):
                    rec["actors"].append(a["actor"])
                if a.get("dispatch"):
                    rec["dispatch_delay_ms"] = a["dispatch"] - a["start"]
                    if a.get("actual_start"):
                        rec["observed_start_minus_dispatch_ms"] = (
                            a["actual_start"] - a["dispatch"]
                        )
                report = folder / (identifier + ".json")
                if report.exists() and "report_sha256" not in rec:
                    obj = read(report)
                    rec.update(
                        report_sha256=sha(report),
                        execution=obj["booking"]["execution_id"],
                        revision=obj["booking"]["source_revision"],
                        terminal=obj["booking"]["state"],
                        operation_ids=[c["id"] for c in obj["commands"]],
                        event_ids=[e["seq"] for e in obj["events"]],
                    )
            include[k]["service"] = {
                key: v[key]
                for key in (
                    "status",
                    "seed",
                    "started",
                    "finished",
                    "actual",
                    "remaining",
                    "setup",
                    "cleanup",
                )
            }
            include[k]["service"].update(
                suite=suite,
                receipt=suite + "/results.json",
                trace=suite + "/events.jsonl",
                lines=[n for n, a in rows],
                bookings=refs,
                measurements=[
                    a
                    for n, a in rows
                    if "winners" in a
                    or "operation" in a
                    or "notice" in a
                    or "offset_ms" in a
                ],
            )
    for f in sorted(root.glob("*/browser.json")):
        data = read(f)
        attempts[f.parent.name] = dict(
            command="node scripts/qualify_redesign_browser.cjs .qualification/redesign-v08/"
            + f.parent.name
            + (" --presence" if f.parent.name.startswith("presence") else ""),
            browser_sha256=sha(f),
            outcomes={a["browser"] + "/" + a["id"]: a["result"] for a in data},
            failures={
                a["browser"] + "/" + a["id"]: a.get("error", "")[:180]
                for a in data
                if a["result"] == "FAIL"
            },
        )
    for phase in web:
        for record in read(root / phase / "browser.json"):
            item = include[record["id"]]
            item.setdefault("browser", {})[record["browser"]] = dict(
                record,
                receipt=phase + "/browser.json",
                setup="Clean isolated browser context, file URLs and 127.0.0.1:19446. Profile closed after suite.",
            )
    for key, item in include.items():
        checks = []
        if key in CHECKS:
            checks.append(item.get("service", {}).get("status", "NOT RUN"))
        if key in REQUIRED_BROWSER:
            for channel in ("msedge", "chrome"):
                checks.append(
                    item.get("browser", {}).get(channel, {}).get("result", "NOT RUN")
                )
        if not checks:
            raise ValueError(key)
        item["status"] = next(
            s for s in ("FAIL", "NOT RUN", "BLOCKED", "PASS") if s in checks
        )
    return include, attempts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--root", type=Path, default=ROOT / ".qualification" / "redesign-v08"
    )
    cli.add_argument(
        "--out",
        type=Path,
        default=ROOT / "docs" / "evidence" / "spell-redesign-20261212",
    )
    cli.add_argument(
        "--service",
        nargs="+",
        default=["candidate", "alerts", "alerts2", "race1", "timing"],
    )
    cli.add_argument("--web", nargs="+", default=["browserCandidate", "presence"])
    args = cli.parse_args()
    base = args.root
    previous = SPELL / "docs/v0.8/RELEASE_GATES.json"
    old = read(previous)
    cases, attempts = extract(base, args.service, args.web)
    groups = {
        k: dict(
            status=status,
            local_receipts=ids.split(),
            next_action=next_action,
            prior_candidate=old["gates"][k]["status"],
        )
        for k, (status, ids, next_action) in GROUPS.items()
    }
    files = [
        *ROOT.glob("*.lock"),
        *ROOT.glob("src/openbexi_portal/**/*.py"),
        *ROOT.glob("src/openbexi_portal/web/*"),
        ROOT / "src/openbexi_portal/executor_session.py",
        ROOT / "src/openbexi_portal/executor_dta.py",
        ROOT / "scripts/portal_compose.py",
        ROOT / "scripts/qualify_portal_recovery.py",
        ROOT / "tests/test_portal_recovery.py",
        *ROOT.glob("scripts/*redesign*.py"),
        ROOT / "scripts/qualify_redesign_browser.cjs",
        ROOT / "scripts/qualify_redesign_foundation.ps1",
        ROOT / "scripts/package_spell_offline.py",
        ROOT / "tests/test_portal_redesign.py",
        ROOT / "pyproject.toml",
        *ROOT.glob("scripts/qualify_spell_portal*.py"),
        *SPELL.glob("server/requirements*.lock"),
        *SPELL.glob(".github/workflows/*.yml"),
        previous,
        ROOT / "prompts/spell-v0.8-portal-redesign-and-qualification.md",
    ]
    wheel = next((base / "wheels-final").glob("*.whl"))
    archive = ROOT / "dist/SPELL-portal-offline-v0.8.zip"
    counts = Counter(v["status"] for v in cases.values())
    payload = dict(
        release="0.8.0",
        decision="HOLD",
        scope="Local simulation. Uncommitted sources overlay installed images. No immutable final pair.",
        collected_utc=datetime.now(timezone.utc).isoformat(),
        host=read(base / "platform.json"),
        test_python=platform.python_version(),
        repositories={p.name: head(p) for p in (ROOT, SPELL)},
        image_baseline=old["browser_portal_candidate"]["subjects"],
        file_sha256={
            f.relative_to(ROOT.parent).as_posix(): sha(f) for f in sorted(files)
        },
        artifacts={f.name: sha(f) for f in (wheel, archive)},
        receipts_root=".qualification/redesign-v08",
        deployment=read(base / "deployment.json"),
        publication_preflight=read(base / "release-preflight.json"),
        pytest=suites(base),
        cases=cases,
        counts=counts,
        groups=groups,
        selection=dict(ordered_service_phases=args.service, browser=args.web),
        attempts=attempts,
    )
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "ledger.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    lines = [
        "# Local simulator case results",
        "",
        "The [ledger](ledger.json) contains the requested triggers, acceptance conditions, phase results and receipt locations. Each ID counts once. A missing required phase prevents a pass.",
        "",
        "| ID | Result | Evidence and remaining work |",
        "| --- | --- | --- |",
    ]
    for k, v in cases.items():
        api = v.get("service", {})
        browser = v.get("browser", {})
        actual = api.get("actual", "")
        if browser:
            actual += (
                " " + " · ".join(f"{k} {r['result']}" for k, r in browser.items()) + "."
            )
            if not api:
                actual += " " + v["trigger"]
        remaining = list(
            dict.fromkeys(
                x["remaining"] for x in [api, *browser.values()] if x.get("remaining")
            )
        )
        text = (
            " ".join([str(actual), *remaining])
            .strip()
            .replace("|", "\\|")
            .replace("\n", " ")
        )
        lines.append(f"| {k} | {v['status']} | {text} |")
    (args.out / "cases.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print(counts)
    print({k: v["status"] for k, v in cases.items() if v["status"] != "PASS"})


if __name__ == "__main__":
    main()
