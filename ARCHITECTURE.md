# RestoreProof — Architecture

## Components

```
            ┌────────────────┐      ┌──────────────────┐
 inventory  │    sources     │      │      ledger      │
 ─────────► │ JsonFileSource │      │ build / merge    │
            │ AwsRdsSource   │      │ (pure functions) │
            └───────┬────────┘      └────────┬─────────┘
                    │  list[Resource]        │ dict[id, LedgerEntry]
                    └───────────┬────────────┘
                                ▼
                        ┌──────────────┐   Policy
                        │    report    │ ◄─────────
                        │ compute_status│
                        │ build_rows    │
                        └──────┬───────┘
                               ▼
                     evidence pack (dir | zip)
              report.md · evidence.csv · evidence.json
                        manifest.json (SHA-256 chain)
```

- **`models.py`** — `Resource`, `LedgerEntry`, `RestoreTest`, `Policy`
  dataclasses plus ISO-8601 parsing. Plain dicts at the edges (JSON in/out),
  dataclasses inside.
- **`sources.py`** — pluggable inventory. `JsonFileSource` for offline use;
  `AwsRdsSource` (boto3, lazy import, `Describe*`/`List*` only) for AWS RDS,
  with helpers for newest snapshot times and AWS Backup restore jobs.
- **`ledger.py`** — pure merge functions: inventory + backup observations +
  restore-test records → coverage ledger. No I/O except `load_ledger` /
  `dump_ledger`. Purity is deliberate: the merge rules are the product's
  core logic and are unit-tested directly.
- **`report.py`** — status computation and pack rendering.
  Status precedence: `NO BACKUP` > `NEVER TESTED` > `OVERDUE` > `OK`;
  a test exactly at the policy-window boundary counts as OK.
  `manifest.json` SHA-256-hashes every other pack file and carries the
  generation timestamp, so any later edit to the evidence is detectable.
- **`cli.py`** — argparse CLI (`inventory`, `report`). No write path exists
  anywhere in this slice.

## Data flow

1. A source produces the population (`Resource` list) — the denominator an
   auditor cares about. Completeness comes from the source, not from a
   hand-maintained list, which is the spreadsheet failure mode this tool
   exists to remove.
2. Backup observations (newest snapshot/backup per resource) and restore
   test records are merged into the ledger.
3. The report joins population × ledger × policy, computes per-resource
   status and the exceptions list, and renders the pack.

## Extending: slice 2 (orchestrated restore tests)

Add a `runner` module beside `sources`:

- A scheduler picks resources whose ledger status is OVERDUE / NEVER TESTED.
- The runner restores the newest backup into an **isolated** target
  (dedicated subnet/security group, `restoreproof-*` naming, mandatory
  cleanup), times it (→ RTO), and records the backup's timestamp (→ RPO).
- Customer-configured **read-only validation queries** run against the
  restored instance and return counts/hashes only — no row data leaves the
  account.
- The result is appended to the ledger as a `RestoreTest`; a human approver
  signs off in the pack. Slice 1's report code consumes it unchanged.

The runner is the only component that would ever need write permissions,
and it can ship as a separate deployment with its own scoped role so the
read-only core stays read-only.

## Extending: slice 3 (GCP / Azure / SaaS databases)

New sources implement the same one-method interface
(`list_resources() -> list[Resource]`) plus optional observation helpers:

- GCP: Cloud SQL instances + backup runs; restore via the Cloud SQL Admin
  API's point-in-time-restore endpoints.
- Azure: Azure Database for PostgreSQL/MySQL flexible servers + Azure
  Backup vault reports.
- SaaS/managed (Neon, Supabase, Atlas): restore APIs are inconsistent —
  coverage there is best-effort and must be labelled as such in the pack
  rather than silently absent from the population.

Because status, ledger, and pack logic are source-agnostic, each new estate
is an adapter, not a rewrite.
