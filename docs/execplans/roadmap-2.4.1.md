# 2.4.1. Freeze deterministic validation plans

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: APPROVED (EP-M1 passed; independent ledger storage milestone added;
consumer integration pending).

Branch: `roadmap-2.4.1`

Roadmap item: `2.4.1` in `docs/roadmap.md`.

## Purpose / big picture

`khufu plan create` will resolve a consumer contract, source snapshot, selected
suite, declared checks, compatibility inputs, and intended effects into one
redacted, versioned plan. Its semantic hash will identify exactly those inputs.
`khufu plan get` will return a previously persisted plan without re-reading or
silently changing the inputs. `--dry-run` will show the plan preview without
installing or mutating a cluster.

For example, an agent can ask Khufu to plan an Episodic smoke validation and
inspect the resulting plan before any environment or workload is created:

```bash
khufu plan create --app episodic --suite smoke --dry-run --json
khufu plan create --app episodic --suite smoke --json
khufu plan get <plan-id> --json
```

The first request computes a preview with no persisted plan or external effect.
The second computes and persists the same semantic plan. The third returns the
stored, redacted plan and its hash. Exact flags and output fields must be taken
from the shared command descriptor registry and versioned schemas; do not
create a parallel CLI surface.

This increment supplies the frozen boundary consumed by 2.4.2. It does not
submit or execute a run. Consumer integration must use actual Episodic and
Ghillie contracts, chart bindings, and qualified image receipts. It must not
represent Ghillie's warm image/health evidence as application parity.

## Conformance basis and dependency state

Roadmap 2.4.1 requires 2.3.3 and 1.5.3. The roadmap checkbox and exact
predecessor commits are the authority: an approved plan or open PR is not a
satisfied dependency. Before implementation reaches the integrated command
milestone, verify the exact 2.3.3 and 1.5.3 revisions and their acceptance
evidence. The pure plan-domain/hash work below is independently testable while
those prerequisites are open. Do not mark the integrated command milestone
complete until both are qualified.

Conform to `docs/terms-of-reference.md` goals for the two-call agent workflow,
`docs/context.md` definitions of application, plan, source fingerprint and
artefacts, and `docs/khufu-design.md` §§4.1–4.2, 5.1–5.3, 6.1–6.3, 7.1, 7.4,
8.3–8.4, 9, 10.1–10.4, 11, 12.1–12.2, 13.1 and 15.1. Preserve all accepted ADRs
and the fixed Linux, rootless Podman, kind, kubectl and Helm substrate. ADR
0001 fixes Khufu's repository and release home; ADR 0002 fixes the substrate;
ADR 0003 fixes worker supervision; ADR 0004 gives Nile Valley ownership of the
shared typed fixture specifications. Planning consumes these decisions without
reopening them.

Use the 2.3.1 frozen-source and image identity primitives as inputs once their
exact candidate is integrated. Its `ImagePort.plan -> ImagePlan`, source
fingerprint and image snapshot provide source/image facts; they are not a
persisted plan API. Reuse the shared command descriptor registry, response
writer, contract decoder, and profile/workspace resolution. Consume only an
integrated, qualified platform-lock digest when one is available. If the
required compatibility tuple has no such receipt, report it as blocked rather
than fabricate a lock identity. Do not fork those abstractions or add a new
public plug-in surface.

The current consumer witnesses are:

- Episodic revision
  `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c`, with the 2.3.1 installed witness
  image ID
  `sha256:5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83` and
  observed manifest
  `sha256:da05fb7c6ffc5bb89c903b3a5ba81a8c935b0d11cdc2a71d101f8c227a3fea37`.
  Its rendered direct chart binding uses Secret `episodic-local` and one
  required `DATABASE_URL` `secretKeyRef` with key `database-url`; the
  ExternalSecret fixture is a separate provisioning witness. In the pinned
  consumer's separate ExternalSecret test,
  `tests/test_helm_external_secret_contract.py`, the function
  `test_helm_external_secret_wires_database_url` asserts the name `episodic`.
  Do not copy that fixture name into the direct rendered chart binding.
- Ghillie corrected source revision
  `fcd348bb52c7dd934aeca7973ce43e4a443657ae`, with the latest 2.3.1 warm image
  witness ID
  `sha256:3cb7ab8797809433f1925ba638d91639c19984152d5065e92b33ce1ddcdd77ee` and
  observed manifest
  `sha256:99bdafefd2582dbc72234dff8ef859961b6ff2266c605acb7fe529435a4078f2`.
  Its chart binding is nested at `secrets.existingSecretName` and imports the
  existing Secret through `envFrom`, preserving runtime key
  `GHILLIE_DATABASE_URL`.

The 2.3.1 Ghillie witness was a warm build and a loopback health probe. Its
runtime lacked the packaged `asyncpg` driver. These facts establish an image
receipt, not a cold build, database readiness, report-domain behaviour or
application parity. Keep those claims outside 2.4.1 acceptance. Refresh all
consumer and receipt identities from the actual integration base before
implementation; these recorded values are the baseline fixtures to compare, not
an assertion that the current tree already contains them.

At 2.3.1 worktree head `46b9e81d077f087caf311815fa101361b8286e8a`, package tree
`7c15dfb65068ebd452e084109862f858600744ab` built wheel SHA-256
`31d3ccf10b58693a03501f52e22efdc50feb07b97175d2d0a175aa3d7548aaa6` on CPython
3.14.7. This is a predecessor wheel receipt, not the 2.4.1 candidate.

## Constraints

- The plan domain is pure. It receives typed, validated inputs and computes a
  plan; it does not invoke Podman, kind, Helm, kubectl, application hooks or
  host test entrypoints.
- `khufu plan create` and `khufu plan get` use the generated command registry,
  versioned schemas, shared machine envelope and stable exit taxonomy.
- A plan contains source fingerprints and immutable artefact/image references,
  compatibility results, declared checks/trust, and effects. It contains no
  plaintext credentials or secret canary material.
- A plan records host-check trust authorization but never invokes a trusted
  check. Check declarations must satisfy the 1.5.3 trust model before the plan
  is persisted.
- The semantic digest uses a versioned canonical projection of stable plan
  inputs. It excludes generated plan IDs, request IDs, timestamps, display
  fields, response pagination and the image-build attempt nonce. The nonce is
  receipt/attempt metadata, not semantic plan input.
- A plan uses the consumer source root and frozen snapshot identity. Relative
  paths resolve from that root; path traversal and out-of-root symlinks are
  rejected by the existing contract and frozen-source rules.
- Contract, workspace, profile, source snapshot, selected checks and artefact
  receipts must resolve from one consistent input snapshot. If consumer source
  changes during resolution, refuse or restart the whole resolution before
  persistence; never combine fields read from different source states.
- `--dry-run` causes no persistent plan write or external effect. Ordinary
  `plan create` persists through the existing Ledger writer. `plan get` uses
  the existing read-only `SQLiteReader` and never recomputes from changed
  source.
- Extend existing Ledger and `SQLiteReader` records/queries only. Do not add a
  `PlanStore` port, storage service, repository hierarchy, or parallel SQLite
  layer. Store typed, redacted `FrozenPlan` bytes with the existing
  `Plan(plan_digest, environment_digest)` identity in one transaction.
- Store plans at version 8 over the verified indexed version 7 schema
  from `d2d30c8`. Refuse the unpublished version 7 plan layout before writes.
  This integration preserves execution ownership without enabling roadmap phase
  5.
- Do not add a dependency, public option, command alias, alternate provider,
  new source-freezing implementation or second response writer.
- Do not change accepted ADRs or broaden 2.4.1 into run submission, worker
  lifecycle, environment mutation, live deployment, or consumer migration.

## Tolerances

These are initial limits for the implementation after surveying the candidate
tree; ExecPlan files are excluded from all counts. Count net changed lines by
purpose in the final PR. If a limit is exceeded, split the work or record the
reason for independent review before continuing.

- Files: stop above 20 non-ExecPlan files for the full task. The storage
  amendment may touch at most 12 additional files beyond the existing EP-M1
  implementation; the pre-storage correction may touch three more.
