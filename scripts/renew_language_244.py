"""Stage verified native language reports outside the historical evidence tree.

Always create a new snapshot. Never edit the companion checkout's tracked reports
or promote a partial allocation. The original upstream checker evaluates every
contract and all four dimensions of each staged report.
"""

import argparse
import base64
import gzip
import hashlib
from importlib import import_module
import json
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import uuid

from qualify_language_244 import SPELL, INVENTORY_SHA256, PDF_SHA256

# Matches the companion distribution/record_language_regressions.py producers.
DIRECT = {
    "data",
    "files",
    "data-race",
    "flow",
    "common-silence",
    "dta",
    "ui",
    "time",
    "python",
    "common",
}
REVIEW = {
    "obs": "obs",
    "cmd": "cmd",
    "events": "events",
    "scheduler": "scheduler",
    "value_units": "value-units",
    "timing": "timing",
    "resource": "resource",
}
COMPOSED = {
    "python_sections": (
        "python",
        "legacy-compare",
        "database-import",
        "database-values",
        "user-database",
    ),
    "command_display_composed": (
        "command-scheduling",
        "command-catalog",
        "command-group",
        "gcs-display",
    ),
    "prompt_timeout": ("prompt-timeout",),
    "child_arguments": ("child-arguments",),
    "child_execution": ("child-start", "child-modes"),
    "child_returns": ("child-start", "child-modes"),
    "child_policy": ("child-policy", "child-start", "child-modes"),
    "database_scope": ("database-import",),
    "database_values_composed": ("database-values", "user-database"),
    "predefined_containers": ("dta", "dta-ipc", "child-arguments"),
    "legacy_compare_composed": ("legacy-compare",),
    "wait_time": ("wait-time",),
    "wait_control": ("wait-controls",),
    "wait_interval": ("wait-intervals",),
    "proc_dictionary_composed": ("proc-metadata", "proc-lifecycle"),
}
AGGREGATES = {
    "v05_" + k + "_complete": k + "_complete_report"
    for k in ("command", "common", "database", "flow", "special", "ui", "observation")
}
AGGREGATES.update(
    v05_data_complete="data_aggregate_report", v05_limit_complete="limit_full_report"
)
RETAINED = {
    "scdb": ("scdb", "database-import"),
    "database_import": ("database-import", "files", "data"),
    "user_database": ("user-database", "files", "data"),
    "limit": ("limit", "obs"),
    "rng": ("rng-catalog",),
    "notification": ("notification",),
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def historical_locator(root):
    """Resolve retained Windows worktrees inside a verified, read-only mirror."""
    if root is None:
        return Path
    root = root.resolve(strict=True)
    files = json.loads((root / "captures.json").read_bytes())
    verified = set()

    def locate(original):
        key = PureWindowsPath(original)
        if (
            key.anchor.lower() != "c:\\"
            or len(key.parts) < 5
            or key.parts[2] != ".qualification"
            or ".." in key.parts
            or any(":" in part for part in key.parts[1:])
        ):
            raise ValueError("Invalid historical capture path")
        target = root.joinpath(*key.parts[1:]).resolve(strict=True)
        if not target.is_relative_to(root):
            raise ValueError("Historical capture outside mirror")
        # The producer checks hashes and identities against the original reports.
        # Verify the entire workspace too, including logs used for replay.
        folder = target if target.is_dir() else target.parent
        if folder not in verified:
            for path in folder.rglob("*"):
                if not path.resolve().is_relative_to(root):
                    raise ValueError("Historical capture outside mirror")
                if path.is_file():
                    name = str(
                        PureWindowsPath(key.anchor, *path.relative_to(root).parts)
                    )
                    if digest(path) != files[name]["sha256"]:
                        raise ValueError("Changed historical capture " + name)
            verified.add(folder)
        return target

    return locate


def write(path, value):
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n",
        encoding="utf8",
        newline="\n",
    )


