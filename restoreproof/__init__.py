"""RestoreProof — read-only restore-test evidence for cloud databases.

Inventories databases, tracks backup and restore-test coverage against a
policy window, and emits a tamper-evident, auditor-ready evidence pack.
This slice is strictly read-only: it never executes a restore and never
writes to any cloud account.
"""

__version__ = "0.1.0"