- Code: stop above 1,518 net lines across source and tests for the full task.
  The storage amendment has an additive ceiling of 780 net Python/test lines
  beyond EP-M1's recorded 598-line Python delta; the pre-storage correction has
  an additional ceiling of 140 net Python/test lines.
- Canonical body handling: within the storage ceiling, reserve at most 350
  net Python/test lines and five files for immutable body encoding, bounded
  round-trip retrieval and boundary tests. This is a line allocation, not a
  byte limit. Derive and justify the full canonical-body byte bound from the
  typed plan fields independently of the 64 KiB structural-summary cap.
- Configuration: stop above 80 net lines.
- Documentation: stop above 180 net lines excluding ExecPlans.
- Interface: stop if new public behaviour exceeds `plan create`, `plan get`,
  and documented `--dry-run` behaviour.
- Dependencies: stop if a runtime or development dependency must be added.
- Architecture: stop if pure planning needs subprocess, Kubernetes, terminal,
  or logger dependencies, or if a new persistence format conflicts with the
  accepted schema/ledger design.
- Iterations: after three unsuccessful focused repair attempts, record the
  failing evidence and revise the plan before further changes.
- Ambiguity: stop if a required plan field or hash boundary is not derivable
  from the governing docs and actual consumer contract.

The EP-M1 baseline is five non-plan files and a 598-line Python delta. Its
staged verification at `22d2507f` passed 1,418 tests and eight snapshots; log:
`/tmp/test-khufu-roadmap-2.4.1-staged-22d2507f.out`. The added correction
budget is bounded to three files and 140 net Python/test lines for shared
Secret-name validation and generated semantic mutation tests. The storage
budget is separately bounded to 12 files and 780 net Python/test lines for the
existing Ledger/SQLiteReader, migration, atomicity tests, WAL canary tests,
rollback controls and milestone validation. No new dependency or public command
is included. Together these ceilings estimate 20 affected files and 1,518 net
Python lines; stop if other categories or interfaces grow.

## Risks

- Risk: 2.3.3 or 1.5.3 remains unqualified while plan internals are ready.
  Severity: high. Likelihood: medium. Mitigation: allow pure domain work, but
  block the installed/integrated command milestone until exact predecessor
  receipts exist.
- Risk: a timestamp, request nonce, or image attempt nonce enters the semantic
  hash and makes equivalent requests differ. Severity: high. Likelihood:
  medium. Mitigation: define and snapshot the canonical digest projection;
  mutate the nonce alone as a negative control.
- Risk: redacted fields omit a semantic input or expose a value while hashing.
  Severity: high. Likelihood: medium. Mitigation: hash typed secret references
  only, inject canaries, and test source/effect mutations independently.
- Risk: image or source receipts are mistaken for live consumer parity.
  Severity: high. Likelihood: medium. Mitigation: carry receipts as immutable
  input evidence and name their limitations; do not deploy or claim a run.
- Risk: workspace/profile resolution differs between planning and execution.
  Severity: medium. Likelihood: medium. Mitigation: reuse the existing resolver
  and test from consumer roots outside the Khufu checkout.
- Risk: a weak Secret-name validator admits an invalid name or a generated
  semantic mutation suite fails to reach a plan field category. Severity: high.
  Likelihood: medium. Mitigation: reuse the existing validator and add a direct
  `bad..name` refusal plus generated field-class counters before storage
  changes.
- Risk: unpublished version 7 plan bodies collide with the supported modes
  layout. Verify the complete declarations and exact marker in one snapshot
  before any writes. Refuse draft databases without rewriting them.

## Progress

- [x] (2026-12-27) Reconciled roadmap, design, context, Terms of Reference,
  2.3.1 image receipts and 2.3.3 binding requirements.
- [x] (2026-12-27) Drafted plan with pure planning, installed command,
  consumer witness, digest and non-vacuity milestones.
- [x] Independent design review and revision in `f369144`.
- [x] (2026-12-27) Pure domain implementation and focused verification.
- [x] EP-M1.1 corrective checks for shared Secret-name validation and
  generated semantic mutations (assessment `8175182135`).
- [x] Independent Ledger/SQLiteReader storage milestone: immutable redacted
  plan bytes, schema-v8 migration and atomic retrieval.
- [ ] Integrated installed-wheel `plan create` / `plan get` acceptance.
- [ ] Documentation, roadmap and required gate completion.

## Surprises & discoveries

- Observation: the corrected Ghillie warm image witness still lacked
  `asyncpg`, and only a loopback health probe was recorded. Evidence: the last
  2.3.1 receipt at branch head `46b9e81`. Impact: use its image identity only
  as a plan input witness; do not claim that the plan acceptance demonstrates
  Ghillie runtime or report parity.
- Observation: the 2.3.1 image plan has an attempt nonce in its execution
  receipt, distinct from stable build inputs. Evidence: the 2.3.1 plan's
  installed receipt validation. Impact: explicitly exclude it from the semantic
  plan digest.

## Decision log

- D1. Decision: define plan identity from a versioned canonical projection of
  semantic inputs, excluding the build attempt nonce and generated metadata.
  Rationale: deterministic plans must remain identical for equivalent inputs,
  while source, artefact, compatibility, trust or effect changes must alter
  identity. Rejected including execution-attempt fields because they would make
  equivalent plans differ without changing intended behaviour. Date/Author:
  2026-12-27, planning agent.
- D2. Decision: keep 2.3.1 image/source primitives as typed plan inputs and
  avoid embedding image-build execution in the plan API. Rationale: 2.3.1
  already owns source freezing and image identity; the plan owns the
  higher-level validation input and effects. This preserves one implementation
  of each responsibility. Date/Author: 2026-12-27, planning agent.
- D3. Extend the existing ledger and reader with immutable plan bodies.
  The initial prototype used version 7. The joined predecessor now owns that
  marker for execution modes. Version 8 adds plan bodies without changing any
  earlier declarations or enabling foreground work.

## Outcomes & retrospective

EP-M1 verifies the internal domain projection and its installed equivalent. The
consumer inputs, controlled substitutions and commands are recorded below.
Integrated 2.3.3 and 1.5.3 evidence and an authoritative compatibility tuple
are still required. EP-M2, EP-M3 and the roadmap checkbox remain open.

## Verification plan

The plan-domain model is a pure function from validated, frozen inputs to a
canonical plan and semantic digest. The persistence/CLI layer stores or reads
that result but cannot change its semantic projection.

### Deterministic semantic hash

Use unit tests and Hypothesis properties over canonical serialization and the
semantic digest. Generate valid plans covering every semantic field class,
record the class counts, and reorder nested mappings as a positive equivalence
case. A serializer fault that uses insertion order must fail that case. Mutate
each valid semantic input class—source, artefact, compatibility, check/trust
and effect—and require canonical bytes and hash to change. A no-op mutation is
not a witness and must be rejected. Keep attempt nonce and generated metadata
outside the hash projection: varying only the nonce keeps the hash fixed while
receipt metadata differs. Add a fault control that feeds the nonce into the
projection and demonstrate that the test rejects it.

### Secret and snapshot boundaries

Inject a test-owned canary at the parser boundary and scan its raw, URI-escaped
and base64 forms across stdout, stderr, serialized plans, SQLite database
bytes, and open `-wal`, `-shm` and rollback-journal files. The canary must be
present in the input and every output/persistence path must be reached. A
deliberate serializer/store leak must fail. This proves only the observed
channels for generated canaries; it is not a universal proof for unobserved
channels or arbitrary values.

For snapshot consistency, use a test-owned barrier between contract and
artefact resolution. First prove an unchanged source resolves successfully.
Then mutate a tracked or untracked source at the barrier and assert both
resolution stages were reached. A mixed-revision plan must not persist; the
resolver must use one snapshot identity or return a stale-input error. This
control detects a service that independently rereads a moving working tree.

### Immutable ledger storage

