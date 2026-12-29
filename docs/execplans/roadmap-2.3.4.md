# 2.3.4. Characterize Episodic with a temporary PostgreSQL fixture

Status: PARTIAL. The source characterization, installed parser refusal and
controlled lifecycle checks passed. Live execution remains blocked by the
authenticated target and direct deployment prerequisites.

This task temporarily characterizes the existing Episodic database bootstrap
and application behaviour while the shared deployment path is being proved.
Success is observable when an isolated test-only PostgreSQL fixture reproduces
the consumer's actual `DATABASE_URL`, migrations, database readiness, and a
real application operation, and the public contract cannot select that fixture.

## Conformance basis and dependency state

Roadmap 2.3.4 depends on 2.3.3 and 1.2.1. It requires a test-only harness for
the existing bootstrap, `DATABASE_URL`, and database-aware readiness. The public
`.khufu.toml` schema must not select it, and roadmap 3.3.2 explicitly removes
the fixture after shared CNPG parity is established.

Follow Khufu design §§3.2, 4.1–4.2, 6.2, 7.2, 8.3–8.4, 9, 10.2–10.4, 11,
12.1–12.2, 13–15 and 16, plus the terms of reference and context. Preserve
accepted ADRs, particularly ADR 0002's rootless kind substrate and ADR 0004's
shared typed service specifications. This fixture is a temporary extraction
tool, not a PostgreSQL product capability.

2.3.3 and 1.2.1 are prerequisites. Reconcile exact branch heads and acceptance
evidence before integration. Keep the fixture out of public command
descriptors, schemas, plans, installed API and production packaging. Do not
make other consumers or future user contracts depend on it. If the task cannot
be implemented without adding a public selectable capability, stop and record
that conflict.

## Actual Episodic behaviour to preserve

Use the exact Episodic revision recorded in the 1.2.1 baseline and capture the
revision in evidence. Preserve its existing local PostgreSQL bootstrap, the
chart's named application Secret and `DATABASE_URL`, database migrations,
database-aware readiness, writable object-store mount, and real application
operation. The PostgreSQL fixture is confined to the designated extraction
slice. It does not replace the chart's direct Secret binding or the separate
ExternalSecret fixture. It does not change application semantics.

At pinned Episodic revision `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c`,
`scripts/local_k8s/manifests.py::local_postgres_manifest` describes a
local-only PostgreSQL Service and one-replica StatefulSet using
`postgres:16-alpine`, `PGDATA=/var/lib/postgresql/data/pgdata`, and `emptyDir`.
It parses the configured `DATABASE_URL` to derive the database, user and
password. Its Pod readiness uses `pg_isready` with the decoded user and
database, with a five-second initial delay and period and a three-second
timeout. Preserve these as baseline facts; they are not public Khufu contract
fields. Apply Secret material through stdin or a private process channel and
canary-scan argv, stdout, stderr, logs, reports and ledger fields.

Application readiness is a separate check: `episodic/api/runtime.py` builds the
database probe with `SELECT 1`, and `HealthReadyResource.on_get` returns 200
only when all checks pass, otherwise 503. It proves connectivity, not schema
migration. Record the migration result/head and the application operation
independently.

Use the real domain operation represented by
`tests/test_profile_template_api.py::test_profile_and_template_api_round_trip`:
create a series profile and episode template through their API, assert both 201
responses and the template's profile reference, update both, reject stale
writes, and verify history plus the structured brief. The exact request and
assertion details come from the pinned consumer source and tests. Do not call
this a live #505 receipt; the baseline review found no such receipt. A separate
`tests/test_episodic_baseline.py` preview witness also checks a temporary
object-store write and profile persistence across an upgrade; only use that
upgrade assertion if its exact pinned evidence is part of the task's candidate
receipt.

The test harness provisions an isolated PostgreSQL instance only inside the
test-owned rootless kind cluster, outside the installed Khufu wheel. The
harness returns only typed references and test-scoped readiness results. Secret
values remain in Kubernetes Secret objects and the private test process
environment. Never place plaintext credentials in plans, logs, reports, command
arguments, ledger fields, snapshots, or evidence.

