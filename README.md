# RestoreProof

**Read-only restore-test evidence for cloud databases.**

## The problem

Every major compliance framework requires that backups are not just taken,
but regularly **tested by actually restoring them**:

- **SOC 2** — Availability criteria **A1.2 / A1.3** and **CC7.5**: recovery
  procedures, including restoration from backups, are tested.
- **ISO/IEC 27001:2022** — Annex **A 8.13**: backup copies shall be
  maintained and *regularly tested*.
- **HIPAA** — 45 CFR **164.308(a)(7)(ii)(A)** (data backup plan) and
  **(D)** (testing and revision procedures).
- **NIST SP 800-53** — **CP-4** (contingency plan testing) and **CP-9**
  (information system backup).

Compliance platforms automate the easy half: they check that a backup or
snapshot *exists*. The restore test itself is still evidenced by hand —
someone restores into a staging instance, takes screenshots, and maintains
a spreadsheet of which databases were tested and when. Databases missing
from the spreadsheet are never tested, and nobody notices until an auditor
(or an incident) does.

## What this tool does

RestoreProof replaces the spreadsheet:

1. **Inventory** — builds the complete database population from a source
   (AWS RDS via boto3, or a JSON file for offline use).
2. **Ledger** — a coverage ledger per database: last backup seen, and every
   recorded restore test with its measured **RTO** (restore duration),
   measured **RPO** (recovery-point age), validation result, and approver.
3. **Report** — compares the ledger against a policy window (e.g. every
   database restore-tested within 90 days), marks each database
   `OK` / `OVERDUE` / `NEVER TESTED` / `NO BACKUP`, lists the exceptions,
   and emits a tamper-evident evidence pack.

## Safety: strictly read-only

This slice **never executes a restore and never writes to any cloud
account**. The AWS source uses only `Describe*` / `List*` API calls. The
ledger records restore tests that happened (run by your existing process,
or by a future orchestrated slice); RestoreProof itself changes nothing in
your environment.

## Quickstart (offline, sample data)

```bash
cd restoreproof
python -m restoreproof report \
  --inventory examples/sample_inventory.json \
  --ledger    examples/sample_ledger.json \
  --policy    examples/policy.json \
  --out       examples/output/
```

Output:

```
Evidence pack written to examples/output
Population: 5 | NEVER TESTED=1, NO BACKUP=1, OK=2, OVERDUE=1
```

The sample population is five fictional RDS instances (PostgreSQL, MySQL,
MariaDB) with a mix of OK, OVERDUE, NEVER TESTED, and NO BACKUP coverage.
A generated pack is committed under `examples/output/`.

List the population on its own:

```bash
python -m restoreproof inventory --inventory examples/sample_inventory.json
```

### AWS source (optional)

```bash
pip install boto3
python -m restoreproof inventory --source aws --region us-east-1
```

boto3 is imported lazily — the JSON source and all tests run without it.

## Evidence pack format

The pack is a directory (or zip with `--zip`) containing:

| File | Contents |
|---|---|
| `report.md` | Human-readable summary, control-mapped (SOC 2 A1.2/A1.3/CC7.5, ISO A 8.13, HIPAA 164.308(a)(7), NIST CP-4/CP-9), with the exceptions page |
| `evidence.csv` | One row per database: last backup, last restore test, RTO, RPO, validation, approver, status |
| `evidence.json` | The same data in structured form, plus policy and control mapping |
| `manifest.json` | SHA-256 hash of every other pack file plus the generation timestamp — the pack is tamper-evident and provably system-generated, not a set of screenshots |

## Tests

```bash
python -m pytest
```

Covers status computation (including the exact policy-window boundary),
ledger merging, policy parsing, and manifest hashing.

## Roadmap

- **Slice 2 — orchestrated restore tests:** run a restore into an isolated
  target on a schedule, execute customer-configured read-only validation
  queries (counts/hashes only, no row data), measure RTO/RPO automatically,
  clean up, and write the result into the ledger. Human approver sign-off
  stays in the loop.
- **Slice 3 — more estates:** GCP Cloud SQL and Azure Database sources,
  plus managed/SaaS databases where restore APIs allow.

## License

MIT — see `LICENSE`.

---

*Assisted-by: Muse*
