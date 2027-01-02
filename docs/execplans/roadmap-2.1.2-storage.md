# 2.1.2 Persist creation requests and authenticated readiness

Status: IN PROGRESS under the roadmap mandate.

## Purpose / big picture

A supervised worker with a job ID needs to recover exactly the public inputs
admitted by its caller. An interrupted writer must leave either an unresolved
intent or a complete authenticated result. Prove these properties with two
independent SQLite connections and a killed test writer. Deliver this internal
part of roadmap 2.1.2 on `roadmap-2.1.2-storage`. Leave the roadmap open.

## Constraints

Base on the verified join `roadmap-2.1.2-storage-base` of `f817ef4` and
`636c1de`. The inspected index tree was
`2755990b5fe5cda47d8f8ca1046d32f515fa4586`. Record the committed base and
reconcile differences before starting. Retain every existing ledger shape,
local filesystem policy, WAL, foreign keys and private file protections.
Version 9 owns only creation requests and readiness. Reserve version 10 for
refusal storage and version 11 for later local start. Refuse future schemas.
Keep production dispatch, public commands, real cluster effects, cleanup,
adoption, new execution modes and release changes outside this increment.

## Tolerances (exception triggers)

Allow 26 non-plan files and 2,050 net lines across this increment including
tests and guides. Target 450 lines for migration and codec. Allow up to 780 for
admission and reconstruction within the cumulative cap. Reserve the remaining
budget for completion and evidence. Keep files within 400 lines. Split adapter
operations by responsibility. Escalate a required schema rewrite, a new
dependency, altered public behaviour, a missing trust boundary or a cumulative
overrun to the integration lead before exceeding scope.

## Risks

The fingerprint deliberately excludes the environment name. A query by plan
alone substitutes another environment. An existing job can have several keys
under the physical schema. A joined query filtered by the expected scope can
conceal an extra key. A restart can also see a pruned job with no history.
Exercise each case independently. A successful child exit or a decoded event
alone provides no authority to claim a resource.

## Progress

- [x] 2026-12-29. Inspected both parents together and reconciled the storage
  boundaries with the lead's architecture review.
- [x] EP-M1. Prove exact additive migration and bounded representation.
- [x] EP-M2. Prove atomic admission and reconstruction by claimed job.
- [x] EP-M3. Prove atomic completion with controlled evidence and crash tests.
  Qualify the installed candidate and complete the full gates.

## Surprises & discoveries

`khufu/domain/environment.py` hashes the version, platform, node and effective
configuration. `khufu/application/creation_job.py::request` separately hashes
the ASCII name. The plans primary key is (plan, environment). The idempotency
primary key is (environment, scope, key), with a foreign key to job and
environment. The existing `find_submission` checks the forward link only. The v8
`plan_body` validates the complete application projection. Creation bytes
cannot satisfy that contract. The existing `_finish` records ambiguity which
leaves an indeterminate attempt. It cannot precede a success observation.

## Decision log

- 2026-12-29. Keep existing request and scope digests. Store the name
  separately and bind the request to its job and hashed key. Preserve the v8
  table and its codec unmodified. Reserve successful completion for an
  authenticated service call while the creation attempt remains open.
- 2026-12-29. Retain immutable creation evidence through terminal detail
  pruning. A retained record never authorizes fresh execution. Never use a
  recorded identity alone to authorize future mutations.

## Outcomes & retrospective

EP-M1 qualified the v9 migration against an installed v8 producer. EP-M2 passed
all nine gates and its installed package passed 63 copied cases. EP-M3 now
covers internal completion, crash recovery and retention with controlled
observations. The initial EP-M3 candidate passed the gates and installed
checks. Independent review identified additional failure cases. Qualification
of the repaired candidate passed locally. No dispatch or live host
qualification is claimed.

## Context and orientation

Read `docs/contents.md`, `docs/repository-layout.md`, the 2.1.2 ExecPlan
sections EP-M2a through EP-M2b3 and the 2.4.1 ExecPlan migration evidence. In
`khufu/adapters/ledger_schema.py`, verification compares exact declarations and
the version marker in one snapshot. Migration repeats verification under the
writer lock. The application owns transitions through `recover` and
`record_change` in `khufu/application/jobs.py`. The worker currently claims a
job without dispatching it. Keep this behaviour.

## Conformance basis

Roadmap 2.1.2 requires 1.2.1 and 2.1.1. Design sections 8.2 and 8.3 govern
rootless creation and target identity. Sections 11.1 and 11.2 govern storage
and scoped replay. Preserve 2.2.1 ledger, 2.2.3 submission, v7 execution modes
and v8 application plans. Treat the joined branches as candidate evidence until
their prerequisites land. Future live observations remain governed by the
parent 2.1.2 plan and 2.1.3.

## Verification plan

### Abstract model

Let E hash the ASCII name, P hash the creation encoding, S hash the canonical
operation `environment.create`, K be the caller key digest and J the job.
Admission commits (E,P) and (E,S,K) mapping to J together with the request and
supervised mode. Readiness adds one canonical identity B, its digest D,
inventory (D,E) and an outcome referring to D for J's unique open intent.

### Invariants and lemmas

Rebuilding the pinned request from the name and comparing every encoded byte
determines the same typed inputs. Checking E binds the omitted field. Exactly
one reverse creation mapping plus the forward lookup binds K, S and J. The
reserved writer serializes racing submissions and cancellation. Rechecking the
same worker, intent and cancellation under that lock excludes stale completion.
SQLite rollback makes each write prefix invisible to an independent reader. A
repeated receipt grants no second effect.

### Trusted assumptions

Trust SQLite transaction semantics on supported local storage, the existing
digest implementation and the packaged candidate pins. The authorized caller
must authenticate external observations and retain the environment and creation
locks. A storage test cannot prove journal completeness, absence or live target
ownership.

### Methods per obligation

Use Hypothesis for canonical reconstruction, cross-environment substitutions
and key variation. Use pytest for migration and failure injection, independent
processes for crash recovery and pytest-bdd for the service boundary. Mutate
one guard at a time in isolated leased copies and require the corresponding
assertion to fail. Restore the original and rerun. No skipped required checks.

