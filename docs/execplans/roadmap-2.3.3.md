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

### Independent M1 and M2 evidence

The following PRs were open at the dependency check. These base and head pairs
identify the reviewed stacks, without implying merge or qualification.

| Task  | PR  | Base                                       | Head                                       |
| ----- | --- | ------------------------------------------ | ------------------------------------------ |
| 1.5.1 | #66 | `4f0f1c61f16b3247a51009c5a0765bf5c2116097` | `1d16546642537751c7d3d438647c7be2c273a3c3` |
| 1.4.4 | #67 | `6ad1a2f7cd13da51b5b234561f46c5f3cda2f39f` | `9e7658deb464d2410e1293958cb42f59b11b749c` |
| 1.4.5 | #70 | `545e660a717f3fd2f34298c4b685f0fde31d1fd7` | `7e6da34bb59aeffc90ec76bd9b1dc986ec6d1f30` |
| 2.1.3 | #81 | `e35f9e9aeff8733caebaea3d4170f9d1b4db5c17` | `49b9af2e92f2f8900fc9425e49bb6af860114531` |
| 2.2.5 | #82 | `f6c0a8a5554103c1e698a6ed3b13a4a994f85140` | `1722f328ac1cb7ed7df007c45c89be30fa0c9dd0` |
| 2.3.2 | #83 | `cc488e4aecd13de9df1a1d428e3a65b5f731022f` | `6ae3cf1e594ce1f30f6eb2070f9818e8d0760689` |

Checkpoint `dedf964` includes #83 and the shared contract model. The other
heads require integration before reliance on their final behaviour. No CLI,
profile, lock, owner database or target substitute was introduced.

The first focused run failed collection twice because the module was absent.
Removing Flux checks in memory failed two cases. Ignoring the requested
executor failed the generated foreign-owner property. Each mutant exited 1. The
restored command passed 137 tests including one snapshot.

```sh
.venv/bin/python -m pytest -q tests/test_chart_bindings.py tests/test_release_ownership.py \
  tests/test_image_identity.py tests/test_application_contract.py tests/test_import_boundaries.py::test_production_dependencies
```

### Installed chart projection

Staged source tree `60049464f110e45ac6b8aba9e511df08866be70e` produced wheel
SHA-256 `22e7c4c9ca6ae146ff9494bfcc58a2845337a6262629c55d3d86438f4549a356`. The
dependency lock SHA-256 was
`65a4c6911c4999157429f1c8998a3e38ceb38e03061ea5f48eafcc98bea9f059`. Use the
build and locked installation commands in [2.3.2](roadmap-2.3.2.md) with leased
directory `verify233-dedf964`. Its `admitted.py` opened private copies of both
successful 2.3.2 ledgers. An initial relative path was refused. Absolute paths
succeeded. The installed interpreter checked the module origin and recovered
the recorded builds. The archive digest and two node observations were
controlled inputs using the same manifest descriptors as 2.3.2. The resolver
refused a generated credential-shaped value without echoing it in the error.
Only names and image fields entered the JSON overrides.

```sh
v="$PWD/.venv/bin/python"
(cd "$s" && .venv/bin/python -I admitted.py && "$v" -I render.py)
helm template "$app" "$source/charts/$app" --namespace sandbox -f "$source/$local" -f - < "$s/$app.json"
```

Helm 4.1.1 rendered each named application container with
`image.repository=localhost/khufu/build`, the respective `image.tag` below, and
`image.pullPolicy=Never`. Both overlays normally use `IfNotPresent`. Each
actual direct render omitted Secret and ExternalSecret resources. The following
references are local to the release namespace. Neither chart render proves CNPG
or Valkey provisioning.

| Consumer and local overlay                      | Declared path                | Deployment check                                                     | Image tag                          |
| ----------------------------------------------- | ---------------------------- | -------------------------------------------------------------------- | ---------------------------------- |
| Episodic `charts/episodic/values.local.yaml`    | `existingSecretName`         | One required `DATABASE_URL` from `episodic-local` key `database-url` | `fcdba81208004aa48628ca73c85e22ee` |
| Ghillie `tests/helm/fixtures/values_local.yaml` | `secrets.existingSecretName` | One `envFrom.secretRef` named `ghillie-local`                        | `f2a23c601a614e498ffa442150a5084d` |

Chart SHA-256 hashes cover sorted relative paths, each followed by a zero byte
and the raw SHA-256 of that file. Overlay hashes cover the original bytes.

- Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` chart
  `c20ec4ab45c854beb3ef164254b26dcfabd1090450695aa24d49fc99fcfbe313`, overlay
  `be2d1adb4aa57ace7dd000766abdb994dcaeadc1a5feabb7a63b83fb0f8225db`. Verified
  writable mount declaration at `/tmp` and readiness path `/health/ready`. The
  control changed the rendered key and failed.
- Corrected Ghillie `2a11d890b2d257edf3108777a4333a5e214ae3ea` chart
  `def3a0249128ed730e6aa062246c0d430bdd97b6ccbeff6dab4c8333d452a06f`, overlay
  `2b6c4a2d3af2dfe8ece729c6051997395bb3aa9a0d6b627ba3dc8c14a56d8c8b`.
  Flattening the binding and rendering again failed the reference check. This
  overlay supplies no readiness probe. Verify readiness independently. The
  import alone cannot establish the `GHILLIE_DATABASE_URL` key or driver.

Both wrong-tag renders failed the image assertion. No cluster was contacted, so
no resource teardown was necessary. Platform lock, authenticated target, worker
lock, live imports, durable owner recording, actual Helm command ordering, full
canary checks and application operations remain pending. Roadmap 2.3.3 stays
open through M3–M5 and the remaining M2 command controls.

### M2 client rendering on the integrated image base

Integrated parent `0249f2a5e38e7a2691cf0ebc396223483ec5d64c` into
`44338040da5ab8fdd94d25b3b777decb8525ea96`. The latter missed hosted coverage
at 96.98%. Repeat aggregate measurement on the new candidate.

The new adapter initially failed collection. Real Helm 4.1.1 rejected an
unquoted comma-containing values filename and accepted its CSV encoding. The
corresponding CmdMox assertion failed before encoding. Disabling ownership
checks in memory defeated all three Flux, unknown and foreign no-dispatch
controls. Stale imports, invalid references and escaping paths also refuse
before Helm. The tests check exact arguments, client selectors, private file
mode, cleanup, child diagnostic isolation and empty or failed output.

```sh
uv run --offline --locked --with slipcover==1.1.0 python -m slipcover --json --out /tmp/85-scoped.json \
  -m pytest -q tests/test_helm_deployment.py tests/test_release_ownership.py tests/test_chart_bindings.py \
  tests/test_command_builders*.py tests/test_image_identity.py tests/test_application_contract.py \
  tests/test_import_boundaries.py::test_production_dependencies
```

All 189 passed with one SlipCover rewrite warning. Only type-checking imports
were missed in the chart, ownership and command files and their new tests. The
installed probe used source tree `1fa7f7e3718019ffe743ffde510cbcb3a250dc4d`
before test-only additions, wheel SHA-256
`64dff1d0810afc64219762644fa686e718eacc1ed26d06eb9d6d2947d977ac62` and the
unchanged dependency lock. The old ledger was refused as unsupported. Use
private copies from `wheel77-7c15dfb` and the current digest decoder. Rebuild
and install as above in leased `verify85-0249f2a`, then run both probes.

```sh
v="$PWD/.venv/bin/python"
(cd "$s" && env -i PATH=/usr/bin:/bin HOME="$s" .venv/bin/python -I admitted.py)
(cd "$s" && env -i PATH=/usr/bin:/bin HOME="$s" "$v" -I render.py)
```

The two successful receipts, tags, config IDs and manifest descriptors are
recorded in
[2.3.1](roadmap-2.3.1.md#review-repair-on-the-combined-lifecycle-base). Chart
and overlay hashes were unchanged. The installed Cuprum command matched the
independent stdin render for each application. The following hashes cover the
rendered text.

- Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c`, tag
  `109da94173114b018689fd15c28e0abd`, digest
  `d65a02b4d4cf77497a0a340289a05771d36e0680c7fc8d09733de6a4a724ef05`.
- Ghillie `fcd348bb52c7dd934aeca7973ce43e4a443657ae`, tag
  `2189ad74319a46d595c599cc9f26312c`, digest
  `2fb9c124aa561dd2cf13a00aee7f7b9bc20f644d97ba6024cd9373e6925f9c5b`.

Both wrong tags and both wrong binding controls still failed as required. The
explicit private path was absent for the client-only probe. The archive, nodes
and ownership observations remained controlled. No cluster resources were
created. M2 mutation ordering, M3–M5, production target authentication, durable
owner recovery and live acceptance remain open.