For the direct chart path, the pinned local witness uses Secret
`episodic-local`; the rendered Deployment must have one required `DATABASE_URL`
`secretKeyRef` with key `database-url`. Confirm that binding against the exact
consumer revision before implementation. Keep the separate ExternalSecret
fixture as a distinct provisioning witness. Do not pass Secret bytes through
Helm arguments or capture them in output.

## Invariants and proof sketch

- The fixture harness is test-only and cannot be selected by `.khufu.toml`,
  parsed as a user option, called by installed public commands, or included in
  the installed wheel. Inspect the built wheel to prove it contains no fixture
  module or entry point.
- PostgreSQL resources and credentials are owned by the test environment and
  isolated namespace. Target identity is verified by 2.1.3 before every
  mutation. Cleanup only touches the exact test-owned resources after their
  ownership is verified.
- The application receives the same `DATABASE_URL` semantics. Database
  connectivity readiness and the migration head are separate observations; both
  must pass before the domain operation.
- The acceptance operation is a real Episodic domain operation using the
  migrated database and writable object store: profile and template create,
  update, stale-write rejection, history and structured-brief assertions. A
  health endpoint or `SELECT 1` alone is not success.
- The fixture is temporary, has no public rendering or selection path, and
  has an explicit 3.3.2 removal target once CNPG parity is established.

Model the fixture as a typed test-only capability with states absent, starting,
ready, failed, and cleaned. The relation maps those states to namespace-scoped
Kubernetes resources, Secret references, database schema state, application
readiness, and teardown evidence. Correctness requires that only ready plus
expected migrated schema enables the application operation; cleanup removes
only recorded owned objects. Prove non-selectability with schema and
installed-command rejection tests, and prove the real workflow with rootless
kind. The finite harness lifecycle does not warrant a formal solver.

Verification is non-vacuous only when the positive witness reaches every
required part of the application operation and each fault control reaches its
intended branch. Keep explicit coverage assertions for absent, starting, ready,
failed and cleaned fixture states; a test skip or a filtered-away witness is a
failure. Seed one representative defect per critical boundary: allow a public
fixture selector, accept operation before the expected migration, and remove by
resource name without checking ownership. The corresponding tests must reject
each defect for that boundary's reason. Rootless-kind evidence is required for
actual cluster identity and application behaviour; controlled fakes cannot
prove those platform facts.

Secret handling has a bounded evidence claim. Generated canaries scanned in
argv, captured streams, logs, reports and ledger fields can show that those
observed outputs did not contain the test secret. They cannot prove that no
unobserved channel or arbitrary secret value can ever leak. Pair the canary
checks with the data-flow boundary review: Secret bytes enter only Kubernetes
Secret data and the private test process environment, while public results
contain references and classifications only. Do not describe this as a
universal proof of secret non-disclosure.

## Behaviour scenarios

Add the Khufu acceptance feature at
`tests/features/episodic_postgres_extraction.feature` and bind it to pytest-bdd
steps that invoke the pinned consumer operation. Keep the existing Episodic
unit/API test as the domain assertion source. The acceptance behaviour is:

```gherkin
Feature: Preserve Episodic's database-backed profile and template operation

  Scenario: Persist a profile and its episode template
    Given the pinned Episodic image and chart use the test-owned database
    And migrations report the expected schema head
    And database-aware readiness is successful
    When the client creates a series profile and an episode template
    And updates both records and attempts a stale write
    Then both create responses contain persisted IDs
    And the template refers to the created profile
    And the stale write is rejected
    And history and the structured brief match the updated records

  Scenario: Do not treat database connectivity as migration success
    Given PostgreSQL accepts a connection but the expected migration is absent
    When database-aware readiness and the migration check run
    Then readiness may report connectivity only
    And the migration check fails
    And the application operation does not report success

  Scenario: Clean up only the test-owned PostgreSQL fixture
    Given a similarly named PostgreSQL resource is not owned by this test
    When the test teardown runs
    Then teardown leaves the foreign resource in place
    And reports the cleanup outcome separately
```

