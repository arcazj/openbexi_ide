"""Verify complete portal coverage and independently check the reference allocation."""

import argparse
import csv
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from uuid import UUID

from qualify_language_244 import (
    CASES,
    EXTRA,
    IDE,
    build_suites,
    verify_effects,
    SPELL,
    INVENTORY_SHA256,
    PDF_SHA256,
    inventory,
    portal_modules,
    sha,
)
from openbexi_portal.language import validate_source
from language_244_extension import TEST_CHILD


DIMENSIONS = {"positive", "boundary", "failure", "recovery"}


def audit_inputs(root, identifiers):
    """Collect every changed input even when the upstream checker stops at the first."""
    root = root.resolve()
    hashes = {}
    reports = {}
    affected = defaultdict(set)

    def digest(relative):
        location = (root / relative).resolve()
        if not location.is_relative_to(root):
            raise ValueError("External evidence path")
        if location not in hashes:
            if not location.is_file():
                return None
            with location.open("rb") as f:
                hashes[location] = hashlib.file_digest(f, "sha256").hexdigest()
        return hashes[location]

    coverage = json.loads((root / "conformance/coverage.json").read_bytes())
    if coverage["inventory_sha256"] != digest("conformance/inventory.json"):
        raise ValueError("Allocation does not match the inventory")
    rows = coverage["rows"]
    if len(rows) != len(identifiers) or {r["id"] for r in rows} != identifiers:
        raise ValueError("Incomplete or duplicate allocation")
    for row in rows:
        refs = row.get("evidence", {})
        if row.get("status") != "QUALIFIED" or set(refs) != DIMENSIONS:
            affected[row["id"]].add("missing evidence")
        for ref in refs.values():
            path = ref["report"]
            if digest(path) != ref["sha256"]:
                affected[row["id"]].add(path)
                continue
            if path not in reports:
                data = json.loads((root / path).read_bytes())
                inputs = data["inputs"]
                if not inputs or not data.get("runtime_image"):
                    raise ValueError("Missing evidence identity in " + path)
                reports[path] = sorted(k for k, v in inputs.items() if digest(k) != v)
            if reports[path]:
                affected[row["id"]].add(path)
    return dict(
        reports=len(reports),
        changed_reports={k: v for k, v in reports.items() if v},
        affected_items={k: sorted(v) for k, v in sorted(affected.items())},
        affected_count=len(affected),
    )


def verify_library(folder, pins):
    """Tie the overriding revision to the isolated test used for its approval."""
    booking_id = str(UUID(pins["test_booking"]))
    if pins != json.loads((folder / "test-library.json").read_bytes()):
        raise ValueError("Changed child approval record")
    trial = json.loads((folder / (booking_id + ".json")).read_bytes())
    booking = trial["booking"]
    if (
        booking["id"] != booking_id
        or booking["execution_id"] != pins["test_run"]
        or booking["source_revision"] != pins["local"]
        or booking["procedure"] != "pass_report"
        or booking["test"] is not True
        or booking["destination"] != "test-dss-a"
        or booking["state"] != "FINISHED"
        or trial["source"] != TEST_CHILD
        or trial["commands"]
        or "standalone validation" not in trial["report"]
        or sum(e["kind"] == "Dispatched" for e in trial["events"]) != 1
    ):
        raise ValueError("Child approval has no matching successful test")


