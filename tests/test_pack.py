import hashlib
import json
from datetime import datetime, timezone

from restoreproof.ledger import build_ledger
from restoreproof.models import Policy, Resource
from restoreproof.report import build_pack_files, write_pack

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def _pack(tmp_path=None):
    resources = [Resource(id="db1", engine="postgres", region="us-east-1")]
    ledger = build_ledger(
        resources,
        backup_observations={"db1": "2026-12-01T00:00:00Z"},
        restore_tests={"db1": [{"tested_at": "2026-11-18T00:00:00Z",
                                "duration_seconds": 842,
                                "recovery_point_age_seconds": 3600,
                                "validation_result": "passed",
                                "approver": "J. Alvarez"}]},
    )
    return build_pack_files(
        __import__("restoreproof.report", fromlist=["build_rows"]).build_rows(
            resources, ledger, Policy(90), NOW),
        Policy(90), NOW)


def test_manifest_hashes_match_files():
    files = _pack()
    manifest = json.loads(files["manifest.json"])
    assert manifest["generated_at"] == "2026-12-02T12:00:00Z"
    assert set(manifest["files"]) == {"report.md", "evidence.csv", "evidence.json"}
    for name, digest in manifest["files"].items():
        assert hashlib.sha256(files[name]).hexdigest() == digest


def test_manifest_changes_when_content_changes():
    a = _pack()
    resources = [Resource(id="db2", engine="mysql", region="us-west-2")]
    ledger = build_ledger(resources)
    from restoreproof.report import build_rows
    b = build_pack_files(build_rows(resources, ledger, Policy(90), NOW), Policy(90), NOW)
    assert json.loads(a["manifest.json"])["files"] != json.loads(b["manifest.json"])["files"]


def test_write_pack_to_disk(tmp_path):
    resources = [Resource(id="db1", engine="postgres")]
    ledger = build_ledger(resources, backup_observations={"db1": "2026-12-01T00:00:00Z"})
    out = write_pack(tmp_path / "pack", resources, ledger, Policy(90), now=NOW)
    names = sorted(p.name for p in out.iterdir())
    assert names == ["evidence.csv", "evidence.json", "manifest.json", "report.md"]
    evidence = json.loads((out / "evidence.json").read_text())
    assert evidence["resources"][0]["status"] == "NEVER TESTED"
    assert evidence["exceptions"] == ["db1"]
    assert "A 8.13" in (out / "report.md").read_text()