Map these scenarios to the repository's existing pytest-bdd runner. Do not add
a framework or treat the quoted scenarios as passing evidence by themselves.

## Acceptance criteria

- A repository-level source hazard test proves that public schema and
  descriptor registries contain no PostgreSQL fixture selector or production
  capability. Unknown or injected fixture fields fail validation with no side
  effect.
- A test-only harness starts an isolated PostgreSQL fixture with explicit
  ownership labels and unique test identity, creates the exact application
  Secret reference, and passes `DATABASE_URL` without exposing its value.
- The original Episodic migration chain succeeds against the fixture, records
  the expected head, and is repeat-safe. Application database-aware readiness
  proves connectivity only; the independently recorded migration result gates
  the domain operation.
- The existing Episodic image and chart run against the fixture. The test
  verifies database bootstrap, migration, writable object-store mount,
  readiness, and the real profile/template API operation described above. The
  evidence includes created IDs, template-to-profile linkage, updated records,
  stale-write rejection, history and structured brief.
- Negative controls cover absent PostgreSQL service, wrong Secret key,
  unreachable endpoint, missing migration, stale schema, empty readiness
  selection, wrong namespace/cluster identity, and a similarly named foreign
  fixture. Each fails before a false ready/success result.
- Cleanup tests cover normal completion, application failure, migration
  failure, cancellation before and during startup, and interruption during
  cleanup. Cleanup independently verifies the authenticated cluster identity,
  namespace UID, exact Service and StatefulSet UIDs and test owner identity. It
  never removes an unrecognized object by name alone. Cleanup evidence is
  separate from the primary application result.
- Installed-candidate evidence records exact Khufu wheel digest, Episodic
  revision, original and built image identities, private target identity,
  commands, migration head, application assertion, failure controls, and
  teardown. Real rootless-kind execution is distinct from source fixtures and
  controlled command tests.
- Record the image's observed immutable `imageID`, not its existing tag alone.
  Do not invent a platform-lock digest. Link one only if the 3.1.1 artefact has
  produced and verified an exact lock receipt; otherwise record it as
  unavailable and keep lock-qualified claims out of this task's evidence.
- The fixture is marked test-only in source, packaging and documentation and
  appears in the explicit future removal checklist for 3.3.2. No claim is made
  that PostgreSQL is a supported Khufu service.

## Non-goals

This task does not add PostgreSQL to the public contract schema, make raw
PostgreSQL a supported Khufu capability, change Episodic's application
behaviour, replace CNPG, modify its operator pins, change Ghillie/Corbusier, or
remove the fixture before 3.3.2 parity criteria pass. It does not claim CNPG
equivalence from this raw fixture.

## Milestones

### M1. Capture the consumer baseline and public-boundary proof

Record exact Episodic revision, image identity, chart values, Secret name and
key, local PostgreSQL manifest facts, migration head, readiness predicate,
writable mount, smoke suite, and the profile/template API operation. Inspect
current public descriptors and `.khufu.toml` schema using CodeGraph. Define the
test-only harness boundary and prove it is unreachable from public parsing,
planning, and installed command metadata. Confirm 2.3.3 and 1.2.1 dependency
receipts.

Acceptance: a baseline table maps each behaviour to its source, existing test,
fixture assertion, and later removal evidence. The public schema has a
failure-inducing negative control for attempted fixture selection.

### M2. Add red fixture, migration, and readiness tests

Add tests for isolated resource ownership, private Secret reference, migration
head, retry behaviour, database-aware readiness, and the profile/template
application operation. Add negative controls for wrong key, missing service,
wrong target, stale migration state and cleanup of a foreign object. Use
generated credentials only in memory or test-owned Kubernetes Secrets and
canary-scan all observable outputs.

Acceptance: each negative test fails for the specific intended reason, and none
can pass by health-only response or test skip.

### M3. Implement the test-only extraction harness

Implement the fixture in the test harness and its test-only dependencies, not
in a Khufu runtime module. Keep it out of the public schema, registry,
installed wheel and user guides. Start and inspect only test-owned PostgreSQL
resources. Supply the actual application Secret reference and use the
consumer's existing migrations/readiness path. Record per-resource identity and
independently bounded cleanup outcome.