def verify_run(folder, additional=()):
    """Check each observation once. Never combine different builds or duplicate attempts."""
    cases = {**CASES, **build_suites(SPELL), **EXTRA}
    results = {}
    subject = None
    utc = ""
    origins = {}
    for path in (folder, *additional):
        record = json.loads((path / "language.json").read_bytes())
        if (
            record.get("manual_sha256") != PDF_SHA256
            or record.get("inventory_sha256") != INVENTORY_SHA256
            or results.keys() & record["results"].keys()
            or (subject is not None and record.get("subject") != subject)
        ):
            raise ValueError("Mismatched run metadata or duplicate procedures")
        subject = record.get("subject", {})
        results.update(record["results"])
        origins.update(dict.fromkeys(record["results"], path))
        utc = max(utc, record["utc"]) if "utc" in record else ""
    if set(results) != set(cases) or not subject or not utc:
        raise ValueError(
            "A full run against the pinned manual and inventory is required"
        )
    from portal_compose import WORKER, GATEWAY
    from portal_driver import fingerprint

    tree = IDE / ".session/spell-driver" / subject["driver"]
    if (
        subject["images"] != [GATEWAY, WORKER, GATEWAY]
        or not tree.resolve().is_relative_to((IDE / ".session/spell-driver").resolve())
        or not tree.is_dir()
        or fingerprint(tree) != subject["driver"]
        or subject["modules"] != portal_modules()
    ):
        raise ValueError("Recorded build differs from the local candidate")
    executions = set()
    bookings = set()
    operations = set()
    probes = defaultdict(list)
    for name, case in cases.items():
        data = results[name]
        expected_items = ["CMP-LRM244-" + item for item in case.items]
        if (
            data.get("passed") is not True
            or data["expected"] != case.expected
            or data["section"] != case.section
            or data["pages"] != case.pages
            or data.get("state") != case.expected
            or data["source_sha256"] != sha(case.source.encode())
            or data["executed_source_sha256"]
            != sha(validate_source(case.source).encode())
            or data["items"] != expected_items
            or data["execution"] in executions
            or operations.intersection(data.get("operations", []))
        ):
            raise ValueError("Failed or stale procedure result for " + name)
        executions.add(data["execution"])
        operations.update(data.get("operations", []))
        detail = json.loads((origins[name] / (name + ".json")).read_bytes())

        verify_effects(case, detail)
        if getattr(case, "children", ()):
            verify_library(origins[name], detail["test_library"])
        booking = detail["booking"]
        dispatches = [e for e in detail["events"] if e["kind"] == "Dispatched"]
        if (
            detail["source"] != case.source
            or data.get("operations", []) != [r["id"] for r in detail["commands"]]
            or booking["id"] in bookings
            or booking["satellite"] != "SAT-A"
            or booking["test"] is not True
            or booking["destination"] != "test-dss-a"
            or booking["state"] != case.expected
            or booking["phase"] != case.expected
            or not booking["start"] <= booking["dispatched"] <= booking["latest"]
            or booking["latest"] - booking["start"] != 15000
            or booking["execution_id"] != data["execution"]
            or booking["source_revision"] != data["revision"]
            or len(dispatches) != 1
            or dispatches[0]["booking"] != booking["id"]
            or dispatches[0]["detail"] != data["execution"]
            or sha(detail["report"].encode()) != data["report_sha256"]
        ):
            raise ValueError("The execution evidence differs for " + name)
        bookings.add(booking["id"])
        for item in expected_items:
            probes[item].append(name)
    return utc, dict(probes)


def verify_adapter(folder, reference, images, client_digest):
    """Check the delivered worker independently of the language reference image."""
    record = json.loads((folder / "attempt.json").read_bytes())
    raw = (folder / "raw/checks.json").read_bytes()
    cases = json.loads(raw)
    if (
        record["process_verified"] is not True
        or record["authoritative_native_status"] != "FINISHED"
        or [record["server_image"], record["worker_image"], record["server_image"]]
        != images
        or record["ide_client_sha256"] != client_digest
        or record["snapshot_sha256"] != reference["procedure_source"]
        or record["output_sha256"] != sha(raw)
        or record["observed_checks"] != len(cases)
        or len(cases) != 4
        or cases.keys() != reference["cases"].keys()
    ):
        raise ValueError("Incomplete adapter run or mismatched runtime")
    failures = {}
    for name, row in cases.items():
        if sha(row["source"].encode()) != reference["cases"][name]["original_source"]:
            raise ValueError("Changed adapter case " + name)
        if row["passed"] is not True:
            failures[name] = row.get("error", "No successful verdict")
    if record["passing_checks"] != len(cases) - len(failures) or record[
        "passed"
    ] is not (not failures):
        raise ValueError("Adapter summary disagrees with individual observations")
    return dict(
        execution=record["execution_id"],
        checks_sha256=sha(raw),
        total=len(cases),
        passed=record["passing_checks"],
        failures=failures,
    )


