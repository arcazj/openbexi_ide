"""The conformance audit must fail closed on stale or incomplete evidence."""

import hashlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_language_244

    return check_language_244


def store(path, data):
    wire = json.dumps(data, sort_keys=True).encode()
    path.write_bytes(wire)
    return hashlib.sha256(wire).hexdigest()


def test_finished_process_does_not_hide_failed_adapter_checks(tmp_path, audit):
    (tmp_path / "raw").mkdir()
    cases = {
        k: {"source": k, "passed": k != "memory"}
        for k in ("memory", "scheduled", "ranging", "limits")
    }
    reference = {
        "procedure_source": "snapshot",
        "cases": {k: {"original_source": audit.sha(k.encode())} for k in cases},
    }
    result = dict(
        process_verified=True,
        authoritative_native_status="FINISHED",
        execution_id="job",
        server_image="server",
        worker_image="worker",
        ide_client_sha256="client",
        snapshot_sha256="snapshot",
        output_sha256=store(tmp_path / "raw/checks.json", cases),
        observed_checks=4,
        passing_checks=3,
        passed=False,
    )
    store(tmp_path / "attempt.json", result)
    args = tmp_path, reference, ["server", "worker", "server"], "client"
    assert set(audit.verify_adapter(*args)["failures"]) == {"memory"}
    store(tmp_path / "attempt.json", dict(result, passed=True))
    with pytest.raises(ValueError, match="summary disagrees"):
        audit.verify_adapter(*args)
    cases["memory"]["source"] = "replacement"
    result["output_sha256"] = store(tmp_path / "raw/checks.json", cases)
    store(tmp_path / "attempt.json", result)
    with pytest.raises(ValueError, match="Changed adapter case"):
        audit.verify_adapter(*args)


@pytest.fixture
def allocation(tmp_path, audit):
    folder = tmp_path / "conformance"
    folder.mkdir()
    identity = store(folder / "inventory.json", {"rows": [{"id": "entry"}]})
    source = store(tmp_path / "source.json", {"value": 1})
    proof = store(
        folder / "verification.json",
        {"inputs": {"source.json": source}, "runtime_image": "sample"},
    )
    entry = {
        "id": "entry",
        "status": "QUALIFIED",
        "evidence": {
            k: {"report": "conformance/verification.json", "sha256": proof, "check": k}
            for k in ("positive", "boundary", "failure", "recovery")
        },
    }
    data = {"rows": [entry], "inventory_sha256": identity}
    store(folder / "coverage.json", data)
    return data


def test_rehashes_repeated_references_on_each_audit(tmp_path, audit, allocation):
    assert audit.audit_inputs(tmp_path, {"entry"})["affected_count"] == 0
    store(tmp_path / "source.json", {"value": 2})
    changed = audit.audit_inputs(tmp_path, {"entry"})
    assert changed["affected_count"] == 1
    assert changed["changed_reports"] == {
        "conformance/verification.json": ["source.json"]
    }


def test_report_tampering_and_missing_dimensions_fail(tmp_path, audit, allocation):
    store(tmp_path / "conformance/verification.json", {})
    assert audit.audit_inputs(tmp_path, {"entry"})["affected_count"] == 1
    del allocation["rows"][0]["evidence"]["recovery"]
    store(tmp_path / "conformance/coverage.json", allocation)
    result = audit.audit_inputs(tmp_path, {"entry"})
    assert "missing evidence" in result["affected_items"]["entry"]


def test_rejects_duplicate_rows_and_external_reports(tmp_path, audit, allocation):
    path = tmp_path / "conformance/coverage.json"
    row = allocation["rows"][0]
    allocation["rows"].append(row)
    store(path, allocation)
    with pytest.raises(ValueError, match="duplicate"):
        audit.audit_inputs(tmp_path, {"entry"})
    allocation["rows"].pop()
    row["evidence"]["boundary"]["report"] = "../example.json"
    store(path, allocation)
    with pytest.raises(ValueError, match="External"):
        audit.audit_inputs(tmp_path, {"entry"})


def test_focused_run_cannot_claim_full_probe_set(tmp_path, audit):
    store(
        tmp_path / "language.json",
        dict(
            manual_sha256=audit.PDF_SHA256,
            inventory_sha256=audit.INVENTORY_SHA256,
            results={"lrm_logic": {"passed": True}},
        ),
    )
    with pytest.raises(ValueError, match="full run"):
        audit.verify_run(tmp_path)