Acceptance: fixture lifecycle tests pass and public schema/command tests
continue to reject any attempt to select it.

### M4. Prove rootless consumer behaviour

Install the exact candidate wheel in an isolated CPython 3.14 environment and
run the original Episodic image and chart on a fresh test-owned rootless kind
cluster. Execute migrations, database-aware readiness, writable mount checks,
and the real application operation. Exercise cold and existing-environment
cases only when the identity is freshly verified. Run cleanup and verify all
owned resources are gone.

Acceptance: exact installed candidate passes the real operation and all
teardown checks. If rootless host qualification or target verification is
unavailable, record the live milestone blocked; mocked tests do not substitute.

### M5. Record the removal contract and run gates

Add the raw fixture to the 3.3.2 removal checklist in
`docs/developers-guide.md` with these parity conditions: shared CNPG deployment
passes the same migration/head, database readiness, writable mount, smoke and
profile/template operation assertions; the public schema has no raw PostgreSQL
selector; no test or installed module imports the fixture after removal. Keep
this fixture only until those conditions are proved in 3.3.2. Run all
repository gates.

Acceptance: the removal target and evidence are explicit, and the task's
mandatory gates pass. This does not mark 3.3.2 complete.

## Exact validation commands

From the Khufu repository root using the locked CPython 3.14 environment,
capture each command's full output and exit status under `/tmp`.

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

Run the focused tests added by the implementation using their actual paths.
These are proposed responsibility names, not claims that the files already
exist. Resolve final paths against the established test layout before
implementation; do not create placeholder tests at invented paths or weaken
coverage.

```sh
uv run --locked pytest -q tests/test_episodic_postgres_fixture.py
uv run --locked pytest -q tests/test_episodic_postgres_readiness.py
uv run --locked pytest -q tests/test_public_fixture_exclusion.py
uv run --locked pytest -q tests/e2e/test_episodic_postgres_extraction.py
```

Run real rootless kind as a separate host acceptance command. If the required
rootless Podman, kind, authenticated target verification, network, or user
systemd qualification is unavailable, the host test is blocked, never skipped
into a pass. Run ordinary test gates sequentially according to repository
instructions.

## Failure handling and rollback

If the fixture can be selected by a public schema or command, stop and correct
the boundary before any cluster test. If a target mismatch occurs, do not
create or delete resources. If migration or readiness fails, retain bounded
test evidence and keep readiness false. Do not print database URLs or
credentials to diagnose failures.

Cleanup revalidates the exact environment and resource UIDs before removing
test-owned PostgreSQL resources. If ownership differs, leave them in place and
report the mismatch. If cleanup is interrupted, preserve a pending cleanup
receipt and retry only for verified owned objects. Never delete a similarly
named PostgreSQL resource.

Rollback removes only the test-only harness and its fixture-owned test data. It
does not change the public contract schema, consumer chart, application
database behaviour, platform lock, or production estate. Do not remove the
fixture early through this rollback. Its planned removal belongs to 3.3.2.

For 3.3.2, remove the fixture only after 3.3.1 proves CNPG parity for the
migration head, database readiness, writable object-store semantics, and the
same profile/template assertions. Remove the harness and fixture-only tests or
dependencies, then prove no source, public schema, command descriptor, test or
installed wheel references the raw fixture. Do not count this future checklist
as completed removal evidence.

## Completion record

Update this plan with exact dependency SHAs, Episodic revision, candidate wheel
digest, observed imageID, chart and Secret binding, migration head, readiness
evidence, application operation, negative-control results, cleanup outcomes,
host blockers, and test-owned teardown. Keep credentials and unbounded logs out
of the plan.

## Revision note

The plan now follows the pinned local PostgreSQL manifest and readiness facts,
separates connectivity from migration evidence, and names Episodic's actual
profile/template API operation and cleanup boundaries. It treats the harness as
test-only and outside the wheel, records observed image identity instead of
assuming a digest-qualified tag, and defers the platform-lock receipt until the
3.1.1 artefact exists. It also names the future 3.3.2 removal evidence.