Extend the existing Ledger writer and `SQLiteReader`; do not introduce a new
PlanStore port or storage hierarchy. Persist the existing immutable
`FrozenPlan.encoding` bytes with `Plan(plan_digest, environment_digest)` in one
transaction. The reader performs a bounded, read-only lookup by both digests,
enforces a separately justified full-body byte bound, recomputes
`Digest.of(encoding)`, and verifies both stored identities before returning the
bytes. The 64 KiB structural-summary cap applies only to structural summaries;
it does not define or prove the canonical body's bound. Never truncate
canonical plan bytes and then claim their digest was verified.

Test exact replay of the same identity and bytes as idempotent. Reject a
duplicate identity paired with different bytes, malformed/corrupt encoding,
digest mismatch, environment mismatch and unknown environment without changing
any rows. Inject failure after identity insertion but before body insertion; a
second connection must observe neither partial row. Inject failure during the
last DDL from v6 and v7. Verify that rollback preserves all previous rows,
declarations and the original marker. Refuse both the actual draft v7 plan
layout and a collision differing only in the final table. A competing writer
must be able to commit between the inspection queries. Recheck under
`BEGIN IMMEDIATE` and do not repeat the committed migration. The integration
gate records the base commit, schema marker and migration signature. If the
observed base is not the expected version, stop before writes and revise the
migration step to target the actual next version.

Keep a SQLite connection open in WAL mode while scanning generated canaries in
the database, `-wal` and `-shm` bytes. Inspect any journal present. Exercise
rollback-journal detection separately in a test-owned SQLite database.
Production ledgers require WAL and cannot produce a simultaneous rollback
journal. Include raw, URI-escaped and base64 forms. The canary must be present
at the public input boundary, the persistence path must commit, and every file
must be inspected; a deliberately leaky serialization/store control must fail.
This evidence is bounded to exercised values and files, not a universal proof
about unobserved channels.

### No-effect and stored-read behaviour

Use `CmdMox` with store and external-command ports plus the installed CLI. A
`--dry-run` positive witness must return a plan preview while counters prove
zero plan-store writes and zero external effects. Inject a forbidden write or
command and require the assertion to fail. Persist a plan, change or remove the
source, then call `plan get`; it must return the original stored plan and hash
without creating a new snapshot or effect.

### Compatibility and consumer inputs

Unit tests cover compatible and empty chart/Kubernetes/lock intersections.
Reach both branches with concrete valid intervals; injecting a conflicting
chart range must yield a planning error and no stored plan. Installed-wheel
tests use the pinned Episodic and Ghillie contracts, assert each exact Secret
binding and immutable image ID/manifest receipt, then alter a binding or image
identity to require a changed plan or refusal. Do not claim application parity
from these planning inputs.

Non-trivial invariants are determinism, digest completeness, redaction,
compatibility refusal, and absence of effects in preview/get paths. Ordinary
finite and generated-property tests are sufficient; no formal solver is
warranted. Assumptions are that the validated contract decoder supplies only
typed, closed data; the frozen-source/image receipt is authoritative for the
recorded input; canonical serialization implementation follows its documented
version and the future storage layer returns committed bytes faithfully. This
plan does not prove those dependencies internally or that a third-party image
is safe. Record these assumptions explicitly in test evidence.

## Milestones and plateaus

### EP-M1. Define and verify the pure semantic plan

Requirements: roadmap 2.4.1 deterministic hash and stale-input behaviour;
design §§5.1, 6, 7.1, 9 and 10; D1 and D2.

Model typed plan inputs for application/contract identity, source fingerprint,
suite and check declarations, trust authorization, immutable artefact/image
references, compatibility facts and typed effects. Define one canonical hash
projection with schema/version identity. Keep plan ID, request ID, created-at,
attempt nonce and output truncation outside the semantic digest. Domain tests
do not require 2.3.3 or 1.5.3 to have merged, but their public integrations do.

Acceptance evidence: focused pure tests pass; same inputs/order-equivalent maps
hash identically; each valid semantic mutation changes the digest; nonce-only
change does not; a wrong compatibility tuple is refused. No effect port is
called. The mutation controls prove the assertions are not vacuous.

Conformance check: pure domain imports no adapter or CLI; schema/protocol is
versioned; no new public field or dependency; all hash fields trace to design
inputs. Recovery: revert only the pure domain increment if digest semantics
conflict with an upstream decision; do not persist a competing format.

### EP-M1.1. Close the shared validation and mutation-coverage findings

Apply assessment `8175182135` before storage work. Reuse the repository's
existing Secret-name validation and prove the malformed name `bad..name` is
rejected at the plan boundary. Do not write a second validator. Expand the
generated semantic-mutation suite so each plan field class is reached and
reported, while equivalent map orderings and nonce-only differences retain the
same digest.

Acceptance evidence: the invalid-name negative control fails for the intended
validation diagnostic; generated tests show non-zero accepted witnesses for
every semantic field class and reject a seeded serializer mutation. This is a
pure domain/test correction: no CLI, persistence, new port, or new dependency.
Budget: at most three files and 140 net Python/test lines.

Conformance check: the existing Secret validator remains the only validator;
the plan digest projection and public schema are unchanged except for tests
that reveal and correct existing omissions. Recovery: revert only these
correction tests/refinements if they require a new validation abstraction or
unapproved schema field.

### EP-M1.5. Persist immutable plans in the existing ledger

This is an independently deliverable storage milestone between the pure plan
domain and EP-M2. It may proceed while roadmap 2.3.3 and 1.5.3 remain open,
because it does not expose a CLI or resolve/execute consumer checks. The
verified comparison is `d2d30c8` with indexed v7 modes.

Use the existing typed `FrozenPlan.encoding` and `FrozenPlan.digest`, and the
existing `Plan(plan_digest, environment_digest)` identity. Add a v7-to-v8
schema migration and extend the current Ledger writer transaction plus
`SQLiteReader` retrieval. A plan identity and its canonical redacted bytes
commit atomically. Enforce body-size and exact-digest checks before returning
any bytes. Preserve the existing application-owned transaction and error
boundaries; add no PlanStore port, new repository/adapter layer, or standalone
database. The canonical-body work is limited to 350 net Python/test lines and
five files within the storage ceiling. Derive and justify its byte bound from
the complete typed plan projection, independently of the 64 KiB structural-
summary cap; never truncate valid canonical bytes to fit that summary cap.

Keep version 7 execution modes exactly. Refuse the unpublished version 7 plan
shape before writing. Retain the integrated indexes at their original versions.
No earlier plan reference receives a fabricated body.

Acceptance evidence: identical plan identity and bytes replay successfully; the
same identity with different bytes conflicts; malformed data, digest mismatch,
wrong environment, unsupported schema and unknown environment are rejected with
no partial changes. A fault between plan-reference and body inserts leaves
neither row visible to a second connection. A fault during migration leaves a
usable prior database. Bounded retrieval returns immutable bytes only after
digest and environment verification. Raw canaries do not appear in database,
WAL, SHM, journal, or public output while the database is open.

Milestone gates: run focused storage/schema tests, the existing Ledger tests,
then the ordinary formatting, type, lint and test gates sequentially. Build and
install an isolated wheel and exercise the Ledger writer/reader API from
outside the checkout. Update `docs/developers-guide.md` with the reusable
Ledger plan-record/retrieval contract and the supported schema migration
boundary. Do not expose or invoke `plan create` or `plan get` until EP-M2
prerequisites are qualified. Record rollback and reopened-reader evidence.
Select exact focused test paths from the current Ledger test layout; do not
create a second hierarchy of storage tests.

Conformance check: no new database/port hierarchy; the schema-v8 candidate
extends the actual indexed v7 and rejects draft plan collisions; the migration
lock race rechecks the marker; canonical bytes are redacted and immutable; no
CLI or cluster command executes. Recovery: interrupting the migration keeps the
original marker; failed insert transactions leave no plan reference/body; a
populated schema-v8 database is never downgraded by deleting its plan data.

### EP-M2. Resolve and persist consumer plans