### Formal verification decision

The proof depends on actual SQLite isolation and authenticated observations.
Exercise those boundaries directly. No new Rust extension or solver is needed.

### Suggested BDD features

Given two admitted environments with identical platform bytes and caller key,
when one worker is cancelled before completion, then only its peer can commit
the matching identity and inventory. Reopening must recover the same result.

## Plan of work

### EP-M1. Install exact v9 storage

Start with failing migration and codec tests. Name the v8 threshold separately
and guard both expected declarations and installation of `PLAN_BODIES` at 8.
Add two strict tables at 9. Key creation requests by job with environment,
plan, scoped key digest, ASCII name and canonical request bytes. Reference jobs
by (job, environment) and plans by (plan, environment). Key readiness by
environment with a unique originating job, identity bytes and resource digest.
Enforce the originating request pair and inventory pair with exact foreign keys
and corresponding unique parent keys. Constrain digest lengths to 32. Never
synthesize rows for legacy jobs. Verify all cross-record equalities again on
reads, even where individual foreign keys pass.

Use BLOBs with SQL byte bounds before projection, including the 1–49 byte name,
1–16,384 byte request and existing 16 KiB identity limit. Check storage class
before fetching. Never filter corruption into apparent absence. Build a pure
pinned constructor beside `freeze` sharing its resolved defaults, without
simulating doctor readings. Compare its encoding exactly with stored bytes
before returning. Reuse `identity_codec.encode` and `decode` for B. Reject
malformed, extra, duplicate, reordered, wrong-version and oversized bytes even
with a matching digest. Distinguish an in-bound invalid body from an over-limit
one. Never persist credential material, raw keys or streams.

Test fresh creation, exact v1–v8 upgrades, repeated opening, read-only refusal
of old versions, concurrent migration between marker and declaration reads, two
altered declarations, future markers and rollback after the first new table.
Reopen v8 fixtures with independent application plans in two environments and
prove their original bytes and mode rows survive. Update older fixture builders
to drop v9 additions in child-first order before lowering markers. Preserve
existing v7 and v8 refusal controls.

### EP-M2. Admit and recover the same job

Use the existing host admission and manager selection before reserving a
writer. Factor the transaction-local reservation from application submission so
typed creation uses the same decisions and collision reread. No nested
transactions. Validate the typed candidate before mutation. For a new key,
ensure environment and scoped plan references, job, mapping, supervised mode
and request commit together. Roll back on any failure including a late typed
refusal. Resolve conflicts before adding references. Replay verifies the
original request without adding history or starting a worker. Reject missing
legacy evidence without backfilling. Preserve generic submissions.

On reconstruction by job, require one request, one supervised mode and one
canonical creation mapping for that job. Limit the reverse creation lookup to
two rows. Independently refuse any other mapping except a validated
`jobs resume` binding to that job in the same environment. Compare job,
environment, plan, scope and key through `creation_job.request` and
`find_submission`. Restore stored digests with the adapter codec. Require the
current claimed worker, running state and no cancellation or pruning for
executable work. Repeat these checks in the intent transaction. Keep receipt
replay separate from work authorization. Test concurrent identical submissions,
a conflicting plan, missing links, wrong scope, aliased keys, changed job,
legacy mode, stale invocation, cancellation and cross-environment swaps. Remove
the reverse uniqueness check and require the alias test to fail.

### EP-M3. Commit authenticated readiness once

Keep the existing ambiguous exit path. Add a separate internal service for the
still-open running attempt. Require confirmed prior absence, matching rootless
backend, full container ID tied to the exact supervised invocation and complete
creation window, and two independently authenticated observations. Bind
evidence to the claimed job and attempt. Require the existing window checks and
`bootstrap.confirm_agreement`. Accept no standalone boolean, caller-supplied
identity or child status as authorization. Collect external evidence under the
mutation locks before reserving the writer. Exercise with test-owned evidence
only. If the origin cannot be substantiated, leave the attempt unresolved or
follow the established ambiguous path.

Inside one writer transaction reconstruct and recheck the claim and request.
Recover exactly one open intent and compare the entire expected intent from
`_begin`, including step, attempt, inputs, observer and no-replay policy.
Reject any intervening cancellation, replacement or existing ready record.
Insert inventory, immutable readiness and the success observation through
`record_change` with D as evidence. Record the legal succeeded transition in
the same transaction. Read back the bound identity before commit. No external
calls inside that transaction. Never overwrite or adopt a collision.

Kill a child writer at each persisted prefix and after commit, synchronize
using test-owned barriers and assert each barrier was reached. Reopen from
another process and verify intent, history, event, inventory and ready bytes
together. Vary origin, worker, immutable fields, marker, CA, endpoint, image,
backend and cancellation independently. Mutate the claim recheck and split the
transaction in separate copies. Require stale-claim and crash tests to fail.
Check retained identity after pruning and refuse execution. Exercise a
generated canary through typed rejection and scan database, WAL, journal and
captured diagnostics for raw, escaped and encoded forms with a leaking control.

## Milestones and plateaus

Commit the reviewed plan first. Gate each milestone in order. EP-M1 provides
verifiable storage, EP-M2 recovers authorized work and EP-M3 demonstrates
atomic completion. Update this plan after each checkpoint. Keep one reviewable
increment against the joined base and leave production wiring to a successor.

## Concrete steps

From the dedicated worktree root run focused checks as each test file exists.
Capture commands and statuses under the lease with pipeline failure enabled.

```sh
git branch --show-current
git rev-parse HEAD HEAD^{tree}
.venv/bin/python -m pytest -q tests/test_ledger_schema.py tests/test_plan_storage.py tests/test_creation_storage.py
.venv/bin/python -m pytest -q tests/test_creation_submission.py tests/test_submission_idempotency.py
.venv/bin/python -m pytest -q tests/test_creation_readiness.py tests/test_creation_recovery.py tests/test_bootstrap.py
.venv/bin/python -m pytest -q tests/test_environment_create_bdd.py tests/test_identity_codec.py
git diff --cached --check
```