def matrix(folder, probes, evidence):
    packages = defaultdict(lambda: dict(items=0, probed=0, stale=0))
    rows = json.loads((SPELL / "conformance/inventory.json").read_bytes())["rows"]
    with (folder / "requirements.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "Requirement",
                "Package",
                "Pages",
                "Kind",
                "Portal procedures",
                "Portal observation",
                "Reference evidence inputs",
            ]
        )
        for row in sorted(rows, key=lambda r: (r["package"], r["id"])):
            key = row["id"]
            hits = probes.get(key, [])
            group = packages[row["package"]]
            stale = key in evidence["affected_items"]
            group["items"] += 1
            group["probed"] += bool(hits)
            group["stale"] += stale
            label = "Probed" if hits else "No separate portal probe"
            if hits == ["lrm_child_arguments"]:
                label = "Invalid arguments only"
            elif any(x.startswith("lrm_suite_") for x in hits):
                label = "Four dimensions exercised"
                if key.endswith(("HAS-KEY", "INTEGER-OCTAL", "LEGACY-NOT-EQUAL")):
                    label = "Migration suite plus native source or database test"
            writer.writerow(
                [
                    key,
                    row["package"],
                    row["pages"],
                    row["kind"],
                    " ".join(hits),
                    label,
                    "Stale or incomplete" if stale else "Hashes verified",
                ]
            )
    return dict(packages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Complete output of qualify_language_244.py"
    )
    parser.add_argument(
        "--adapter",
        type=Path,
        help="Also require the four preserved checks on this portal's delivered worker",
    )
    parser.add_argument(
        "--additional",
        type=Path,
        action="append",
        default=[],
        help="Disjoint procedures on the identical candidate, with original execution records",
    )
    args = parser.parse_args()
    identifiers = inventory()
    if not __debug__:
        parser.error("Run with assertions enabled")
    utc, probes = verify_run(args.directory, args.additional)
    evidence = audit_inputs(SPELL, identifiers)
    adapter = None
    if args.adapter:
        reference = (
            SPELL
            / "docs/v0.8/evidence/browser-portal-20261212/native-compatibility.json"
        )
        subject = json.loads((args.directory / "language.json").read_bytes())["subject"]
        adapter = verify_adapter(
            args.adapter,
            json.loads(reference.read_bytes()),
            subject["images"],
            sha((IDE / "src/openbexi_runtime/spell_server_client.py").read_bytes()),
        )
    packages = matrix(args.directory, probes, evidence)
    count = len(CASES) + len(EXTRA) + len(build_suites(SPELL))
    # Run the project's own dependency and dimension checker unchanged.
    check = subprocess.run(
        [sys.executable, str(SPELL / "conformance/check.py")],
        cwd=SPELL,
        capture_output=True,
        text=True,
        timeout=240,
    )
    accepted = (
        check.returncode == 0 and json.loads(check.stdout).get("accepted") is True
    )
    findings = dict(
        utc=utc,
        manual_sha256=PDF_SHA256,
        inventory_sha256=INVENTORY_SHA256,
        inventory_size=len(identifiers),
        procedures=count,
        probed_items=len(probes),
        packages=packages,
        probes=probes,
        full_portal_probe_coverage=set(probes) == identifiers,
        unprobed=sorted(identifiers - set(probes)),
        upstream_accepted=accepted,
        delivered_adapter=adapter,
        upstream_error=check.stderr.strip().splitlines()[-1:]
        if check.returncode
        else [],
        **evidence,
    )
    (args.directory / "allocation.json").write_text(
        json.dumps(findings, indent=2) + "\n", encoding="utf8"
    )
    print(
        f"{count} native procedures, {len(probes)}/{len(identifiers)} items probed, "
        f"{len(evidence['changed_reports'])}/{evidence['reports']} reports with changed inputs, "
        f"upstream accepted={accepted}"
    )
    if adapter:
        print(f"Delivered adapter passed {adapter['passed']} of {adapter['total']}")
    return int(
        not accepted
        or not findings["full_portal_probe_coverage"]
        or evidence["reports"] != 47
        or bool(evidence["affected_items"])
        or bool(adapter and adapter["failures"])
    )


if __name__ == "__main__":
    raise SystemExit(main())