Prerequisites: EP-M1.1 and EP-M1.5, exact qualified 2.3.3 and 1.5.3 heads and
evidence, plus the integrated 2.3.1 source/image identity primitives. 2.3.4 is
not an implicit prerequisite because its temporary raw PostgreSQL fixture is
deliberately not a public contract capability.

Implement the application service for contract, workspace, profile, source,
check/trust, artefact and compatibility resolution. Reuse the existing contract
decoder, source freezer/fingerprinter, chart binding model, command descriptor
registry, response writer and ledger. Resolve the storage gap described below
before implementing this service. Define `plan create` persistence and
`plan get` as read-only retrieval. Dry-run returns a computed preview without
writes or infrastructure commands.

Exercise the pinned Episodic and corrected Ghillie contracts and images. For
Episodic, preserve the `episodic-local` `DATABASE_URL` secret-key binding and
record the actual image ID and observed manifest. For Ghillie, preserve the
nested `secrets.existingSecretName` / `envFrom` binding and
`GHILLIE_DATABASE_URL`, and record the 2.3.1 warm image receipt. The plan must
not reinterpret a source or warm-health receipt as application-domain success.
Do not include Ghillie's missing `asyncpg` limitation as a plan failure unless
the selected plan explicitly declares that independent check.

Acceptance evidence: `plan create` yields a stored redacted plan; `plan get`
returns the same stored hash after source changes; both consumer plans preserve
their real bindings and image receipts. Stale source, changed manifest/image
identity, or incompatible chart range changes the new plan hash or fails
planning before any external effect. Secret canaries do not appear in output or
stored plan, including SQLite database, `-wal`, `-shm`, and rollback-journal
artefacts inspected while the store is open. A source change between input
resolutions refuses the mixed snapshot before persistence.

Conformance check: no raw PostgreSQL selection, secret values, app imports,
hooks or command execution enter planning; selected check trust is recorded but
not executed. Recovery: leave persisted plans immutable; create a new plan for
changed inputs rather than rewriting the old one.

### EP-M3. Qualify the installed headless surface

Build the locked CPython 3.14 wheel in an isolated output directory and install
it in a fresh environment outside the checkout. Exercise exact CLI commands
`plan create --app episodic --suite smoke --dry-run --json`,
`plan create --app episodic --suite smoke --json`,
`plan get <returned-plan-id> --json`, and the equivalent Ghillie calls. Verify
the emitted machine envelope is bounded, stable and free of prompts/ANSI;
install/dry-run/get cause no Podman, kind, Helm, kubectl or application
entrypoint invocation. Confirm package files match the built wheel and that the
source checkout is not importable in the isolated process.

Acceptance evidence: installed-wheel tests prove command descriptors and
schemas match the CLI, persisted retrieval succeeds, dry-run writes no plan,
and the semantic hash matches the pure-domain receipt. No cluster is created
and no consumer is claimed migrated.

Conformance check: one shared engine and command registry, no alternate
execution path, exact 2.3.3/1.5.3 dependency revisions, complete trace links.
Recovery: discard the isolated venv and wheel output; no external resource was
created. Record blocked prerequisites rather than skipping installed acceptance.

## Concrete steps and commands

Run in the Khufu repository root at the `roadmap-2.4.1` worktree. Confirm the
actual test file paths before adding tests; the names below identify
responsibilities and must not become placeholder files.

```plaintext
Red: uv run --locked pytest -q tests/test_plan_digest.py
Expected: missing semantic plan model/digest fails at the focused assertion.
Green: uv run --locked pytest -q tests/test_plan_digest.py tests/test_plan_domain.py
Expected: canonical-equivalence, mutation, nonce-exclusion and compatibility cases pass.
Refactor: uv run --locked pytest -q tests/test_plan_domain.py tests/test_plan_service.py tests/test_plan_cli.py
Expected: pure-domain and service/CLI contracts pass with the same digest.
Installed: make build-release
Install the produced wheel into a fresh CPython 3.14 environment and run the installed command cases from EP-M3.
```

Repository milestone gates run sequentially after implementation, in this order:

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

Capture command, exit status, candidate revision and bounded log path for each
gate. Ordinary tests do not replace the isolated installed-wheel or consumer
contract checks. If an exact predecessor is not available, mark dependent
checks blocked and continue only the independent pure milestone.

## Idempotence and recovery

Pure plan calculation is deterministic and repeatable. Persisting a plan is an
explicit operation; retry must either return the existing identical semantic
plan under the defined store identity or report a conflict, never silently
overwrite a plan with changed semantic input. `plan get` is repeatable and
read-only. A changed input produces a new plan; an existing plan remains
unchanged. A failed preview leaves no plan row and no external effect. A
partially failed write must roll back atomically within the ledger transaction
that records the plan reference.

## Artefacts and notes

Record exact branch/base/head, dependency revisions, installed wheel digest,
consumer revisions, chart bindings, source fingerprints, artefact/image IDs and
manifest digests, canonical plan hash, command output schema, property
generation/classification counts, negative controls and gate receipts. Keep raw
credentials and unbounded logs out of the plan and evidence bundle.

## Interfaces and dependencies

The pure domain owns the typed plan, immutable redacted `FrozenPlan.encoding`
and canonical digest. The application service resolves
workspace/profile/contract/source/check/artefact inputs through existing
services and ports. Persistence extends the existing Ledger writer transaction
and bounded read-only `SQLiteReader`; it adds no PlanStore port or storage
hierarchy. The CLI layer maps `plan create` and `plan get` through the shared
descriptor registry and response writer after EP-M2 prerequisites qualify.
Adapters may perform read-only file, profile and ledger access as required by
those services; they must not install infrastructure during planning. No new
runtime or development dependencies are authorized.

## Revision note

- 2026-12-27: Initial draft. Added the pure-vs-integrated dependency boundary,
  exact Episodic/Ghillie source and image witnesses, semantic hash treatment of
  the attempt nonce, installed-wheel acceptance, and explicit non-vacuity
  controls. Review clarified the direct Episodic Secret binding versus its
  separate ExternalSecret fixture, and added snapshot-consistency and raw
  SQLite/WAL canary evidence.
- 2026-12-29: Added assessment `8175182135`'s pre-storage Secret-name and
  generated-mutation corrections, then an independent Ledger/SQLiteReader
  storage milestone. The additive budgets are 140 Python/test lines and three
  files for correction, plus 620 lines and 12 files for storage. Storage uses
  schema v7 after actual v6, rejects the incompatible #86 v7-mode, and tests a
  lock-serialized two-opener migration race. At integration, whichever
  migration lands first owns v7; the other composes from the actual base as the
  next version. The canonical-body budget is separate from the 64 KiB
  structural-summary cap and includes an independently justified byte bound. No
  CLI is added before EP-M2 prerequisites qualify.

## EP-M1 evidence

The pure implementation builds on `f369144bc30472d660d1cbe7ecd3928ef651f196`.
It reuses the existing job effects, ledger digest, image reservation and
manifest checks. The versioned semantic input records commitment digests for
the contract, settings, complete check declarations and any reviewed host
authorization. It grants no trust. The compatibility check tests membership of
one exact locked node in every supplied closed interval. Resolving complete
chart and operator requirements under Helm semantics belongs upstream. The test
lock, intervals, check, trust, settings and contract commitments are synthetic.
No qualified lock was available. No plan is persisted.

The integrated branch's older Ghillie image record predates `fcd348b`. The
independent 2.3.1 worktree at `46b9e81` and the leased `wheel77-7c15dfb`
receipts confirmed both successful fingerprints and image IDs recorded in
`tests/fixtures/plans/receipts.toml`. Both build harness statuses were zero.
The source manifests in this fixture come from the corresponding installed
probe in the 2.3.1 plan. They differ in purpose from the later loaded node
manifests. The two chart and overlay digest pairs come from the 2.3.3 direct
renders. The following comparison in the Ghillie repository returned zero,
confirming those inputs remained identical across the correction.