### Render inspection after assessment 8174289938

PR #85 at `c4c69d85ce8f8484175fcfac9788e44889bf0b8e` passed hosted Act
validation 52448235297 and lint-test 52448235251. Integrated PR #83 at
`b98fd1263fb8d3d7037049408491a8f0dcc986c6`. The repaired code and tests before
this documentation update formed tree
`8437fc33952411e845b279b791f81bc2a2ac9b52`. The PyYAML 6.0.3 pin moved from
development to runtime dependencies, matching the private client work. The
manifest adapter uses bounded safe parsing and requires a single application
container with the imported name, pull policy and caller-supplied Secret
projection. It publishes only a fixed refusal or the digest.

The following focused checks passed 140 tests. Ruff, ty, Pylint, DF12 lint and
Nose also passed.

```sh
.venv/bin/pytest -q --tb=line tests/test_helm_deployment.py tests/test_chart_bindings.py \
  tests/test_release_ownership.py tests/test_runtime_wheels.py tests/test_import_boundaries.py
```

Built with `uv build --offline --wheel`, installed in a fresh directory using
`uv pip install --offline --no-deps --target`, and verified the loaded module
location with CPython 3.14 in isolated mode using locked dependencies. Wheel
SHA-256 was `5aaace1fc96210f2b5e1d3d78203ecef122325bf365d8e0800b88e8b6bba8874`.
The leased `85-preview.tog0AnBf/final.py` witness used the real charts and
overlays at the two revisions above and controlled `_imports()` test image
evidence. The local-name renders produced these SHA-256 digests.

- Episodic `863630316e102a7a69efca331a99cfef9313bdeb748852206891d0a3d66f9df6`.
- Ghillie `1e6ec642c6a070b755f891a0a3c3eadd38a16e87fb9ca1bfe7282fe251171705`.

The first ignored Secret override still matched the overlay default. Repeated
both successful renders with `nondefault-probe` and independently redirected
the tag and Secret overrides to an unused path. Each of the four commands
reached the manifest refusal. See `/tmp/85-consumer-final.out` and
`/tmp/85-focus2.out`. No cluster was contacted. The preview does not authorize
an upgrade. M2 ordering, live observation and compatibility checks, durable
ownership and M3–M5 acceptance remain outstanding.

### Direct Secret comparison after CodeScene review

The prior nine local gates passed with 1,400 tests and eight snapshots. Logs are
`/tmp/<target>-khufu-roadmap-2.3.3-staged-2047c1b.out`. Hosted Act validation
52452435624 passed at `2b1594d034bce2dada9bca3ef6852a518f906207`.

CodeScene reported complexity 9 in `_binding` against `b98fd12`. The direct key
comparison now owns the checks against imported Secrets and the exact required
reference, including the literal boolean. The whole-Secret path still rejects
shadowing. CodeScene scored the module 10.0. Comparing the staged code tree
`6022fa6d15cc89cddcec2985c22f6c92806835d3` against `b98fd12` in an isolated
index reported no findings. The 52 Helm, binding and ownership tests passed, as
did Ruff, ty, Pylint and Nose.

Rebuilt and installed the wheel as above. SHA-256 was
`f166370c0d193a693ada2d067a2dd5192e3eceaa506f070cf36925219f206b43`. The
isolated installed probe reproduced the two local and two nondefault render
hashes and all four refusals byte for byte. See `/tmp/85-refactor-probe.out`.
This remains client-only evidence.

### Release namespace and workload coverage after assessment 8175219896

At `c87e5bfff60b606533ad78297fcc7d894bffc807`, Act validation 52454442877 and
lint-test 52454442822 passed. Eleven new CmdMox controls then showed that an
otherwise successful Helm render could bypass the release namespace or leave
extra workloads or containers unexamined. All eleven failed before the repair.
The caller now binds the Secret reference to the release namespace. The
workload selector accepts the single Deployment and supporting resource types
observed in both pinned local charts. Reject other resources, explicit foreign
namespaces and additional init or ephemeral containers. Keep an omitted
namespace valid because both Helm renders depend on that default.

The five-module pytest command above passed 151 tests. Ruff and ty passed.
CodeScene scored all four changed Python files 10.00. A further control
substituted a StatefulSet for the Deployment. All 12 controls passed with
`.venv/bin/pytest -q --tb=line tests/test_helm_deployment.py -k unverified`. See
`/tmp/r85-scope-<case>.out` for `red`, `green`, `lint` and `recheck`.