Have the candidate gate runner execute sequentially with separate logs.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test
make audit
make markdownlint
make nixie
```

## Validation and acceptance

Build the exact staged tree in a leased checkout using
`uv build --wheel --out-dir "$lease/dist"`. In a clean Python 3.14 environment
install the locked dependencies and wheel. Copy the focused tests and fixtures
outside the checkout and repeat the commands with the installed interpreter and
`--import-mode=importlib`. Assert package paths resolve inside that environment
and compare installed package bytes to the wheel. Record the wheel digest,
candidate tree, migration signatures and substantive assertions. Retain
existing Episodic and Ghillie plan digest witnesses, running
`tests/test_plan_digest.py` against the installed package. Report source and
installed evidence separately. No live consumer, cluster or release claim.

## Idempotence and recovery

Retry only after reopening and resolving the scoped mapping. Never replay a
kind effect. Before migration preserve a consistent private SQLite backup with
writers stopped. On migration failure verify the prior schema and rows before
retrying. Older binaries must refuse v9. Roll back by restoring the verified
backup only when no later committed work would be discarded. Otherwise retain
the ledger and repair forward.

## Artefacts and notes

Record bounded receipts with exact revisions, command exits, wheel SHA-256,
consumer fixture revisions and failing mutation names. Keep private databases,
credentials and unbounded output outside repository evidence.

## Interfaces and dependencies

Use narrow typed creation methods on the existing SQLite adapter and a
creation-specific port extending the required ledger and control operations.
Keep SQL in adapters, pure codecs in domain and all authorization decisions in
application services. Document reuse and retention in the developers' guide and
update design section 11.1. Keep the public surface unchanged.

## Revision note

Initial draft incorporates the joined v8 declarations, independent environment
binding and the lead's atomic readiness review. Live authorization and dispatch
remain separate work.

## Reviewed amendments for implementation

Under the environment mutation lock, before recording a new effect intent,
check within the writer for ready identity or another unresolved creation for
the same environment. Refuse either collision even for distinct scoped keys.
Test two competing jobs, including a killed initial worker. Never defer the
first collision check until after an external action. Preserve predecessor
aliases. Reject ambiguous creation mappings without imposing global uniqueness
on the predecessor idempotency table.

Require an exact unique job and environment pair on creation requests. Check
that inventory has an exact parent key for the proposed foreign key. Include
the exact declaration of any required new unique index in verification,
migration rollback and missing or non-unique replacement controls. Exercise
real inserts followed by `PRAGMA foreign_key_check`.

Pruning removes worker and history rows. Do not reference disposable rows from
retained readiness. Before pruning require matching success and evidence. After
explicit pruning permit read-only identity via the retained job, request and
inventory. Missing history without a tombstone is corruption. Never infer an
executable claim from retained readiness. Test a crash after success but before
worker finalization. A late finalizer and reconciliation must preserve the
result without repeating observation or creation. Refuse late success after
interruption or an ambiguous outcome. Check running state, current claim,
cancellation, pruning, job and intent inside the completion writer.

The joined base commit is `11b3a8767d8730fae978117509884f62ce5c106c`. All nine
gates passed, including 2,372 tests and 11 snapshots. The join qualifies the
job history import and uses a compiled digest pattern to avoid duplicate code.
The worker-loss controls now patch the qualified call. Both failed on the stale
target and passed after the repair. No ledger semantics changed. The lead
accepts the amended plan and the stated limits. This is a comparison branch.
Reconcile both independently reviewed parents before merge.

## EP-M1 implementation and verification

On 29 December 2026 the storage checkpoint on `b3bf4bf` changed nine non-plan
files by 234 net lines. The implementation tree before this receipt was
`3cdbdb99ed2b24114cda004ce5d794ae89442bce`. The two new strict tables use the
existing inventory primary key and an inline unique job and environment pair on
creation requests. No extra explicit index was needed. A real paired insert
passed `PRAGMA foreign_key_check`. Omitting inventory failed the insert. The
database accepted exactly 49 bytes for the name and 16,384 for each body and
refused both zero and one byte over each limit.

The pinned topology permits exact byte comparison without parsing untrusted
JSON. `environment.restore` validates the name separately. A restored request
does not bypass doctor, claim or cancellation checks. The application service
must enforce those before work. EP-M2 and EP-M3 must constrain type and length
in SQL before projecting any stored body.

The first focused run failed nine cases on missing storage and reconstruction.
The repaired run used the following commands with exit zero. The first three
commands covered the nine changed Python files before staging this receipt.

```sh
files=$(git diff --cached --name-only -- '*.py')
.venv/bin/ruff format --check $files
.venv/bin/ruff check $files
.venv/bin/ty check $files
.venv/bin/python -m pytest -q tests/test_creation_storage.py tests/test_ledger_schema.py \
  tests/test_plan_storage.py tests/test_foreground_migration.py tests/test_image_receipts.py \
  tests/test_ledger_artefacts.py tests/test_worker_supervision.py tests/test_job_migration.py \
  tests/test_foreground_selection.py tests/test_identity_codec.py tests/test_environment_create.py \
  tests/test_plan_digest.py --tb=line