```sh
git diff --exit-code 2a11d890b2d257edf3108777a4333a5e214ae3ea fcd348bb52c7dd934aeca7973ce43e4a443657ae \
  -- charts/ghillie tests/helm/fixtures/values_local.yaml
```

The smoke examples preserve the public references in the conformance basis. The
Ghillie witness still lacks the driver and report-domain evidence. The pure
increment created no consumer build, application process or cluster and
required no infrastructure teardown.

The inert projection failed both receipt checks, while its order-only property
passed. Adding mutation and validation cases exposed 13 failures. A further
missing-lock control reproduced an attribute error and now requires the stable
incompatibility refusal. The final focused command passed 203 tests.

```sh
uv run --locked pytest -q -s tests/test_plan_digest.py tests/test_plan_domain.py \
  tests/test_image_receipts.py tests/test_image_identity.py tests/test_import_boundaries.py tests/test_substrate_fitness.py
```

Each consumer has 17 independent mutations covering application, contract,
settings, revision, source fingerprint, suite, chart, overlay, binding, image
ID, manifest, lock, node, range, declaration, authorization and effect. Every
mutation changed the bytes and digest. An in-memory serializer fault added the
attempt nonce and another disabled key sorting. Both failed the property for
each consumer with an all-zero replacement nonce and reversed range keys. A
fifth fault appended build argument values and failed the generated canary
control. The control checks raw, percent-encoded and base64 forms in the
semantic bytes only. CLI and SQLite channel tests still require EP-M2.

The staged implementation tree before documentation was
`a5313b0fe8a4f1b2fbac2f2fbfb7c5d61d0482f4`. Its wheel SHA-256 was
`962428d0894e53d611d33474314b94e1e1ee9410991a74cfb9d6f50a6fc538b8`. A CPython
3.14 interpreter outside the checkout with `PYTHONPATH` unset and `-I` verified
the installed module origin. It reconstructed both input examples in reverse
mapping order and reproduced these domain hashes.

- Episodic `7478ba7feb0c8d7d68aca0ad0e2ae9c4fa7bf9b8008b8d0da014d30dc3772827`.
- Ghillie `f37d5622bd5885edff41cffeea76a908bbc01107a0bf9c908e09033cda520a64`.

Changing only effective settings changed each installed plan. This probe
exercised the pure module, leaving the installed CLI milestone open.

The isolated replay uses the leased `static241-f369144/installed.py` probe. Set
`probe` to that absolute path and `out` to an empty leased directory.

```sh
mkdir "$out/source" "$out/foreign"
git archive "$(git write-tree)" | tar -x -C "$out/source"
cd "$out/source"
uv build --wheel --out-dir "$out/wheel"
uv venv --python 3.14 "$out/env"
UV_PROJECT_ENVIRONMENT="$out/env" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$out/env/bin/python" "$out"/wheel/*.whl
unset PYTHONPATH
cd "$out/foreign"
"$out/env/bin/python" -I "$probe" "$out/source/tests/fixtures/plans/receipts.toml"
```

Ruff, ty, Pylint, DF12, duplication, interrogate, Vulture, Skylos and CodeScene
passed. The staged delta checked three Python files with no new findings. See
`/tmp/pr241-static-focus.out`, `/tmp/pr241-static-lint.out`,
`/tmp/pr241-extra.out`, `/tmp/pr241-wheel.out`, `/tmp/pr241-injected.out` and
`/tmp/pr241-delta.json`. Five non-plan files add 599 Python lines, 26 fixture
lines and 40 guide lines. Full gates and hosted checks remain pending. Reassess
the code allowance before integrated work begins.

### Integration with PR #85

Merged `c4c69d85ce8f8484175fcfac9788e44889bf0b8e` into the worktree at
`8749c183c4cc59a849a7e242e0e3a4f97876ea22`. Retained the local chart preview
under Helm ownership and the separate semantic plan section. Verified both
consumer revisions, nonces, fingerprints, image IDs and manifest references
against 2.3.1. Chart, overlay and binding identities match 2.3.3, which now
records the same corrected Ghillie revision and both build tags.

The four focused plan and image identity and receipt modules passed 83 tests.
Repeating the isolated replay above on staged tree
`b66ce9a1a9ee762afb918a76a079486a34d26801` produced wheel SHA-256
`4ccc9fb0fbbd2fd9ec2778418be07ed3887e338a7412710a5e1a1d3e27e15eac`. Both plan
hashes reproduced unchanged. This replay does not qualify live deployment or
resolve the outstanding integration prerequisites.

### Integrated duplication check

Nose identified structural similarity between the plan inputs and the Helm
preview request. Keep the two layers separate. The domain input now owns
`image_record()` because it binds the build, receipt and manifest together. The
adapter and the public projection are unchanged. The scoped delta now contains
598 Python lines. Nose 0.20.0, Ruff, ty, Pylint and CodeScene passed. The 83
focused cases passed again. Repeating the installed replay on staged tree
`1034cef4f848c64b097fc113ce8297a509ebb28b` produced wheel SHA-256
`86eea36ec9f6f932d6fe9d27fd09c0243a38aaa19248d789f8e851f0877a0d37`. Both plan
hashes matched the original witnesses.

### Storage gap and integration with PR #85 at `2b1594d`

CodeGraph at `fe098c6b0c0edb4b43c6ef36e6e841944fb6279a` confirmed that there is
no existing `PlanStore`. The leased result `plan-port-fe098c6/port.json` shows
that `khufu.domain.ledger.Plan` contains only a plan digest and an environment
digest. `SQLiteReader.owned` enumerates these references by environment. A
digest cannot reconstruct the reviewed bytes. Before EP-M2, review an extension
to the existing ledger for immutable plan bytes, atomic reference creation,
schema migration and readback with digest verification. Keep preview
independent of writes. This integration introduces no storage, schema or
service changes.

The preceding head `fe098c6` passed 1379 local tests and eight snapshots in
`/tmp/test-khufu-pr76-roadmap-2.4.1-6bc9b3a0.out`. The new worktree merge uses
`2b1594d034bce2dada9bca3ef6852a518f906207`. Retain the chart preview's
projection checks and the separate plan guide. All 18 plan cases initially
failed because the upstream image plan now requires the local tag and build
argument digest. Supply both through the existing image declaration helpers in
the witnesses only. The pure plan and its image record remain unchanged.

Ruff, ty and Nose passed. The focused run below passed 111 cases. The Python
delta remains 598 lines. The isolated replay with the updated leased probe
`static241-f369144/installed-2b1594d.py` on staged tree
`91ece5b77de0a62f31082252bfebb8ab9248a39f` produced wheel SHA-256
`6e3a1e60e57225db8b14fb56f4d1bd6fcdbcfe02d9e59381528fcd165c7175d4`. Both plan
hashes reproduced unchanged. The real chart controls remain those of the parent
PR. Full gates for this integration are pending.

```sh
uv run --locked pytest -q tests/test_plan_digest.py tests/test_plan_domain.py \
  tests/test_image_receipts.py tests/test_image_identity.py tests/test_helm_deployment.py --tb=line
```

### EP-M1.1 correction on 15a0d21

The original plan validator accepted all four invalid Secret references,
including `bad..name`. Expose the release validator as `valid_secret_name` and
reuse it in both projections. The cases also cover a trailing hyphen, a label
over 63 characters and a full name over 253 characters. Each now raises the
fixed invalid-input diagnostic. The correction uses three Python files and 47
net lines, leaving the storage allowance unchanged.

```sh
.venv/bin/python -m pytest -q tests/test_plan_digest.py tests/test_plan_domain.py \
  tests/test_helm_deployment.py --hypothesis-show-statistics --tb=line
```

Staged tree `1471eb70e060358b247e15e1f8d35ca3c84e835f` before this receipt
passed 50 cases. Hypothesis recorded 40 valid examples for each consumer, with
every one of the 17 named mutations reaching both assertions on every example.
The 1360 accepted changes independently altered both canonical bytes and
digest. Mapping order and attempt-only controls also passed. In a separate
process, replace the plan serializer in memory to remove `revision` before
encoding. With `--hypothesis-seed=8175182135`, both consumer properties failed
at the omitted revision assertion. The control process exited 1.