Built and installed source tree `0efd9a3b5eee33d303c031c62b971b9bf8dde448`
before the last test-only addition using the offline wheel procedure above.
Wheel SHA-256 was
`e530a4223c883c88038d64f2e97d475b21a29a4482933e7296e6c6a5ef268407`. The
isolated interpreter verified the installed module origin. Repeating the direct
Helm template commands with the `verify233-dedf964` overrides and the two
`85-preview.tog0AnBf` chart copies produced these raw stdout digests.

- Episodic `f6ddcd33bb0a7e53cda6af916be6d92920433c1cf08c40f3efb366a4c9107a22`.
- Ghillie `345dd001f1193089eb19b386a4af8be273807aad8a5c3df96759123f16343b71`.

For both, installed verification accepted the original documents, rejected a
foreign namespace on the Deployment and independently on the ServiceAccount,
and accepted matching explicit namespaces. See `/tmp/r85-scope-probe.out`.
These checks cover client preview only. M2 ordering, compatibility, live
ownership, actual deployment and M3–M5 acceptance remain outstanding.

### Image volume refusal after assessment 8175802703

Hosted Act validation 52457861208 and lint-test 52457861182 passed for
`7794644f2070efdb3d40a2d752454cb0a0d062a3`. The admitted preview has image
evidence for the application container alone. Before repair, appending an image
volume after a valid scratch volume passed verification under all three
policies. Running the following command failed all three refusal assertions.

```sh
.venv/bin/pytest -q --tb=line tests/test_helm_deployment.py -k image_volume
```

Reject any volume with an `image` field, including a null value, and malformed
volume collections. The five-module pytest command above passed 159 tests,
including the three policy cases and four malformed inputs. Ruff and ty passed.
CodeScene scored both changed Python modules 10.00.

Repeated the offline installation and direct Helm procedure above for tree
`183e2da66250cd150d691fee637792f31bb3f191`. Wheel SHA-256 was
`0f47e45e60b7437dcde66a667931613efc0e0d0a33263bc46ccfe56dcf68fa76`. The
isolated interpreter verified the installed module origin and both raw render
digests matched the namespace checks above. Episodic retained its `emptyDir`
and Ghillie had no volumes. For each render, append an image volume referencing
`other.invalid/assets:local` with `Always`, `IfNotPresent` and `Never` in turn.
All six attempts returned only `Rendered workload refused` without an exception
context. Removing the volume restored both documents and both passed
verification. The namespace controls also passed. See `/tmp/r85-vol-<case>.out`
for `red`, `green`, `lint` and `probe`. This remains preview evidence only. No
cluster or image registry was contacted.

### Integrating image recovery and job controls

Hosted lint-test run 52460857605 checked out merge `4f105a4` of
`48330c30cd44b65f9cda8f07da50885bdf0b4a8d` into
`ea7666e032509bc35084bd3b6b2ed91583026234`. Integrating the same predecessor
locally reproduced the Nose finding between the type imports in
`application/job_controls.py` and `adapters/commands/chart.py`. Qualifying the
domain types alone left a smaller match. The chart adapter now also imports its
client and projection types alongside the existing imports from those same
adapter modules. Job controls remain unchanged. No dependency across those two
components or duplication suppression was introduced.

On tree `ce7d6dce764aed76bf4ddb30a93d3edeb2d9b2eb`, `make duplication` passed
with Nose 0.20.0. Ruff and ty passed and CodeScene scored the chart module
10.00. The following command passed 175 tests.

```sh
.venv/bin/pytest -q --tb=line tests/test_helm_deployment.py tests/test_chart_bindings.py \
  tests/test_release_ownership.py tests/test_runtime_wheels.py tests/test_import_boundaries.py \
  tests/test_job_controls.py
```

See `/tmp/r85-merge-<case>.out` for `red`, `green` (partial repair, failed),
`green2`, `cs` and `focused`. Full gates and fresh hosted checks remain due.

### Integrating the revised application contracts and archive recovery

Staged PR #83 at `8f93b36` on top of `719430c`. The published merge `cfd31f3`
joined `719430c` with `a32ea41`, which includes `8f93b36`. Kept the archive
recovery guidance before the direct Helm section. The merged lock passed
`uv lock --check --offline`. The first focused run passed 204 tests and failed
ten during fixture construction. The parent now rejects upward traversal in a
chart path and requires a complete ingress binding pair.

