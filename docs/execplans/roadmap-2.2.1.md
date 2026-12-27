# 2.2.1. Implement the durable SQLite ledger

Status: APPROVED. This task adds the durable storage boundary needed by job
submission, recovery, inventory cleanup, and independent observers. Success is
observable when a private local ledger survives process restart, enforces its
relational constraints, rejects unsafe storage locations, and contains only
redacted metadata and references.

## Scope and design traceability

Roadmap task 2.2.1 requires a SQLite ledger under `$XDG_STATE_HOME/khufu`,
transactions, foreign keys, WAL, records for environments, plans, jobs, steps,
inventories, idempotency keys, events, and artefact references, and refusal of
network filesystems and repository paths. Its schema check must establish that
no column can hold secret values.

Follow [Khufu design §11.1](../khufu-design.md#111-ledger) for location,
durability, ownership, schema and concurrency contracts. Preserve the accepted
architecture in [§4](../khufu-design.md#4-architecture) and the secret and
evidence rules in [§13](../khufu-design.md#13-evidence-secrets-and-delivery).
Roadmap 2.2.2 owns job and step transition semantics. This task stores the
records and constraints those transitions will use, but does not implement
workers, command execution, job state transitions, or a second execution path.

Reuse the domain and port boundaries established by task 1.5.1. Keep SQLite
types and SQL in the adapter. Keep database selection and transaction
coordination in the application service. Domain records remain immutable, pure
values. Do not expose a production extension point for test doubles.

## Invariants and proof sketch

The relational model must satisfy these properties.

- Every child row references an existing parent through an enabled foreign
  key. Deleting or changing a referenced identity follows the documented
  restriction or cascade policy.
- A write transaction is all-or-nothing. A process interruption cannot leave
  a partially inserted job graph or event record.
- Each stored field has a documented semantic type and bounded meaning. No
  field stores credential material, raw secret-bearing command output, or an
  unredacted input value. Artefact references identify separately stored,
  redacted evidence and do not embed it.
- Ledger selection resolves to a private local directory outside repository
  roots and rejects network filesystems before creating or mutating the DB.
- Idempotency uniqueness is scoped to the owning environment and operation
  scope defined by the design. Reusing the same key in another scope remains
  independent.
- Concurrent connections observe committed transactions only. SQLite uses
  WAL and a finite busy timeout, with bounded and stable failure reporting.

The abstract model is a finite set of typed rows with parent-child
relationships and an append-only event relation. The representation relation
maps each row to one SQLite table row, with IDs and foreign keys preserving
identity. The principal lemmas are that insert sequences preserve referential
integrity, rollback restores the pre-transaction model, and the declared column
allowlist excludes secret-bearing fields. Validate these obligations with
schema inspection, transaction fault injection, foreign-key violation tests,
and round-trip tests. A formal solver is not warranted for this ordinary SQLite
adapter.

Schema inspection cannot prove that arbitrary future callers will never put
secret bytes into an otherwise permitted text field. The design must therefore
store only explicitly redacted values and typed references at this boundary,
reject known secret-bearing key names, and test generated secret canaries
through every write API. State this limitation in the implementation
documentation. Do not claim that SQL column types alone prove absence of
secrets.

## Acceptance criteria

- The ledger is created in the resolved `$XDG_STATE_HOME/khufu` location with
  owner-only directory and file permissions. An unset XDG variable follows the
  design's specified fallback. Symlink, repository-root, network filesystem,
  and unsafe-permission cases fail before database mutation.
- The schema contains environments, plans, jobs, steps, inventories,
  idempotency keys, events, and artefact references, with versioned migration
  metadata, required indexes, uniqueness constraints, and foreign keys.
- Unsupported or malformed schema versions are rejected before enabling WAL
  or performing any other database mutation. A test opens the same database
  afterwards and verifies its bytes and prior schema version are unchanged.
- Permission and generated-canary checks inspect the main database and any
  `-wal`, `-shm`, or rollback-journal files while the connection is open and
  WAL activity is present. The test scans file bytes as well as query results
  and diagnostics.
- Every connection enables and verifies foreign-key enforcement and WAL. The
  busy timeout and transaction behaviour are explicit and tested.
- Schema tests compare actual table and column declarations to an explicit
  allowlist. No credentials, secret values, raw output, or unrestricted payload
  columns are present. Generated canaries are absent from database bytes, query
  results, errors, and logs after redaction.
- Tests establish rollback after a failure between related writes,
  persistence across independent process connections, migration from an empty
  database, and deterministic refusal of unsupported schema versions. Inject a
  failure partway through schema creation, reopen the database, and verify the
  preceding schema remains usable. Interrupt a transaction after its first row
  write, then use a second process to verify that none of the transaction's
  rows became visible.
- A database-level unique constraint enforces the design's scoped
  idempotency-key identity under two concurrent connections.
- The application service uses the storage port and the adapter remains
  replaceable in tests without becoming a production plugin mechanism.

## Non-goals

This increment does not implement job submission, state-machine transitions,
idempotency behaviour, worker supervision, per-environment locks, observer
commands, pruning, cluster operations, or a general database backend
abstraction. It does not store plaintext credentials or full process output.

## Milestones

### M1. Map the existing storage contracts

Inspect the domain, application, ports, schemas, tests, and dependency rules
introduced by 1.5.1. Confirm no ledger or equivalent persistence adapter
already exists. Write a table-and-column inventory from design §11.1 and record
which later task owns each field's behaviour. Define the XDG resolution,
network-filesystem detection, repository containment, permissions, migration,
and busy-timeout policy from the accepted design before coding.

Acceptance: a reviewed schema sketch maps every roadmap entity to its
relationships and identifies every text-like column's purpose and bound.

### M2. Add red schema and location tests

Test empty-database migration, exact schema, foreign keys, WAL, permissions,
invalid paths, repository containment, unsupported versions, migration failure,
scoped idempotency uniqueness, and rollback. For the unsupported version test,
capture the database digest and schema version before opening, attempt the
open, and verify after reopening that both are unchanged. Keep a connection
open while generating canary-bearing rejected and accepted writes so that WAL,
SHM, and journal files can be scanned before SQLite removes them. Add generated
canaries at the application write boundary and assert that persisted rows,
database bytes, and diagnostics do not contain raw, URL escaped, or base64
canary values. Ensure each assertion is reached and include a negative control
that attempts an invalid foreign key and observes the expected integrity
failure.

Acceptance: each new behaviour fails before implementation for its intended
reason. No passing skip is accepted for required filesystem or SQLite tests.
Inject failure after at least one schema statement and after at least one row
write in a multi-row transaction. A second process must observe the unchanged
pre-transaction state.

### M3. Implement the adapter and application boundary

Reject an unsupported schema version before setting WAL mode or beginning any
schema write. Implement schema migration and typed records in the SQLite
adapter. Add the application service operations needed to create, read, and
transactionally link the records in this task. Use explicit SQL transactions
and parameterized queries. Make filesystem checks before opening the database.
Keep schema migrations deterministic and fail closed on newer or malformed
versions.

Acceptance: the tests from M2 pass, including rollback and a second process
reading only committed records.

### M4. Verify integration and document limits

Exercise the storage port through the application service, validate module
dependency direction, and update the developer and design documentation for the
storage API, location policy, migration behaviour, and secret boundary. Run all
repository gates in the order below and report exact outcomes.

Acceptance: no contract requires a later task to bypass the ledger adapter, and
every limitation about schema-level secret guarantees is explicit.

## Exact validation commands

Run commands from the Khufu repository root using its locked CPython 3.14
environment. Capture full output in `/tmp` logs and retain the exit status.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

Run focused tests during M2 and M3 with the exact test paths added by the
implementation, for example:

```sh
uv run --locked pytest -q tests/test_ledger_schema.py
uv run --locked pytest -q tests/test_ledger_locations.py
uv run --locked pytest -q tests/test_ledger_transactions.py
```

Replace example paths if the established 1.5.1 test layout provides a
co-located equivalent. Do not mark a gate passed if a required command cannot
run. Audit may report the unpublished local project as unavailable on PyPI;
record that distinction without treating it as dependency audit coverage.

## Failure handling and recovery

If XDG resolution or filesystem classification is ambiguous, stop before
creating a ledger and resolve it against design §11.1. Do not guess whether a
mount is local. If SQLite returns busy, expose a bounded stable error and leave
the transaction rolled back. If migration fails, preserve the original
database, report the migration identifier without row contents, and verify that
reopening sees the prior schema version. Never delete or rewrite a user's
ledger as automatic recovery.

If a test finds secret bytes in the database, stop implementation, identify the
write boundary with a synthetic canary, and correct the application redaction
or accepted stored-field model. Do not weaken the canary scan or schema
assertion. For a failed migration, retain the failing DB in the test fixture
and prove rollback before changing migration code.

## Rollback

Before a schema migration, create a test-only backup and exercise restoration
against a disposable database. Runtime code must not silently downgrade or
delete a user's ledger. Rollback of this code change means reverting the
adapter and migration together while retaining compatible read behaviour for
any already-created schema, or adding a reviewed forward migration. Do not
claim rollback safety until that behaviour has been tested.

## Completion record

During execution, update this plan with the implementation revision, schema
version, exact commands and exit statuses, test counts, artefact or wheel
identities where applicable, and remaining limitations. Link any consumer
witnesses and record failed or blocked evidence. Keep credentials and raw
unbounded logs out of the plan.
