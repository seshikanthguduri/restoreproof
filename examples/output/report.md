# RestoreProof — Restore-Test Evidence Report

Generated: 2026-12-02T16:03:01Z (system-generated; not screenshots)
Policy: every in-scope database restore-tested within 90 days.

## Control mapping

| Framework | Control | Requirement |
|---|---|---|
| SOC 2 (AICPA TSC) | A1.2 / A1.3 / CC7.5 | Recovery procedures, including backup restoration, are tested. |
| ISO/IEC 27001:2022 | Annex A 8.13 | Backup copies shall be maintained and regularly tested. |
| HIPAA (45 CFR) | 164.308(a)(7)(ii)(A) and (D) | Data backup plan; testing and revision procedures. |
| NIST SP 800-53 | CP-4 / CP-9 | Contingency plan testing; information system backup. |

## Summary

- Population: 5 databases
- OK: 2
- OVERDUE: 1
- NEVER TESTED: 1
- NO BACKUP: 1

## Coverage

| Resource | Engine | Region | Last backup | Last restore test | RTO (s) | RPO (s) | Validation | Approver | Status |
|---|---|---|---|---|---|---|---|---|---|
| analytics-replica | postgres | us-west-2 | 2026-11-30T22:45:00Z | - | - | - | - | - | NEVER TESTED |
| billing-prod | mysql | us-east-1 | 2026-12-01T04:30:00Z | 2026-05-22T10:15:00Z | 1530 | 7200 | passed | J. Alvarez | OVERDUE |
| legacy-reporting | mariadb | eu-west-1 | 2026-11-29T01:10:00Z | 2026-10-30T09:00:00Z | 2210 | 5400 | passed | M. Okafor | OK |
| orders-prod | postgres | us-east-1 | 2026-12-01T03:00:00Z | 2026-11-18T14:05:00Z | 842 | 3600 | passed | J. Alvarez | OK |
| sessions-cache-db | mysql | us-west-2 | - | - | - | - | - | - | NO BACKUP |

## Exceptions

- analytics-replica: NEVER TESTED
- billing-prod: OVERDUE
- sessions-cache-db: NO BACKUP
