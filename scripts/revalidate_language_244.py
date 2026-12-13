"""Recheck a fresh renewal against the active SPELL allocation without installing it."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from install_language_244 import bindings
from qualify_language_244 import inventory, PDF_SHA256, INVENTORY_SHA256
from renew_language_244 import SPELL, digest, verified_sessions, write


def read(path):
    return json.loads(path.read_bytes())


def relocated(data, staged, active):
    """Match the installer's one permissible input path change, including its hash."""
    old, new = staged["report"], active["report"]
    if (
        new in data["inputs"]
        or staged["sha256"] != active["sha256"]
        or data["inputs"].get(old) != active["sha256"]
    ):
        raise ValueError("Invalid command report relocation")
    inputs = dict(data["inputs"])
    inputs[new] = inputs.pop(old)
    payload = (
        json.dumps({**data, "inputs": inputs}, indent=2, ensure_ascii=False) + "\n"
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def verify_set(path, coverage, manifest, checker):
    root = SPELL.resolve()
    index = manifest["reports"]
    allocation = bindings(coverage)
    if (
        set(allocation) != inventory()
        or len(index) != 47
        or manifest["accepted"] is not True
        or manifest["total"] != 47
        or manifest["renewed"] != 47
        or manifest["counts"] != {"QUALIFIED": 763}
    ):
        raise ValueError("Incomplete reference allocation")
    counts = Counter()
    for row in coverage["rows"]:
        for entry in row["evidence"].values():
            name = Path(entry["report"]).stem
            info = index[name]
            if (
                info["report"] != entry["report"]
                or info["sha256"] != entry["sha256"]
                or info["renewed"] is not True
                or path / (name + ".json") != root / info["report"]
            ):
                raise ValueError("Unexpected report binding for " + name)
            counts[name] += 1
    if counts != {k: r["bindings"] for k, r in index.items()}:
        raise ValueError("Reference binding totals differ")
    gate = checker.validate(read(root / "conformance/inventory.json"), coverage, root)
    if gate["accepted"] is not True or gate != read(path / "gate.json"):
        raise ValueError("The upstream conformance checker disagrees")
    return allocation, gate


def corruption_controls(checker, coverage, reports, inputs, gate):
    """Change one byte in each disposable report. Never write to the active checkout."""
    with TemporaryDirectory(prefix="spell244-") as temp:
        copy = Path(temp).resolve()
        files = inputs | {info["report"] for info in reports.values()}
        files.update({"conformance/inventory.json", "conformance/coverage.json"})
        for relative in files:
            source = (SPELL / relative).resolve(strict=True)
            destination = (copy / relative).resolve()
            if not source.is_relative_to(SPELL) or not destination.is_relative_to(copy):
                raise ValueError("External report or evidence input")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        inventory_data = read(copy / "conformance/inventory.json")
        if checker.validate(inventory_data, coverage, copy) != gate:
            raise ValueError("Isolated reference verification failed")
        rows = coverage["rows"]
        for name, report in reports.items():
            relative = report["report"]
            # Check this row first to avoid parsing every other large report
            # before hitting the deliberately changed input.
            index = next(
                i
                for i, row in enumerate(rows)
                if any(ref["report"] == relative for ref in row["evidence"].values())
            )
            ordered = dict(
                coverage, rows=[rows[index], *rows[:index], *rows[index + 1 :]]
            )
            path = copy / relative
            with path.open("ab") as stream:
                stream.write(b"\n")
            try:
                checker.validate(inventory_data, ordered, copy)
            except ValueError as exc:
                if str(exc) != "Evidence report hash mismatch: " + rows[index]["id"]:
                    raise
            else:
                raise ValueError("Changed evidence accepted for " + name)
            shutil.copyfile(SPELL / relative, path)
            report["altered_copy_rejected"] = True
        if checker.validate(inventory_data, coverage, copy) != gate:
            raise ValueError("The restored evidence no longer passes")


def compare(stage, sequence):
    if not __debug__:
        raise RuntimeError("Enable upstream assertions")
    root = SPELL.resolve()
    cf = root / "conformance"
    sys.path[:0] = [str(cf), str(root / "distribution")]
    import run_language_regressions as runner
    import check as checker

    stage = stage.resolve(strict=True)
    coverage = read(cf / "coverage.json")
    live = (
        (root / coverage["rows"][0]["evidence"]["positive"]["report"]).resolve().parent
    )
    if (
        stage.parent != root / ".qualification/language-renewals"
        or live.parent != cf / "evidence"
    ):
        raise ValueError("Use a separate staged renewal and installed allocation")
    rebuilt, current = [read(path / "renewal.json") for path in (stage, live)]
    if live.name != "v08-" + current["staged_manifest_sha256"][:16] or any(
        v != current[k] for k, v in rebuilt.items() if k != "reports"
    ):
        raise ValueError("Different reference subjects or suite provenance")
    raw, complete, failures = verified_sessions([sequence], rebuilt["image"], runner)
    if (
        failures
        or not complete
        or len(raw) != 61
        or digest(sequence) != rebuilt["complete_sequence_sha256"]
        or read(sequence)["source_commit"] != rebuilt["source_commit"]
        or {k: digest(file) for k, file in raw.items()} != rebuilt["verified_suites"]
    ):
        raise ValueError("Different native sequence or suite result")
    mapping, gate = verify_set(stage, read(stage / "coverage.json"), rebuilt, checker)
    if verify_set(live, coverage, current, checker) != (mapping, gate):
        raise ValueError("Requirement, dimension or check changed")
    reports = {}
    inputs = set()
    for name, new in sorted(rebuilt["reports"].items()):
        installed = current["reports"][name]
        if any(
            installed[k] != value
            for k, value in new.items()
            if k not in {"report", "sha256"}
        ):
            raise ValueError("Changed report metadata for " + name)
        data = read(root / new["report"])
        match = new["sha256"] == installed["sha256"]
        if not match and (
            name not in ("v05_command_complete", "v05_common_complete")
            or relocated(
                data,
                rebuilt["reports"]["command_display_composed"],
                current["reports"]["command_display_composed"],
            )
            != installed["sha256"]
        ):
            raise ValueError(
                "Rebuilt report differs from installed evidence for " + name
            )
        if data["runtime_image"] != rebuilt["image"]:
            raise ValueError("Mixed references to native runtime images")
        inputs.update(read(root / installed["report"])["inputs"])
        reports[name] = dict(
            report=installed["report"],
            installed_sha256=installed["sha256"],
            rebuilt_sha256=new["sha256"],
            byte_identical=match,
            bindings=new["bindings"],
            checked_inputs=len(data["inputs"]),
            suites=new["suites"],
        )
    corruption_controls(checker, coverage, reports, inputs, gate)
    return dict(
        utc=datetime.now(timezone.utc).isoformat(),
        gate=gate,
        manual_sha256=PDF_SHA256,
        inventory_sha256=INVENTORY_SHA256,
        active_coverage_sha256=digest(cf / "coverage.json"),
        image=current["image"],
        native_sequence_sha256=digest(sequence),
        suites=rebuilt["verified_suites"],
        native_checks=sum(x["raw"]["checks"] for x in read(sequence)["suites"]),
        verified_reports=len(reports),
        bindings=sum(r["bindings"] for r in reports.values()),
        unique_inputs=len(inputs),
        reports=reports,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", type=Path)
    cli.add_argument("sequence", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    result = compare(args.stage, args.sequence)
    write(args.output, result)
    print(
        result["verified_reports"],
        "reports,",
        result["bindings"],
        "bindings,",
        result["unique_inputs"],
        "distinct inputs,",
        result["native_checks"],
        "native checks",
    )