Ruff, ty, Pylint, Nose and CodeScene passed. See `/tmp/pr88-name-red.out`,
`/tmp/pr88-name-final.out`, `/tmp/pr88-revision-mutant-final.out` and
`/tmp/pr88-name-lint2.out`. No schema, persistence or CLI change is included.
The full gates for this correction remain pending.

### Storage implementation review

The lead approved separating the constructor, bounded reader and boundary tests
across three files. Independent review then demonstrated that an invalid body
could have a matching digest. Five controls reproduced that gap. The additional
validation and tests have a 170-line allowance within the then applicable
620-line ceiling. The file allowance above includes the canonical validator and
room for its controls.

Field counts alone do not imply a finite byte bound. The implementation admits
complete projections up to 1 MiB. For example, 4,096 checks of 231 bytes plus a
separator each leave 98,304 bytes for other fields. This is an aggregate limit,
independent of response summaries. Refuse excess bytes without truncation. The
isolated integration passed 143 focused cases before the additional URI-escaped
canary check. Repeat on the integrated tree with the full gates and installed
wheel. The correction at `8b4eeda` passed 1,422 tests and eight snapshots
before adding storage.

### Integrated storage evidence

Hosted runs 52457821231 and 52457821239 passed on the pre-storage correction
`8b4eeda`. The first integrated storage run passed 1,436 tests but failed
duplication. The repair shares version validation while preserving the
distinction between a JSON list and an in-memory tuple. All nine gates then
passed on tree `c14266b309b46b1c83df7f0f0c37b627e100b776`, including 1,436
tests and eight snapshots. The Python delta against `2b1594d` is 1,097 lines.

The CPython 3.14.7 wheel had SHA-256
`c2db0ed9def53ddadd8d0af53979f8a4db430e5e96d25f9ffb76a9a67d88d9ca`. All 84
package files matched the staged source, wheel and isolated install. The
storage, domain and digest suites ran outside the checkout with 35 passes. The
lock SHA-256 was
`6e888985abb4b543f9835f207291816df4c538d31b2e07a03baa5d3bb13d1534`. This
qualifies internal storage only. Consumer resolution and public plan commands
still require qualified deployment and contract predecessors.

### Storage concurrency and disclosure review

Assessment 8176219482 reviewed `48b138d` on `2b1594d`. The test-only change
retained package tree `0e83745ed794eb535b78b525d179b160551d7b94`. Local logs
for tree `e7ed03ad746f601b1006975ce26f691941a54367` cover all nine gates,
including 1,436 tests and eight snapshots. Hosted runs 52460549131 and
52460549137 passed. Those receipts predate the following repair.

The lead approved 160 additional net Python and test lines for the two observed
gaps within the revised ceilings above. A trace callback committed a real
second writer's upgrade after the first writer read the version but before its
schema query. The original implementation failed this control with
`unsupported ledger schema`. One read savepoint now covers both queries and
preserves an enclosing migration transaction. The delayed writer still rechecks
the version after acquiring its reservation.

The storage test supplies a generated value as a raw build argument for both
application witnesses. The receipt commitment must change. The scanner checks
the open database, WAL and shared memory for raw, URI-escaped, JSON-escaped and
base64 forms. Three independent test-owned SQLite stores deliberately persist
probe bytes. The detector must identify the selected file in each case,
including a real rollback journal during an uncommitted update. Only the test
controls use rollback mode. Public parser and installed command coverage remain
outstanding.

After the repair, 147 focused tests passed with the following command. Scoped
Ruff, ty and the pinned duplication check passed. The three changed Python
files scored 10.00 in CodeScene. Repeat the full gates and installed
qualification before accepting this milestone.

```sh
.venv/bin/python -m pytest -q tests/test_plan_storage.py tests/test_ledger_*.py \
  tests/test_job_migration.py tests/test_image_receipts.py \
  tests/test_worker_supervision.py tests/test_plan_digest.py \
  tests/test_plan_domain.py --tb=short
```

## Reviewed amendment to 2.4.1 EP-M1.5

### Integration decision and stop conditions

On 29 December 2026 the read-only review used CodeGraph MCP snapshots of these
Git objects.

- PR #88 at `265c839ea115684738e6b93daae953228f589d86` compares with
  `2b1594d034bce2dada9bca3ef6852a518f906207`. Its unpublished v7 contains
  `plan_bodies`, the earlier two-column controls table and no artefact index.
- PR #85 at `719430cf89229452e213f1a20f498467e5f2de52` has v6 receipts,
  revisioned controls and no artefact index.
- PR #86 at `8c86141ca71ce41ecae3f8eaf33e8f9c7610c2af` has v7 execution
  modes and requires `artefacts_by_event` for every nonzero marker. Its common
  ancestor with #85 is `958489e0545bc804d913f5c10ef66bcf1b106969`.

These are separate candidates. No integrated release or migration has been
proved. Adopt the modes-first sequence only after verifying the actual
predecessor contains both increments and the authoritative #86 schema. Record
its exact head, tree, base and migration signature. Recheck with
`git merge-base --is-ancestor 8c86141 HEAD` and
`git merge-base --is-ancestor 719430c HEAD` or document exact squash
equivalence and compare declaration and migration objects. If an accepted
earlier shape lacks the index, stop and reconcile that lineage explicitly. Do
not silently remove index verification or reinterpret draft databases. This
sequence does not authorize foreground execution.

### Implementation

Keep a single `khufu/adapters/ledger_schema.py` migration and verifier.
Preserve #86's `_expected_schema`, supported marker set, index and
`INSTALL_CONTROLS` backfill. Keep the #88 read savepoint around the version and
schema queries on initial inspection and during the recheck under
`BEGIN IMMEDIATE`. Preserve the reader's read-only policy in
`khufu/adapters/ledger.py`. Use the following exact additive sequence.

- Marker zero denotes empty storage. Require all base declarations and
  `artefacts_by_event` at v1, history and sequence index at v2, workers at v3,
  worker events at v4, revisioned controls plus both control indexes at v5 and
  image receipts at v6. Keep these declarations byte-for-byte.
- Introduce `MODE_VERSION = 7`. Keep #86's `MODES` declaration unchanged.
  Install it only for earlier versions. Preserve stored modes. Legacy jobs with
  no ownership evidence remain unknown.
- Set `CURRENT_VERSION = 8`. Add #88's existing strict `PLAN_BODIES`
  declaration only at v8. Retain the composite foreign key and 1 MiB body
  check. Do not synthesize missing bodies for historical references. Check the
  supported marker list and the exact expected declaration set separately.
  Write the new marker last, within the migration transaction.
- Preserve #88's scoped plan methods and #86's mode and ownership methods in
  the concrete reader, writer and existing ports. The #86 writer already has
  384 lines. Move cohesive private write details to an existing appropriate
  adapter or a small internal helper if needed to keep every file within 400
  lines. Do not add a second persistence hierarchy or CLI handlers.

### Regression evidence and failure controls

Keep supported fixtures realistic. Use a shared test helper in
`tests/ledger_refusal.py` to remove bodies and modes when creating pre-v7
fixtures. Its `remove_worker_extensions` currently removes later worker
extensions separately. Reuse it without double-dropping tables. The 399-line
`tests/test_worker_supervision.py` leaves only one spare line.

- Update `tests/test_foreground_migration.py` (v3/v6), both legacy cases
  in `tests/test_foreground_selection.py`, v5 in
  `tests/test_image_receipts.py`, v4 and the exact table inventory in
  `tests/test_ledger_schema.py`, and v2/v3 in
  `tests/test_worker_supervision.py`. Keep the existing malformed and
  obsolete-shape refusals meaningful. Replace v7 transaction diagnostics with
  the new current version. Do not make old fixtures valid by weakening
  production checks.