```

All 248 cases passed. In a leased copy, bypassing the encoding comparison failed
`test_invalid_bytes`. Reinstalling the v8 table unconditionally failed
`test_v8_upgrade`. Each mutant exited 1. Restoring both files passed the nine
new cases. The wheel helper's v4 fixture retained its job on upgrade. Hashing
sorted non-null SQLite schema declarations separated by line feeds with no
trailing separator gave these SHA-256 digests.

- v8 retained 19 declarations and
  `645fc791f6018ac1bbc549cb0c52720bdecd2c2c144a05dd7480a574385b0500`.
- v9 had 21 declarations and
  `c0050675083d9d01c0cae8e7e43ba5289bb5989d7d957793f56b93b2419c3124`.

Revision on 29 December 2026 records the exact additive migration and the
bounded reconstruction controls. Full gates, installed qualification, atomic
admission and authenticated completion remain outstanding. Dispatch stays
disabled.

The duplication gate rejected two test patterns on `c51c9eea`. Consolidating
the legacy fixture downgrade and checking the version on the still-open v8
connection after observer refusal resolved both. Nose 0.20.0 passed without
suppressions. The revised test also checks the job count after upgrade.

### EP-M1 qualification on 29 December 2026

Nose rejected duplicated test setup. After sharing the helpers all nine gates
passed for tree `053bd3fc`, including 2387 tests and 11 snapshots. Audit
excluded the unpublished local package. Logs under `/tmp` use the gate name and
suffix `-khufu-roadmap-2.1.2-storage-053bd3fc.out`.

Built v8 from `f817ef4` and v9 from that staged tree in isolated exports. For
each, ran `uv build --wheel --no-sources`, installed locked dependencies with
`uv sync --locked --no-install-project` and installed the wheel using
`uv pip install --no-deps`. On CPython 3.14.7 all 91 and 117 package members
respectively matched their sources. The v9 wheel had SHA-256
`7c7c9a5d65630b127a474274c5415b55d6fa09492b9b3cd9805eee3f1415cac3`. The lease
receipt `installed-v9.kekvSUkC/RECEIPT` records 114 installed tests and the
handover. The reader refused v8 without mutation. Writer migration preserved
four jobs with their modes, mappings and scoped plan bodies across two
environments. No requests were backfilled. Foreign keys remained valid. These
are Episodic and Ghillie fixtures. Admission, authenticated readiness and live
consumer evidence remain open.

### EP-M2 review amendment on 29 December 2026

The original reverse lookup incorrectly ruled out keyed resumes. The lifecycle
service can legitimately bind a resume key before checking whether the job is
running or terminal. The lead accepts the architecture review correction.
Exercise two distinct keys through the resume service while running and after
completion. Neither may obscure the creation key or authorize another effect.
The rejection query must also detect alien scopes and cross-environment aliases
beyond valid resume rows. Verify a second creation key is rejected.

Let late typed refusal escape the writer before converting it to a result. Use
an independent connection to cancel between initial verification and intent.
Recheck authorization in the intent transaction and assert that no child
starts. Cancellation after committed intent cannot establish absence of
effects. Preserve unresolved evidence and the no-replay policy.

### EP-M2 implementation and evidence on 29 December 2026

The lead raised the admission allowance from 550 to 700 net lines for actual
resume and cancellation interleavings, then to 780 for missing control and
missing step cases. The cumulative limit remains unchanged. Against `1416c40`
this checkpoint adds 764 net lines across ten non-plan files, including both
guides. Against `11b3a87` the total is 1,000 net lines across 19 non-plan
files. This leaves 650 lines and three additional files for EP-M3. The
pre-receipt tree was `2b1749fe564c2f95757c7ddab367b8bf9dbf3e78`.

The application shares submission policy and the original collision reread.
Creation adds its scoped references inside the same writer. A failed
verification escapes the transaction before becoming a refusal. A replay
validates the original request, including an explicit control row. A real prune
tombstone preserves replay but cannot authorize execution. The SQL reader
filters input sizes and storage classes before projection. It excludes only
same-environment resume bindings with a digest-sized key, then requires exactly
one matching creation mapping in a two-row window. The application also
verifies the forward mapping and supervised mode.

Reuse `job_controls.require_claim` inside the writer that records intent. The
collision scan checks retained creation jobs independently of the step table. A
missing step cannot conceal an unresolved attempt in history. Distinct systemd
invocations were necessary in the competing-worker fixture. Reusing one
invocation initially hit a uniqueness constraint before reaching the intended
guard. The repaired case kills a test worker after intent and requires a second
worker to refuse before its child is called.

The first run produced 18 failures, including absent submission and
reconstruction entry points, missing request rows and a cold-open barrier
failure. The race now starts after schema initialization. The final focused
command passed 185 cases and two snapshots with exit zero.

```sh
.venv/bin/python -m pytest -q tests/test_creation_submission.py tests/test_creation_storage.py \
  tests/test_creation_recovery.py tests/test_submission_idempotency.py \
  tests/test_submission_idempotency_hypothesis.py tests/test_submission_idempotency_race.py \
  tests/test_submission_consumers.py tests/test_environment_mutation_lock.py \
  tests/test_environment_create_bdd.py tests/test_jobs_barrier.py tests/test_foreground_selection.py \
  tests/test_plan_digest.py --tb=line