## Independent characterization at `aecf3f9`

PR #72 landed as `bf4d5c35825d6f0ea357abf00ff3b38db3ac83be` from
`f6a83aef6fce43bbfaf2682ca236814f25a34279`. PR #85 (2.3.3) remains open at
`44338040da5ab8fdd94d25b3b777decb8525ea96`. The current branch was planned over
`dedf96467e6ff21a4926fc7385cf5c639db8c902`. Integrate and recheck the
predecessor before relying on its deployment service. The private-target worker
and authenticated live observations remain prerequisites for any real mutation.
No host configuration or cluster resource changed.

Use a clean Git archive of Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c`
as `SOURCE`. The original local bootstrap puts a literal password in the
StatefulSet. The extraction consumes that rendering in private memory and moves
the decoded password into a Secret reference before handing the result to the
test sink. The witness verifies the original data directory, readiness timing,
user, database, image, mount and volume. Both application and database use the
same generated material. The sink retains one boolean. A wrong image never
reaches it.

| Source or baseline                                               | Observed behaviour                                                                                             | Check now and at 3.3.2                                                                                 |
| ---------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `scripts/local_k8s/manifests.py`                                 | Service and one PostgreSQL 16 Alpine replica                                                                   | `test_pinned_bootstrap` checks the pinned renderers. Replace with CNPG readiness and binding evidence. |
| Chart tree `ae2b349d7f34771e677d1f6d1ff7d280c2cf3c50`            | Required `episodic-local/database-url`, `/tmp` on `emptyDir`                                                   | Real Helm render and changed Secret name control. Retain the application mount and Secret reference.   |
| `episodic/api/runtime.py` and `episodic/api/resources/health.py` | Database probe uses `SELECT 1`. Readiness reports 200 or 503.                                                  | Require nonempty successful database evidence and verify migration independently.                      |
| 1.2.1 migration receipt                                          | Head `20261123_000019` using corrected migration revision `9692aaa32c73a0974ddef17e5ec81743c1496816`           | Missing and stale heads block the operation. Repeat migration on the real candidate remains required.  |
| `tests/test_profile_template_api.py`                             | Both creates return 201, updates advance to revision 2, both stale writes return 409 with `revision_conflict`. | Run the real round trip with profile linkage, both paged histories and updated brief before removal.   |
| 1.2.1 Granian smoke and object store                             | `test_granian_serves_health_endpoints` and write under `/tmp/episodic-object-store`                            | Repeat smoke and actual write on the candidate and CNPG replacement.                                   |

The historical Pod manifest digest is
`sha256:5f3dbfecb49a95c842878aee155f14fb38e3b9f76582fa749dbc79e7da0f3f49`. This
is not a new running image receipt. The earlier witness used the corrected
migration separately. Do not infer that the unmodified source can migrate the
database. No platform lock or new image identity is available.

### Focused verification

Run the following with `SOURCE` exported from the clean archive and the locked
CPython 3.14 environment. Use the consumer's original chart with Helm 4.1.1.

```bash
.venv/bin/pytest -q --tb=line tests/episodic_postgres_source.py tests/test_episodic_postgres*.py \
  tests/test_public_fixture_exclusion.py tests/test_package_boundaries.py::test_installed_boundaries
helm template episodic "$SOURCE/charts/episodic" -n episodic \
  -f "$SOURCE/charts/episodic/values.local.yaml" --set existingSecretName=episodic-local