- In `tests/test_plan_storage.py`, replace the old mode refusal fixture.
  Verify a real #86 v7 ledger containing mode, job history, cancellation,
  worker and image evidence upgrades to v8 with every value preserved. Require
  a v7 read-only refusal before upgrade. Keep v6 and add v7 for the race
  between marker and declaration reads. Also retain the distinct delayed-opener
  test after verification but before writer reservation. Prove the rival
  committed and only one migration ran.
- Test both the exact unpublished #88 v7 shape and a near-match with the
  supported #86 v6 prefix plus bodies instead of modes. The latter isolates the
  v7 collision from earlier controls and index drift. Require refusal for both
  reader and writer, without database or WAL changes. Also test a correct
  marker with altered SQL, such as a removed mode constraint, changed plan byte
  limit or missing artefact index. Negative control in an isolated snapshot
  must fail when exact schema comparison is disabled.
- Inject failure on the final body DDL from v6 and v7. For v6 prove the
  preceding mode DDL rolled back. Check the original marker, declarations and
  rows against a recorded snapshot before retry. Prove successful reopen,
  unchanged references, unknown ownership where applicable, and read-only
  access after migration. Keep live cancellation and retention observations
  intact. Do not fabricate ownership to satisfy a test.

Run the following sequentially on the integrated candidate, preserving exit
status and bounded logs. The designated gate runner owns full gates.

```sh
.venv/bin/python -m pytest -q tests/test_plan_storage.py tests/test_ledger_*.py \
  tests/test_job_migration.py tests/test_image_receipts.py tests/test_worker_supervision.py \
  tests/test_foreground_migration.py tests/test_foreground_selection.py \
  tests/test_plan_digest.py tests/test_plan_domain.py --tb=short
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

Build isolated wheels for the exact predecessor and integrated candidate. Use
the predecessor installer outside the checkout to produce a disposable v7
witness. Close its writer before opening the same directory through the v8
installer. Record both package trees, wheel and lock hashes, commands,
observations and teardown. Refresh the developer guide and branch plan. Recount
changed files against the integrated base and revise any exceeded tolerance
before implementation. This proposal is not gate evidence.

### Recovery

A failed migration must leave a usable prior database. Retry only after
diagnosing the failure and verifying the prior shape. Preserve private backups
before any upgrade. Roll back via an authenticated pre-upgrade backup with all
writers stopped. Never downgrade by editing the marker, dropping plan rows or
renaming an incompatible database into place. Keep the storage milestone open
until the repaired candidate passes. EP-M2 and EP-M3 still require qualified
deployment and contract predecessors.

### Review checkpoint before the join

The original snapshots above expose incompatible drafts. On 29 December the
rebased comparison candidate for PR 85, staged tree
`578bbf3efd501be80c1b0ff90b355476b63fffd9`, incorporated PR 83 at `a32ea41`. PR
86 advanced to `2523f02` and is undergoing a further retention repair. Compare
the exact reviewed objects again before executing this amendment. Record the
resulting comparison commit, tree and schema digest before assigning the
version. An unpublished draft missing the artefact index remains unsupported.

The independent integrity review requires both the index and the exact modes
schema in the joined predecessor. If either is absent, stop the migration.
Verify the supported versions from that actual tree. Never synthesize rows to
force an incompatible historical database through verification.

The lead approves up to 12 additional changed files and 450 additional net
Python lines for adapting the verified migration and historical fixtures. The
earlier tree had 1,182 net Python lines relative to `2b1594d`. Recount only
task changes against the joined predecessor. Keep the 400-line module limit and
the existing storage and response bounds.

### Verified comparison for the storage migration

On 29 December 2026 the join of PR 85 at `cfd31f3` and PR 86 at `54fdac5`
produced commit `d2d30c8c022ca4bf051d017d60cc3a6ff72653f6`, tree
`c7e2ccbaf2ae5898ef1a659999d3d7345dda6c4e`. All nine local gates passed,
including 1,771 tests and ten snapshots. The 156 focused cases also passed. The
comparison hashes sorted non-null `sqlite_schema.sql` strings joined by line
feeds without a terminal line feed using SHA-256.

- Indexed version 6 has 17 entries and digest
  `8ee9aa43cda19bdad9ba5a71804ff251b582d353a5fcfe06e9e848062180878f`.
- Migrated and fresh version 7 each have 18 entries and digest
  `866e74886e2c3ec4efe3253375c3132b3d116d8a62c18516a89feaf6b9c4f09a`.

Only the strict execution modes table was added. Integrity and foreign keys
were checked. Assign immutable storage version 8 against that comparison.
Reject either missing prerequisite and the competing version 7 draft before any
write. The joined candidate still awaits landed dependency qualification.

### Version 8 integration evidence

The join of `9963fd2e` with `d2d30c8` retains the latter's indexed schema and
adds only the strict plan bodies table. The SQLite writer delegates the two
inserts to `khufu.adapters.plan_records` inside the caller's existing
transaction. This keeps the writer within 400 lines. Against the joined
predecessor the task changes 19 non-plan files and adds 1,234 net Python lines.
These totals include the historical migration fixture adaptations.

A source-level upgrade preserved the environment through writer and reader
reopen. The sorted declarations had the verified version 7 digest before
upgrade. Version 8 had 19 entries and SHA-256
`645fc791f6018ac1bbc549cb0c52720bdecd2c2c144a05dd7480a574385b0500`. The focused
command above passed 188 cases, including image and worker history,
cancellation, ownership, rollback and both race windows. Removing the
declaration comparison in a disposable copy failed all five schema refusal
cases. They cover the original draft and isolated collision, missing index and
weakened mode and body constraints. Ruff, ty and the pinned duplication
detector passed on the updated code. Integrated full gates and installed
predecessor handover are still pending.

### Legacy observer fixture repair

The first integrated suite on tree `19b48653` passed 1,817 tests and failed
`test_observers_end_independently`. Its disposable version 4 fixture retained
the new version 8 plan table. Strict schema validation correctly refused the
hybrid. Exclude that table when constructing the fixture. The production
verifier and the checks for reader refusal, unchanged database bytes, writer
migration and all five job examples remain intact. The following command passed
21 cases after the repair.

```sh
.venv/bin/python -m pytest -q tests/test_jobs_processes.py tests/test_ledger_schema.py --tb=short
```

The separate installed predecessor handover passed 45 tests using the version 7
and version 8 wheels. It retained job identity and supervised ownership and
verified teardown. The version 8 wheel had SHA-256
`cc32654157e2377aca6787cf3c150cb1cd7b5566e6a41736cd042e8871ecc403`. Repeat the
integrated gates including the corrected observer fixture.

### Storage qualification at `f817ef4`

After the fixture correction all nine repository gates passed with 1,818 tests
and ten snapshots. Both
[Act Validation](https://github.com/leynos/khufu/actions/runs/52475719346) and
[CI](https://github.com/leynos/khufu/actions/runs/52475719764) passed. The
installed handover used the earlier export `19b4865`. Its package tree
`25ab4f2425ca3a1e2dfc54ae50ae78878b65065c` matches `f817ef4:khufu`. The probe
verified 91 package members on CPython 3.14.7 and removed the private witness.
This closes the storage milestone only. The command milestone still requires
qualified 2.3.3 and 1.5.3 revisions and separate consumer evidence.

### Refresh the integrated planning prerequisites

The comparison branch at `6424043` includes the revised #86 at `9352a1c`, #85 at
`72935ce` and #68 at `b2cf6d6`. Its nine gates passed, with 2,275 tests and
eleven snapshots. Resolve the worker migration test conflict by retaining the
newer worker assertions and removing the plan tables before simulating either
previous schema. Retain the image fixture import ordering. The increment
remains 1,235 net Python lines and 20 non-plan files. Repeat the installed v7
to v8 handover and all nine gates. Integration does not establish landed
prerequisites, a platform lock or live chart acceptance.

The v7 wheel for `6424043` had SHA-256
`b0e138c0bc63f09217579a01e0f3eb01ab3a031fc081182a2e5f54dd98d421b0`. The v8
candidate staged at `7c0c33e5` had package tree
`44ec76e1c4b6fe242a5b5010e505cc32b2590b6e` and wheel SHA-256
`adf0a029aa00759303e73b286ecdd191bf0fa3ce7919986c736d11ba8818553f`. Both used
CPython 3.14.7 and the same locked dependencies. The first fixture correctly
refused an inherited set-group-ID directory. With the private fixture at mode
0700, all 45 installed tests passed with no skips. Both wheels matched their
exports. The schema grew from 18 to 19 declarations while retaining the
environment, sole job identity and supervised mode. The receipt in
`evidence/khufu-88-7c0c33e5-wheel` records the teardown and payload checks.

In the integrated run 2,321 tests passed and the digest policy property
exceeded its 200 ms deadline at 266.25 ms. Preserve the generated examples and
replay the property before repeating the gates without relaxing its deadline.
The formatter reordered one fixture import and wrapped this plan.

The focused digest property passed with the prior examples. All nine gates then
passed on staged tree `5e2ce2e7`, including 2,322 tests and eleven snapshots
with the original deadline. Its package tree is identical to the installed v8
witness. The integrated comparison qualifies storage only. The separate
projection increment must bind ordered checks to their reviewed declarations
and source evidence.

### Review amendment for complete source revisions

Review 8189272834 identified that check planning accepts 40 or 64 lowercase
hexadecimal characters but the frozen plan and stored validator accept only
40. Design review confirmed these fields refer to a source object identifier.
They are independent of Helm revisions. The lead approves 1,650 net Python
lines, 23 non-plan files and 100 guide lines against `6424043` for alignment
and its regression tests. No DDL, envelope or public command changes.

- [x] Share one pure domain predicate for all three boundaries. Preserve
  every character in approvals and canonical bytes. Keep version 1 and schema
  8. Earlier unpublished readers cannot read the longer identifiers. Document
  that limit. Preserve a 40-character body and digest unchanged.
- [x] Exercise both lengths through planning, freezing, storage and reopened
  reads. Distinguish two revisions with a common 40-character prefix and reject
  stale grants. Reject nearby lengths, uppercase, non-hex, a final newline and
  non-strings. Recompute the digest of malformed bodies to isolate reader
  checks. Run `uv run --locked pytest -q tests/test_plan_storage.py` and the
  focused plan and check cases above.
- [x] Mutate the three boundaries independently. Require truncation, prefix
  approval and permissive read controls to fail. Requalify the installed
  handover and the nine gates. If rolling back, retain longer bodies for a
  compatible reader. Do not truncate or rewrite saved identities.

### Source revision evidence on 29 December 2026

The first malformed-body fixture referred to a nonexistent plan attribute.
After correcting that harness error, the baseline at `7aff207` failed six cases
and passed 25. Two valid long revisions failed at freezing and four non-string
inputs raised `TypeError` instead of a bounded input refusal. Share the pure
`valid_source_revision` check across the three boundaries. Neither the
canonical encoder nor approval equality required changes.

```sh
uv run --locked pytest -q tests/test_plan_revision.py --tb=short
uv run --locked pytest -q tests/test_plan_storage.py
uv run --locked pytest -q tests/test_plan*.py tests/test_checks.py tests/test_check_constraints.py \
  tests/test_import_boundaries*.py --tb=short