```

Four isolated edits each exited 1. Bypassing reverse validation admitted three
alien aliases. Removing the control join replayed a missing marker. Requiring
an existing step hid the killed worker. Dropping intent-time verification
invoked the child after an independent cancellation. Restoring the source
passed all 32 admission cases. The lease stores the bounded
`v9m2-mutations.log` and `v9m2-focused.log` receipts.

Ruff and ty passed on the changed Python files. Nose 0.20.0 passed without
suppressions and `cs delta 11b3a87 --error-on-warnings` reported no new issues
across 17 eligible files. Full gates remain separate.

Revision on 29 December 2026 corrects the earlier investigation-only assessment
and records the reviewed admission limits. The caller must still obtain trusted
doctor evidence before supplying a candidate. The tests use controlled worker
claims and never dispatch a production command.

### EP-M2 qualification

All nine gates passed on tree `90ce1a01`, with 2419 tests and 11 snapshots. The
wheel SHA-256 was
`78e24e53a48a51cc84b0d730da6a387b5fe92698d3703964df9e64f99de8644e`. The lock
SHA-256 was `4e4b4b35d93df7a258d2f3bf944a99801583e5185d4bb58a31bb062e32b09e1c`.
Under CPython 3.14.7 all 118 installed files matched package tree `b15297f`.
After correcting test collection and private directory permissions the isolated
installation passed all 63 copied cases, including 32 admission cases. The
lease receipt `v9m2-90ce1a01-evidence/RECEIPT` records the failures, successful
rerun and removal of the installation and test state. No live dispatch occurred.

### EP-M3 storage checkpoint on 29 December 2026

The lead approved 24 non-plan files for a separate behavioural feature and the
lifecycle retention guard. The cumulative limit rose to 1,750 net lines for
interrupted, substituted and damaged outcomes. Assessment 8180530986 identified
missing creation-specific property tests. The lead authorized 25 files and
1,850 net lines to cover the environment and key variations. The implementation
tree before this receipt was `cf21d9a438a1d889bd445c9c1ce9e574abc66d1a`. Against
`7545ba5` it adds 826 net lines in 13 non-plan files. Against `11b3a87` the
cumulative total is 1,825 net lines in 25 non-plan files.

The creation evidence port returns an attributed origin and two independently
inspected views. Its journal adapter binds the anchor to the full worker unit,
invocation, backend user, executable and container ID. The application calls
`confirm_agreement` before the writer reservation and rechecks authorization
inside it. Completion commits inventory, the identity, the observed effect and
terminal state together. Readback verifies the precise intent and success
events before pruning. After explicit pruning only retained links support
inspection. The observation source and prior absence are trusted inputs in this
checkpoint. Production dispatch, end-to-end live authentication, cleanup and
consumer qualification remain outstanding.

The initial failing test lacked the readiness service. The crash launcher
initially loaded a pytest-bdd decorator outside pytest. Moving the scenario to
the existing storage test module kept the spawned writer independent of pytest
configuration. Later a deliberate swap of the two event references passed
SQLite foreign-key checks and initially escaped detection. The reader now
checks the event kind and step against each linked history row.

The following focused command exited zero with 447 cases. Nose 0.20.0 found no
duplication and `cs delta 11b3a87 --error-on-warnings` reported no findings
across 22 eligible files. Ruff formatting, Ruff checks and ty passed on the
changed Python files. The complete candidate gates remain a separate check.

```sh
.venv/bin/python -m pytest -q tests/test_creation_readiness.py tests/test_creation_storage.py \
  tests/test_creation_submission.py tests/test_creation_recovery.py tests/test_creation_origin.py \
  tests/test_creation_window.py tests/test_identity_codec.py tests/test_bootstrap.py \
  tests/test_environment_mutation_lock.py tests/test_jobs_commands.py tests/test_jobs_barrier.py \
  tests/test_worker_supervision.py tests/test_plan_storage.py tests/test_import_boundaries.py \
  tests/test_import_boundaries_bdd.py tests/test_creation_scope.py --tb=line
```

Six child processes exited at confirmed barriers after inventory, readiness,
the effect event, observation, terminal transition and commit respectively.
Only the committed result survived reopening. The pre-commit cases recovered
the prior logical snapshot and unresolved intent. Removing the writer claim
check admitted both cancellation and a substituted invocation. Committing
inventory separately leaked a partial result. Both isolated mutants exited 1.
Restoring the original code passed the then-current 28 readiness cases. The
lease retains `v9m3-mutations.log` and `v9m3-final-focused.log`.

The canary passed through rejected typed observations. The tests scanned
database files, live WAL and captured diagnostics for raw, escaped and encoded
forms. The separate leak controls in the plan storage suite exercised the
database, WAL and rollback journal without altering the real WAL policy.
Hypothesis generated distinct names and caller keys, including a fixed
one-character and 49-character pair. The service refused worker, name, key and
persisted name substitutions without changing the peer claim.

Revision on 29 December 2026 records the EP-M2 qualification correction and the
EP-M3 controlled proof. The remaining release and host conditions have not been
satisfied by these tests.

### EP-M3 independent review and repair

All gates on `d0a86080` passed, including 2,451 tests and 11 snapshots. The
lead reported 227 installed cases on that candidate. These receipts predate the
following repairs. The lead authorized one further test module and a cumulative
2,050 lines across 26 non-plan files for evidence loss, premature observation
and bounded crash-test teardown. The repair adds 209 net lines against
`d0a86080`, including formatting. The cumulative total is 2,034 net lines
across 26 non-plan files.

In a private export, seven controls failed against the earlier implementation.
Deleting readiness while leaving inventory admitted another creation both
before and after pruning. Removing both typed records concealed successful
creation from the retention guard. With no intent, an absent event, a changed
input or an altered observer, the evidence source ran prematurely. One source
even inserted the missing intent after observation began and reached success.

The revised intent guard refuses retained inventory. Pruning independently
checks the canonical operation scope of the original job. Completion verifies
the registered request, current claim, sole intent and event before observation
and again before committing. A blocked source cannot insert evidence
retroactively. The code releases the writer between the two checks.

The original six subprocess cases passed under SlipCover 1.1.0 on CPython
3.14.7 directly and with one xdist worker. Their timeout path still lacked a
bounded reap. The new `tests/test_creation_crash.py` terminates only the
test-owned writer on timeout and joins it for at most five further seconds. The
deliberate stalled-child control requires the actual termination status.

```sh
python -m slipcover --source khufu --branch --json --out "$lease/slip.json" -m pytest -q \
  tests/test_creation_crash.py tests/test_creation_scope.py --tb=short
.venv/bin/python -m pytest -q tests/test_creation_scope.py tests/test_creation_crash.py \
  tests/test_creation_readiness.py tests/test_creation_storage.py tests/test_creation_submission.py \
  tests/test_jobs_commands.py --tb=line