```

All 28 focused tests passed. Repeating the render with `probe-name` changed the
selected Secret and retained the required key and optional flag. The five
lifecycle states are exercised with controlled callbacks. The two refusal
scenarios use pytest-bdd. A successful callback in these tests proves admission
only. The live profile/template scenario, migration retry, canary scans of the
real command and ledger, and UID-confirmed teardown remain open. The separate
ExternalSecret witness is unchanged.

`uv build --offline --wheel` produced `khufu_cli-0.1.0-py3-none-any.whl`,
SHA-256 `d7f169736a3ec3aab121e080436ede79bacafc9bb1c983b6cc3b0d3a64539649`. The
wheel contains neither the tests tree nor a fixture entry point. After
`uv pip install --offline --no-deps --target` into an empty directory, an
isolated interpreter using locked dependencies verified the imported module
location, parsed the Episodic smoke plan and rejected `--postgres-fixture`.
There was no console script in this wheel. This is installed parser evidence
only. Installed CLI qualification remains open.

In an isolated copy, admitting the `fixture` contract field failed the
rejection assertion. Bypassing the head comparison invoked the operation, and
bypassing the UID comparison invoked removal. Each mutation failed the intended
test independently. Logs are `/tmp/234-negative.out` and `/tmp/234-unit.out`.
Ruff, ty, Pylint, DF12 lint and Nose passed. Full gates and integrated
qualification remain pending.

### Integration with 2.3.3

Saved recovery tree `fe5daa92cf56569aeb78e1cbc2688f0cd4476ae0` and replayed the
scoped changes over the no-commit merge of `4433804`. Verified the fixture and
tests byte for byte and appended the removal notes to the predecessor guide.
Before this evidence update the integrated tree was
`9c9fc17224ab042ccf490a15db317822ded4bf1b`. The two additional test modules
`tests/test_chart_bindings.py` and `tests/test_release_ownership.py` brought
the focused run to 52 passing tests. DF12 lint and Nose passed again.

The integrated wheel supersedes the earlier packaging receipt. Its SHA-256 is
`22e7c4c9ca6ae146ff9494bfcc58a2845337a6262629c55d3d86438f4549a356`. The
isolated installed registry accepted the smoke plan and refused the fixture
selector again. The test tree and fixture modules were absent. This integration
does not qualify the live deployment path.

### Refresh against PR #85 at `c4c69d8`

Merged `c4c69d85ce8f8484175fcfac9788e44889bf0b8e` into `06761fc` locally. Kept
the predecessor guide and appended the fixture removal checklist. Before this
evidence update, tree `36e10e4cf999e09f3aaf4aa9fc89578a362c621a` passed the
same 52 focused tests, including the pinned source witness and wheel boundary.
See `/tmp/234-c4c69d8-focused.out`. The new wheel SHA-256 is
`64dff1d0810afc64219762644fa686e718eacc1ed26d06eb9d6d2947d977ac62`. The
isolated installed registry accepted the smoke plan and refused the fixture
selector. Live migration and consumer qualification remain pending.

### Partial startup recovery after assessment 8174589571

The prior local test run passed 1,387 tests and eight snapshots
(`/tmp/test-khufu-roadmap-2.3.4-staged-434c4e1.out`). At `3fc7185`, Act
validation 52449954318 passed. CI 52449954376 passed on attempt two after the
hosted spelling check fell back to a stale bundled dictionary on the first
attempt. The tracked dictionaries matched PR #85.

The test-only driver now passes one private document per create, in Secret,
Service and StatefulSet order. A private, serialized SQLite journal commits
each intent before invoking the sink. Each acknowledged UID is synchronized
before the next create. Only the complete receipt may enter the operational
checks. Reopen the same file and scope after interruption. Cleanup seals
startup and rechecks every confirmed identity in reverse order. A successful
removal callback must confirm absence after UID-preconditioned deletion. An
outstanding intent without an acknowledged UID stays unresolved even when a
same-named object appears. Missing evidence cannot authorize removal.

The initial focused run failed to collect the absent journal. In an isolated
copy, dropping UID writes prevented the next create, bypassing UID comparison
removed a replacement and inferring a lost response from a lookup caused an
extra removal. Each mutation failed its targeted test. The intact candidate
passed 42 focused tests, including the pinned source witness, all four startup
prefixes, interrupted deletion and the wheel boundary. See
`/tmp/87-partial-mut.out` and `/tmp/87-partial-green.out`. Ruff, ty, Pylint,
DF12 lint and Nose passed. With the pinned archive in `SOURCE`, run

```sh
.venv/bin/pytest -q --tb=line tests/episodic_postgres_source.py tests/test_episodic*.py \
  tests/test_public_fixture_exclusion.py tests/test_package_boundaries.py::test_installed_boundaries
