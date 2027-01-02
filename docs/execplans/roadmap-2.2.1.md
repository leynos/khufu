# 2.2.1. Implement the durable SQLite ledger

Status: Implemented and integrated with its parents through `ca9bf972`, which
passed all eight local gates with 1,042 tests. Formal review and qualification
after PR #66 lands remain open.

This task adds the durable storage boundary needed by job submission, recovery,
inventory cleanup, and independent observers. Success is observable when a
private local ledger survives process restart, enforces its relational
constraints, rejects unsafe storage locations, and contains only redacted
metadata and references.

## Scope and design traceability

Roadmap task 2.2.1 requires a SQLite ledger under `$XDG_STATE_HOME/khufu`,
transactions, foreign keys, WAL, records for environments, plans, jobs, steps,
inventories, idempotency keys, events, and artefact references, and refusal of
network filesystems and repository paths. Its schema check must establish that
no column can hold secret values.

Follow [Khufu design §11.1](../khufu-design.md#111-ledger) for location,
durability, ownership, schema and concurrency contracts. Preserve the accepted
architecture in [§5](../khufu-design.md#5-architecture) and the secret and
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

### Implementation evidence on 27 December 2026

The planning checkpoint is `c8ac36d` on task 1.5.1 at `93f57e6`. The CodeGraph
survey found no existing Khufu ledger. The schema inventory is in
`khufu/adapters/ledger_schema.py` and independently asserted in
`tests/test_ledger_schema.py`. The developer guide maps the eight record types,
key scopes and private state policy. Version 1 accepts only typed SHA-256
identities as 32-byte blobs. It has no generic text, credential field,
arbitrary metadata or command arguments. No check on these bytes can establish
that a caller has not forged a digest. The adapter assumes trusted ancestors
that remain stable during verification and open.

The initial schema test failed at collection because the adapter was absent. A
later behavioural run exposed an unavailable runtime annotation in the observer
fixture. After correction, the following commands succeeded with CPython 3.14.

- `uv run --locked pytest -q tests/test_ledger*.py` passed 19 cases,
  including the behavioural scenario, generated identities, an actual worker
  exit inside an open write and an observer opening during a transaction.
- `uv run --locked pytest -q tests/test_import_boundaries*.py` passed 74 cases.
- Ruff 0.17.8, ty 0.0.56 and the pinned DF12 Pylint checks passed on the
  changed Python files. CodeScene scored the three adapter modules 10.00.

An in-memory replacement of the environment column list with
`environment,credential` failed the independent allowlist assertion. Removing
the step foreign key made the orphan insertion succeed and failed the expected
refusal. Neither mutation was persisted. A separate injected second-statement
failure left no table and version zero. The test restored an empty backup and
verified that migration could subsequently complete. The schema checks also
reject a foreign database claiming version one.

All local gates passed after integration with `b910a10`, including 418 tests
and five snapshots with a single pytest worker. See the PR for hosted results.
This storage increment does not establish consumer deployment or release
qualification. A platform lock and consumer images are unnecessary for these
local database checks.

### Reviewed recovery correction before publication

The first adapter could verify individual digests but a recovering observer
could not find the unknown rows from a known environment or job. Under §11.1
extend the unpublished version 1 schema with an ordered event sequence and a
closed event kind, and provide environment and job queries on the existing
port. Resolve plan and inventory references against a protected immutable
object directory and verify their content before returning it. No arbitrary
payload enters SQLite. Hash direct constructor inputs even for exactly 32
bytes, and reserve binary digest reconstruction for the storage decoder.
Exercise a new observer after process exit, unrelated scopes, ordering, missing
and altered files, and a 32-byte generated canary. Record changed line counts,
lint repairs and focused results before full gates. Keep event transition rules
and worker execution deferred to 2.2.2 and later tasks.

The reviewed correction adds 138 net production lines and 88 net test lines
against the previously staged tree, including the new recovery fixture. It
keeps the existing storage port. The new `owned` query scopes plans and
resources by environment. The `events` query orders typed intent and outcome
records by SQLite integer primary key. Both public digest constructors hash
their inputs. The canary test now exercises an exactly 32-byte input.

The recovery case first failed to import the absent resolver. The initial
schema change then broke the artefact foreign key by changing the default event
primary key to the sequence. Referencing the unique event digest explicitly
restored the original relationship. A spawned writer now publishes two
immutable objects and commits the graph before exiting. A new reader starts
with the job identity, obtains its environment and verifies both objects and
the ordered events. Missing and altered objects fail closed.

The integrated focused command
`uv run --locked pytest -q tests/test_ledger*.py tests/test_import_boundaries*.py`
passed 105 tests, including 21 ledger cases. Ruff, ty and DF12 passed.
Documenting the nested mount fixture restored 100% focused interrogate
coverage. CodeScene scored the three adapter modules 10.00 after factoring the
two enumeration paths into one typed query. The 418-test run above includes
these recovery changes.

### Hosted coverage repair

The integrated candidate at `24c1ce999cf926860edc55b6574641a8bded4967` passed
456 tests locally.
[Hosted run 52121556375](https://github.com/leynos/khufu/actions/runs/52121556375)
failed before either ledger writer started. In instrumented xdist workers the
multiprocessing spawn path imported frozen `runpy`, and SlipCover raised an
attribute error while constructing its loader for that module.

The following focused reproduction used the hosted SlipCover 1.1.0 and xdist
3.8.0 with two workers on local CPython 3.14.7. The hosted interpreter was
3.14.11. Both tests failed with the same missing `get_resource_reader`
attribute before repair and both passed afterwards.

```sh
mkdir -p build
CI=true PYTEST_XDIST_AUTO_NUM_WORKERS=2 \
  uv run --locked --with slipcover==1.1.0 --with coverage \
  python -m slipcover --branch --xml --out build/ledger-coverage.xml \
  -m pytest -v -n auto tests/test_ledger_recovery.py::test_recover \
  tests/test_ledger_transactions.py::test_interrupted
```

The test helper now runs the same writer bodies in a fresh interpreter through
a Cuprum catalogue allowing only the current Python executable. The 20-second
timeout, commit and interruption exit codes, process exit during an open
transaction, and subsequent independent reads are preserved. The XML includes
branch and line measurements for the ledger adapters. No coverage exclusion or
production change was needed. This focused result does not establish the hosted
result for the repaired head.

### Ledger safety and coverage after process isolation

[Hosted run 52122723974](https://github.com/leynos/khufu/actions/runs/52122723974)
on `97eee929417eb7d237831f8d05c73527be1026de` passed the tests. Coverage fell
from 97.99% to 96.45%, exceeding the one percentage point tolerance. Repeat the
focused measurement before and after the repair with distinct XML output names.

```sh
mkdir -p build
CI=true PYTEST_XDIST_AUTO_NUM_WORKERS=2 \
  uv run --locked --with slipcover==1.1.0 --with coverage \
  python -m slipcover --branch --xml --out build/ledger-coverage-after.xml \
  -m pytest -q -n auto tests/test_ledger*.py
```

All 21 original cases and all 32 revised cases passed in their respective runs.
For the ledger modules under `khufu/` in the focused XML, sum the covered and
valid lines and branch outcomes before calculating percentages. Line coverage
rose from 277/294 (94.22%) to 289/294 (98.30%). Branch coverage rose from 45/54
(83.33%) to 51/54 (94.44%). The three adapters covered 228/231 lines and 48/50
branches after repair. The remaining five production lines are imports guarded
by `TYPE_CHECKING`. Repository-wide coverage still requires the integrated run.
No exclusions changed.

The new cases reject hard links to the database or sidecars, ambiguous
directories, an unreadable database, unavailable WAL and writes outside an
explicit transaction. A second opener commits between initial inspection and
migration, proving the delayed opener preserves the winning state. A separate
recovery test reuses the publisher to remove an inventory object and verify
that ownership, job and plan survive. The independent process and crash tests
still run. The record union must map completely to distinct storage tables.

A process-local mutation that opened an implicit transaction inside insert
failed the missing-transaction assertion. The unmodified code passed the same
case under SlipCover. All five changed test files scored 10.00 in CodeScene.

### Integrated candidate and assessment 8123060042

PR #71 at `59f8c60b16742082bc337aee99bcbfb4f2ed28eb` passed the following local
commands in order. Each exited 0. The test target used one worker.

- `make fmt`
- `make check-fmt`
- `make typecheck`
- `make lint` (84 boundary tests)
- `make test` (507 tests and five snapshots)
- `make test-workflow-contracts`
- `make audit` (unpublished local `khufu-cli` omitted by the auditor)
- `make markdownlint`
- `make nixie`

The hosted
[Act validation](https://github.com/leynos/khufu/actions/runs/52124869924) and
[CI](https://github.com/leynos/khufu/actions/runs/52124869938) both reported
success on that head. These results precede the review repair.

The mount, fresh-process recovery and shared-content inventory tests failed on
the assessed head. The repair qualifies the nearest existing backing mount
before creation and preserves checks for links and repositories along the
entire path. A controlled mount classification models a local mount under an
unsupported ancestor. It does not establish a new host qualification.

Version 1 is still unpublished. The inventory key now includes the environment
because the resource digest addresses content without encoding proven live
ownership. The exact schema check refuses earlier experimental definitions. Do
not reuse an experimental database as migration evidence for task 2.2.2. Use
the corrected version 1 definition as its predecessor. The scoped idempotency
key and operation conflict policy are unchanged for task 2.2.3.

Starting with only a job identity, the reader discovers a pending step and
resolves both redacted evidence objects by event. Separate connections contend
for the same key with distinct job identities. The loser sees the busy result,
then the uniqueness failure on retry, without persisting its job. A different
scope permits the same key. Independent declaration checks cover SQL types,
nullability, defaults, key positions, hidden columns, digest widths, event
kinds and strict tables. All eight record shapes round-trip in the canary test.

```sh
uv run --locked pytest tests/test_ledger*.py tests/test_import_boundaries*.py -q --tb=short
```

The command exited 0 with 119 tests. The two-worker SlipCover command above
with output `build/ledger-coverage-rev.xml` exited 0 with 35 tests. Production
ledger coverage was 309/314 lines and 55/58 branches. Three isolated mutations
each exited 1 in the corresponding test. These relaxed the artefact digest
width, made the scoped key depend on job identity and logged a generated canary
in Base64. The mutation harness discarded captured output. Repeat integrated
gates and hosted checks for this revision.

### Assessment 8123505263 and object recovery

For PR #71 at `3bddabbfea36f2f28d8f3192e1609b241ced63dd` the local commands
below each exited 0 in order. The test target ran with `PYTEST_XDIST_WORKERS=1`
in the environment.

- `make fmt`
- `make check-fmt`
- `make typecheck`
- `make lint`
- `make test` (520 tests)
- `make test-workflow-contracts`
- `make audit` (the local project remains unpublished)
- `make markdownlint`
- `make nixie`

The hosted
[Act validation](https://github.com/leynos/khufu/actions/runs/52126762184) and
[CI](https://github.com/leynos/khufu/actions/runs/52126762062) succeeded on
this head. These results precede the following repair.

Integrated `d3ea0e3d6641997b0da1a746b9a8d006ef013a88` before editing. The
relative object directory and migration diagnostic regressions both failed on
the integrated base (pytest exit 1). The shared path check now rejects relative
paths and parent traversal before checking the entire ancestry. The storage
adapter validates location and permissions. The application verifies bytes from
the `ObjectReader` port against the expected identity. This keeps the same
digest guarantee when a test substitutes a reader.

An injected second schema statement failure reports
`ledger migration v1 transaction failed` without exposing SQL or row contents.
The rollback test reopens version 0 with no partial tables. Bypassing digest
verification in a process-local mutation failed the substitute reader test
(exit 1). The following focused command passed 121 tests (exit 0).

```sh
uv run --locked pytest tests/test_ledger*.py tests/test_import_boundaries*.py -q --tb=short
```

All six changed Python files scored 10.00 in CodeScene. Repeat integrated and
hosted gates before accepting this repair.

### Assessment 8123870263 and reader boundary

For `a56a877d332cb5a30b1766c2915c1ce1dba2cbf8`, the integration lead reported
exit 0 for each of `make fmt`, `make check-fmt`, `make typecheck`, `make lint`,
`make test` (541 tests), `make test-workflow-contracts`, `make audit`
(excluding the unpublished project), `make markdownlint` and `make nixie`.
Hosted
[Act validation](https://github.com/leynos/khufu/actions/runs/52129099411) and
[CI](https://github.com/leynos/khufu/actions/runs/52129099400) succeeded. These
results cover the previous repair only.

The next repair preserves the busy classification and identifies migration v1.
Check all foreign keys independently, exercise SQLite constraints, reject
schema drift, and verify that read access never creates a missing database or
changes its contents. Split read and write capabilities at the port. Read-only
SQLite must still observe committed WAL frames. Never use immutable mode
against a live database. Reuse the existing write transaction and connection
boundary for application services that require both capabilities.

The migration contention and caller exception tests failed before the repair
(pytest exit 1). A competing connection now holds a real writer reservation.
The opener reports `ledger migration v1 busy`, preserving version 0 with no
partial tables. Setup failure translation ends before yielding the connection.
The caller's own operating system exception keeps its type. The following
focused check passed 137 tests (exit 0).

```sh
uv run --locked pytest tests/test_ledger*.py tests/test_import_boundaries*.py -q --tb=short
```

A process-local control removed each of the seven foreign keys independently.
For plans, jobs, steps, inventories, idempotency, events and artefacts, both
the corresponding orphan insert and the independent SQLite declaration check
caught the mutation. Removing the environment digest width or event kind
constraint separately caused the corresponding invalid insert to succeed and
the test to fail. The controls did not change tracked schema declarations.

The read-only connection rejected direct deletion and preserved database and
existing WAL bytes across all five queries. A missing database or parent
directory remained absent. A cold read may require SQLite's own coordination
files. The tests deliberately allow that effect while forbidding database
initialization, migration and writes. The path checks reject tmpfs, and the
alias assertions require the exact original directory entries even for a
symlink at the main database name.

The review also suggested an optional logging observer. This increment keeps
bounded failure messages and does not add a separate telemetry interface. The
nine local gates above passed with 557 tests and five snapshots on the review
repair based on `a56a877`. At `40de32ff6f52642063349fc7dae58ea21d760fea` both
[Act validation](https://github.com/leynos/khufu/actions/runs/52132146258) and
[CI](https://github.com/leynos/khufu/actions/runs/52132146262) passed.

### Assessment 8124226662 and independent refusal controls

Distinguish a busy WAL switch from a busy migration, verify foreign keys on
each connection and restrict SQLite exception translation to adapter work.
Exercise object privacy and reader WAL refusal under mutations. Keep reference
decoding inside the adapter and generate scoped key, width, event kind and
ordering cases without adding a separate runtime extension point.

Before repair, a rollback-journal reservation, an observer foreign-key check
and a caller-raised SQLite exception each failed their new assertions (pytest
exit 1). The WAL reservation control still passed. Setup now reports
`ledger busy` while the migration transaction retains
`ledger migration v1 busy`. Both refusals preserve the original journal mode,
empty schema and version 0. A real SQLite authorizer that ignores the
foreign-key assignment also causes the read-only open to refuse access.

The transaction translates SQLite errors only around its own statements, commit
and rollback. A caller-raised SQLite exception retains object identity, rolls
back a pending insert and leaves the writer reusable. The storage codec
validates restored reference width before constructing an opaque digest.
Bounded Hypothesis examples exercise key scope, malformed widths, the event
kind constraint, and insertion versus digest ordering.

Removing directory validation allowed a public object directory. Removing file
validation allowed a public file and a hard-linked file. Removing the reader's
WAL check accepted an initialized rollback journal. All four process-local
mutations failed their intended refusal assertions. The following command
passed 148 tests (exit 0).

```sh
uv run --locked pytest tests/test_ledger*.py tests/test_import_boundaries*.py -q --tb=short
```

Ruff, ty, Pylint, DF12, interrogate, Skylos, Vulture and Nose checks passed.
All fourteen ledger Python files scored 10.00 in CodeScene. All nine local
gates passed with 568 tests and five snapshots on the repair to `40de32f`. Logs
are at `/tmp/<target>-khufu221-pr71-wal-reader.out`. Hosted checks are separate.

### Discovery integration

The combined candidate `e0a6e8e` with `4158b7b` passed all nine local gates,
including 604 tests. Logs are at `/tmp/<target>-khufu-roadmap-2.2.1.out`. The
audit excluded the unpublished local package.

### Discovery integration review and refusal controls

Commit `084bfe9a9b833c026aa021460a20816dd1310d4a` records the integrated
604-test local gate result above. Hosted Act Validation run `52140864010` and
CI run `52140863908` both passed on that exact head. Assessment `8125653128`
answered request `8125623944` without identifying further implementation
defects. Separate pre-merge checks identified two missing negative controls and
a documentation gap.

Design §11.1 now records the supported filesystems, procfs mount identity check
and repository exclusions. One new test verifies that a bare repository
ancestor stops creation before the directory or database appears. Another holds
an uncommitted write and proves a rival cannot enter its transaction body
before obtaining the writer reservation. After commit the rival sees the
committed record.

Removing the bare repository condition in memory let the database open.
Replacing `BEGIN IMMEDIATE` with `BEGIN` in a separate process allowed the
rival read. Each mutation failed the corresponding test with pytest exit 1. The
unmodified adapter passed all 66 ledger tests on ext4 with the following
command. Ruff format, Ruff check and ty passed on the two changed test files.

```sh
uv run --locked pytest -q tests/test_ledger*.py --tb=short
```

### Integrated verification at `3ab44e4`

The tested revision was `3ab44e40b6ebe34f311e0cc3444379737f72f80a` with parent
`0a350707d200f889f38433d06dc52d370b21cd43`. Each command below exited zero. The
test target passed 634 tests and 5 snapshots. The audit excluded the
unpublished local package. Local gate logs are at
`/tmp/<target>-khufu-roadmap-2.2.1-merged-0a35070.out`.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=1
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

[Act Validation](https://github.com/leynos/khufu/actions/runs/52144165089) and
[CI](https://github.com/leynos/khufu/actions/runs/52144165104) passed on that
head. The hosted coverage run reported 634 passes, one warning and 97.17%
project coverage against a 97.99% baseline.

This verifies the version 1 ledger and includes the bare repository and writer
reservation controls. The 97.38% coverage result belongs to the earlier
`990d3b7` candidate. This task does not establish a consumer job submission
flow. PR #66 remains open. Verify the landed base, integrated head, required
checks and formal review before merge.

### PR 71 inline review 5067243155

At `22750312e44cb1f283f386a8f3ec96e6290e1b84`, test the actual recovery query
with event-owned evidence and unrelated references. Require an indexed search
for populated and empty events. Keep the existing primary key and lookup
argument order. Include the event-leading index in the initial, unpublished
version 1 declaration and its exact verification. Reject any mismatched
development schema without silently modifying it. Leave version 2 for the
existing history migration.

Before repair the actual observer query scanned the covering primary-key index.
Both index shape controls also failed (three failures, pytest exit 1). The
initial transaction now creates `artefacts_by_event` on `(event, digest)`
before publishing version 1. Its exact declaration participates in schema
verification. The two open modes refuse omitted and reversed indexes without
changing database bytes. An invalid index declaration rolled back all tables
and the version marker. A retry then initialized the empty database.

The regression traces the actual observer queries for a populated and an empty
event. It checks ordered results with a digest shared across events, then
requires an indexed search without an additional sort for each query. With
30,000 additional unrelated references, both lookups together reached zero
SQLite progress callbacks at an interval of 100 instructions. Removing the
index on that disposable connection produced 1,831 callbacks and a scan. The
control preserved identical results. These local instruction counts illustrate
the difference and are not timing thresholds.

```sh
uv run --locked pytest -q tests/test_ledger_artefacts.py --tb=short
uv run --locked pytest tests/test_ledger*.py tests/test_import_boundaries*.py -q --tb=short
```

The focused suite passed 154 tests (exit 0). Ruff, ty, Pylint, DF12,
interrogate, Skylos, Vulture and Nose passed. CodeScene scored each of the
three changed Python modules 10.00. Full gates and review remain pending.

### Integrate the current discovery contract

Merge #66 at `31ca66e` into `d7d31c9`. The zero-context diff for `khufu` and
`tests` has the same stable patch ID before and after the integration,
`497fa2e218627ddbc03a9c5be7fc8d00f7b729bf`. Run all nine gates against the
combined implementation. Keep 2.2.1 open pending qualification after #66 lands.
If integration fails, keep the published branch intact while repairing the
candidate.

Local gates began on staged tree `ef61b12f`. The formatter updated this plan.
All nine gates passed, including 906 tests. The published tree is
`7f090a11eec412797018ba02102965b7893f9c6b`.
[CI](https://github.com/leynos/khufu/actions/runs/52520602170) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52520602321)
passed at `0769735`. Earlier installed evidence remains scoped to its wheel.

### Review amendment for generated transaction histories

At `a4722ef` the orphan and interrupted-write examples use fixed orders.
Generate valid topological orders as well as invalid permutations. Compare each
insert with an independent model of the immediate parent constraints, including
cross-environment references. Require exact successful prefixes. For a
generated first failure position, including after several successful writes,
reopen the database independently. Verify the entire committed baseline and
absence of every new key, with unchanged version and indexes. An uninterrupted
valid sequence must instead persist every expected record.

Check the documented directory preconditions explicitly. Trusted ancestors must
remain stable during verification and open. Do not claim concurrent replacement
protection. Verify the controls on isolated exports by disabling foreign keys,
committing a partial prefix on failure and bypassing the directory check
separately. A missing rollback alone can be masked by close. Use the focused
ledger command above, then repeat all nine gates. Discard mutated copies and
revert only the test change if the reference model is wrong. This exercise
checks the actual SQLite adapter. A separate solver model would still need
these checks to establish correspondence.

CI runs 52521376223 and 52519206109 both reported SlipCover assertion
rewriting, Node action deprecations and missing post-job cache paths. The
workflow, dependency manifest and lock are unchanged relative to #66. No
warning filters or workflow changes are part of this test amendment.

### Generated transaction evidence

Test tree `83acb61518875809b15ec6aea2efdff33623f653` adds 224 Python lines in
two test modules. The independent model names the lookup key and immediate
parent for each of the eight record kinds. A generated priority order drives
both a legal traversal and an arbitrary permutation. A separate missing parent
insert can occur before any valid row, between writes or after the eighth row.
The explicit six-row case exercises rollback after a non-empty prefix. Wrong
environment cases use a real committed environment with an unrelated plan or
job. Each successful insert is read in its transaction. The accepted prefix
must match the model exactly. After reopening, the baseline and every candidate
key must match the predicted commit or rollback and the schema version and
indexes must be unchanged.

The ancestor check renames a trusted directory after closing the writer and
places a symlink at its former path. The path remains stable throughout each
open. Both access modes refuse the alias without changing the database. The
original directory still has its original inode and readable baseline. This
does not exercise or promise protection against concurrent replacement.

The focused ledger and import command above passed 220 cases. In three isolated
exports, check the import origin before running the affected tests. Disabling
foreign keys after setup failed all three generated cases. Changing rollback to
commit failed the independent lookup after six successful writes. Omitting the
initial directory check allowed both aliases to open and failed both controls.
Each altered run returned 1. The disposable copies were removed. The lease
`txn71.6EDCOV7x` retains `final`, `foreign.log`, `partial.log` and
`ancestor.log`. Scoped Ruff, ty and Nose passed. CodeScene scored both test
modules 10.00. Full gates and qualification after the parent lands remain open.

All nine gates passed on staged tree `f0095db7`, including 911 tests and five
snapshots. This includes the generated transaction and ancestry controls.

### Concurrent first open after review 6547637245

On top of `750e9aa`, keep exclusive creation when the initial database
inspection finds no file. Classify a competing creation as `ledger busy`
without opening the winner. Remove the second existence check because a winner
appearing between the two checks can otherwise escape validation. On retry
apply every existing ownership, type, link and mode check. Preserve ordinary
read-only and unrelated I/O failure behaviour. No migration or retry loop
belongs in this repair.

Allow up to 100 extra net Python lines and ten guide lines. Force a competing
private file and an unsafe winner after a negative existence result and at
exclusive creation. Verify the public diagnostic, untouched winner. Install a
failing SQLite connection trap for the losing call. Check a successful or
refused retry. Run the tests on both sides of the change and restore the second
check in an isolated export. Run the corrected object reader example, remove
the fixture type assertion and check the suggested private docstring against
enforced Ruff rules.

```sh
uv run --locked pytest -q tests/test_ledger_locations.py tests/test_ledger_observer.py
make fmt && make check-fmt && make typecheck && make lint
PYTEST_XDIST_WORKERS=1 make test && make test-workflow-contracts
make audit && make markdownlint && make nixie
```

Withhold publication on an unexpected diagnostic or any write to the competing
file. Revert the repair as a unit if it breaks existing readers.

#### Review example and fixture controls

Run the two developers' guide examples in sequence with a temporary ledger, a
private object directory and a mode-0600 file containing the bytes
`canonical plan` named by their digest. The old expression raised `NameError`
for `job`. The corrected example returned exactly the stored bytes. Moving the
fixture path import to type-checking scope alone failed the behavioural
scenario because the decorator evaluated the annotation. The final repair uses
the runtime import to construct both WAL observation paths. All 12 observer and
artefact cases passed. Keep the returns section on `_seed`. Replacing it with
the requested one-line docstring failed the enforced Ruff 0.17.8 DOC201 check.

Allow up to 130 net Python lines for the first-open repair, including explicit
interleaving and file metadata assertions. Keep file policy local to the
existing adapter and preserve all sidecar checks.

Both unsafe and private winners reached the connection trap after the initial
inspection on the old implementation. At exclusive creation both reported
unavailable instead of busy. All 30 location and observer tests passed after
the repair, including unrelated I/O failure. Reintroducing the second existence
check in an isolated export reached the trap twice. Restoring the inspection
result passed all 30 cases. CodeScene reports overall complexity in the
seven-function module despite mean complexity falling from 6.17 to 5.86.
Combining validation and creation in one function raised its complexity to 11.

### Separate Linux mount classification

Commit `668d566` passed the nine gates with 916 tests and five snapshots. Both
hosted checks passed. CodeScene still reported overall complexity at 9.38. Move
only the Linux file descriptor and mount table classification to
`ledger_mount.is_local`. Retain the same call sites and policy for readers,
writers and immutable objects. Both modules now score 10.00. Repeat the
location tests and nine gates. If classification changes, restore the in-module
function before proceeding.

### Integrated candidate verification

The following sequential commands each exited 0 on the candidate with index tree
`2ce4c1d9d837da63a0c3cdf489b7235a0c1a7b54`. The test suite passed 916 cases
and five snapshots with one worker.

```sh
make fmt
make check-fmt
make typecheck
make lint
PYTEST_XDIST_WORKERS=1 make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

Formatting affected only documentation. The published tree was
`dac962fa460f0939d146f39dd1bbccbc83180790` at
`c2c8ffd2b26cd75e52519c611a1a9bd498d3cdac`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52563227272) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52563227287)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.

### Durability and mount policy guards after review 6588906859

The Testing (Overall) check found two rules that no test protected.

- `test_writer_durability` requires `synchronous=FULL` on a new and a reopened
  ledger. The check proposed reading the setting through a separate raw
  connection. SQLite scopes it to one connection, and a second connection
  reported 2 while the first was set to 0, so that test could never fail. The
  new test reads the writer's own handle.
- `tests/test_ledger_mount.py` tests `is_local` directly against synthetic
  kernel tables. It covers each supported filesystem, six refused ones, other
  mounts beside the selected one, and a repeated or missing mount.

Changing FULL to NORMAL, renaming each supported filesystem, adding `overlay`
and relaxing the single-mount rule each failed these tests.

The malformed digest test now checks stored rows through a raw connection. Two
tests keep the private handle, because no public method exposes a query plan, a
reader's settings or a reader write. Comments say so. Allow 90 further test
lines for this amendment.