```

The first command passed 15 isolated cases with one pytest import-rewrite
warning. This is a compatibility check, not a coverage measurement. The broader
isolated selection passed 455 cases. The second command passed 101 cases on the
worktree. Ruff, ty, Nose 0.20.0 and CodeScene delta against `11b3a87` passed.
The lease `v9m3-review.ZhLjndbf` holds `review-red.log`, `green-focus.log`,
`slip-final.log` and `actual-focused.log`.

Revision on 29 December 2026 records the evidence-loss controls and the
additional check before observation. The repaired tree supersedes the initial
qualification and requires its own gates and installed checks.

### Repaired completion qualification

Tree `97c310b5eb185daf631560525de940009308528a` passed all nine gates,
including 2459 tests and eleven snapshots. Logs use the gate name and suffix
`-khufu-roadmap-2.1.2-storage-97c310b5.out` in `/tmp`. The lease receipt is
`v9m3-97c310b5-evidence/RECEIPT`. The CPython 3.14.7 installation matched all
119 package members. The wheel SHA-256 was
`f095eb7a83d7c01fdcd4ace52c49e3368dbba56258d9208911ce689958ff4068`. The lock
SHA-256 was `4e4b4b35d93df7a258d2f3bf944a99801583e5185d4bb58a31bb062e32b09e1c`.

All 235 isolated cases passed, including the six abrupt writer boundaries,
timeout, retention corruption, canary and stale invocation controls. The v9
reader refused v8 without mutation. Writer migration retained four scoped
Episodic and Ghillie fixture jobs, plans and execution modes. The foreign key
check was clean. Both private installations and databases were removed. This
proves storage behaviour with controlled observations. No live dispatch or
authenticated cluster acceptance follows from this result.

### Hosted coverage repair for PR 89

The hosted test job `52491935544` on `50d14e9` failed all seven crash cases
before starting the child. Multiprocessing imported frozen `runpy` lazily.
SlipCover 1.1.0 attempted to remove a missing `get_resource_reader` attribute
from its loader. The earlier isolated command restricted tracing to
`--source khufu`, leaving that import outside its active scope. Removing the
restriction reproduced all seven failures on local CPython 3.14.7. The hosted
interpreter was 3.14.11.

Following the environment-lock process test, the crash fixture now starts the
current Python interpreter with `-m tests.test_creation_crash`. The child
reopens the private ledger and reconstructs its one claimed job instead of
receiving a serialized work object. Keep the 20-second writer deadline, the
independent barrier file, exit 73, pre-commit snapshot comparisons and the
post-commit assertions. The timeout control requires a killed and reaped child
within five seconds. No coverage filter or production change is needed.

In two isolated environments with the same locked dependencies and SlipCover
1.1.0, run this focused form of the hosted command from the source export and
then from the copied tests directory outside the source tree.

```sh
PYTEST_XDIST_AUTO_NUM_WORKERS=2 python -m slipcover --branch --xml --out coverage.xml \
  -m pytest -v -n auto tests/test_creation_crash.py