def retained_inputs(name, original, archive):
    """Only allow the original negative captures, even after relocation."""
    if name == "limit":
        base, numeric, ranges = original["counterexamples"]
        refs = [
            ("--baseline", base),
            ("--numeric_failure", numeric),
            ("--range_failure", ranges),
        ]
        refs.extend(
            ("--retained_failure", row)
            for row in original.get("retained_qualification_failures", [])
        )
    else:
        refs = [("--baseline", original["baseline"])]
        if name == "scdb":
            previous = original["retained_observations"]
            refs.extend(
                [
                    ("--checkpoint-gap", previous["checkpoint_lambda_error"]),
                    (
                        "--policy-oracle-correction",
                        previous["save_failure_policy_oracle"],
                    ),
                ]
            )
    args, missing = [], []
    for flag, ref in refs:
        checksum = ref["sha256"]
        if len(checksum) != 64 or any(c not in "0123456789abcdef" for c in checksum):
            raise ValueError("Invalid retained reference")
        candidates = [Path(ref["path"])]
        if archive:
            candidates.append(archive / (checksum + ".json"))
        path = next(
            (p for p in candidates if p.is_file() and digest(p) == checksum), None
        )
        if path:
            args.extend((flag, str(path.resolve())))
        else:
            missing.append(dict(option=flag, sha256=checksum))
    return args, missing


def retained_review(name, raw, captures):
    """Run file-producing upstream CLIs in a disposable copy, never in place."""
    paths = [raw[key].resolve() for key in RETAINED[name]]
    if name == "notification":
        args = ["--result", paths[0]]
    elif name in {"database_import", "user_database"}:
        args = [paths[0], "--files", paths[1], "--data", paths[2]]
    elif name == "scdb":
        args = [paths[0], "--database-import", paths[1]]
    else:
        args = paths
    tracked = (
        subprocess.check_output(["git", "ls-files", "-z"], cwd=SPELL)
        .decode("utf8")
        .split("\0")
    )
    with TemporaryDirectory(prefix="lrm-") as directory:
        root = Path(directory)
        for relative in tracked:
            if not relative or relative.startswith("conformance/evidence/"):
                continue
            if relative.startswith("docs/") and not relative.startswith(
                "docs/reference/"
            ):
                continue
            source = SPELL / relative
            if not source.is_file():
                continue
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        output = root / "conformance/evidence" / (name + ".json")
        output.parent.mkdir(exist_ok=True)
        script = root / "conformance" / (name + "_report.py")
        process = subprocess.run(
            [sys.executable, "-E", "-X", "utf8", script, *args, *captures],
            cwd=root,
            capture_output=True,
        )
        if process.returncode:
            raise ValueError(process.stderr.decode("utf8", "replace")[-260:])
        return json.loads(output.read_bytes())


def verified_sessions(paths, image, runner):
    """Admit individual completed stages only, even while a longer session runs."""
    definitions = {
        k: (script, args, minimum) for k, script, args, minimum in runner.SUITES
    }
    selected = {}
    origins = {}
    failures = []
    complete = None
    for path in paths:
        session = json.loads(path.read_bytes())
        if session["image"] != image or session["runner_sha256"] != digest(
            Path(runner.__file__)
        ):
            raise ValueError("Wrong image or native regression runner")
        primary = session["complete_sequence"] is True
        if (
            primary
            and session.get("passed") is True
            and session.get("state") == "completed"
        ):
            if complete or [s["suite"] for s in session["suites"]] != list(definitions):
                raise ValueError("Ambiguous or incomplete regression sequence")
            complete = path
        for stage in session["suites"]:
            if stage.get("passed") is not True:
                failures.append(
                    dict(
                        suite=stage["suite"],
                        log=stage["log"]["sha256"],
                        reason=stage.get("error", "Failed suite")[:400],
                    )
                )
                continue
            name = stage["suite"]
            script, args, minimum = definitions[name]
            command = stage["command"]
            if (
                origins.get(name) == primary
                or stage["exit_code"] != 0
                or command[1:3] != ["-X", "utf8"]
                or Path(command[3]).resolve() != SPELL / "conformance" / script
                or command[4:] != [*args, "--image", image]
            ):
                raise ValueError("Duplicate or mismatched suite: " + name)
            raw = Path(stage["raw"]["path"])
            if (
                digest(Path(stage["log"]["path"])) != stage["log"]["sha256"]
                or runner.validate_report(raw, image, minimum) != stage["raw"]
            ):
                raise ValueError("Changed native evidence: " + name)
            # Only the original sequence can supersede a focused run.
            if primary or name not in selected:
                selected[name] = raw
                origins[name] = primary
    return selected, complete, failures


