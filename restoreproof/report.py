"""Status computation and evidence-pack generation."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import LedgerEntry, Policy, Resource, fmt_ts, parse_ts

STATUS_OK = "OK"
STATUS_OVERDUE = "OVERDUE"
STATUS_NEVER = "NEVER TESTED"
STATUS_NO_BACKUP = "NO BACKUP"

CONTROL_MAP = [
    ("SOC 2 (AICPA TSC)", "A1.2 / A1.3 / CC7.5",
     "Recovery procedures, including backup restoration, are tested."),
    ("ISO/IEC 27001:2022", "Annex A 8.13",
     "Backup copies shall be maintained and regularly tested."),
    ("HIPAA (45 CFR)", "164.308(a)(7)(ii)(A) and (D)",
     "Data backup plan; testing and revision procedures."),
    ("NIST SP 800-53", "CP-4 / CP-9",
     "Contingency plan testing; information system backup."),
]


def compute_status(
    resource: Resource,
    entry: LedgerEntry | None,
    policy: Policy,
    now: datetime,
) -> dict:
    """Per-resource coverage status against the policy window.

    Precedence: NO BACKUP (nothing seen) > NEVER TESTED (backup exists,
    no restore test) > OVERDUE (last test older than the window; a test
    exactly at the window boundary still counts as OK) > OK.
    """
    entry = entry or LedgerEntry(resource_id=resource.id)
    last_test = entry.last_restore_test
    row = {
        "resource_id": resource.id,
        "engine": resource.engine,
        "account": resource.account,
        "region": resource.region,
        "last_backup_seen": entry.last_backup_seen,
        "last_restore_test": last_test.tested_at if last_test else None,
        "rto_seconds": last_test.duration_seconds if last_test else None,
        "rpo_seconds": last_test.recovery_point_age_seconds if last_test else None,
        "validation_result": last_test.validation_result if last_test else None,
        "approver": last_test.approver if last_test else None,
    }
    if entry.last_backup_seen is None and last_test is None:
        row["status"] = STATUS_NO_BACKUP
    elif last_test is None:
        row["status"] = STATUS_NEVER
    else:
        deadline = parse_ts(last_test.tested_at) + timedelta(
            days=policy.restore_test_window_days
        )
        row["status"] = STATUS_OK if now <= deadline else STATUS_OVERDUE
    return row


def build_rows(
    resources: list[Resource],
    ledger: dict[str, LedgerEntry],
    policy: Policy,
    now: datetime,
) -> list[dict]:
    return [
        compute_status(r, ledger.get(r.id), policy, now)
        for r in sorted(resources, key=lambda r: r.id)
    ]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def render_markdown(rows: list[dict], policy: Policy, generated_at: datetime) -> str:
    counts = {s: 0 for s in (STATUS_OK, STATUS_OVERDUE, STATUS_NEVER, STATUS_NO_BACKUP)}
    for row in rows:
        counts[row["status"]] += 1
    exceptions = [r for r in rows if r["status"] != STATUS_OK]
    lines = [
        "# RestoreProof — Restore-Test Evidence Report",
        "",
        f"Generated: {fmt_ts(generated_at)} (system-generated; not screenshots)",
        f"Policy: every in-scope database restore-tested within "
        f"{policy.restore_test_window_days} days.",
        "",
        "## Control mapping",
        "",
        "| Framework | Control | Requirement |",
        "|---|---|---|",
    ]
    for framework, control, req in CONTROL_MAP:
        lines.append(f"| {framework} | {control} | {req} |")
    lines += [
        "",
        "## Summary",
        "",
        f"- Population: {len(rows)} databases",
        f"- OK: {counts[STATUS_OK]}",
        f"- OVERDUE: {counts[STATUS_OVERDUE]}",
        f"- NEVER TESTED: {counts[STATUS_NEVER]}",
        f"- NO BACKUP: {counts[STATUS_NO_BACKUP]}",
        "",
        "## Coverage",
        "",
        "| Resource | Engine | Region | Last backup | Last restore test | RTO (s) | RPO (s) | Validation | Approver | Status |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            "| {resource_id} | {engine} | {region} | {b} | {t} | {rto} | {rpo} | {v} | {a} | {s} |".format(
                resource_id=r["resource_id"], engine=r["engine"] or "-",
                region=r["region"] or "-",
                b=r["last_backup_seen"] or "-", t=r["last_restore_test"] or "-",
                rto=r["rto_seconds"] if r["rto_seconds"] is not None else "-",
                rpo=r["rpo_seconds"] if r["rpo_seconds"] is not None else "-",
                v=r["validation_result"] or "-", a=r["approver"] or "-",
                s=r["status"],
            )
        )
    lines += ["", "## Exceptions", ""]
    if exceptions:
        for r in exceptions:
            lines.append(f"- {r['resource_id']}: {r['status']}")
    else:
        lines.append("- None. Every in-scope database is within the policy window.")
    lines.append("")
    return "\n".join(lines)


def build_pack_files(
    rows: list[dict], policy: Policy, generated_at: datetime
) -> dict[str, bytes]:
    """Return {filename: bytes} for the pack, including the hash manifest.

    manifest.json lists the SHA-256 of every other pack file; the manifest
    itself carries the generation timestamp, chaining the pack's contents
    to a point in time.
    """
    md = render_markdown(rows, policy, generated_at).encode("utf-8")

    buf = io.StringIO()
    fields = ["resource_id", "engine", "account", "region", "last_backup_seen",
              "last_restore_test", "rto_seconds", "rpo_seconds",
              "validation_result", "approver", "status"]
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: ("" if row.get(k) is None else row[k]) for k in fields})
    csv_bytes = buf.getvalue().encode("utf-8")

    evidence = {
        "generated_at": fmt_ts(generated_at),
        "policy": policy.to_dict(),
        "controls": [
            {"framework": f, "control": c, "requirement": r}
            for f, c, r in CONTROL_MAP
        ],
        "resources": rows,
        "exceptions": [r["resource_id"] for r in rows if r["status"] != STATUS_OK],
    }
    json_bytes = json.dumps(evidence, indent=2, sort_keys=True).encode("utf-8")

    files = {"report.md": md, "evidence.csv": csv_bytes, "evidence.json": json_bytes}
    manifest = {
        "generated_at": fmt_ts(generated_at),
        "algorithm": "SHA-256",
        "files": {name: _sha256(data) for name, data in sorted(files.items())},
    }
    files["manifest.json"] = json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8")
    return files


def write_pack(
    out_dir: str | Path,
    resources: list[Resource],
    ledger: dict[str, LedgerEntry],
    policy: Policy,
    now: datetime | None = None,
    as_zip: bool = False,
) -> Path:
    now = now or datetime.now(timezone.utc)
    rows = build_rows(resources, ledger, policy, now)
    files = build_pack_files(rows, policy, now)
    out = Path(out_dir)
    if as_zip:
        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, data in files.items():
                zf.writestr(name, data)
        return out
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (out / name).write_bytes(data)
    return out
