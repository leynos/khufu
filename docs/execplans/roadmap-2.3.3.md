# 2.3.3. Deploy chart releases with executor ownership and environment locks

Status: APPROVED. This task deploys the chart through one direct Helm service
while preserving environment ownership and application-specific bindings.
Success means same-executor upgrade is safe, foreign or Flux-owned release
mutation is refused before Helm, and Episodic and Ghillie retain their real
chart and Secret behaviour through the installed candidate.

## Conformance basis and dependency state

Roadmap 2.3.3 depends on 2.3.2 and 1.5.1. It requires lock-aware direct Helm
deployment driven by chart bindings, recording the executor for every release,
and refusing a release already owned by another executor.

Follow Khufu design §§4.1, 4.2, 6.2, 7.4, 8.3–8.5, 9, 10.2–10.4, 11.6,
12.1–12.2, 13, 14 and 15.1. Preserve all accepted ADRs and the fixed Linux,
rootless Podman, kind, kubectl and Helm substrate. The executor of each
top-level resource is recorded in the ledger. Direct Helm and Flux must never
reconcile the same release.

2.3.2 and 2.1.3 are still open dependencies. 2.3.2 must provide a qualified
per-node image identity; 2.1.3 must provide authenticated target verification.
2.2.5's per-environment mutation lock is also pending. Pure chart binding,
ownership comparison, response, and command tests may proceed independently. Do
not claim live deployment acceptance or introduce a private replacement lock
while those contracts are unqualified. Integrate exact predecessor heads and
verify their candidate evidence before implementation relies on them.

PR #67 (1.4.4) supplies the shared command descriptors, console dispatcher, and
response boundary. PR #70 (1.4.5) supplies profile persistence and provenance.
Confirm exact stacked or merged revisions in the task base. Do not fork the CLI
registry, response writer, or profile resolver.

## Application witnesses and binding contract

Use the real Episodic and Ghillie charts, values, Secret references, images,
and readiness. Synthetic schema examples cannot replace them. Keep later
application-level parity evidence separate from this deployment increment. The
contract must preserve chart-specific nested paths and secret references.

- Episodic direct Helm values bind `existingSecretName` to the application
  Secret (the current local witness uses `episodic-local`). The Deployment must
  contain one required `DATABASE_URL` `secretKeyRef` with key `database-url` in
  that named Secret. This direct Secret fixture is separate from the
  ExternalSecret fixture used to characterize another provisioning path. Verify
  the direct values and rendered Deployment in the pinned consumer before
  changing bindings. Secret bytes never enter Helm argv, logs, diagnostics,
  reports, plans, or captured output.
- Ghillie's chart uses nested `secrets.existingSecretName` and imports the
  existing Secret through `envFrom`. Preserve that path and the
  `GHILLIE_DATABASE_URL` runtime contract. If the consumer helper currently
  emits a mismatched key, track and fix it in an independently reviewable
  Ghillie PR. That application fix and the packaged async driver are required
  for later Ghillie domain-operation acceptance, but do not become a reverse
  dependency that blocks this Khufu chart-binding and executor-ownership
  milestone. Do not add a Ghillie-only path in Khufu.
- Both charts' image repository, tag, and pull policy are bound to the exact
  qualified 2.3.2 image. Validate rendered Pod image references against
  imported per-node image identities.
- Retain each chart's database bootstrap, migration, writable mount,
  and readiness behaviour. Preserve Episodic's real application operation.
  Ghillie's separate runtime key/driver repair and report-domain operation are
  required for later full Ghillie adoption evidence, not this chart and
  executor-ownership increment.

## Invariants and proof sketch

- The application release identity is
  `(environment_id, namespace, application_instance, release_name)`. A
  namespace match alone is not ownership. A stable executor identity and
  release identity in the ledger are authoritative before Helm invocation.
  Read-only Helm release metadata and Flux object metadata are corroborating
  signals only. Labels alone never prove ownership.
- A same-executor compatible release may be upgraded. Unknown, foreign, or
  Flux-owned release is refused before Helm. No direct Helm/Flux dual owner
  exists.
- A same release name in another namespace or environment is a different
  release identity. A legitimate same-owner upgrade proceeds after the ledger
  executor and observed metadata are reconciled.