def child_arguments(raw, destination):
    """Locate the two original negative harness captures by their exact SHA-256.

    Their original Windows paths refer to another machine. Resolve these two
    paths to local copies while preserving the upstream report's own checks.
    """
    from importlib.util import module_from_spec, spec_from_file_location

    cf = SPELL / "conformance"
    spec = spec_from_file_location(
        "child_arguments_review", cf / "child_arguments_report.py"
    )
    review = module_from_spec(spec)
    spec.loader.exec_module(review)
    harness = json.loads((cf / "evidence/child_arguments_harness.json").read_bytes())
    archive = SPELL / "docs/v0.8/evidence/compatibility-archive"
    redirects = {}
    for key, name in (
        ("raw", "rejected-harness"),
        ("missing_key_assumption", "missing-key"),
    ):
        ref = harness[key]
        file = archive / ("child-arguments-" + name + ".json")
        capture = json.loads(file.read_bytes())
        if (
            capture["schema"] != "openbexi.immutable-capture/1"
            or capture["encoding"] != "gzip+base64"
            or capture["original_path"] != ref["path"]
            or capture["sha256"] != ref["sha256"]
        ):
            raise ValueError("Wrong child harness capture")
        body = gzip.decompress(base64.b64decode(capture["payload"], validate=True))
        if (
            len(body) != capture["uncompressed_bytes"]
            or hashlib.sha256(body).hexdigest() != ref["sha256"]
        ):
            raise ValueError("Child harness capture checksum failed")
        copy = destination / file.name
        copy.write_bytes(body)
        redirects[ref["path"]] = copy
    # This module instance is private. Only archive location changes. The
    # original review rechecks both digests, failures, logs and script bodies.
    return review.qualify(raw, locate=redirects.__getitem__)


def aggregate(name, sequence, sources, image, wheels, pair, destination, locate):
    """Only upstream producers may combine coverage across native suites."""
    if sequence is None:
        raise ValueError("Requires a completed and validated full native sequence")
    qualify = import_module(AGGREGATES[name]).qualify
    if name == "v05_data_complete":
        return qualify(sequence)
    if name == "v05_limit_complete":
        revision = json.loads(sequence.read_bytes())["source_commit"]
        return qualify(
            sources["limit-features"],
            sources["limit"],
            sequence,
            revision,
            image,
            *wheels,
        )
    options = {}
    if name in {"v05_command_complete", "v05_common_complete"}:
        options["feature_report"] = destination / "command_display_composed.json"
    if name in {
        "v05_command_complete",
        "v05_common_complete",
        "v05_database_complete",
        "v05_flow_complete",
        "v05_ui_complete",
    }:
        options["locate"] = locate
    if name in {"v05_ui_complete", "v05_common_complete"}:
        if not pair:
            raise ValueError("Independent native build evidence required")
        return qualify(sequence, *wheels, pair, **options)
    return qualify(sequence, *wheels, **options)


def review_command_cases(sources, image, revision):
    """Retain independent case reviews even if an old donor archive is missing."""
    import command_display_composed_report as review

    result = {}
    for key, kind in zip(
        COMPOSED["command_display_composed"],
        ("scheduling", "catalog", "group", "display"),
        strict=True,
    ):
        path = sources[key]
        if kind == "group":
            review.groups.review(path, None, revision, image, composed=True)
            raw = review.read(path)
            leaves = raw["checks"]
        elif kind == "display":
            raw, leaves = review.displays.verify_cases(path, image, revision)
        else:
            raw, leaves = review.commands.verify_cases(path, image, revision, kind)
        if (
            not raw["composed"]
            or not leaves
            or not all(case.get("passed") is True for case in leaves.values())
        ):
            raise ValueError("Unverified native cases: " + key)
        result[key] = dict(sha256=digest(path), cases=len(leaves))
    return result


