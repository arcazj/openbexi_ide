"""Qualification evidence must retain the original claims and source bindings."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


@pytest.fixture
def renewal(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import renew_language_244

    return renew_language_244


def test_review_requires_all_four_contract_dimensions(renewal):
    dims = ("positive", "boundary", "failure", "recovery")
    bindings = [("claim", d, d) for d in dims]
    report = dict(
        runtime_image="image",
        inputs={"source": "sha"},
        checks={d: dict(contracts=["claim"], dimension=d, passed=True) for d in dims},
    )
    upstream = SimpleNamespace(
        supported_check=lambda r, k, d: r["checks"][k]["dimension"] == d
    )
    renewal.check_contracts(report, bindings, "image", upstream)
    with pytest.raises(ValueError):
        renewal.check_contracts(report, bindings, "other", upstream)
    report["checks"]["recovery"]["contracts"] = []
    with pytest.raises(ValueError):
        renewal.check_contracts(report, bindings, "image", upstream)
    report["checks"]["recovery"]["contracts"] = ["claim"]
    report["checks"]["failure"]["passed"] = False
    with pytest.raises(ValueError):
        renewal.check_contracts(report, bindings, "image", upstream)


def test_relocate_archived_review_verifies_sidecars(renewal, tmp_path):
    root = tmp_path / "old" / ".qualification" / "abc" / "run"
    root.mkdir(parents=True)
    capture, log = root / "result.json", root / "run.log"
    capture.write_text("{}")
    log.write_text("original")
    prefix = "C:/old/.qualification/abc/run/"
    files = {
        str(renewal.PureWindowsPath(prefix + f.name)): {"sha256": renewal.digest(f)}
        for f in (capture, log)
    }
    (tmp_path / "captures.json").write_text(json.dumps(files))
    locate = renewal.historical_locator(tmp_path)
    assert locate(prefix + capture.name) == capture
    for bad in (
        "C:/old/else/abc/run/result.json",
        prefix + "../run/result.json",
        "D:/old/.qualification/abc/run/result.json",
    ):
        with pytest.raises(ValueError):
            locate(bad)
    log.write_text("changed")
    with pytest.raises(ValueError, match="Changed historical capture"):
        renewal.historical_locator(tmp_path)(prefix + capture.name)


def test_install_requires_unchanged_complete_bindings(renewal):
    from install_language_244 import bindings

    inventory = json.loads((renewal.SPELL / "conformance/coverage.json").read_bytes())
    before = bindings(inventory)
    assert len(before) == 763
    row = inventory["rows"][0]
    ref = row["evidence"]["positive"]
    ref["report"] = "renewed/" + Path(ref["report"]).name
    assert bindings(inventory) == before
    ref["check"] += "-other"
    assert bindings(inventory) != before
    del row["evidence"]["failure"]
    with pytest.raises(ValueError, match="four dimensions"):
        bindings(inventory)


def test_install_refuses_partial_sequence(renewal, tmp_path, monkeypatch):
    import install_language_244 as installer

    folder = tmp_path / ".qualification/language-renewals/partial"
    folder.mkdir(parents=True)
    (folder / "renewal.json").write_text(json.dumps({"accepted": False}))
    monkeypatch.setattr(installer, "SPELL", tmp_path)
    monkeypatch.syspath_prepend(str(renewal.SPELL / "conformance"))
    with pytest.raises(ValueError, match="incomplete native sequence"):
        installer.install(folder)
    assert not (tmp_path / "conformance/coverage.json").exists()


def test_retained_trace_can_move_but_cannot_change(renewal, tmp_path):
    source = tmp_path / "baseline.json"
    source.write_bytes(b"original negative case")
    checksum = renewal.digest(source)
    ref = dict(path=str(source), sha256=checksum)
    original = dict(baseline=ref)
    assert renewal.retained_inputs("notification", original, None) == (
        ["--baseline", str(source)],
        [],
    )
    archive = tmp_path / (checksum + ".json")
    source.rename(archive)
    source.write_bytes(b"replaced")
    assert renewal.retained_inputs("notification", original, tmp_path) == (
        ["--baseline", str(archive)],
        [],
    )
    archive.write_bytes(b"replaced")
    args, absent = renewal.retained_inputs("notification", original, tmp_path)
    assert not args and absent == [dict(option="--baseline", sha256=checksum)]
    original.update(
        counterexamples=[ref] * 3, retained_qualification_failures=[ref] * 2
    )
    assert len(renewal.retained_inputs("limit", original, tmp_path)[1]) == 5
    original.update(
        retained_observations=dict(
            checkpoint_lambda_error=ref, save_failure_policy_oracle=ref
        )
    )
    assert len(renewal.retained_inputs("scdb", original, tmp_path)[1]) == 3


def test_original_writer_cannot_replace_tracked_evidence(
    renewal, tmp_path, monkeypatch
):
    monkeypatch.setattr(renewal, "SPELL", tmp_path)
    script = tmp_path / "conformance/notification_report.py"
    old = tmp_path / "conformance/evidence/notification.json"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"historical")
    script.write_text(
        "from pathlib import Path\nimport sys\n"
        "out=Path(__file__).parent/'evidence/notification.json'\n"
        "assert not out.exists() and sys.argv[1]=='--result' and sys.argv[3]=='--baseline'\n"
        "out.write_bytes(Path(sys.argv[2]).read_bytes())\n",
        encoding="utf8",
    )
    raw = tmp_path / "raw.json"
    raw.write_bytes(b'{"fresh":true}')
    monkeypatch.setattr(
        renewal.subprocess,
        "check_output",
        lambda *a,
        **kw: b"conformance/notification_report.py\0conformance/evidence/notification.json\0",
    )
    assert renewal.retained_review(
        "notification", {"notification": raw}, ["--baseline", str(old)]
    ) == {"fresh": True}
    assert old.read_bytes() == b"historical"


def test_fresh_stage_and_log_cannot_be_substituted(renewal, tmp_path):
    log = tmp_path / "log.txt"
    log.write_text("Passed")
    raw = tmp_path / "run.json"
    raw.write_text("{}")

    def reference(path):
        return {"path": str(path), "sha256": renewal.digest(path)}

    runner = SimpleNamespace(
        __file__=__file__,
        SUITES=[("fixture", "run.py", [], 1)],
        validate_report=lambda path, *_: reference(path),
    )
    step = dict(
        suite="fixture",
        command=[
            sys.executable,
            "-X",
            "utf8",
            str(renewal.SPELL / "conformance/run.py"),
            "--image",
            "id",
        ],
        passed=True,
        exit_code=0,
        log=reference(log),
        raw=reference(raw),
    )
    session = dict(
        image="id",
        runner_sha256=renewal.digest(Path(__file__)),
        complete_sequence=False,
        suites=[step],
    )
    path = tmp_path / "session.json"
    path.write_text(json.dumps(session))
    assert renewal.verified_sessions([path], "id", runner) == (
        {"fixture": raw},
        None,
        [],
    )
    with pytest.raises(ValueError):
        renewal.verified_sessions([path, path], "id", runner)
    with pytest.raises(ValueError):
        renewal.verified_sessions([path], "changed", runner)
    raw.write_text("changed")
    with pytest.raises(ValueError):
        renewal.verified_sessions([path], "id", runner)
    raw.write_text("{}")
    log.write_text("different")
    with pytest.raises(ValueError):
        renewal.verified_sessions([path], "id", runner)
