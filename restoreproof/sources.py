"""Inventory sources.

Two implementations:
- JsonFileSource: reads a JSON file (offline, sample data, tests).
- AwsRdsSource: AWS RDS + AWS Backup via boto3, imported lazily so the
  tool runs fine without boto3 installed. Read-only API calls only.
"""
from __future__ import annotations

import json
from pathlib import Path

from .models import Resource, fmt_ts


class JsonFileSource:
    """Load the database population from a JSON file.

    Expected shape: a list of objects, or {"resources": [...]}.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def list_resources(self) -> list[Resource]:
        data = json.loads(self.path.read_text(encoding="utf-8"))
        rows = data["resources"] if isinstance(data, dict) else data
        return [Resource.from_dict(r) for r in rows]


class AwsRdsSource:
    """Inventory AWS RDS instances in one account/region (read-only).

    Uses DescribeDBInstances for the population. Snapshot and AWS Backup
    restore-job observations are exposed as helper methods for callers
    that build ledger observations; nothing here writes to AWS.
    boto3 is imported lazily in __init__.
    """

    def __init__(self, region: str, profile: str | None = None):
        try:
            import boto3  # lazy: optional dependency
        except ImportError as exc:  # pragma: no cover - depends on env
            raise RuntimeError(
                "boto3 is required for the AWS source: pip install boto3"
            ) from exc
        session = boto3.session.Session(profile_name=profile, region_name=region)
        self._rds = session.client("rds")
        self._backup = session.client("backup")
        self.region = region
        sts = session.client("sts")
        self.account = sts.get_caller_identity()["Account"]

    def list_resources(self) -> list[Resource]:
        resources: list[Resource] = []
        paginator = self._rds.get_paginator("describe_db_instances")
        for page in paginator.paginate():
            for inst in page.get("DBInstances", []):
                resources.append(
                    Resource(
                        id=inst["DBInstanceIdentifier"],
                        engine=inst.get("Engine", ""),
                        account=self.account,
                        region=self.region,
                        created=fmt_ts(inst.get("InstanceCreateTime")),
                        arn=inst.get("DBInstanceArn"),
                    )
                )
        return resources

    def latest_snapshot_times(self) -> dict[str, str]:
        """resource id -> ISO time of its newest available snapshot."""
        latest: dict[str, str] = {}
        paginator = self._rds.get_paginator("describe_db_snapshots")
        for page in paginator.paginate(SnapshotType="automated"):
            for snap in page.get("DBSnapshots", []):
                if snap.get("Status") != "available":
                    continue
                rid = snap["DBInstanceIdentifier"]
                when = fmt_ts(snap.get("SnapshotCreateTime"))
                if when and (rid not in latest or when > latest[rid]):
                    latest[rid] = when
        return latest

    def restore_jobs(self) -> list[dict]:
        """Completed AWS Backup restore jobs (raw dicts, read-only)."""
        jobs: list[dict] = []
        token = None
        while True:
            kwargs = {"MaxResults": 100}
            if token:
                kwargs["NextToken"] = token
            resp = self._backup.list_restore_jobs(**kwargs)
            jobs.extend(resp.get("RestoreJobs", []))
            token = resp.get("NextToken")
            if not token:
                return jobs
