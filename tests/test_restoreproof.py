from datetime import datetime, timezone

import pytest

from restoreproof.ledger import build_ledger, merge_backup_observations, merge_restore_tests
from restoreproof.models import LedgerEntry, Policy, Resource
from restoreproof.report import (
    STATUS_NEVER,
    STATUS_NO_BACKUP,
    STATUS_OK,
    STATUS_OVERDUE,
    compute_status,
)

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
POLICY = Policy(restore_test_window_days=90)


def entry(rid, backup=None, tests=None):
    return LedgerEntry.from_dict(
        {"resource_id": rid, "last_backup_seen": backup, "restore_tests": tests or []}
    )


def test_ok_within_window():
    e = entry("db1", backup="2026-12-01T00:00:00Z",
              tests=[{"tested_at": "2026-11-18T00:00:00Z", "validation_result": "passed"}])
    assert compute_status(Resource(id="db1"), e, POLICY, NOW)["status"] == STATUS_OK


def test_exactly_at_window_boundary_is_ok():
    # 2026-09-03 + 90 days == 2026-12-02 exactly.
    e = entry("db1", backup="2026-12-01T00:00:00Z",
              tests=[{"tested_at": "2026-09-03T12:00:00Z"}])
    assert compute_status(Resource(id="db1"), e, POLICY, NOW)["status"] == STATUS_OK


def test_one_second_past_boundary_is_overdue():
    e = entry("db1", backup="2026-12-01T00:00:00Z",
              tests=[{"tested_at": "2026-09-03T11:59:59Z"}])
    assert compute_status(Resource(id="db1"), e, POLICY, NOW)["status"] == STATUS_OVERDUE


def test_never_tested_with_backup():
    e = entry("db1", backup="2026-12-01T00:00:00Z")
    assert compute_status(Resource(id="db1"), e, POLICY, NOW)["status"] == STATUS_NEVER


def test_no_backup_no_test():
    e = entry("db1")
    assert compute_status(Resource(id="db1"), e, POLICY, NOW)["status"] == STATUS_NO_BACKUP


def test_missing_entry_is_no_backup():
    assert compute_status(Resource(id="ghost"), None, POLICY, NOW)["status"] == STATUS_NO_BACKUP


def test_latest_test_wins():
    e = entry("db1", backup="2026-12-01T00:00:00Z", tests=[
        {"tested_at": "2026-01-01T00:00:00Z"},
        {"tested_at": "2026-11-01T00:00:00Z", "duration_seconds": 600},
    ])
    row = compute_status(Resource(id="db1"), e, POLICY, NOW)
    assert row["status"] == STATUS_OK
    assert row["last_restore_test"] == "2026-11-01T00:00:00Z"
    assert row["rto_seconds"] == 600


def test_merge_backup_keeps_newest():
    ledger = build_ledger([Resource(id="db1")],
                          backup_observations={"db1": "2026-11-01T00:00:00Z"})
    ledger = merge_backup_observations(ledger, {"db1": "2026-10-01T00:00:00Z"})
    assert ledger["db1"].last_backup_seen == "2026-11-01T00:00:00Z"
    ledger = merge_backup_observations(ledger, {"db1": "2026-12-01T00:00:00Z"})
    assert ledger["db1"].last_backup_seen == "2026-12-01T00:00:00Z"


def test_merge_restore_tests_dedupes():
    ledger = build_ledger([Resource(id="db1")])
    tests = {"db1": [{"tested_at": "2026-11-01T00:00:00Z", "approver": "A"}]}
    ledger = merge_restore_tests(ledger, tests)
    ledger = merge_restore_tests(ledger, tests)
    assert len(ledger["db1"].restore_tests) == 1


def test_merge_does_not_mutate_input():
    ledger = build_ledger([Resource(id="db1")])
    merge_backup_observations(ledger, {"db1": "2026-12-01T00:00:00Z"})
    assert ledger["db1"].last_backup_seen is None


def test_policy_parsing_default_and_validation():
    assert Policy.from_dict({}).restore_test_window_days == 90
    assert Policy.from_dict({"restore_test_window_days": 30}).restore_test_window_days == 30
    with pytest.raises(ValueError):
        Policy.from_dict({"restore_test_window_days": 0})
    with pytest.raises(ValueError):
        Policy.from_dict({"restore_test_window_days": -5})
