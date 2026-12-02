"""RestoreProof CLI.

Subcommands:
  inventory  print the database population from a source
  report     build an evidence pack from inventory + ledger + policy

Read-only: no subcommand writes to any cloud account or executes a restore.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .ledger import load_ledger
from .models import Policy
from .report import build_rows, write_pack
from .sources import AwsRdsSource, JsonFileSource


def _load_inventory(args) -> list:
    if args.source == "aws":
        return AwsRdsSource(region=args.region, profile=args.profile).list_resources()
    return JsonFileSource(args.inventory).list_resources()


def cmd_inventory(args) -> int:
    resources = _load_inventory(args)
    print(json.dumps([r.to_dict() for r in resources], indent=2))
    print(f"# {len(resources)} resources", file=sys.stderr)
    return 0


def cmd_report(args) -> int:
    resources = _load_inventory(args)
    ledger = load_ledger(args.ledger) if args.ledger else {}
    policy_data = json.loads(Path(args.policy).read_text(encoding="utf-8")) if args.policy else {}
    policy = Policy.from_dict(policy_data)
    now = datetime.now(timezone.utc)
    rows = build_rows(resources, ledger, policy, now)
    out = write_pack(args.out, resources, ledger, policy, now=now, as_zip=args.zip)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    print(f"Evidence pack written to {out}")
    print(f"Population: {len(rows)} | {summary}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="restoreproof", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add_source(p):
        p.add_argument("--source", choices=["json", "aws"], default="json")
        p.add_argument("--inventory", help="JSON inventory file (json source)")
        p.add_argument("--region", help="AWS region (aws source)")
        p.add_argument("--profile", help="AWS profile (aws source)")

    p_inv = sub.add_parser("inventory", help="list the database population")
    add_source(p_inv)
    p_inv.set_defaults(func=cmd_inventory)

    p_rep = sub.add_parser("report", help="build an evidence pack")
    add_source(p_rep)
    p_rep.add_argument("--ledger", help="ledger JSON file")
    p_rep.add_argument("--policy", help="policy JSON file")
    p_rep.add_argument("--out", required=True, help="output directory (or .zip path with --zip)")
    p_rep.add_argument("--zip", action="store_true", help="write a zip pack instead of a directory")
    p_rep.set_defaults(func=cmd_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