```

Both runs passed seven cases and emitted the same pytest import-rewrite
warning. Both XML reports measured 56 of 86 crash-module lines and 50% of its
branches. The child interpreter has independent imports. The coverage figures
describe the focused module in the parent, not whole-project coverage. The
ordinary crash and readiness selection passed 31 cases in the worktree and 31
with `--import-mode=importlib` outside the checkout. All 119 installed package
files matched the wheel and source. The wheel SHA-256 was
`f095eb7a83d7c01fdcd4ace52c49e3368dbba56258d9208911ce689958ff4068`. The lease
`coverage89.4KiTzO4a` holds the failure, both XML files, test logs and package
identity receipt.

Revision on 29 December 2026 records the coverage-specific test harness repair.
The cumulative non-plan change is 2,042 net lines across 26 files. Ruff, ty,
Nose and CodeScene delta passed. Full gates and the hosted rerun remain
separate from the focused results.

### Coverage amendment for PR 89 on 29 December 2026

At `2e7c784` all 2,459 hosted tests passed. Coverage reached 96.98% against
96.99% required. The reviewed extension permits one new test module of up to
220 lines and 40 lines of plan evidence. This adds 167 test lines, bringing the
non-plan change to 2,209 net lines in 27 files. No exemptions changed.

Keep the six process crashes. Separately raise a writer exception at each
barrier in the same interpreter. Require an unchanged database before commit,
successful recovery and refusal of a second completion. Also exercise a
duplicate readiness insertion after an inventory write, absent jobs, a
substituted canonical identity, control deletion during observation and a
Boolean child result. Each corruption begins with a real reservation.

Repeat in an isolated locked checkout with SlipCover 1.1.0 before and after
adding the module. Use a separate output file for each run.

```sh
export PYTEST_XDIST_AUTO_NUM_WORKERS=2
.venv-coverage/bin/python -m slipcover --branch --xml --out ../amended.xml -m pytest -q -n auto tests/test_creation*.py
```

The focused suite grew from 252 to 263 passing cases. Covered lines grew from
5,788 to 5,937. Of the 149 additional lines, seven were production guards, 18
were existing crash harness lines and 124 were new test lines. Both runs
emitted the pytest import rewrite warning. The hosted coverage decision remains
pending. All 11 new cases also passed against the previously verified installed
wheel with unchanged package tree `9e0c70ce`.

In disposable copies, removing the controls join or digest comparison, ignoring
duplicate receipts, accepting Boolean status or committing inventory early each
caused the corresponding test to fail. All 11 passed on restoration. Lease
`coverage89.4KiTzO4a` holds the XML files and fault logs. Revert this test
module and amendment together if the verification approach changes.

### Storage qualification at 2da369d

The full nine gates passed on tree `975f5db2`, including 2,470 tests and eleven
snapshots. Vulture rejected the mock attribute assignment in the first version.
The corrected test constructs the fault explicitly. All eleven new cases passed
again under isolated imports from the installed wheel. Hosted action validation
52497048501 and lint and test 52497048641 passed at
`2da369d48a408b9aa2e776eee4377f22077b7156`, superseding the pending coverage
result above. Assessment 8181989894 confirmed the three storage milestones on
inspection. The guide now covers every supported earlier schema and the current
migration diagnostic. Live ownership remains unproved.

### Review amendment for the storage boundary

Before declaring this increment ready, address the architecture findings
against the unchanged package tree `9e0c70ce`. Keep schema v9 and preserve the
transactional observations. Limit this amendment to 380 additional net Python
lines and 60 guide lines. Gate each step with the existing nine gates.

1. Return facts about competing jobs, readiness and inventory from the store.
   Let the application refuse adoption and decide whether pruning would lose
   evidence. Keep bounded projections and referential checks in the adapter.
   Prove missing rows, aliases, orphan inventory and late competing work still
   refuse inside the same transaction. Close cursors on every path.
2. Keep canonical identity and fingerprint semantics in the domain. Decode
   stored bytes and validate storage bounds and body digests in the adapter.
   Expose typed values across the port. Repeat corruption and substitution
   controls and verify an unchanged v9 database and installed wheel.
3. Offer bounded failure classifications through the existing diagnostic
   publication service after leaving locks and writers. Prove a throwing or
   refusing sink cannot change the primary outcome or disclose canaries. Actual
   worker composition remains part of the production dispatch work.

Use the focused creation tests before and after each change. Remove the
relevant guard in a disposable copy and require an assertion failure. Revert
each increment independently on failure. No stored data conversion or change to
the accepted identity contract is authorized here.

### Review step 1 on 29 December 2026

At `f738cbc`, the creation suite passed 263 cases. Two new controls then failed
on the missing projection and a suspended rival stream. The store now reports
independent job and environment facts in one bounded query. The application
refuses a second creation on either readiness or inventory and checks retained
links on any readiness row or a successful job with either creation witness.
Keep the stream of rival identities inside the same writer and close it on
early refusal. Every creation query uses a scoped cursor. There is no change to
schema v9 or the public interface.

Run `.venv/bin/python -m pytest -q tests/test_creation*.py --tb=line`. All 265
cases passed, including aliases, late competing work and recovery. In
disposable copies, removing either target witness, ignoring the original scope
or leaving the stream open failed the corresponding assertion. After
restoration all ten scope cases passed. Logs under `coverage89.4KiTzO4a` include
`arch-after3.log`, `arch-mut3.log` and `arch-restored3.log`.

Nose identified duplicate job lookup in the first test draft. Use the existing
claim check instead. CodeScene flagged the larger intent method. Extract the
admission decision into the creation service's private availability check. Both
checks passed on revision. This step uses 61 net Python lines, leaving 319 for
the remaining two steps. The full gates remain separate.

### Review step 2 on 29 December 2026

At `70539fb` the 265 creation tests passed. A new readback test then exposed
raw identity bytes at the port. The SQLite adapter now handles bounded request
reconstruction, identity encoding and decoding and stored digest verification.
The domain constructs the pinned candidate and defines the inventory digest
over the unchanged canonical identity. The application still verifies the
request and the committed history. Neither the schema nor its version changed.

Use a leased index export and run the following in a locked Python 3.14
environment. Copy the tests outside the checkout for the installed run.

```sh
uv build --wheel --no-sources --python 3.14 --out-dir "$r/dist"
UV_PROJECT_ENVIRONMENT="$r/env" uv sync --locked --no-install-project
uv pip install --no-deps --python "$r/env/bin/python" "$r"/dist/*.whl
cd "$r/run"
"$r/env/bin/python" -m pytest --import-mode=importlib -q tests/test_creation*.py tests/test_bootstrap.py \
  tests/test_identity_codec.py --tb=line
```

All 362 cases passed both in the worktree and against the installed wheel. All
119 package files matched the wheel and tree
`0d2f080469f7950150af632a0c0c757e8fe795ab`. The wheel SHA-256 was
`335fae234e3baf8dd0fbe3d39b4c8950a424b1858da38129c16d8eb906603d1b`. The earlier
installed wheel from tree `9e0c70ce` wrote a version 9 success. The new
installation read its preview identity with unchanged logical snapshot, schema
marker and valid foreign keys. Remove the private fixture after checking.

An early size mutation survived because the oversized fixture's digest was
wrong. Bind inventory to the oversized bytes so only the SQL projection limit
protects the decoder. Removing that limit, the resource digest check, request
binding, canonical comparison or creation body comparison each failed the
corresponding test. All 48 focused cases passed after restoration. Receipts are
in `coverage89.4KiTzO4a/arch2` and the adjacent `arch2-mut2.log`.

Step 2 adds 90 net Python lines and 14 net guide lines. The two steps use 151
of 380 net Python lines. Focused Ruff, ty, Pylint, DF12 lint, Nose and
CodeScene passed. The full gates remain separate.

### Review step 3 on 29 December 2026

At `8e25b7e` all 268 creation tests passed. The first nine diagnostic cases
failed because no sink was available. Adding a fifth service parameter exceeded
the four-parameter limit. Group the store, environment locks and optional sink
in `CreationWorker`. Migrate all callers to its two methods without a second
execution path. Preserve the existing durable work value.

Publish a single event through `publish_diagnostic` after the writer and
mutation lock unwind. Keep phase names closed. Classify exceptions without
reading their arguments. A zero command exit remains indeterminate. Only
committed readiness reports success. Interruptions retain their original
exception. No production worker composition or live dispatch is included.

Run `.venv/bin/python -m pytest -q tests/test_creation*.py --tb=line`. All 279
cases passed. The diagnostic sink reacquired both resources before collecting
the event and either refused delivery or raised an exception. A disposable copy
exposed an exception canary, bypassed safe publication, reversed the lock and
report boundaries or misclassified cancellation. Each mutation failed the
corresponding assertion. All eleven cases passed on restoration. Keep only the
classification of the induced leak in the log.

Repeat the installed commands from step 2. All 373 cases passed. All 119
installed package files matched the wheel and package tree
`f83a696a5055b36e72412c6525c287ed106e734e`. The wheel SHA-256 was
`a8d57f50baf350b7205f747be073ec351e67e2e1e7aef5721b4dbaa80e40abe4`. See
`coverage89.4KiTzO4a/arch3`, `arch3-mut.log` and `arch3-restored.log`.

The first lint passes identified duplicate import blocks and missing slots.
After consolidating imports and declaring the stage vocabulary, focused Ruff,
ty, Pylint, DF12 lint, Nose, CodeScene and Skylos passed. The three steps use
379 net Python lines and 34 guide additions. Full gates remain separate.

### Final storage amendment qualification

The lead accepts 30 non-plan files. The earlier 27 omitted the users' migration
guide, domain identity codec and new creation diagnostic tests. They explain
the upgrade, remove storage translation from domain policy and verify delivery
outside the transaction. This corrects the amendment's file-count omission.
Against `2da369d` the final delta is 379 net Python lines and 30 net guide
lines, within the unchanged 380 and 60 limits.

Each step passed all nine gates separately. Commit `70539fb` passed 2,472 tests,
`8e25b7e` passed 2,475 and `8840f19` passed 2,486. Each passed eleven
snapshots. The
[hosted tests](https://github.com/leynos/khufu/actions/runs/52505044363) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/52505044325)
passed. The dependency audit excludes the unpublished local package.

At `8840f1932a1811d0c861330424acb0fc42a6102a`, the package tree was
`f83a696a5055b36e72412c6525c287ed106e734e`. Rechecking the final wheel
`a8d57f50baf350b7205f747be073ec351e67e2e1e7aef5721b4dbaa80e40abe4` matched all
119 installed files. In the same isolated run directory as the 373 cases above,
the following additional command passed all nine digest cases on CPython
3.14.7. The test blob matched the checkout and the package import came from the
installed environment.

```sh
"$r/env/bin/python" -I -m pytest --import-mode=importlib -q tests/test_plan_digest.py --tb=line
```

### Review amendment for creation sequences

Review 8179672219 identified gaps beyond the generated key checks. The lead
accepts one additional test module and up to 310 net Python lines and 30 guide
lines relative to `4e0edc1`. Limit the combined diff to 34 non-plan files. No
new schema, command, application policy or dependency is authorized.

- Model two environments and keys independently of the writer. Compare the
  real SQLite ledger with the model across admission, replay, intent,
  cancellation, completion, finalization and pruning. Preserve one attempt,
  require success before readiness and verify retained identity and inventory
  after pruning. Force a completed and pruned path and an unresolved path.
- Narrow the creation reader capability used for retention. Keep the existing
  readiness check mandatory in the prune transaction. Explain why diagnostic
  publication surrounds the mutation scope. Document propagated storage,
  reference and transition failures without broadening the exception contract.
- Run 30 examples of 16 steps. Repeat with
  `uv run --locked pytest -q tests/test_creation*.py --hypothesis-seed=890213`.
  Remove the pending recheck and prune guard separately in private copies.
  Require each to fail at its specific assertion. Repeat all nine gates and the
  installed selection including digest cases. Revert the amendment as a unit if
  it changes storage semantics.

The preceding final tree was `75cda0de82b9cad8db23b9d18097244ee103eae1`. The
corresponding local gate logs use the pattern
`/tmp/<gate>-khufu-roadmap-2.1.2-storage-staged-76ea13de.out`.

### Creation sequence evidence on 29 December 2026

At `184f099` all 279 creation cases passed. The new state machine generates
histories for two environments and two caller keys. Its independent model
tracks admission, cancellation, intent, success, stop and retention. It checks
attempt identity, unresolved work, event counts, inventory and exact replay. A
forced sequence exercises stale completion, a second key, a successful read
before and after pruning, and cancellation of an open intent. Both reads
preserve the complete logical snapshot.

The first run failed on the preview context reused across environments. Bind
each controlled client to its own context. Share the temporary ledger lifetime
with the job state machine, keeping both transition models separate. Nose
exposed the duplicated fixture. CodeScene flagged nested invariant checks, so
the model now verifies each job individually.

Keep creation observations off `ControlStore`. Pruning uses `RetentionStore` to
combine worker control with the three `CreationReader` queries. It must recheck
retained links under the same writer before discarding detail. Both
reconstruction and readiness retrieval describe their propagated failures. Keep
the phase tracker private to `CreationWorker` because its scope must surround
the lock and both transactions. The worker knows when the operation has
committed or unwound. The existing publication service owns serialization and
handler failures. Moving publication inside a phase could hold a writer or lock
across an external callback.

The seeded creation command above passed 281 tests. The model uses 30 examples
with a 16-step bound and seed 890213. Both state machine modules also passed
all four tests without a fixed seed. In separate disposable mutations, removing
the initial pending check let the observer run without intent. Removing the
retention guard concealed missing creation records. Both controls failed for
those reasons. Restoring the code passed all 12 sequence and scope cases.

Repeat the step 2 build and installation, then run in the copied test tree.

```sh
"$r/env/bin/python" -I -m pytest --import-mode=importlib -q tests/test_creation*.py tests/test_bootstrap.py \
  tests/test_identity_codec.py tests/test_plan_digest.py tests/test_job_state_machine_hypothesis.py \
  --hypothesis-seed=890213 --tb=line
```

All 386 installed cases passed, including digest checks. All 119 installed
package files matched the wheel and tree
`c34b68561d73f2519bdceac98ec782506e4a3c3f`. The wheel SHA-256 was
`9373fed74b5730706c8e94f36d1af9c1f92c1c96dfe4ee032b37b4868d18ecea`. The lease
`coverage89.4KiTzO4a` holds the `seq-build` receipt and sequence logs. Focused
Ruff, ty, Pylint, DF12 lint, Nose, CodeScene and Skylos passed. The amendment
uses 293 net Python lines and seven guide additions. The combined diff contains
33 non-plan files. All nine gates passed as recorded below.

At `47422ede50542cdb30a9152a51613b8ec1f754f0` the qualified tree was
`08c5f44f4ea575fc56a70685b0074f7ee4ce1565`. Each command exited zero, in order,
for `make fmt`, `make check-fmt`, `make typecheck`, `make lint`, `make test`,
`make test-workflow-contracts`, `make audit`, `make markdownlint` and
`make nixie`. The suite passed 2,488 tests and eleven snapshots. Audit excluded
the unpublished local project. The logs use
`/tmp/<gate>-khufu-roadmap-2.1.2-storage-354b2bc3.out`. Both
[hosted tests](https://github.com/leynos/khufu/actions/runs/52510613234) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/52510612258)
passed. The storage qualification remains separate from live ownership.

### Post-observation pending check

The initial pending mutation above only establishes admission. In an isolated
export of `240c237`, replace the post-observation call at
`khufu/application/creation_job.py` line 384 with these two statements. Leave
the initial check and the rest of the transaction unchanged.

```python
run = job_history.recover(store, job.job)
effect = readiness.intent(job, work.key)
```

Run the following command from the export using the candidate interpreter.

```sh
python -m pytest -q tests/test_creation_readiness.py::test_changed_during_reads --tb=short
```

The mutant exited 1 with four failures. Changing the observer or deleting the
event reached a later `LedgerReferenceError`. Changing the control or replacing
the invocation failed to raise `TransitionError`. Restoring the original file
(SHA-256 `e4fe1df3675f0df641a3acf253d547821add26674cfd4dade43ea154449eb2b8`)
passed all four cases with exit 0. The isolated module path was checked before
running the mutant. These controls exercise the second check after both reads.