- The worker first verifies authenticated target identity (2.1.3), acquires
  the OS-backed environment mutation lock (2.2.5), verifies image import
  identity (2.3.2), then checks release ownership and invokes Helm. Ordering is
  enforced by application services and typed Cuprum effects.
- Chart bindings resolve only declared typed fields. Secret references are
  pre-handler redacted and never serialized as values into command or evidence
  channels.
- Failure before Helm leaves release ownership and cluster resources
  unchanged. Failure during Helm records the intent and result for recovery; it
  does not trigger a second executor or hidden Flux reconcile.

The abstract model is a release key mapped to executor identity, chart digest,
and image identity. A deployment is enabled only when the authenticated
environment, lock owner, image identity, chart bindings, and release executor
all agree. A same-owner compatible update changes the release state; a
foreign/unknown owner leaves the model unchanged and has zero Helm calls. Prove
the finite ownership cases with pure model tests and property-generated
identity mismatches. Verify external behaviour with real Helm and rootless
kind. No additional formal solver is warranted.

## Acceptance criteria

- A legitimate same-owner upgrade succeeds and records the stable executor
  and chart/image identities. Unknown, foreign, and Flux-only releases are
  refused before Helm. A matching release name elsewhere is not ownership.
  Label-only claims of ownership are refused. No direct Helm/Flux dual owner
  exists.
- Ownership resolution reads Helm release metadata and Flux owner metadata
  without mutating either. Tests cover ledger/metadata agreement, missing
  ledger owner, Flux-only ownership, label-only claims, and a same name in
  another namespace. Only stable ledger executor identity can authorize an
  upgrade.
- Tests establish order: authenticated target verification, environment lock,
  image-import identity, release ownership check, then Helm effect. Lock
  contention and observer timeout keep their governing distinct exit codes.
- Namespace boundaries are checked. Same release spelling in a different
  namespace/environment does not imply ownership; a foreign executor in the
  target namespace is refused.
- Episodic direct Helm values preserve `existingSecretName` and render one
  required `DATABASE_URL` `secretKeyRef` with key `database-url`. The direct
  Secret fixture is tested separately from the ExternalSecret fixture. Database
  bootstrap/migrations, writable mounts, readiness, existing smoke suite, and a
  real application operation remain intact.
- Ghillie renders its nested `secrets.existingSecretName` and `envFrom`
  binding. The Ghillie application key/driver fixes and successful non-health
  domain operation belong to separately reviewable Ghillie work and later
  Ghillie adoption evidence. They are tracked but do not block Khufu 2.3.3
  binding and ownership acceptance. Preserve deterministic report-domain tests
  where the current pinned consumer can run them.
- Secret-canary negative controls fail if any secret value appears in Helm
  argv, stdout/stderr, logs, response JSON, events, or report. Only secret
  names and key references are observable.
- Each consumer's original application-specific tests remain active. Shared
  infrastructure checks do not replace them. Consumer fixes are separate PRs
  linked to this Khufu task and candidate.
- Installed wheel acceptance records exact candidate digest, consumer SHAs,
  platform-lock digest, image identities, chart digest, commands, assertions,
  failure evidence, and teardown. Real rootless-kind execution is distinct from
  source fixtures and simulated Helm output.

## Non-goals

This task does not install or manage Flux, permit Helm/Flux dual ownership,
create a Ghillie-only execution path, deploy production, change consumer domain
behaviour inside Khufu, expand chart scope, add another provider or container
engine, or claim adoption based on a source-level PR. Consumer application
defects remain in their own repositories.

## Milestones

### M1. Reconcile dependencies and map both real charts

Record exact 2.3.2, 2.1.3, 2.2.5, 1.5.1, #67 and #70 heads, bases, PR states,
and evidence. Confirm dependency integrations before relying on them. Use
CodeGraph to inspect chart-binding parser/render services, ownership records,
typed Cuprum command catalogue, and tests. Map every image and Secret binding
from both consumer chart values to rendered Deployment/Pod fields. Record
CNPG/Valkey bindings and namespace boundaries. Identify consumer application
defects for separate PRs, never as Khufu-specific branches.

Acceptance: a table maps each chart field to source fixture, descriptor,
rendered field, Secret reference, owner, verification, and test. Open
predecessor dependencies block only the dependent live integration milestone.

### M2. Add red typed binding and ownership tests

