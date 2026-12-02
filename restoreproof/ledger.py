"""Coverage ledger: merge inventory, backup observations, restore tests.

All functions here are pure — they take plain data in and return new
LedgerEntry objects, which keeps the logic trivially testable.
"""
from __future__ import annotations

import json
from pathlib import Path

from .models import LedgerEntry, Resource, RestoreTest, parse_ts


def empty_ledger(resources: list[Resource]) -> dict[str, LedgerEntry]:
    return {r.id: LedgerEntry(resource_id=r.id) for r in resources}


def merge_backup_observations(
    ledger: dict[str, LedgerEntry], observations: dict[str, str]
) -> dict[str, LedgerEntry]:
    """Fold {resource_id: last_backup_iso} into the ledger (keeps newest)."""
    out = {rid: LedgerEntry.from_dict(e.to_dict()) for rid, e in ledger.items()}
    for rid, seen in observations.items():
        entry = out.setdefault(rid, LedgerEntry(resource_id=rid))
        if entry.last_backup_seen is None or parse_ts(seen) > parse_ts(entry.last_backup_seen):
            entry.last_backup_seen = seen
    return out


def merge_restore_tests(
    ledger: dict[str, LedgerEntry], tests: dict[str, list[dict]]
) -> dict[str, LedgerEntry]:
    """Fold {resource_id: [restore test dicts]} into the ledger."""
    out = {rid: LedgerEntry.from_dict(e.to_dict()) for rid, e in ledger.items()}
    for rid, rows in tests.items():
        entry = out.setdefault(rid, LedgerEntry(resource_id=rid))
        known = {(t.tested_at, t.approver) for t in entry.restore_tests}
        for row in rows:
            test = RestoreTest.from_dict(row)
            if (test.tested_at, test.approver) not in known:
                entry.restore_tests.append(test)
    return out


def build_ledger(
    resources: list[Resource],
    backup_observations: dict[str, str] | None = None,
    restore_tests: dict[str, list[dict]] | None = None,
) -> dict[str, LedgerEntry]:
    ledger = empty_ledger(resources)
    if backup_observations:
        ledger = merge_backup_observations(ledger, backup_observations)
    if restore_tests:
        ledger = merge_restore_tests(ledger, restore_tests)
    return ledger


def load_ledger(path: str | Path) -> dict[str, LedgerEntry]:
    """Load a ledger JSON file: a list of entries, or {id: entry}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    entries: dict[str, LedgerEntry] = {}
    if isinstance(data, dict):
        rows = [{"resource_id": rid, **body} for rid, body in data.items()]
    else:
        rows = data
    for row in rows:
        entry = LedgerEntry.from_dict(row)
        entries[entry.resource_id] = entry
    return entries


def dump_ledger(ledger: dict[str, LedgerEntry]) -> list[dict]:
    return [ledger[rid].to_dict() for rid in sorted(ledger)]
