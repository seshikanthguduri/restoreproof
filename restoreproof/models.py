"""Core data models (plain dicts at the edges, dataclasses inside)."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone


def parse_ts(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp into an aware UTC datetime."""
    if not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def fmt_ts(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Resource:
    """One database in the population."""

    id: str
    engine: str = ""
    account: str = ""
    region: str = ""
    created: str | None = None  # ISO-8601
    arn: str | None = None

    @classmethod
    def from_dict(cls, data: dict) -> "Resource":
        return cls(
            id=str(data["id"]),
            engine=str(data.get("engine", "")),
            account=str(data.get("account", "")),
            region=str(data.get("region", "")),
            created=data.get("created"),
            arn=data.get("arn"),
        )

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RestoreTest:
    """One recorded restore test for a resource."""

    tested_at: str  # ISO-8601
    duration_seconds: float | None = None  # measured RTO
    recovery_point_age_seconds: float | None = None  # measured RPO
    validation_result: str = ""  # e.g. "passed" / "failed"
    approver: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "RestoreTest":
        return cls(
            tested_at=str(data["tested_at"]),
            duration_seconds=data.get("duration_seconds"),
            recovery_point_age_seconds=data.get("recovery_point_age_seconds"),
            validation_result=str(data.get("validation_result", "")),
            approver=str(data.get("approver", "")),
        )

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LedgerEntry:
    """Coverage record for one resource."""

    resource_id: str
    last_backup_seen: str | None = None  # ISO-8601
    restore_tests: list[RestoreTest] = field(default_factory=list)

    @property
    def last_restore_test(self) -> RestoreTest | None:
        if not self.restore_tests:
            return None
        return max(self.restore_tests, key=lambda t: parse_ts(t.tested_at))

    @classmethod
    def from_dict(cls, data: dict) -> "LedgerEntry":
        return cls(
            resource_id=str(data["resource_id"]),
            last_backup_seen=data.get("last_backup_seen"),
            restore_tests=[RestoreTest.from_dict(t) for t in data.get("restore_tests", [])],
        )

    def to_dict(self) -> dict:
        return {
            "resource_id": self.resource_id,
            "last_backup_seen": self.last_backup_seen,
            "restore_tests": [t.to_dict() for t in self.restore_tests],
        }


@dataclass
class Policy:
    restore_test_window_days: int = 90

    @classmethod
    def from_dict(cls, data: dict) -> "Policy":
        window = int(data.get("restore_test_window_days", 90))
        if window <= 0:
            raise ValueError("restore_test_window_days must be a positive integer")
        return cls(restore_test_window_days=window)

    def to_dict(self) -> dict:
        return {"restore_test_window_days": self.restore_test_window_days}
