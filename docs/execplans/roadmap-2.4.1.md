# 2.4.1. Freeze deterministic validation plans

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: APPROVED (EP-M1 focused checks passed, integration pending).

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
  `plan create` needs the missing plan persistence capability. `plan get`
  returns the stored representation and never recomputes from changed source.
- Do not add a dependency, public option, command alias, alternate provider,
  new source-freezing implementation or second response writer.
- Do not change accepted ADRs or broaden 2.4.1 into run submission, worker
  lifecycle, environment mutation, live deployment, or consumer migration.

## Tolerances

These are initial limits for the implementation after surveying the candidate
tree; ExecPlan files are excluded from all counts. Count net changed lines by
purpose in the final PR. If a limit is exceeded, split the work or record the
reason for independent review before continuing.

- Files: stop above 14 non-ExecPlan files.
- Code: stop above 600 net lines across source and tests.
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

No comparable implementation budget history has been established for this task.
The plan is limited to one domain/application/CLI surface and consumer
fixtures; a larger cross-repository change requires a separate plan.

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

## Progress

- [x] (2026-12-27) Reconciled roadmap, design, context, Terms of Reference,
  2.3.1 image receipts and 2.3.3 binding requirements.
- [x] (2026-12-27) Drafted plan with pure planning, installed command,
  consumer witness, digest and non-vacuity milestones.
- [x] Independent design review and revision in `f369144`.
- [x] (2026-12-27) Pure domain implementation and focused verification.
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

### EP-M2. Resolve and persist consumer plans

Prerequisites: exact qualified 2.3.3 and 1.5.3 heads and evidence, plus the
integrated 2.3.1 source/image identity primitives. 2.3.4 is not an implicit
prerequisite because its temporary raw PostgreSQL fixture is deliberately not a
public contract capability.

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

The pure domain owns the typed plan and canonical semantic digest. The
application service resolves workspace/profile/contract/source/check/artefact
inputs through existing ports. Storing and retrieving the canonical bytes
requires additional ledger support. The CLI layer maps `plan create` and
`plan get` through the shared descriptor registry and response writer. Adapters
may perform read-only file, profile and ledger access as required by those
services; they must not install infrastructure during planning. No new runtime
or development dependencies are authorized.

## Revision note

- 2026-12-27: Initial draft. Added the pure-vs-integrated dependency boundary,
  exact Episodic/Ghillie source and image witnesses, semantic hash treatment of
  the attempt nonce, installed-wheel acceptance, and explicit non-vacuity
  controls. Review clarified the direct Episodic Secret binding versus its
  separate ExternalSecret fixture, and added snapshot-consistency and raw
  SQLite/WAL canary evidence.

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
