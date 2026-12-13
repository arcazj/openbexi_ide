"""Install a completely verified renewal in the paired conformance checkout.

Keep old reports intact. Only the active allocation is replaced and only after
the unmodified upstream checker has validated both the staged and final paths.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import uuid

from renew_language_244 import SPELL, INVENTORY_SHA256, PDF_SHA256, digest, write


def bindings(coverage):
    result = {}
    for row in coverage["rows"]:
        if row["id"] in result or row["status"] != "QUALIFIED":
            raise ValueError("Missing or duplicate requirement")
        result[row["id"]] = {
            dimension: (Path(value["report"]).name, value["check"])
            for dimension, value in row["evidence"].items()
        }
    if len(result) != 763 or any(
        set(v) != {"positive", "boundary", "failure", "recovery"}
        for v in result.values()
    ):
        raise ValueError("Every requirement needs all four dimensions")
    return result


def install(snapshot):
    if not __debug__:
        raise RuntimeError("Enable upstream assertions")
    root = SPELL.resolve()
    cf = root / "conformance"
    sys.path.insert(0, str(cf))
    import check

    folder = snapshot.resolve(strict=True)
    if not folder.is_relative_to(root / ".qualification/language-renewals"):
        raise ValueError("Use an original staged renewal")
    report = json.loads((folder / "renewal.json").read_bytes())
    if (
        report["accepted"] is not True
        or report["renewed"] != 47
        or len(report["reports"]) != 47
        or len(report["verified_suites"]) != 61
        or not report["complete_sequence_sha256"]
    ):
        raise ValueError("Cannot install an incomplete native sequence or allocation")
    if (
        digest(cf / "inventory.json") != INVENTORY_SHA256
        or digest(root / "docs/reference/SPELL - Language Reference - 2.4.4.pdf")
        != PDF_SHA256
    ):
        raise ValueError("Reference changed")
    inventory = json.loads((cf / "inventory.json").read_bytes())
    current = cf / "coverage.json"
    original = current.read_bytes()
    published = subprocess.check_output(
        ["git", "show", "HEAD:conformance/coverage.json"], cwd=root
    )
    if json.loads(original) != json.loads(published):
        raise ValueError("The allocation contains local edits")
    candidate = json.loads((folder / "coverage.json").read_bytes())
    allocation = bindings(candidate)
    if bindings(json.loads(original)) != allocation:
        raise ValueError("The requirement-to-check mapping changed")
    names = {file for row in allocation.values() for file, check_id in row.values()}
    if names != {name + ".json" for name in report["reports"]}:
        raise ValueError("Report set changed")
    if not check.validate(inventory, candidate, root)["accepted"]:
        raise ValueError("Staged validation failed")
    # Keep historical donor records available. Only the new snapshot is written.
    target = cf / "evidence" / ("v08-" + digest(folder / "renewal.json")[:16])
    if not target.resolve().is_relative_to(cf):
        raise ValueError("Invalid destination")
    target.mkdir()
    for name, item in report["reports"].items():
        src = folder / (name + ".json")
        dst = target / src.name
        if (
            not item["renewed"]
            or root / item["report"] != src
            or digest(src) != item["sha256"]
        ):
            raise ValueError("Changed producer output " + name)
        data = json.loads(src.read_bytes())
        if data["runtime_image"] != report["image"]:
            raise ValueError("Mixed runtime images")
        # Two aggregate reports cite the newly reviewed command report. Move
        # this input reference together with its bytes and keep the exact hash.
        old = (folder / "command_display_composed.json").relative_to(root).as_posix()
        if old in data["inputs"]:
            key = (
                (target / "command_display_composed.json").relative_to(root).as_posix()
            )
            data["inputs"][key] = data["inputs"].pop(old)
            write(dst, data)
        else:
            dst.write_bytes(src.read_bytes())
        item.update(
            staged_sha256=item["sha256"],
            sha256=digest(dst),
            report=dst.relative_to(root).as_posix(),
        )
    for row in candidate["rows"]:
        for link in row["evidence"].values():
            renewed = report["reports"][Path(link["report"]).stem]
            if link["sha256"] != renewed["staged_sha256"]:
                raise ValueError("Inconsistent report hash")
            link.update(report=renewed["report"], sha256=renewed["sha256"])
    gate = check.validate(inventory, candidate, root)
    if not gate["accepted"] or bindings(candidate) != allocation:
        raise ValueError("Relocated allocation failed verification")
    report["staged_manifest_sha256"] = digest(folder / "renewal.json")
    write(target / "gate.json", gate)
    write(target / "renewal.json", report)
    temporary = current.with_name(uuid.uuid4().hex + ".tmp")
    try:
        write(temporary, candidate)
        if current.read_bytes() != original:
            raise ValueError("Allocation changed during verification")
        temporary.replace(current)
    finally:
        temporary.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    print(install(parser.parse_args().snapshot))