```

The pinned original migration chain rolled back at `20261010_000013` because
asyncpg returned the catalogue constraint type as bytes and the validator
expected text. The separate `9692aaa32c73a0974ddef17e5ec81743c1496816`
candidate cast the field to text and reached `20261123_000019` twice. This does
not satisfy the original-chain requirement. The live authenticated driver, real
operation and teardown remain open. No cluster was contacted.

### Refresh against PR #85 at `2b1594d`

Tree `1337883` passed 1,401 tests and eight snapshots before this merge
(`/tmp/test-khufu-roadmap-2.3.4-staged-1337883.out`). Integrating
`2b1594d034bce2dada9bca3ef6852a518f906207` into `e8df8cc3` retained the
semantic chart preview and the partial startup recovery instructions. The
resulting tree before this evidence update was
`0962db79d601257b3feee4ec9bcc0d8146a1fd81`.

Repeat the preceding focused command with `tests/test_helm_deployment.py`
appended. All 70 checks passed against a fresh Git archive of Episodic
`93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` (`/tmp/j87-source2b-final.log`). The
offline wheel had SHA-256
`5aaace1fc96210f2b5e1d3d78203ecef122325bf365d8e0800b88e8b6bba8874`. Installed
into an empty target, its registry parsed the Episodic smoke plan and rejected
`--postgres-fixture`. The wheel excluded the private helpers and fixture entry
points.

PR #85 acceptance, a working migration chain on the selected consumer, live
authenticated startup, the application operation and verified teardown remain
outstanding. The fixture stays private until removal after CNPG parity.

### Separate intent admission from receipt validation

The preceding tree `e026e735` passed 1,440 tests and eight snapshots locally
(`/tmp/test-khufu-roadmap-2.3.4-e026e735.out`). CodeScene reported complexity
11 in `Startup.create` at `93709c0`. Keep ordering, pending intent and cleanup
checks together in `_record_intent`. Commit that intent on the same connection
before dispatch. Validate and persist the returned identity separately.

The 14 startup checks passed before extraction. Afterwards the focused fixture
command above, without the chart suite, passed 42 checks. Moving the intent
write after dispatch in an isolated copy let a lost response reach dispatch
again. The unconfirmed creation test failed as expected. CodeScene checked nine
eligible files against `2b1594d` with no findings. The startup module scored
10.00. The live prerequisites above remain open.

### Recover after deletion when the reply is lost

Review 8175645090 identified a gap on `db68e7f`. After a successful deletion
but before the journal update, recovery could wait forever for an object that
had already gone. The regression removed the exact object, interrupted the
callback, reopened the journal and supplied authenticated absence. It failed
with the receipt still pending before the repair.

Only a fresh authenticated lookup of this fixture's exact object key may return
`ConfirmedAbsent(scope, kind)`. The observer must verify the cluster, namespace
UID and extraction scope first. An unavailable observation returns `None`. A
mismatched scope, wrong kind, replacement UID or unavailable lookup cannot
discharge the receipt. An intent without an acknowledged creation UID still
requires investigation. Confirmed absence for a known receipt commits the
existing removal flag without invoking deletion again. A further reopen with no
evidence confirms the update survived. No journal migration is needed.

On tree `b0d3b6831beb09f625640ab44df1334f124aa747` the 19 startup tests passed.
Repeating the focused command from the partial startup checkpoint with the same
pinned source passed 47 checks. Ruff, ty, Pylint, DF12, Nose and the CodeScene
delta passed. The missing creation UID control is included in the lost creation
test.

This is controlled recovery evidence. A live driver still needs authenticated
target observations and UID-preconditioned removal, qualified chart and image
deployment, the working migration chain on the selected source, writable-store
and profile/template checks, secret canary scans and verified teardown. The
original migration failure above remains distinct from the corrected candidate.
No live cluster was contacted.

### Integrate PR 85 at `cfd31f3`

The merge of `cfd31f394e9165b139f20847fe53486cf17511ee` into
`48bbbf87d326411a082d3c3f3777668cb978f051` produced tree
`444a1e8849af8e602b457d823874d81b2f98d2dc` before this evidence update. The
startup journal and its tests match the authenticated absence repair.
Production code, the indexed version 6 ledger and the control and worker tests
match the predecessor. No schema change was needed.

With `SOURCE` pointing to the same pinned Episodic archive, 368 tests passed
without skips. Ruff formatting and lint, ty, Pylint, DF12, Nose and the
CodeScene delta passed. The focused run did not contact a cluster. The live and
migration obligations above remain open. Repeat full gates and hosted checks
before accepting the integration.

```sh
.venv/bin/pytest -q --tb=line tests/episodic_postgres_source.py tests/test_episodic*.py \
  tests/test_public_fixture_exclusion.py tests/test_package_boundaries.py::test_installed_boundaries \
  tests/test_helm_deployment.py tests/test_chart_bindings.py tests/test_release_ownership.py \
  tests/test_image_receipts.py tests/test_image_recovery.py tests/test_ledger_schema.py \
  tests/test_control_boundaries.py tests/test_job_controls.py tests/test_worker_supervision.py
