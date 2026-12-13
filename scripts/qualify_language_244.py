"""Run native 2.4.4 probes against an isolated Docker project and verify the evidence."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

import qualify_redesign as q

IDE = Path(__file__).resolve().parents[1]
SPELL = IDE.parent / "openbexi_spell_plugin"
sys.path.insert(0, str(IDE / "src"))
from openbexi_portal.language_cases import CASES as CATALOG  # noqa: E402
from openbexi_portal.language import executable_source  # noqa: E402
from language_244_suites import EXTRA, PLAN_CASES, build_suites, repair_files  # noqa: E402
from language_244_extension import (  # noqa: E402
    interact,
    sample_clock,
    verify_interactions,
    test_library,
)

CASES = dict(CATALOG)

PDF_SHA256 = "ed13fae748997a48d6930ac40a30fb31f8b54119be0005a0431a1920613801c3"
INVENTORY_SHA256 = "18a022c53f36064d05f934adb1d1e2e2944eb6ce6560ae3973b5bacf3b4b62fa"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def portal_modules():
    """Include bundled procedure sources and keep nested module names distinct."""
    root = IDE / "src/openbexi_portal"
    return {
        file.relative_to(root).as_posix(): sha(file.read_bytes())
        for file in sorted(root.rglob("*.py"))
    }


def subject(project):
    """Bind results to the active Docker images, checked driver and worker source."""
    from portal_driver import fingerprint
    from portal_compose import WORKER, GATEWAY

    prefix = project + "-"
    images = subprocess.check_output(
        [
            "docker",
            "inspect",
            "--format",
            "{{.Image}}",
            prefix + "portal-1",
            prefix + "worker-0-1",
            prefix + "test-dss-a-1",
        ],
        text=True,
    ).splitlines()
    if images != [GATEWAY, WORKER, GATEWAY]:
        raise ValueError("Unexpected qualification images")
    driver = subprocess.check_output(
        ["docker", "exec", prefix + "portal-1", "printenv", "SPELL_GENERIC_DRIVER"],
        text=True,
    ).strip()
    if (
        not re.fullmatch("[0-9a-f]{64}", driver)
        or fingerprint(IDE / ".session/spell-driver" / driver) != driver
    ):
        raise ValueError("Missing or changed integrated simulator driver")
    return dict(
        images=images,
        driver=driver,
        modules=portal_modules(),
    )


def inventory():
    pdf = SPELL / "docs/reference/SPELL - Language Reference - 2.4.4.pdf"
    original = SPELL / "conformance/inventory.json"
    if (
        sha(pdf.read_bytes()) != PDF_SHA256
        or sha(original.read_bytes()) != INVENTORY_SHA256
    ):
        raise ValueError("Language reference or requirement inventory changed")
    rows = json.loads(original.read_bytes())["rows"]
    ids = {row["id"] for row in rows}
    if len(ids) != 763 or len(rows) != 763:
        raise ValueError("Incomplete reference")
    for case in CASES.values():
        if not {"CMP-LRM244-" + key for key in case.items} <= ids:
            raise ValueError(case.items)
    return ids


STAGES = (
    ("TRANSPORT", "ACCEPTED"),
    ("LOADING", "LOADED"),
    ("RELEASE", "RELEASED"),
    ("ACKNOWLEDGEMENT", "ACKNOWLEDGED"),
    ("ONBOARD_EXECUTION", "SUCCEEDED"),
)


def verify_effects(case, detail):
    """Compare the ordered effects to the test plan, never to what the run requested."""
    commands = detail["commands"]
    booking = detail["booking"]
    if tuple(row["command"] for row in commands) != case.commands:
        raise ValueError("Unexpected command count or order")
    if not all(marker in detail["report"] for marker in case.markers):
        raise ValueError("Missing native procedure evidence")
    verify_interactions(case, detail)
    if any(marker.startswith("Child ") for marker in case.markers):
        records = re.findall(
            r"^Child (\w+)#(\d+) @ ([0-9a-f]{40}) (FINISHED|ERROR|ABORTED)$",
            detail["report"],
            re.MULTILINE,
        )
        events = [
            e["detail"] for e in detail["events"] if e["kind"] == "Child revision"
        ]
        if (
            not records
            or [name + " @ " + revision for name, _, revision, _ in records] != events
            or any(int(number) != i for i, (_, number, _, _) in enumerate(records, 1))
            or detail["report"].count("\tCHILD\tSTART\t") != len(records)
        ):
            raise ValueError(
                "Child revision or launch count differs from the native trace"
            )
        if (
            case == EXTRA["lrm_child_exec"]
            and "\t{'A': 1, 'B': 2}\t" not in detail["report"]
        ):
            raise ValueError("Missing native argument transfer")
    seen = set()
    plans = getattr(case, "plans", ())
    if plans and len(plans) != len(commands):
        raise ValueError("Unmatched command plan")
    for index, row in enumerate(commands):
        operation = row["id"]
        receipt = json.loads(row["receipt"])
        chain = receipt["receipts"]
        probe = next((PLAN_CASES[k] for k in PLAN_CASES if case == EXTRA[k]), None)
        if plans:
            probe = plans[index]
        if probe and (plans or row == commands[-1]):
            from openbexi_portal.command_plan import verified

            mode, names, load = probe
            members = [dict(name=name, load_only=load) for name in names]
            if (
                operation in seen
                or row["booking"] != booking["id"]
                or row["execution"] != booking["execution_id"]
                or row["sat"] != "SAT-A"
                or row["dss"] != "test-dss-a"
                or row["result"] != "SUCCEEDED"
                or not verified(
                    receipt,
                    operation,
                    mode,
                    members,
                    booking["execution_id"],
                    booking["procedure"],
                )
            ):
                raise ValueError("Invalid native command plan receipts")
            seen.add(operation)
            continue
        if (
            operation in seen
            or row["booking"] != booking["id"]
            or row["execution"] != booking["execution_id"]
            or row["sat"] != "SAT-A"
            or row["dss"] != "test-dss-a"
            or row["result"] != "SUCCEEDED"
            or receipt["outcome"] != "SUCCEEDED"
            or receipt["operation_id"] != operation
            or receipt["command_name"] != row["command"]
            or tuple((r["stage"], r["outcome"]) for r in chain) != STAGES
            or any(
                r["operation_id"] != operation
                or r["command_name"] != row["command"]
                or r["satellite_id"] != "GENERIC"
                for r in chain
            )
            or len(
                {
                    (
                        r["scenario_id"],
                        r["satellite_epoch"],
                        r["command_digest"],
                        r["database_digest"],
                    )
                    for r in chain
                }
            )
            != 1
        ):
            raise ValueError("Invalid simulator command receipt chain")
        seen.add(operation)


def exercise(name, case):
    q.current = name
    q.ready()
    library = test_library(q) if getattr(case, "children", ()) else None
    rev = q.draft(name, case.source, mode="automatic")
    # Slot recycling is asynchronous. A cold-start allowance belongs only to
    # the test booking. The procedure's own deadlines remain unchanged.
    run = q.book(
        rev,
        test=True,
        mode="delay",
        time=0,
        tolerance=15000,
        duration=240000 if name.startswith("lrm_suite_") else 90000,
    )
    assert run["destination"] == "test-dss-a" and run["test"]
    assert run["latest"] - run["start"] == 15000, "Missing qualification start window"
    if name == "lrm_suite_files":
        repair_files(q, run)
    if getattr(case, "actions", ()):
        interact(q, run, case)
    if name in ("lrm_pause", "lrm_child_manual"):
        current = q.wait(run, "PAUSED", timeout=20)
        assert current["alert"] == "Resume required"
        q.admin.op(q.admin.op(current, "bind"), "run")
    if case.answer is not None:
        current = q.wait(run, "PROMPT", timeout=20)
        bound = q.admin.op(current, "bind")
        q.admin.op(bound, "answer", answer=case.answer)
    item = q.wait(
        run,
        "FINISHED",
        "ABORTED",
        "ERROR",
        "Uncertain",
        timeout=220 if name.startswith("lrm_suite_") else 60,
    )
    if item["state"] == "Uncertain":
        raise RuntimeError(
            f"Uncertain native result for {run['id']}. {item.get('reason')}"
        )
    detail = q.admin("detail", id=run["id"])
    if library:
        detail["test_library"] = library
    report = detail["report"]
    (q.output / (name + ".json")).write_text(
        json.dumps(detail, indent=2), encoding="utf8"
    )
    assert detail["source"] == case.source and item["source_revision"] == rev["id"]
    verify_effects(case, detail)
    assert sum(e["kind"] == "Dispatched" for e in detail["events"]) == 1
    assert item["state"] == case.expected and case.expected in report, (
        item["state"],
        item.get("reason"),
        report[-380:],
    )
    if case.answer is not None:
        assert any(e["kind"] == "PROMPT" for e in detail["events"])
    if name == "lrm_display":
        assert "LRM244 warning" in report
    if name == "lrm_steps":
        assert "LRM244 begin" in report and "LRM244 end" in report
    if name == "lrm_jump":
        assert "LRM244 destination" in report and "Unable to jump" not in report
    if name == "lrm_pause":
        before, after = report.split("LRM244 before pause")
        assert "PAUSED" in before and "PAUSED" in after
        assert (
            after.index("PAUSED")
            < after.index("RUNNING")
            < after.index("LRM244 after resume")
        )
    if name == "lrm_failure":
        assert "LRM244 deliberate rejection" in report
    return dict(
        execution=item["execution_id"],
        revision=rev["id"],
        state=item["state"],
        operations=[c["id"] for c in detail["commands"]],
        report_sha256=sha(report.encode()),
    )


def main():
    # Existing child examples use the shared catalog. Install the approved
    # short-name override only after those examples have finished.
    suites = build_suites(SPELL)
    CASES.update({k: v for k, v in suites.items() if k.startswith("lrm_suite_")})
    CASES.update(EXTRA)
    CASES.update({k: v for k, v in suites.items() if not k.startswith("lrm_suite_")})
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="spell-redesign-closure")
    parser.add_argument("--port", default=19478, type=int)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cases", nargs="+", choices=list(CASES), default=list(CASES))
    args = parser.parse_args()
    if len(set(args.cases)) != len(args.cases):
        parser.error("Run each procedure once per evidence directory")
    if (
        not __debug__
        or not re.fullmatch(
            r"spell-redesign-((qa|check)[a-z0-9-]*|closure)", args.project
        )
        or args.port in (19443, 19444)
    ):
        parser.error("Use an isolated test project and enable assertions")
    q.base = f"http://127.0.0.1:{args.port}"
    q.project = args.project
    assert f"127.0.0.1:{args.port}" in q.docker_port(q.project).split()
    ids = inventory()
    build = subject(q.project)
    q.output = args.output
    q.output.mkdir(parents=True, exist_ok=False)
    q.seed = secrets.token_hex(3)
    q.current = "language-readiness"
    q.admin = q.Client()
    q.eventually(
        lambda: q.admin("dss", sat="SAT-A", test=True)["destination"] == "test-dss-a"
    )
    results = {}
    for name in args.cases:
        case = CASES[name]
        result = dict(
            section=case.section,
            pages=case.pages,
            items=["CMP-LRM244-" + i for i in case.items],
            expected=case.expected,
            source_sha256=sha(case.source.encode()),
            executed_source_sha256=sha(executable_source(case.source).encode()),
        )
        results[name] = result
        start = time.monotonic()
        try:
            with sample_clock(q, case):
                result.update(exercise(name, case))
            result.update(passed=True)
        except Exception as exc:
            result.update(passed=False, reason=f"{type(exc).__name__}: {exc}"[:500])
        result.update(elapsed=round(time.monotonic() - start, 3))
        print(name, result.get("state", result.get("reason", "")), flush=True)
        (q.output / "language.json").write_text(
            json.dumps(
                dict(
                    utc=q.utc(),
                    subject=build,
                    manual_sha256=PDF_SHA256,
                    inventory_sha256=INVENTORY_SHA256,
                    inherited_items=len(ids),
                    full_compliance=False,
                    results=results,
                ),
                indent=2,
            )
            + "\n",
            encoding="utf8",
        )
        if not result["passed"] and any(
            b["state"] == "Uncertain" and b["test"] and b["procedure"] == name + q.seed
            for b in q.state()["bookings"]
        ):
            break
    if subject(q.project) != build:
        raise ValueError("The candidate changed during the run")
    return int(any(not case["passed"] for case in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