```

On tree `1cdd16471cbe832e567d5daeb50020fc29c96ab5`, the combined revision and
storage selection passed 54 cases. Storage alone passed 23 and the wider
selection passed 322 with one snapshot. The Episodic fixture at revision
`93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` retained all 1,402 bytes from the
pre-change witness and digest
`7478ba7feb0c8d7d68aca0ad0e2ae9c4fa7bf9b8008b8d0da014d30dc3772827`. The long
identifiers are synthetic format controls.

In separate index exports, check the imported module path and run the
corresponding case from `tests/test_plan_revision.py` with each single change.

- Require length 40 in the planner, freezer and reader in turn.
  `test_reviewed_revision` failed on the longer ID at the corresponding
  boundary each time. The short case passed in all three exports.
- Slice the serialized revision to 40 characters. The same test detected the
  truncated readback.
- Compare approval revisions by the first 40 characters while retaining the
  full remaining approval comparison. `test_shared_prefix` detected acceptance
  of the stale grant.
- Admit strings of length 41 in the stored validator.
  `test_invalid_stored_revision` failed for 41 hexadecimal characters and for
  40 followed by a newline. Each body had a matching recomputed digest.

All six controls exited 1. Scoped Ruff, ty, Nose and CodeScene delta checks
passed. On tree `a005528d`, the installed handover passed but `make lint`
exited 2. The full Nose check identified similar code in
`valid_source_revision` and the public ID predicate `_identifier`. The two
grammars differ. Check the two permitted lengths before matching hexadecimal
digits. This bounds the regular expression input and keeps the accepted lengths
explicit. Full-tree `make duplication` then passed without suppressions, as did
the focused 322 tests and one snapshot. Against `6424043` the change uses 1,355
net Python lines, 88 guide lines and 23 non-plan files.

Repeat the installed handover above using `git checkout-index` exports of
`6424043` and staged tree `bd35484a` (package tree `acab871e`). On Python
3.14.7 all 105 and 108 respective package members matched source and installed
files. The candidate wheel SHA-256 was
`3c67a50e16851b886e73675881221cd9cc088a705db333951a5acd18a8023823`. The v7 to
v8 migration preserved ownership, job identity and supervised mode. A separate
reader reopened the exact 1,402-byte pre-amendment body and two different
1,426-byte bodies whose revisions shared 63 leading digits. All 76 installed
plan tests passed without skips. The private database was removed. The nine
gates remain pending on the corrected tree.

On `708e7b7a` eight gates passed. Ruff rejected tuple membership in the new
length guard. Use a set of the same two allowed lengths and repeat installed
qualification and all gates before publication.

The set guard passed installed qualification on tree `9e1277d5`. At `977d051`,
CodeScene found that the extra length branch raised mean complexity in
`khufu/domain/checks.py` to 4.14. Retain the type guard and match exactly 40 or
64 lowercase hexadecimal digits in one bounded full match. Scoped Ruff,
full-tree `make duplication`, the 322 focused tests and one snapshot passed.
`cs delta 6424043 --error-on-warnings` reported no findings.

The repeated installed handover from `6424043` to tree `6d1f8f43` (package tree
`289a35e1`) verified all 105 and 108 package members respectively. The new
wheel SHA-256 was
`9d4052257ad517901ed0943101800024dc30063110977bc10f6d6903a7a0b8a2`. Ownership
and the supervised job survived migration. The separate reader reopened the
original short body byte for byte and distinguished the two long revisions
sharing 63 digits. All 76 installed cases passed without skips and the private
database was removed.

At `c973d6fbfbdfa2155ddf4622ab5173f3b40cd0bc` against `6424043`, the nine gates
passed with 2,353 tests and eleven snapshots. CodeScene found no issues. Hosted
workflow validation `52551734598` passed. Run `52551734583` failed downloading
mdtablefix 0.6.1 before testing and passed on retry without a commit change.
The ordered projection now has a separate
[follow-up PR](https://github.com/leynos/khufu/pull/94) over this revision.
Neither its fixture-based checks nor this migration establish the remaining
platform prerequisites, command dispatch or consumer adoption.

### Revision controls after the bounded full match

On `340ad18f16ff79e80bf70427c299fb166cf6b21a` the package tree remained
`289a35e1`. The first run refused inherited scratch permissions. With private
temporary ledger storage, all 31 revision cases passed before and after the six
independent exports. Each export verified its imported module paths. All six
mutations exited 1 without skips.

The planner, freezer and reader restricted to 40 digits each rejected only the
long ID. Truncation failed readback while the short case still passed. Prefix
comparison accepted the stale grant. Permissive reading admitted both a
41-digit ID and 40 digits followed by a newline despite the expected refusal.
The other 12 malformed bodies remained rejected. The lease retains the harness
and results in `rev88.Fp7Nva6G/run.py` and `rev88.Fp7Nva6G/final.log`. All
temporary exports and ledgers were removed.