```

### Archive integration on 29 December 2026

At `752393141aea3e70a7c294abf74bd8acbbe4307e`, all nine gates passed on tree
`5f7a35b3`, including 1977 tests and ten snapshots. The local logs use the gate
name and suffix `-khufu-roadmap-2.3.4-5f7a35b3.out` under `/tmp`. Hosted
[lint-test](https://github.com/leynos/khufu/actions/runs/52482833286) and
[Act](https://github.com/leynos/khufu/actions/runs/52482833245) passed.

The code and test patch retained stable patch ID
`0276f7ec616795ae8a173fd0488d07a0d278b9eb` across the move from `cfd31f3` to
`35bd222`. The subsequent parent update `e5a0570` changes only the chart
ExecPlan. The pinned source command above must still be run explicitly.
Ordinary discovery does not establish that witness. The parent remains open and
its final accepted revision still requires reconciliation.

### Original chain with a supported host driver

On 29 December 2026 the unmodified Episodic archive at
`93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` reached the migration head twice
using psycopg 3.3.6 on isolated PostgreSQL 16.10. This exercises the supported
host path. The preview application still uses asyncpg. No Secret or migration
changed. The original asyncpg failure above and the corrected consumer branch
remain separate evidence.

Use `uv sync --offline --python 3.14 --locked --no-install-project --no-dev` in
the archive, with an isolated environment. Supply a private host database URL
for the owned database to Alembic without logging it. Check `alembic heads` and
run `alembic upgrade head` twice, inspecting the database through an
independent connection after each invocation.

- The empty database accepted connections and failed the migration gate.
- Both upgrades exited zero. Only the first ran the pricing migration.
  Each independent read returned the single head `20261123_000019`, the
  `series_profiles` table and `uq_pricing_snapshots_content_hash`.
- The credential canary was absent from both outputs. The probe dropped the
  database, stopped the owned server with exit zero and verified the listener,
  PID file and data directory were absent. Files matched a fresh archive.

The lock SHA-256 was
`fadc271f0ccd46fe500ac1d964130b39db3d7f8425127760e31907cc374e4aaa`. The lease
receipt `ep87-pg16.pcXVmTIw/RECEIPT` had SHA-256
`0d9ca06600a88033b05a6d0464179676e761ee64da16b79ee4f75f7fa68f212b`. The cluster
fixture, default driver and application operation still need joint
qualification.

### Integrate the verified chart previews

Merge #85 at `72935ce` into `aec7849`. The zero-context patch ID for `khufu` and
`tests` remains `b24fb9b52d79e3982c5aef711f83eaaa760735d2`. Repeat all nine
gates. The host PostgreSQL and preview receipts remain specific to their own
revisions. They do not prove live orchestration through this integrated
candidate.

The integrated tree `57029f82` passed all nine local gates with 2,063 tests and
ten snapshots. Live fixture authentication and application parity remain open.