Test exact nested chart paths, required Secret names/keys, image repository,
tag, and pull policy for both consumers. Add pure executor ownership cases for
same owner, foreign owner, unknown release, Flux owner, and namespace/env
separation. Add same-name-elsewhere, label-only, and contradictory metadata
cases. CmdMox asserts target/lock/image/ownership checks occur before Helm and
that no secret values reach argv or diagnostics.

Acceptance: negative controls fail for a flattened Ghillie secret path, wrong
Episodic key, owner mismatch, dual Helm/Flux owner, wrong image, and secret
leakage.

### M3. Implement lock-aware direct Helm application service

Use integrated target verification, OS lock, and image import services. Resolve
typed chart bindings from 1.5.1 and invoke Helm only after all preconditions
and release executor checks pass. Record executor identity for each release. On
mutation failure, preserve job intent/outcome and avoid an alternate executor
or retry path.

Acceptance: controlled tests prove ordering, ownership refusal, redaction,
same-owner update, and exact image binding.

### M4. Prove consumer charts and application behaviour

For each exact consumer revision, build/install the candidate wheel and run the
existing contract and chart smoke suites on a fresh test-owned rootless kind
environment. Verify Secret key references without retrieving secret bytes. For
Episodic, run migrations, writable mount checks, readiness, and a real
application operation. For Ghillie, prove chart rendering, nested Secret
binding, image, and readiness. Its application key/driver correction and
non-health report operation remain separate adoption work and do not block this
task. Verify deployed image IDs against 2.3.2 evidence. Teardown verifies exact
target and ownership first.

Acceptance: Episodic demonstrates its real domain operation; Ghillie
demonstrates its actual chart and Secret binding plus readiness. Full Ghillie
domain parity is explicitly pending its separate consumer fixes. Report pinned
adoption only when a published immutable release is actually pinned by the
consumer.

### M5. Installed candidate, documentation, and gates

Record wheel digest and candidate identity. Update user/developer docs and
tested examples for direct Helm ownership. Run complete repository gates in
sequence and preserve consumer app suites as separate evidence.

Acceptance: all available mandatory gates pass. Missing target, lock, import,
consumer, or release evidence remains clearly blocked at its boundary.

## Exact validation commands

Run Khufu gates from the candidate root with managed CPython 3.14 and capture
each command's full output and exit status under `/tmp`.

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

Run focused tests added by the implementation using their actual paths. The
following are responsibility labels and may be adapted to the established test
layout without reducing assertions.

```sh
uv run --locked pytest -q tests/test_chart_bindings.py
uv run --locked pytest -q tests/test_release_ownership.py
uv run --locked pytest -q tests/test_helm_deployment.py
uv run --locked pytest -q tests/e2e/test_consumer_helm_deployment.py
```

For Episodic and Ghillie, run the consumer repositories' documented original
contract, smoke, and domain suites at exact revisions. Run real rootless kind
as a separate mandatory acceptance boundary. If the 2.1.3 target, 2.2.5 lock,
or 2.3.2 image identity is unavailable, mark the corresponding live gate
blocked. A simulator or source fixture cannot substitute for real cluster
acceptance. Each owned resource must be checked before teardown.

## Failure handling and rollback

If target verification, lock acquisition, image identity, or executor ownership
fails, do not call Helm. Preserve the structured failure and unchanged release
evidence. Never claim lock contention as observer timeout. If Helm fails after
intent, retain the recorded outcome for recovery and inspect ownership before
retry. Never switch executor or allow Flux and Helm to reconcile together.

If secret redaction fails, stop and trace the raw value with a generated canary
through every command and response boundary. Do not weaken the test or log Helm
values to diagnose it. If a consumer chart cannot express its existing safe
binding, coordinate a separate consumer change rather than adding
application-specific orchestration in Khufu.

Rollback preserves existing release ownership and accepted deployment evidence.
Do not delete a release or cluster as code rollback. Keep application fixes in
their own PRs and tie them to the exact Khufu candidate.

## Completion record

Record exact predecessor and PR #67/#70 SHAs, candidate wheel digest, platform
lock digest, consumer revisions, actual chart and rendered binding identities,
executor decisions, Secret canary results, systemd/lock evidence, commands,
application assertions, errors, and teardown. Separate source integration,
installed candidate, published release, and pinned adoption. Keep secret values
and unbounded logs out of the plan.