def produce(name, sources, image, destination, pair, revision, locate=Path):
    if name in DIRECT:
        return json.loads(sources[name].read_bytes())
    if name in REVIEW:
        file = sources[REVIEW[name]]
        review = import_module(name + "_report").qualify(json.loads(file.read_bytes()))
        review["raw_report_sha256"] = digest(file)
        return review
    paths = [sources[key] for key in COMPOSED[name]]
    if name == "child_arguments":
        return child_arguments(paths[0], destination)
    module = "child_return" if name == "child_returns" else name
    qualify = import_module(module + "_report").qualify
    if name == "python_sections":
        return qualify(
            dict(
                zip(
                    ("python", "comparison", "database", "values", "user"),
                    paths,
                    strict=True,
                )
            ),
            image,
            locate=locate,
        )
    if name == "command_display_composed":
        return qualify(
            dict(
                zip(("scheduling", "catalog", "group", "display"), paths, strict=True)
            ),
            image,
            revision,
            locate=locate,
            current_cmd=sources["cmd"],
        )
    if name == "prompt_timeout":
        if not pair:
            raise ValueError("Independent native build evidence required")
        return qualify(
            paths[0],
            SPELL / "conformance/evidence/prompt_timeout_baseline.json",
            pair,
            locate=locate,
        )
    if name in {"database_values_composed", "predefined_containers"}:
        return qualify(*paths, image, locate=locate)
    return qualify(*paths, image)


def check_contracts(report, bindings, image, upstream):
    if (
        report.get("runtime_image") != image
        # Several native formats carry verdicts only inside checks. Match
        # the original runner and require every individual verdict below.
        or ("passed" in report and report["passed"] is not True)
        or not report.get("inputs")
        or not report.get("checks")
        or any(c.get("passed") is not True for c in report["checks"].values())
    ):
        raise ValueError("Failed or incomplete native report")
    for item, dimension, key in bindings:
        if (
            not upstream.supported_check(report, key, dimension)
            or item not in report["checks"][key]["contracts"]
        ):
            raise ValueError("Missing native contract " + item + " " + dimension)