Keep the lexical traversal rejection and exercise the checkout boundary with a
valid relative path pointing through a real symlink outside the root. The
CmdMox assertion still requires zero Helm invocations. Supply both ingress keys
so the four collision cases reach the override policy. Neither production
contract required a change.

The following run passed 214 tests on staged tree
`93ad111de9b57041574777e6702253be3a11623e`. See `/tmp/r85-merge8f93b36.out` and
`/tmp/r85-merge8f-green.out`. No cluster was contacted. Full integration gates
and hosted checks remain outstanding.

```sh
.venv/bin/pytest -q --tb=line tests/test_helm_deployment.py tests/test_chart_bindings.py \
  tests/test_release_ownership.py tests/test_runtime_wheels.py tests/test_import_boundaries.py \
  tests/test_archive_recovery.py tests/test_image_receipts.py tests/test_image_recovery.py
```

The nine local gates passed with 1,720 tests and ten snapshots on the `8f93b36`
integration. Hosted coverage on that parent revealed a child interpreter
failure. Replaying the same chart changes on `7d547e6` preserved the complete
binary patch relative to the parent. Only the archive test and its plan changed
between the two integration trees. Repeat the nine gates before publication.
The ledger adapter files match the indexed v6 image predecessor `8812501`. No
v7 layout is introduced here.

### Integrating anonymous archive recovery

Hosted lint-test 52470169341 and Act validation 52470169352 passed for
`cfd31f394e9165b139f20847fe53486cf17511ee` before this integration. Integrated
pull request 83 at `12b083fa07942eac173bcbeece312ac016151f75`. Kept its
anonymous archive recovery guidance and appended the existing direct Helm
ownership and preview sections intact. All parent and child test files matched
their respective sources. The binary patch excluding docs against the new
parent had the same SHA-256 as the previous patch against `a32ea41`,
`e7a55928d343dfd4985bbb4985cdba550d3d5a683e36b7f95f0768a78b84af82`.

On staged tree `6eba25caf8a3047803e1d59026a29dcbc4a103be`, `make duplication`
passed with Nose 0.20.0. The eight-module command above with
`tests/test_archive_stream.py tests/test_image_archive.py` appended passed 299
tests in 28.92 seconds. See `/tmp/r85-12b083f-dup.out` and
`/tmp/r85-12b083f-focused.out`.

All nine gates passed for the integration published as `35bd222`, including
1932 tests and ten snapshots. The lease records the installed chart checks in
`85-95779cfa-receipt.out`. Local logs under `/tmp` use the gate name and suffix
`-khufu-roadmap-2.3.3-staged-95779cfa.out`. After correcting MD018, the four
documentation gates passed with suffix
`-khufu-roadmap-2.3.3-staged-0366124a.out`. Hosted
[lint-test](https://github.com/leynos/khufu/actions/runs/52481841802) and
[Act](https://github.com/leynos/khufu/actions/runs/52481841741) passed.

The installed wheel had SHA-256
`74a39007ffbd4b1449e39f27b0c2598303a88497bdbc3deaaf712beaf99c9a07`. Its package
tree `3f28529` matches the published commit. Helm 4.1.1 rendered Episodic
`93d0a3b` and Ghillie `fcd348b` with default and nondefault Secret names. Four
ignored image tag and Secret overrides were refused. Image observations were
controlled. Live deployment remains open.

### Integrate archive reader retention

Merge #83 at `bda2a9b` into `e5a0570`. Keep the archive diagnostic guidance
with the image section, followed by direct Helm ownership. The zero-context
patch ID for `khufu` and `tests` remains
`fd4ee007c304c9af0573393b322768a2414eae2c`. Repeat all nine gates and installed
chart previews. Neither change qualifies a live install.

All nine gates passed on `6826d458` with 2,018 tests and ten snapshots. The
formatter updated this plan. The wheel SHA-256 was
`a25f08b55c2220cf37a8f94c3f326fc1aaa1c116561ddd5a47af2116a99cb634`. All 98
installed files matched package tree `d7f480ef`. Helm 4.1.1 reproduced the four
preview digests above on Episodic `93d0a3b` and Ghillie `fcd348b`. Each chart
rejected both ignored image and ignored Secret overrides. The probe removed its
private trees. Image observations were controlled and the preview contacted no
cluster.