def snapshot(sessions, build, destination, pair=None, retained=None, historical=None):
    if not __debug__:
        raise RuntimeError("Enable upstream assertions")
    cf = SPELL / "conformance"
    sys.path[:0] = [str(cf), str(SPELL / "distribution")]
    import run_language_regressions as runner
    import check as upstream

    locate = historical_locator(historical)
    info = json.loads(build.read_bytes())
    if (
        info["passed"] is not True
        or digest(build.parent / "installed-record.json")
        != info["installed_record_sha256"]
        or digest(cf / "inventory.json") != INVENTORY_SHA256
        or digest(SPELL / "docs/reference/SPELL - Language Reference - 2.4.4.pdf")
        != PDF_SHA256
    ):
        raise ValueError("Unverified build, manual or inventory")
    image = info["driver_plugin"]["image"]
    wheels = []
    for kind in ("native", "driver"):
        spec = info[kind + "_wheel"]
        wheel = build.parent / "source/.runtime-input" / kind / spec["name"]
        if digest(wheel) != spec["sha256"]:
            raise ValueError("Installed wheel input changed")
        wheels.append(wheel)
    revisions = {json.loads(p.read_bytes())["source_commit"] for p in sessions}
    if len(revisions) != 1:
        raise ValueError("Sessions use different source revisions")
    revision = revisions.pop()
    raw, complete, failures = verified_sessions(sessions, image, runner)
    coverage = json.loads((cf / "coverage.json").read_bytes())
    inventory = json.loads((cf / "inventory.json").read_bytes())
    groups = {}
    for row in coverage["rows"]:
        for dimension, ref in row["evidence"].items():
            groups.setdefault(ref["report"], []).append(
                (row["id"], dimension, ref["check"])
            )
    if len(groups) != 47:
        raise ValueError("The original 47-report allocation has changed")
    destination.mkdir(parents=True, exist_ok=False)
    index = {}
    for relative, bindings in sorted(groups.items()):
        name = Path(relative).stem
        record = index[name] = dict(bindings=len(bindings), renewed=False)
        if name in DIRECT:
            dependencies = (name,)
        elif name in REVIEW:
            dependencies = (REVIEW[name],)
        elif name in COMPOSED:
            dependencies = COMPOSED[name]
            if name == "command_display_composed":
                dependencies += ("cmd",)
        elif name in AGGREGATES:
            dependencies = tuple(stage[0] for stage in runner.SUITES)
        elif name in RETAINED:
            dependencies = RETAINED[name]
            original = json.loads(
                subprocess.check_output(
                    [
                        "git",
                        "show",
                        revision + ":conformance/evidence/" + name + ".json",
                    ],
                    cwd=SPELL,
                )
            )
            captures, absent = retained_inputs(name, original, retained)
            if absent:
                record.update(
                    missing_captures=absent,
                    reason="Missing verified historical captures",
                )
        else:
            raise ValueError("Unknown report: " + name)
        missing = sorted(set(dependencies) - raw.keys())
        if missing:
            record["missing_suites"] = missing
        if missing or record.get("missing_captures"):
            continue
        try:
            if name == "command_display_composed":
                record["reviewed_cases"] = review_command_cases(raw, image, revision)
            if name in RETAINED:
                candidate = retained_review(name, raw, captures)
            elif name in AGGREGATES:
                candidate = aggregate(
                    name, complete, raw, image, wheels, pair, destination, locate
                )
            else:
                candidate = produce(
                    name, raw, image, destination, pair, revision, locate
                )
            check_contracts(candidate, bindings, image, upstream)
        except (
            AssertionError,
            ValueError,
            KeyError,
            OSError,
            ImportError,
            TypeError,
        ) as error:
            import traceback

            last = traceback.extract_tb(error.__traceback__)[-1]
            record["reason"] = (
                f"{type(error).__name__} {Path(last.filename).name}:{last.lineno} "
                + (str(error) or last.line or "")[:300]
            )
            continue
        output = destination / (name + ".json")
        write(output, candidate)
        record.update(
            renewed=True,
            sha256=digest(output),
            report=output.relative_to(SPELL).as_posix(),
            suites=list(dependencies),
        )
    for row in coverage["rows"]:
        if not all(
            index[Path(ref["report"]).stem]["renewed"]
            for ref in row["evidence"].values()
        ):
            row.update(status="OPEN", remaining="Missing renewed evidence", evidence={})
            continue
        for ref in row["evidence"].values():
            fresh = index[Path(ref["report"]).stem]
            ref.update(sha256=fresh["sha256"], report=fresh["report"])
    verdict = upstream.validate(inventory, coverage, SPELL)
    write(destination / "coverage.json", coverage)
    write(destination / "gate.json", verdict)
    summary = dict(
        image=image,
        source_commit=revision,
        build_sha256=digest(build),
        historical_manifest_sha256=digest(historical / "captures.json")
        if historical
        else None,
        verified_suites={k: digest(v) for k, v in raw.items()},
        complete_sequence_sha256=digest(complete) if complete else None,
        failed_attempts=failures,
        renewed=sum(record["renewed"] for record in index.values()),
        total=len(index),
        counts=verdict["counts"],
        accepted=verdict["accepted"],
        reports=index,
    )
    write(destination / "renewal.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--historical",
        type=Path,
        help="Verified mirror of archived producer workspaces",
    )
    parser.add_argument(
        "--retained",
        type=Path,
        help="Directory of original captures named <sha256>.json",
    )
    parser.add_argument(
        "--native-pair",
        type=Path,
        help="Independent build evidence for the upstream paired-build checks",
    )
    parser.add_argument(
        "--build",
        type=Path,
        required=True,
        help="Successful distribution/build_images.py result.json",
    )
    parser.add_argument(
        "sessions",
        type=Path,
        nargs="+",
        help="Original native regression result.json files",
    )
    args = parser.parse_args()
    target = SPELL / ".qualification" / "language-renewals" / uuid.uuid4().hex
    result = snapshot(
        args.sessions,
        args.build,
        target,
        args.native_pair,
        args.retained,
        args.historical,
    )
    print(target)
    print(result["renewed"], "of", result["total"], "renewed", result["counts"])
    raise SystemExit(0 if result["accepted"] else 1)
