# Create one authenticated rootless kind environment (2.1.2)

Status — Approved for implementation after architecture and consumer review.
The positive host qualification remains open. An earlier whole-plan review was
`khufu-80-79054c6-whole`: it found the command still unavailable, and durable
creation, authenticated identity acquisition, and installed host qualification
remain incomplete. The assessment records nine gates, and the lead has
independently checked 1,104 local tests on #80 head `79054c6`. These results
predate EP-M2a and are not its acceptance evidence.

## Purpose / big picture

An operator can submit `environment create`, disconnect, and inspect durable
evidence that the worker created exactly the intended local cluster. A future
worker can distinguish it from a namesake. A host that cannot run the fixed
substrate gives an actionable refusal before any cluster effect.

## Conformance basis

Use branch `roadmap-2.1.2` at `52a45071144cf904c6e02ef4589202095326538f`
(doctor PR 78, task 2.1.1) as the planning base. Read these documents at that
revision and reconcile later changes before integration.

- `docs/roadmap.md` §§2.1–2.2 and 3.1.1, blob
  `63885e9208415c722ca8ff66b3c9dd11a0346e35`.
- `docs/khufu-design.md` §§4.1, 5.1–5.3, 7.1, 8.1–8.3, 8.6, 9,
  10.2–10.4, 11, 13.3, 14 and 15.1, blob
  `28c68eef6d695dca4b812497020f60db559aa550`.
- `docs/terms-of-reference.md` §§5–8, blob
  `d9714ae64f41c8a238356182aa697840261462b0`, and `docs/context.md` definitions
  of environment, marker and platform fingerprint.
- Honour all four foundational ADRs, particularly
  `docs/adrs/adr-0002-fixed-kind-rootless-substrate.md` and the delegation
  experiment in `docs/adrs/adr-0003-systemd-user-service-supervision.md`. Follow
  `AGENTS.md`, `docs/scripting-standards.md`, `docs/developers-guide.md` and
  `docs/users-guide.md` for implementation and operator instructions.

## Context and dependencies

Task 1.2.1 landed through #72 at `bf4d5c35825d6f0ea357abf00ff3b38db3ac83be`. It
is outside the planning base's ancestry. Read its immutable receipt now, then
integrate the landed change with the lead before final qualification. Recheck
the doctor branch’s exact head and gates. Its installed doctor observed 38
checks, exit 3 and `IP_FORWARD_UNSUPPORTED` here. Recheck on the qualification
host.

For execution, reconcile the following branches through the lead. These
observed heads identify work to inspect, without certifying readiness.

- 2.2.1 #71 `084bfe9` owns the local SQLite ledger and inventory.
- 2.2.2 #74 `141b749` owns intent, observation and outcome.
- 2.2.3 #75 `ff682d2` owns scoped idempotency and frozen plan digests.
- 2.2.4 #76 `bbfb362` owns service submission, claim and finalization.
- 2.2.5 `dc9bd2d` supplies locks and independent waiting. Verify its
  publication and interfaces before relying on them.

PR #82 at `ed3f6fa8456c6fdef9db8b54ed4bb72d59786be5` includes the temporary
join commit `880e05048c3521c9b9737154d2e6eb3cfe5365f3`. PR #78's doctor head is
`4286a13b9acdb7c495858455cfa678e136055e1d`; PR #80's creation-task head is
`79054c62f8b9aefb4fe772a9bb5304948c729007`. The published `roadmap-2.1.2-base`
integration commit `e0aee15` joins #78 and #82. Recheck the exact join tree,
bases, and gates before implementation. This worktree still points at #80;
record the full staged-join SHA when it becomes available.

Do EP-M1 independently. Run the delegation comparison as soon as the installed
creation operation and a qualified host are available. A bounded host harness
may launch the same operation inside a disposable user service before the full
job stack lands. Record only the delegation result from that trial. It cannot
certify worker disconnect, cancellation or durable readiness. The prerequisite
for EP-M2 is interface integration, not completion of 2.2.4 or its delegation
decision. Inspect actual contracts via CodeGraph, integrate the relevant job
commits as explicit predecessors and update the base and dependency evidence.
If a necessary inventory field is missing, coordinate the smallest typed
migration with the ledger owner. Never introduce a parallel store, inline
executor, polling loop or temporary job success.

The current CodeGraph results for `jobs.Intent` and `lifecycle.resume` resolve
to an older scratch index. Treat their names as discovery hints only; verify
the exact signatures and call paths on the joined candidate before M2a.

## Constraints

Stay on Linux with local rootless Podman, kind, kubectl and Helm. Use the
generated descriptor and one supervised worker. Keep policy pure in
`khufu/domain`, expose narrow observations through `khufu/ports`, orchestrate in
`khufu/application` and implement effects in `khufu/adapters`. Reuse typed
Cuprum builders and the composition root. Keep fixture injection test-only.

No application deployment, cluster adoption, automatic destructive recovery,
general reuse, foreground execution or new public switches. Task 2.1.3 owns the
general verification gate for subsequent mutations. Bootstrap must already
protect its credentials, authenticate its target and fail closed.

## Tolerances (exception triggers)

The original estimate was 18 changed files besides this plan, 2,100 net Python
and test lines, and 200 guide and fixture lines. The latest measured #80
candidate has 18 non-plan files and 2,004 net Python lines, leaving almost no
room for durable job integration. Add an independently reviewable EP-M2a
reservation of at most eight files, 900 net Python/test lines, and 100
guide/fixture lines. The full remaining task ceiling is 26 files, 3,000 net
Python/test lines, and 300 guide/fixture lines. Measure again against the exact
PR #82/#78 join `e0aee15`; predecessor files and code are the new base and are
not charged to 2.1.2. Keep each code file within 400 lines. Revisit scope for a
new dependency, schema migration, new public contract or three unsuccessful
attempts at one fault. The lead resolves implementation trade-offs under the
mandate. Escalate changes to accepted policy or owner-controlled host settings
to the owner.

## Risks

- A successful kind exit can hide a wrong endpoint or reused name. Require
  independent observations and a fresh private destination before success.
- A lost worker can leave an unrecorded node. Persist intent first, preserve
  ambiguity and reconcile inventory before any retry or cleanup.
- Adding durable job intent must not make a cluster name or label proof of
  ownership. If the new cluster cannot be authenticated, fail closed and keep
  the operation indeterminate. Map the typed identity record contract with #81
  before proposing a migration; do not make #80 depend on completion of #81.
- A delegated interactive baseline cannot establish service behaviour.
  Measure the actual worker. Keep unsupported-host results distinct.
- Task 3.1.1 depends on 2.1.2. Requiring a released platform lock here would
  deadlock delivery. Keep pre-lock evidence explicitly candidate-scoped.

## Plan of work

### EP-M1 — Freeze creation inputs and command boundaries

First write failing unit, property and CmdMox tests for foreign endpoints,
unqualified images, malformed names, conflicting ambient variables and
fingerprint drift. Model a creation request as an explicit environment ID,
frozen platform identity and validated effective kind configuration. Derive the
fingerprint by hashing a deterministic versioned encoding of platform digest
and effective configuration including resolved defaults and digest pin. Record
the normalized configuration itself. Preserve ordered lists, normalize mapping
order and reject unknown or ambiguous values. Store dynamic node and endpoint
observations separately. Test that equivalent inputs encode identically and
changing each material input changes the encoded bytes.

Use the 1.2.1 receipt's single control-plane `kind.x-k8s.io/v1alpha4` Cluster
and this exact candidate node reference.

```text
docker.io/kindest/node:v1.36.1@sha256:3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5
```

Pin the exact kind version, platform and enforced tool compatibility. Pin the
candidate input bytes, calculate their SHA-256 and identify their provenance
separately from a released lock. Exercise the installed worker with this
build-bound candidate through the same resolution path. No ambient override or
caller-selected image. Refuse missing or inconsistent pins before submission.
Task 3.1.1 supplies the complete lock and must requalify against its actual
digest. Never present a fixture digest as the platform lock.

Build one fixed command vector using `KIND_EXPERIMENTAL_PROVIDER=podman`, an
allowlisted environment and validated configuration on stdin. Verify `--retain`
semantics against the pinned kind before relying on it to prevent implicit
deletion after partial failure. Test exact argv, stdin, cancellation, timeout,
stderr redaction and a literal private path containing spaces.

```sh
kind create cluster --name "$cluster" --config - --wait 180s --image "$node" --kubeconfig "$private" --retain
```

### EP-M2 — Commit intent and authenticate the new environment

#### EP-M2a — Bridge creation through durable job intent and observations

This is the first independently reviewable part of EP-M2. Integrate the #82
temporary join at `ed3f6fa` with #78 doctor head `4286a13` using the verified
`roadmap-2.1.2-base` join `e0aee15`, after verifying its exact tree and both
interfaces. The current #80 candidate is `79054c6`. Connect the internal
creation path through the existing `jobs.Intent`, `Ledger.record`, submission
service, and `lifecycle.resume` contracts. Do not add a parallel job or
environment store, inline executor, or a new identity schema. Map the typed
identity record contract with #81 before proposing any migration; do not make
PR #80 depend on completion of #81.

Reuse existing durable job/ledger fields when they can represent the intent and
observations. If they cannot, record the missing field against the exact schema
version and coordinate one smallest forward extension with the ledger owner.
Keep typed environment identity fields out of that extension until the contract
is mapped with #81. No extension may add a second persistence path.

M2a is internal only. Keep the public dispatcher returning its existing
unavailable response. At that boundary, assert zero queued jobs, zero systemd
units and zero real kind invocations. Controlled internal service tests may
exercise the existing jobs stack with a test-owned child and side-effect
counter. Do not expose a public create request, create a real cluster, or
report an environment as ready in M2a. The public dispatcher stays unavailable
until authenticated M2b and safe cleanup are complete.

Use the existing submit path to admit the internal job. After the worker claims
it and transitions it from `QUEUED` to `RUNNING`, persist one creation intent
before child dispatch and before any kind effect. Bind it to the caller's
environment ID, frozen configuration and platform digest, operation, scoped
idempotency identity, and job ID using the existing record shapes. Persist
observations and command outcome through the existing Ledger API. The exit code
from `kind create` alone is not a ready environment: no success result or
reusable ownership claim is allowed until later work proves the new cluster's
authenticated marker, endpoint, and backend identity. If those facts are
missing or disagree, preserve an indeterminate/failed result under the
established exit taxonomy and do not infer ownership by name or label.

Use the existing submit and `lifecycle.resume` path after restart. Recovery
must reconstruct by job ID, reconcile worker invocation and controlled
side-effect observations, and preserve the original intent. A zero test counter
is evidence for the test only. Use durable state to decide whether the same job
can resume. Never infer absence from a missing reply. If the child was invoked
or the effect boundary is uncertain, retain uncertainty and the original
intent; do not replay the kind mutation or claim ownership. A repeated internal
submit resolves to the same job. A different request cannot adopt the first
operation's resource.

Write failure-inducing cases for worker loss before job admission, after
admission while still `QUEUED`, after claim but before intent commit, after
intent commit but before child invocation, after the child has been invoked,
and after it returns but before its outcome record commits. Reopen the Ledger
from another process. Before admission, prove there is no job or unit. After
admission, exercise `lifecycle.resume` against the original job. A unit may
exist before claim. No kind effect may occur. After claim but before committed
intent, a worker unit may exist but child invocation and kind-effect counters
must remain zero. The controlled side-effect counter must be zero before child
invocation and one after it. After invocation, the recovered process retains
the unresolved outcome and does not invoke the child again. A lost result reply
and repeated internal submit must return the original job/outcome identity.
Verify that malformed, mismatched, or unauthenticated observations fail closed
and do not create a typed environment identity.

Acceptance: a real or controlled supervised worker creates one durable intent,
records observations through `Ledger.record`, and preserves uncertainty on
reopening from a separate process. Tests prove zero kind invocation before
intent commit, no duplicate mutation after worker loss, no namesake ownership
inference, and preservation of the first outcome. Keep this milestone inside
the updated eight-file/900-line/100-guide-and-fixture allocation. It does not
claim authenticated readiness or positive host qualification.

The existing creation module already has 388 lines. Keep process recovery in a
separate test module to stay within the 400-line limit. Run it alongside the
existing creation suites using the locked virtual environment.

```sh
.venv/bin/python -m pytest -q tests/test_creation_recovery.py tests/test_environment_create*.py \
  tests/test_bootstrap.py tests/test_creation_host.py --tb=short
```

Record the exact integrated tree, job/ledger contract symbols, base commit,
focused output, and predecessor receipts before marking EP-M2a complete.

EP-M2b may persist typed identity only after its contract has been mapped
against the exact #81 interface and the migration base is verified. M2a can
land independently because its durable intent and observations do not claim
resource ownership or require #81 to complete.

#### EP-M2b — Authenticate and persist the new environment

Do not expose the public dispatcher until M2b has authenticated and atomically
persisted the new environment identity and the safe cleanup path is complete.
Map the exact typed identity contract with #81 before choosing any forward
migration. #81 depends on this task, so use its current contract evidence
without making #80 depend on completion of #81.

Write failing scenarios in `tests/features/environment_create.feature` and
`tests/test_environment_create_bdd.py`. For example, exercise these steps
against observed effects and ledger rows.

```gherkin
Feature: Environment creation
  Scenario: Forwarding is disabled
    Given the host reports disabled IPv4 forwarding
    When I submit environment creation
    Then the exit is 3 with IP_FORWARD_UNSUPPORTED
    And there is no queued job, unit or kind invocation

  Scenario: A worker loses contact after creating a node
    Given a committed creation intent and a new node without verified identity
    When the worker disappears and the same request is submitted again
    Then the outcome remains indeterminate
    And no second cluster is created or deleted

  Scenario: The caller disconnects
    Given an admitted creation job with an independent waiting client
    When the client is interrupted while kind is running
    Then the client exits 130
    And the service records one authenticated result for that job
```

Run the shared doctor before queueing. Disabled forwarding or an unavailable
user manager refuses with exit 3. Missing lingering alone warns. Revalidate
under the creation and environment locks just before mutation. Record changed
conditions in the already committed job. Enforce one concurrent creation and
scope replay to environment, operation, key and plan digest. Exercise races,
identical retries and stale or conflicting plans. Persist intent before each
effect, then observation and outcome through the jobs stack.

Use a fresh, exclusively owned per-environment directory under private local
state. Check ownership and reject symlinks, existing destinations and name
collisions before kind starts. Set mode `0700` and child umask `0077` from the
outset. Verify a fresh regular `0600` kubeconfig without following links.
Observe permissions at creation in tests. Never read or alter
`$HOME/.kube/config`. Remove inherited kubeconfig, provider and remote
connection overrides. Supply explicit private path and context to every client,
including Helm's `--kube-context` where applicable.

Match the rootless Podman connection, new container ID, mapped loopback API
port, observed image ID and repository digest to the frozen request. Verify the
CA against the new node's public CA independently of the kubeconfig. Reject
insecure TLS, remote references and executable credential plugins. Authenticate
the API and read the UID of the newly provisioned `kube-system` namespace as
the marker, following the baseline. Independently resolve the node-admin
context through Podman by full container ID. Require its explicit kubeconfig
and context to authenticate the same UID. Compare the local rootless UID,
storage and connection identity, node ID, CA, port and UID again before
recording readiness. Bind the pinned digest by membership in the observed
repository digests for the matching image ID. Distinguish the OCI index,
platform manifest and config ID. Do not select the first digest. Test
replacement between reads, a foreign backend and a mismatched node-admin UID.
Persist that UID, CA fingerprint, endpoint, container and platform observations
with the environment ID, normalized configuration and successful outcome in one
transaction before reporting readiness. Crash before commit and require
recovery to observe an unresolved intent with no ready record. Never infer
ownership from a name or label. Keep credentials, raw kubeconfigs and process
streams out of ledger fields, plans, diagnostics and reports.

Use existing exit mappings for invalid input (2), conflict (5), target mismatch
(6), infrastructure or post-commit start failure (7), timeout (9) and uncertain
effects (10). Exercise interrupted boundaries before and after kind and before
outcome persistence. A successful process without matching observations cannot
produce a ready environment.

### EP-M3 — Qualify the installed service and delegation

Run a deliberate host driver `tests/host/qualify_environment_create.py` from
outside the checkout. It must invoke the installed CLI, validate the descriptor
and command responses, and fail if any required prerequisite or assertion is
missing. Keep it separate from ordinary pytest collection. Use the actual
transient `systemd-run --user --service-type=exec --collect` worker with its
locked interpreter, explicit safe environment and verified `InvocationID` for
`khufu-job-<job-id>-a<attempt>.service`. No attached terminal, pipe, wait or
independent interactive scope.

Compare default delegation with `Delegate=yes` on fresh isolated environments
under otherwise identical host, user, engine, tools, configuration and pin.
Vary only the service property in the qualification setup. Record effective
delegation, controllers, cgroup paths, invocation identities, readiness, marker
and teardown for each trial. Verify Podman nodes have independent libpod scopes
and remaining children stay supervised. Repeat a differential result to rule
out cache warmth. Enable delegation only if demonstrated necessary. If a nested
scope proves necessary, require lifecycle binding to the worker and prove
cancellation before acceptance. An unsupported required configuration blocks
qualification. Record the ADR 0003 finding in the developer guide without
changing the ADR.

Use Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` as the baseline
witness. Compare topology, digest, authenticated marker and teardown, using
fresh identities. Keep its separate migration receipt distinct. Recheck Ghillie
`bbdfa6177783d620ec905c1f3171669bdb07c6a1` against its real chart and
`tests/helm/fixtures/values_local.yaml` via the 1.5.1 witness (#66). Check
`secrets.existingSecretName` and `GHILLIE_DATABASE_URL` reference
`postgresql-asyncpg-uri` without resolving secret values. Prove neither
application requires a provider branch or embeds a secret in cluster input.
Record the asynchronous driver and deterministic report checks as separate
application obligations. Neither witness establishes application parity here.

## Verification plan

Run from the branch root in a clean environment. Check the baseline SHA-256
against `f00d84d6627027394054ca87c9d7219e48b8a4b1e7435205e284825f10a32eb2`. Add
the named tests and driver during implementation. Run each focused suite red,
green and after refactoring.

```sh
git branch --show-current
git rev-parse HEAD
git show bf4d5c3:tests/fixtures/baseline/episodic/preview.toml | sha256sum
uv run --locked pytest -q tests/test_environment_create.py
uv run --locked pytest -q tests/test_environment_create_bdd.py
```

In isolated scratch copies deliberately remove provider pinning, ignore a
changed digest, accept a decoy UID and enqueue before preflight, one at a time.
Require the corresponding substantive assertion to fail, restore and rerun. Use
Hypothesis state transitions for crash and replay and syrupy for stable
redacted response variants. Check non-TTY output parses as one JSON response
within 65,536 bytes including LF, without prompts, ANSI or canaries.

Have the designated gate runner execute these sequentially at each milestone
with pipefail and separate bounded logs. Record statuses and repair failures.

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
git diff --check
```

Set `out` to a fresh absolute directory in the active scratch lease. Stage the
exact reviewed candidate and verify the tree before building.

```sh
git write-tree
git checkout-index -a --prefix="$out/source/"
cd "$out/source"
uv build --wheel --out-dir "$out/dist"
sha256sum "$out"/dist/*.whl
uv venv --python 3.14 "$out/venv"
UV_PROJECT_ENVIRONMENT="$out/venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --python "$out/venv/bin/python" --no-deps "$out"/dist/*.whl
cd "$out"
export PATH="$out/venv/bin:$PATH"
status=0
khufu doctor --json </dev/null || status=$?
case "$status" in
  0) python -I source/tests/host/qualify_environment_create.py ;;
  3) python -I source/tests/host/qualify_environment_create.py --expect-forwarding-refusal ;;
  *) exit "$status" ;;
esac
```

For the refusal case require exit 3, empty stdout, one bounded stderr envelope
naming the failed forwarding check and unchanged job, unit, image and cluster
inventories. A different refusal cannot pass that check. Also change the
observed network prerequisite after submission and verify a persisted job
refusal before effect intent. Compare time-correlated forwarding observations
with the real preview before concluding a host setting is necessary. The
independent Episodic preview is not a Khufu qualification. Never change
forwarding or bypass the doctor. Obtain a qualified host or owner-managed host
correction for the positive experiment.

## Acceptance, recovery and rollback

Record source and tree, wheel hash, consumer SHAs, candidate or lock digest,
tool versions, actual argv without secrets, observations, assertion counts,
failures and verified teardown in leased evidence. Check cold and warm runs, a
foreign ambient context and concurrent worktrees. Verify the decoy survives.
Delete only inventoried test resources after independent identity rechecks and
record cluster and node absence. On ambiguous ownership retain private state,
report indeterminate and reconcile before retry. Never delete by name. Roll
back through a reviewed revert after draining jobs and preserving ledger
compatibility. Update guides and mark 2.1.2 complete only after real installed
success, delegation evidence, negative controls and all required gates.

## Progress

- [x] 2026-12-27 16:56 UTC — Reconciled dependencies and baseline receipt.
- [x] Architecture and consumer review, revision and approval.
- [x] Commit the gated planning checkpoint.
- [x] EP-M1 — Frozen inputs and typed commands. Original gates passed.
- [ ] EP-M1 — Exercise the installed supervised worker with these inputs.
- [x] EP-M2 — Admission and public bootstrap identity policies.
- [ ] EP-M2a — Internal durable intent and observations through the existing
  job stack; public dispatch remains unavailable.
- [ ] EP-M2b — Authenticated identity persistence and safe cleanup before
  enabling public dispatch.
- [ ] EP-M2 — Durable authenticated creation.
- [ ] EP-M3 — Installed host qualification and documentation.

## Surprises & discoveries

The local IPv4 forwarding value is zero. The historical successful interactive
scope does not establish delegation requirements for the supervised service.

## Decision log

- 2026-12-27 — The lead approved an increase from 1,500 to 2,100 net Python
  and test lines for worker trust, admission and review controls. The review
  candidate adds 1,503 net Python lines relative to doctor 060b956 and 15
  feature lines. Reuse the doctor probe set and avoid a second worker path.

- 2026-12-27 — Use the baseline namespace UID as the marker to avoid an
  unauthenticated first write. Require independent node-admin confirmation.
- 2026-12-27 — Separate immutable candidate evidence from the later platform
  lock to keep the roadmap dependency direction intact.

- 2026-12-27 — A stable namespace UID on an arbitrary endpoint proves
  nothing. Accept it only from a new cluster with a previously absent node,
  independently verified creation provenance, and matching node-admin and
  private client observations. The namespace is created during this cluster
  bootstrap. Writing a separate marker before verifying the target would
  introduce a first mutation without a recorded marker. Task 2.1.3 owns
  subsequent target checks. Here the checks apply only to bootstrap.

## Outcomes & retrospective

EP-M1 used planning head `0829adf92f5ec0a957652b361edba36222adc963` and staged
package tree `1c5b04f4dee63aa24cacc313c80cb89c95a200e1`. The receipt hash above
matched. The host's `kind version` returned v0.32.0 linux/amd64 and
`kind create cluster --help` documented node retention on failure. Actual
partial failure and worker qualification still require a suitable host.

The build-bound input SHA-256 is
`c277f5c9e1b5f23fc27284a1e347538f9e8f9d026fb4800ce4c81647802367c7`. It binds
kind 0.32.0, Podman 5.8.2, kubectl 1.36.2, Helm 4.1.1, linux/amd64 and the
baseline node above. No platform lock exists at this milestone. The isolated
CPython 3.14.7 probe used `uv build --offline --wheel`,
`uv sync --offline --locked --no-dev --no-build --no-install-project`,
`uv pip install --offline --no-deps` and `python -I`. Lock SHA-256 was
`65a4c6911c4999157429f1c8998a3e38ceb38e03061ea5f48eafcc98bea9f059`. The first
probe refused the interpreter's automatic C.UTF-8 locale variable. Allowing
`LC_CTYPE` and rebuilding produced wheel SHA-256
`cd890915188e7422adb3978b0035ce2d0418addb9037cb5cb81f2e34e593bd91`.

Both consumer revisions above were freshly archived with their 1.5.1 contract
overlays from `65048203397150bf446322fe80642f8cf82d2ba1`. Installed discovery
(separate 1.5.1 wheel SHA-256
`db8a2319d32af80cb43b0e78d4d23811ce04b456e32b414affca6eaac02f3504`) confirmed
the two asynchronous URI bindings and distinct functional checks. A literal
template search missed helper indirection. Instead, Helm 4.1.1 `helm template`
with each chart, its actual local values file and `--set-string` for a sentinel
Secret name proved Episodic's `existingSecretName` reached the `DATABASE_URL`
key reference and Ghillie's nested binding reached `envFrom`. No Secret
contents were resolved.

The installed creation adapter replayed the receipt's platform observations and
parsed cluster mapping for both application names. A private executable shim
checked the full command, provider, destination and stdin. Both returned zero
with fingerprint
`5d48e41152dce58d015eca88b8a694eb363fa5321d944f44cc53916ab2da456e`. No cluster,
image or service was created. No host teardown was needed.

The new suite initially failed collection without the adapter. The provider
mutation first survived CmdMox's environment setup. Direct checks of observed
child variables then rejected both mutated status cases. Omitting the platform
digest failed the material drift assertion. Restored copies passed 31 cases.
The focused suite with command builders, import boundaries and substrate
fitness passed 185 cases. These checks cover cancellation and reaping of a
controlled child. They do not prove process-tree cleanup, real worker
delegation, application operation or live cluster creation. Full gates remain
with the designated runner. EP-M2 and EP-M3 remain open.

### EP-M2 admission and identity checkpoint

Base `ee2008f952a95cbc2f48efa46da279247aa4c3ac`, staged package tree
`3edef8d2ba8b94e9aa9af7a20094cd8f4fbe2198`. Repeating the isolated offline
wheel procedure above produced SHA-256
`f0545419c0f30cb4d7d9fcc85bd53a5c4c9840880535b390e7c13031530a59f2` with the
same dependency lock. Installed `khufu doctor --json` with closed stdin exited
3, empty stdout and 38 checks on stderr. The only failure was
`IP_FORWARD_UNSUPPORTED`. The host reported `/proc/sys/net/ipv4/ip_forward` as
zero. Installed `admit("preview", inspect_host(), "linux/amd64")` returned the
same refusal. No host configuration or cluster was changed.

The new tests failed collection before implementation. Four ambiguity tests
then exposed that the general doctor permits unknown observations as warnings.
Admission now requires explicit positive Boolean prerequisites. In scratch,
ignoring the node-admin UID failed the decoy assertion. Removing preflight
refusal admitted the two unsupported hosts and failed both scenarios. Restoring
both checks passed 36 cases. The following focused run passed 229 cases
including one snapshot.

```sh
.venv/bin/python -m pytest -q tests/test_bootstrap.py tests/test_environment_create_bdd.py \
  tests/test_environment_create.py tests/test_doctor.py tests/test_import_boundaries.py tests/test_substrate_fitness.py
```

These tests verify the admission decision and comparison of authenticated
observations. They do not establish that a real adapter acquired those
observations or that no queue entry was created. Integration must exercise the
full enqueue mutation control, revalidation under locks and atomic readiness
with the supervised jobs stack. The digest-only inventory observed at `2605339`
needs a typed persistence decision before recording recoverable identity.
Reassess the original line allowance and migration scope before integrating
that change. EP-M2 and EP-M3 remain open.

### Review checkpoint, 27 December 2026

The original EP-M1 checkpoint `ee2008f` passed the nine local gates with 880
tests and eight snapshots. The isolated wheel SHA-256 was
`cd890915188e7422adb3978b0035ce2d0418addb9037cb5cb81f2e34e593bd91`. The two
real chart renders passed the Secret reference assertions described above. The
admission checkpoint `7f492db` passed 916 tests and eight snapshots. Both
audits excluded the unpublished local `khufu-cli` 0.1.0 package. These results
predate the integrated review repairs.

For assessment 8126257701, the integrated candidate uses
`7f492db7c707d66ebdd6a4b4925926dade4a04ed` with doctor
`060b9568aff4de3d60754326d96732184a092a80`. Three admission scenarios failed
after that integration until admission consumed the typed doctor report. Fresh
checks now use the same asynchronous doctor probe selection as the CLI. The
[developers' guide](../developers-guide.md#frozen-creation-inputs) records the
upstream kind sources and worker trust assumptions.

Keep canonicalization in the pure domain. Design §§5 and 8.2 fix kind and make
compatibility depend on its effective inputs. Both admission and worker checks
call the same pure function with explicit readings. No adapter generates a
second encoding or controls the acceptance policy. Tool lookup, process
environment and execution remain adapter responsibilities.

The earlier effective configuration omitted default networking and inherited
host DNS settings. Three controls failed for explicit defaults, partial
defaults and executable selection before repair. The new mapping fixes IPv4
networking and explicitly clears DNS search inheritance. Worker revalidation
checks the exact process environment, executable paths and file identities
around fresh host observations. Removing revalidation in scratch failed six
cases. Omitting `dnsSearch` failed the equivalence property. Writing a canary
to standard error failed both command assertions. Restoring the adapter passed
both again. The integrated focused suite passed 292 tests and one snapshot,
including identifier properties, worker and doctor controls, bootstrap, import
and substrate checks. Full integrated gates remain pending.

The staged package tree is `7762bba11d0a11654fbd143c75f407b39823a83f`. The
offline wheel procedure above produced SHA-256
`472b61c996770e8353dc48d7cd0adc50e9db6ed179f9bc6fce8b44293570aa38` with the
same lock. From outside the checkout, isolated Python loaded the installed
adapter, applied `worker_environment()` in the probe process and checked all
five tools. Actual doctor readings and the archived receipt's Cluster mapping
gave both consumer names the new fingerprint
`721137b6ee02de406f0e6294497f737980a686676df1e228179079fbaffcc506`. Both
admission and worker revalidation refused disabled forwarding. Replacing the
search path also refused before dispatch. No creation was attempted. This is
installed refusal evidence only. The actual supervised worker, successful
creation, authentication and teardown remain unqualified.

### Hosted executable selection repair, 27 December 2026

Run `52147633375` on `1b30b62f206bdbbc0df8643a8fbca3b204c92c31` failed
`test_selection` after 978 passes. The old fixture selected the runner's
`/usr/bin/printf` for all five tools. Its trust check refused that path. The
log does not establish which path component failed.

The replacement checks five distinct fixture inodes, including precedence over
a shadow `printf`. Only ancestors above the fixture root are isolated.
Production selection and trust checks are unchanged. Reversing the search order
and omitting ancestor checks in separate scratch runs each failed the test.
Restoring both passed. The two creation suites passed 62 cases. The worker
suite passed 19 cases under SlipCover 1.1.0 with two xdist workers and one
pytest assertion-rewrite warning. The test change adds 32 net Python lines
within the approved allowance. Integrated gates and hosted confirmation remain
pending for this repair.

Revision 1, 2026-12-27 — Initial draft for independent review.

Revision 2, 2026-12-27 — Bind identity to two authenticated observations,
require atomic readiness and distinguish refusal from positive qualification.

### Integrate passive doctor observations

PR #80 at `633c013da2ff4101a05ea5d42b866263e9e4c299` failed hosted runs
52149382553 and 52149382554 at the recycled-PID assertion in
`test_stale_pause`. Both runs reported 993 passes and one failure. Integrate
doctor parent `cc8e05a1fc335fff9e4bc82b2754a49a91c325a4`. Its deterministic
fixture binds a test-owned process tree and executable, separating a recycled
PID from a missing process independently of host storage configuration.

Preserve the parent's domain selection policy and its passive store evidence.
Route the synchronous doctor through the same asynchronous implementation as
the worker. The old worker oracle required Podman info and the old version
subcommand. It failed against the admitted client-only flag. Replace that
expectation with the exact four version vectors. A second red control showed
that an ambiguous store reading could pass admission. Require a positive
Boolean at submission and under worker checks. Unknown and inactive stores now
withhold Podman and prevent the creation pipeline. Retain the previous worker
executable selection and trust checks. Share ordered blocking codes through the
doctor report after the duplication gate identified two copies.

The focused commands below passed on the resolved tree. Bypassing pause
identity in memory reproduced the exact recycled-PID failure with exit 1.
Restoring the check passed the storage override control. The combined suite
passed 197 tests and one snapshot. The pinned duplication check passed. The
Python delta against the integrated doctor is 1,566 net lines. Full gates,
hosted confirmation and real-host qualification remain separate obligations.

```sh
export UV_PYTHON=3.14
CONTAINERS_STORAGE_CONF=/nonexistent uv run --locked pytest -q \
  tests/test_doctor.py::test_stale_pause tests/test_doctor_rootless.py::test_pause_identity \
  tests/test_creation_host.py::test_selection tests/test_creation_host.py::test_unverified_store
uv run --locked pytest -q tests/test_doctor*.py tests/test_host_engine.py \
  tests/test_creation_host.py tests/test_bootstrap.py tests/test_environment_create*.py
```

### Pre-merge review at e35f9e9

Review 8126149154 assessed 633c013. Integration at e35f9e9 adds a mandatory
positive store predicate. Cover all 23 predicates against an independent
inventory. Separate the account and environment values, executable trust and
revalidation, and distinguish operating system failures from policy refusals.
Name the bootstrap comparison for agreement only. Preserve the domain's
canonical fingerprint preimage per the earlier decision. Moving the effective
configuration to a command adapter would make admission depend on that adapter
or introduce two normalization paths. Derive canonical bytes from the validated
input without mutable defaults. The two isolated worker units and design notes
bring the scoped delta against cc8e05a to 18 files excluding this plan,
including 1,795 net Python lines. Keep the existing allowances and all host
constraints.

The renamed bootstrap comparison first failed the original implementation with
a missing function. All 23 independent admission and direct predicate cases now
pass. Removing SUBUID from the mandatory tuple in memory defeated both tests.
Removing the worker's positive-evidence check independently defeated the
ambiguous CGROUP_V2 case. Both negative controls exited 1. After restoration,
the creation, bootstrap, import and substrate suites passed 274 cases. The new
`probe_and_revalidate` function replaces `revalidate`. Use
`creation.current_worker()` to collect production account, platform, live
environment and path inputs. The previous installed probe described above used
the older worker interface.

### Worker reconstruction and installed refusals

Local gates for `f7dc5f458757f61eaa11e6c832dd5115b962008d` passed 1,053 tests
and eight snapshots. Hosted `act-validation` run `52152930701` and `lint-test`
run `52152930650` both passed that head.

The subsequent extraction of the evidence-to-request comparison from
`probe_and_revalidate` raised the module's CodeScene score from 9.66 to 10.00.
The same 274 focused cases passed, as did Ruff and ty.

Repeating the offline procedure with the same lock on CPython 3.14.7 produced
these wheel SHA-256 digests:

- Published branch head `f7dc5f4`, built from `git archive`:
  `96694d17c415844ab517cceb56cad2e53f356ccb12db900701bfd948c31f5551`.
- Staged package tree `368493ccd0c756713ddf8d09a2e147f58ec98318`:
  `f3fe34820b6f2282e2576ef92435485809386044932f007cc68705e234f10e0c`.

Outside the checkout, `python -I` checked installed module provenance, derived
the environment from
`worker_inputs.worker_environment(current_worker().account)` and selected all
five tools. The first assertion expecting only disabled forwarding failed. Both
installations then confirmed the exact admission report for `episodic` and
`ghillie` with exit 3, `IP_FORWARD_UNSUPPORTED`, `IP_TABLES_UNLOADED`,
`IP6_TABLES_UNLOADED`, `IPTABLE_NAT_UNLOADED` and `IP6TABLE_NAT_UNLOADED`.
Freezing the default topology reproduced the `721137b6` fingerprint above. Each
call to `creation.check_worker(request)` refused the prerequisites and
independently refused a replaced search path. These checks used the consumer
names only. They created no cluster and provide no supervised execution,
consumer adoption or teardown evidence.

### Assessment 8127812397 on 86a7de0

Eight cases first failed because the shared doctor decoder promoted
pre-releases of kind, Helm, kubectl and Podman to the pinned releases. Both
admission and the worker accepted each substitution. Test with one tool changed
at a time after admitting the normal output. Clear every simulated version
first so a withheld observation cannot leave a previous value behind. The
worker must request fresh readings again. The parser belongs to task 2.1.1.
Reuse its stable release observation for both checks.

Integrated PR 78 at `c909ae9a75b79b2e86932d383ffb192380d77cbb`. The creation,
bootstrap, import, substrate and doctor module controls passed 327 cases and
one snapshot. The delta covers 18 non-plan files and 1,862 net Python lines.
Package tree `55cab288ccf083d5d11fae7400e27c7bfb5fecbc` produced wheel SHA-256
`de80e1804b69fb988f10bb069a2673729a4362e96aa4219eda3cf6d46e73b630` with the
same offline procedure and lock.

From the `pr80-releases` lease outside the checkout, run
`venv/bin/python -I pins.py` and `venv/bin/python -I probe.py`. Both exited
zero. The former supplied controlled readings with actual release formats,
including Helm's Git suffix. Admission and worker revalidation accepted those
readings and independently refused each tool with an inserted `-rc.1`. The
latter exercised the installed `creation.check_worker` against fresh host
probes. It reproduced the five prerequisite failures and the changed search
path refusal above for both consumer names. These are isolated Python
observations only. No cluster was created and neither consumer ran.

EP-M1 still needs positive execution through normal installed supervised worker
resolution on a suitable rootless host. Live delegation comparison, retention
after partial failure, cancellation, authenticated readiness and teardown
remain open. No host configuration was changed.

### Assessment 8174321424 and worker controls

The prior local gates on `227d77dda5cfeb76075a691d3590a42ee436ab63` passed with
1,080 tests and eight snapshots. Assessment 8174321424 confirmed the
pre-release repair and kept the whole plan open. Integrate PR 78 at
`d5af3f9298717f5ed205e0aa8c16863a0f88d1b7`. The diff against that parent covers
18 files besides this plan and 1,997 net Python lines.

The architecture review inferred a base of `82eb4b9`. Against the actual
parent, the following comparison is empty. The host reading error taxonomy,
query UID source, file probe decomposition and ordered doctor mocks belong to
PR 78. When integrating its forthcoming explicit UID interface, supply
`source.uid` in `inspect_async`.

```sh
git diff --cached d5af3f9 -- khufu/adapters/commands/host.py khufu/adapters/host_engine.py \
  khufu/adapters/host_files.py khufu/adapters/host_storage.py tests/test_doctor_evidence.py
```

Keep process composition closed to caller-provided probes. The private command
receives its worker and probe explicitly, and always revalidates before the
pipeline. Both controlled exit cases initially failed without this unit. The
positive recheck now asserts admission. Independent tests exercise executable
replacement, foreign ownership and a writable file without relying on selection
order. A different valid name alone reconstructs a new matching request because
the name is an input to reconstruction. To test unequal identities, hold the
reconstructed request fixed and change only the submitted environment ID.

```sh
.venv/bin/python -m pytest -q tests/test_creation_host.py tests/test_environment_create*.py tests/test_bootstrap.py
```

All 168 focused cases passed including the read-only admission behaviour. In a
disposable copy, remove each home guard, search path comparison, second
environment check, frozen request comparison, platform forwarding, executable
owner or writable mode check separately. Invert the architecture mapping. All
ten changes failed their targeted tests with exit 1. See
`/tmp/80-explicit-mutants`. Ruff, ty, Pylint, DF12 and duplication checks
passed. Repeat the full gates on the integrated revision.

The supervised positive witness remains open. Durable creation, locking, replay
and crash recovery still require the jobs stack. Independent authenticated
observations and atomic readiness persistence remain outstanding. The five host
prerequisites reported above still block live qualification, cancellation,
partial-failure retention, consumer execution and ownership-checked teardown.

### Integrate explicit doctor identity from PR 78

Merge `1e600deb695dd7cc2095486b0e6543ef847be77d` into
`c3c3ef4942fc3708c5a4b16b9c937da05182bb78`. The initial tree
`a274379a6392c5bde6d304c0ba57a74effc6e3ce` forwarded the collected UID but
merged command results after passive store evidence. A contradictory probe
result defeated all three store selection cases. Project the passive store last
and require the exact UID in the asynchronous query. Qualifying CmdMox through
its module avoids a duplicated import block with the doctor tests.

The creation, bootstrap, doctor and doctor evidence suites passed 251 cases and
one snapshot. Ruff, ty and pinned Nose 0.20.0 passed. The integrated delta has
2,004 net Python lines and 18 non-plan files. The preceding live qualification
limits still apply.

### EP-M2a amendment, 29 December 2026

The latest assessment is `khufu-80-79054c6-whole`. It records nine gates and
1,104 local tests on #80 head `79054c6`; the lead independently checked the
1,104-test result. These are prior-candidate receipts, not EP-M2a acceptance.
The assessment still finds `environment create` unavailable and durable
creation, authenticated identity acquisition, and installed host qualification
unfinished. PR #78 head `4286a13` is the doctor predecessor; PR #82 head
`ed3f6fa` includes temporary join `880e050`. The verified join is `e0aee15`;
see the exact evidence below.

M2a is an internal-only durable intent/observation milestone. The public
dispatcher remains unavailable and must create zero jobs, zero systemd units,
and zero real kind invocations. Controlled internal process tests distinguish
the observed side-effect counter before and after the child starts, kill and
restart workers before intent, after intent, after invocation, and before the
outcome record, and prove no replay of a possibly completed kind mutation. The
latest measured #80 delta is 18 non-plan files and 2,004 net Python lines; the
M2a reservation raises the remaining ceiling to 26 files, 3,000 net Python/test
lines, and 300 guide/fixture lines after the exact join. No typed identity
migration is planned before mapping the contract with #81, and #81 completion
is not a prerequisite for #80.

The joined base `e0aee15c2144106dc85a246bc44ca319f358cb9b` has tree
`fd4d70df7cddc60ae568cb33cc7e686b4b9b1f20`. Its nine gates passed with 1,643
tests and eleven snapshots. The initial join `81fe2953` failed the duplication
check. The repair separates optional environment matching from host file
parsing. The integrated creation delta remains 18 non-plan files and 2,004 net
Python lines. CodeGraph confirmed that submission reserves the job and that the
supervisor claim moves it from queued to running before any creation intent.
The controlled worker must not convert an unverified child result into a
successful environment.

### EP-M2a controlled recovery evidence

The implementation on planning checkpoint `21191d0` uses joined base `e0aee15`
above. Before this evidence update the staged implementation and guide tree was
`39f3a968d0687708cd47579ee65bfc3dbb702537`. The two Python files add 380 lines
and the guide adds ten. No migration is needed. `submission.submit` scopes the
frozen creation plan and key. After `supervision.claim`, the mutation lock
protects one `jobs.Intent` written through `record_change` and `Ledger.record`.
Even a zero exit yields only an ambiguous observation. A missing reply cannot
establish absence.

The EP-M2a focused command passed 181 tests. Spawned workers exited before
submission, while queued, after claim, after intent commit, after invocation,
during the uncommitted observation, and after either committed exit status. The
parent reopened the ledger, repeated submission and checked recovery via
`supervision.finalize` and `lifecycle.resume` for claimed jobs. The external
counter remained zero before invocation and one afterwards. Removing the intent
write in an isolated copy failed `test_worker_loss[after-invoke]` with zero
attempts at the independent reader (pytest exit 1).

The public command still returned `COMMAND_UNAVAILABLE` without submission,
process launch or state creation. The worker and child were real processes with
controlled supervision and effects. No systemd unit or cluster was created.
Full candidate gates, authenticated readiness and cleanup remain outstanding.

The pinned coverage check failed all eight worker loss cases before launch.
SlipCover 1.1.0 could not load frozen `runpy` when multiprocessing selected
spawn. Following the ledger writer precedent, the test now starts both the
worker and its controlled effect as fresh Python interpreters through a
test-only Cuprum catalogue. The two Python files now add 405 lines. The missing
intent control still failed with worker exit 1 instead of 71. The following
command passed all 13 cases with one pytest assertion rewrite warning for the
already loaded coverage module.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml \
  --out build/check80.xml -m pytest -n 1 tests/test_creation_recovery.py --tb=short -q
```

## EP-M2b1 amendment: canonical identity codec

Status: Approved after dependency and target review. This amendment is a
pure-domain checkpoint within EP-M2b. It does not add DDL, persistence, target
I/O, origin proof, cleanup, or public dispatch. M2a's worker and ledger
integration remains the only source of durable intent and outcome.

### Contract and field correspondence

CodeGraph inspection of the #81 `bootstrap.Identity`, `_identity`, and
`recheck` contracts confirms the codec must represent the complete typed
identity consumed by the live guard. The encoded object is version 1 and has
these exact fields:

- `request`: `Creation.environment_id`, `platform_digest`, `node`, and
  normalized `configuration`, plus the derived `fingerprint`. Decode rebuilds
  `Creation` and verifies the supplied fingerprint equals its computed value.
- `backend`: `uid`, `storage`, `connection`, and `local_rootless` from the
  verified `Backend` value.
- `container`, `image_id`, `manifest`, `endpoint`, and `marker.ca` and
  `marker.uid`, matching the remaining `Identity` fields exactly.

Do not serialize `Observation`, repository tag order, unrelated image tags, raw
kubeconfig bytes, credentials, command streams, or ambient environment. The
codec preserves every field that `recheck(recorded, node)` compares. Tests must
keep `request.environment_id` and its computed fingerprint unchanged, then alter
`container`, backend binding, image identity, endpoint, marker CA, and marker
UID independently; the decoded identity must retain each altered value so the
live guard rejects the corresponding fresh observation. Changing the creation
request's platform, node pin, or normalized configuration must instead fail
construction or fingerprint validation.

The codec is domain logic only. Preserve ownership of path validation, secure
file access, TLS, process selection, and authenticated observations in the
existing adapters and `bootstrap`/target application path. Do not claim that
serialization proves a created node belongs to this invocation.

### Canonical and bounded representation

Use a typed encoder and decoder for UTF-8 JSON with a required integer version
field, sorted object keys, compact separators, ASCII escaping, no BOM, and no
trailing newline. Reject duplicate keys, unknown or missing fields, non-finite
numbers, booleans where an integer is required, wrong scalar types, unsupported
versions, and non-canonical input bytes. Re-encoding a decoded value must
produce the original bytes exactly. Apply a 16 KiB total encoded-size limit, an
8 KiB configuration limit, and 512-byte limits to the node and endpoint; retain
the stricter per-field validators already enforced by the domain constructors.
Enforce bounds before parsing nested data and before allocating large decoded
collections. No field may carry a secret or unbounded diagnostic.

Do not choose or introduce a ledger schema in this checkpoint. The eventual
storage owner can persist these bytes only after the actual joined migration
base and DDL ordering have been reconciled. Until then, the codec remains an
in-memory pure function.

### Reviewable implementation checkpoint

First add tests for one valid #81 identity witness, field-complete canonical
round-trip, stable bytes, and exact refusal of malformed, oversized,
non-canonical, unsupported-version, unknown-field, and fingerprint-mismatched
inputs. Use bounded Hypothesis strategies for valid typed identities and
mutations; assert generation reaches each identity field and malformed-input
class. Include a secret canary in every string-bearing field and prove the
codec rejects it when it violates the field contract or does not emit it in
bytes. Do not use text redaction as a substitute for omitting secret-bearing
fields.

Then implement the smallest pure domain codec and run the focused codec tests
with the existing #81 bootstrap suites. Add a narrow differential test that
decodes a recorded identity, passes it through `recheck` with the original
observation, then mutates node ID, CA, and marker UID independently while
leaving environment ID and fingerprint unchanged; each mutation must raise
`TargetMismatchError`. A negative control that omits each of those three fields
from the encoded record must fail this test. No test may call Podman, kind,
kubectl, SQLite, the filesystem, or the public dispatcher.

The proof sketch is structural: for accepted typed identities, deterministic
field ordering and scalar encodings make `encode` a single byte representation;
strict decode followed by encode is identity on canonical accepted bytes. The
constructor and fingerprint check ensure the request subrecord cannot claim a
fingerprint for different creation inputs. Field-completeness tests connect the
codec representation to the exact `Identity` fields compared by `recheck`.
Property tests cover arbitrary bounded values and malformed byte classes;
targeted differential tests establish that altered dynamic identity fields
remain visible to the live guard. This proves representation fidelity, not
creation provenance, absence of races, or safety of any effect.

### Revised tolerance

M2a has added 405 net Python lines. Keep this M2b1 checkpoint within three
non-plan files and 450 net Python/test lines, with zero configuration and zero
guide lines. Count the domain codec and its tests against the existing full
task ceiling of 26 non-plan files and 3,000 net Python/test lines; this
checkpoint does not enlarge that ceiling. Recount against the exact integrated
PR 78 and PR 82 base and include M2a's measured 405 lines. Stop for lead review
if the combined ceiling or any retained contract would be exceeded. The
ExecPlan and this amendment do not count toward repository file or line budgets.

### Evidence basis

The field map was checked through CodeGraph on the indexed #81 candidate
`81-227d77d`: `khufu/domain/environment.py::Creation`,
`khufu/domain/bootstrap.py::Identity`, `_identity`, and `recheck`. The source
contract defines `Identity` as `request`, `backend`, `container`, `image_id`,
`manifest`, `marker`, and `endpoint`; its guard recomputes a fresh identity
from the recorded request, backend, and container, then requires exact value
equality. Recheck the symbols on the actual joined candidate before
implementation. The mapping is not evidence that #81 has landed or that its
runtime guard has been qualified.

CodeGraph confirmed the identical Creation and Identity declarations on the
joined M2a candidate. The worker startup repair brings the measured total to
2,409 net Python lines against `e0aee15`. Run the following before the nine
full gates. If a control unexpectedly passes, restore the codec from the
isolated control copy's clean source and repair the assertion. Roll back this
checkpoint by reverting its module and tests together. There is no persisted
state to downgrade.

```sh
.venv/bin/python -m pytest -q tests/test_identity_codec.py tests/test_bootstrap.py
```

### EP-M2b1 implementation evidence

The initial focused run failed during collection because the codec was absent.
On `1c8acf2`, the new `khufu.domain.identity_codec` explicitly lists the public
fields. A bounded structural check ignores quoted configuration and limits
containers before JSON parsing. Comparing the complete re-encoding checks the
derived fingerprint, mandatory version and canonical bytes together. The
focused command above passed 94 cases including the stable wire digest,
generated valid identities, malformed scalars and rejected text canaries.

CodeGraph confirmed that the joined candidate contains `confirm_agreement` but
lacks the downstream `recheck` function. The checked-in differential test
therefore compares independent valid replacements through the bootstrap
contract. A separate isolated copy of the staged source replaced only
`khufu/domain/bootstrap.py` with its exact PR 81 version from
`be4f5590d94deab3c399f24ed3650a7b8e485b18`. Seven additional parameter cases
called `recheck` on the decoded original, requiring acceptance of the original
observation and refusal of each changed observation. All 101 cases passed.
Individually omitting container ID, marker CA or marker UID from the encoder in
that copy failed all 14 differential cases per mutation. The overlay checks
compatibility only. It establishes no authenticated origin or runtime adoption.

### EP-M2a worker coverage follow-up

Hosted coverage of 96.89% missed the 96.99% threshold. Keep the eight real
worker losses and add an independent exception path at the same boundaries to
compare explicit rollback with abrupt termination. A cancellation committed
through another ledger connection after the effect must invalidate even a zero
reply while retaining the original intent. The lead authorized this separate
test increment alongside the codec. The codec and its tests use two files and
425 lines. Worker tests add 43 net lines. The cumulative delta against
`e0aee15` is 22 non-plan files and 2,877 net Python lines, within the original
total ceiling.

The following focused check passed 116 cases with one coverage module rewrite
warning. Overall coverage awaits the full suite.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml \
  --out build/check80b.xml -m pytest -n 1 tests/test_creation_recovery.py \
  tests/test_identity_codec.py tests/test_bootstrap.py --tb=short -q
```

## EP-M2b2. Bind a create observation to the supervised invocation

The 29 December 2026 review of `f41b5b5` (assessment 8177715416) leaves request
reconstruction, worker dispatch, origin, authenticated readiness and cleanup
open. The codec passed all nine gates and 1,900 tests. A coverage overlay timed
out in the installed protocol helper. With coverage tools installed into a
separate locked environment the unchanged helper passed in 8.21 seconds. The
full isolated run passed 1,900 tests and covered 18,262 of 18,796 lines. Both
hosted checks passed.

### Evidence and decision

The [kind v0.32.0 Podman provider][kind-run] invokes Podman with a run
operation and does not return a container ID to Khufu. The
[Podman 5.8.2 event fields][podman-create] include type, action and object ID.
The [system journal][journal-fields] supplies trusted process metadata. The
payload alone cannot prove which process emitted it. Treat this as a
conditional observation on a qualified host under the existing cooperating
worker model. Do not change host configuration, enable more verbose logging or
accept untrusted client-provided journal data.

On the rootless host, `podman info --format '{{.Host.EventLogger}}'` returned
`journald`. A private probe started two unique transient user units with
delegation. Each ran a single detached Podman container from the local BusyBox
image `aaef90e06523` with networking disabled, no pulls and a one-second sleep.
Each complete container ID independently matched one create event, its unit,
invocation, UID and executable. Swapping the invocations failed both
comparisons. A separate create-only pair lacked the executable for one event.
The strict check refused that case. All four containers were removed by full ID
and absence verified. The lease retains `origin80.juTt4lCi` and
`origin80.71rgtsmb` with the commands and results. This proves neither reliable
journal delivery nor attribution through kind.

[kind-run]: https://raw.githubusercontent.com/kubernetes-sigs/kind/v0.32.0/pkg/cluster/internal/providers/podman/provision.go
[podman-create]: https://docs.podman.io/en/v5.8.2/markdown/podman-events.1.html
[journal-fields]: https://www.freedesktop.org/software/systemd/man/latest/systemd.journal-fields.html

### Reviewed contract and limits

Implement the bounded adapter decoder first. It receives a private selected
journal projection and independently established expected values. Check the
exact UID, executable, user unit, current non-zero invocation, container create
action and full lowercase container ID against the independently inspected
node. Decline missing executable evidence even though one probe did not supply
it. The failure reduces availability without authorizing the wrong resource.
Neither a name nor matching labels nor a pair of namespace UIDs can replace
this check. Do not return an authenticated origin or infer prior absence from a
decoded event alone.

The abstract model is a bounded sequence of creation events after a cursor
taken immediately before the single supervised operation. Accept exactly one
well-formed matching item. Any extra create, mismatch, malformed projection,
timeout, lost cursor or truncation preserves uncertainty. The adapter owns
journal field spelling and JSON. Keep the existing domain `Origin` and
`confirm_agreement` as the only bootstrap contract. Reject duplicate keys,
multi-valued fields and raw message payloads. Bound bytes before parsing. Do
not log event contents, credentials or command output.

The subsequent live reader must select only required fields and every container
create for that invocation within the window, without filtering away a
conflicting ID. It must establish cursor continuity, capture a complete bounded
window and refuse missing evidence. Only a locked worker with confirmed prior
absence, independent full-ID inspection and matching backend may combine this
with live identity checks. Recheck the worker inside the readiness transaction
without external I/O. No new ledger version, public command, cleanup, host
mutation or production dispatch belongs in the decoder checkpoint. Reconcile
the shared migration order with PRs 86 and 88 before implementing storage.

### Verification and rollback

Use pytest and Hypothesis to vary each field independently, including
cross-invocation, missing executable, duplicate and oversized observations,
same-name foreign nodes, false prior absence and altered IDs. Remove the
invocation check and then the extra-event guard in isolated copies and require
the corresponding tests to fail. The reader checkpoint will need CmdMox argv
and process controls, cursor-loss and real service probes. Only a separate
installed kind test can qualify integration.

```sh
.venv/bin/python -m pytest -q tests/test_creation_origin.py tests/test_bootstrap.py
```

Run the nine standard gates before publication. The lead approves three more
non-plan files and 390 net Python lines for the decoder and tests, taking the
cumulative ceiling to 29 files and 3,390 lines. Record the adapter reuse
boundary in the developer guide. Revert the decoder and tests together if the
contract fails. No database or host rollback applies.

### EP-M2b2 decoder evidence

On `a05d275`, the initial test failed to import the missing adapter. The
decoder now accepts exactly one complete newline-terminated projection within 8
KiB. It checks all seven event and process fields against the expected
operation and requires the six observed journal metadata fields. The cursor is
opaque. The reader must establish continuity independently. No event contents
enter a diagnostic or an ownership record.

The focused command passed 83 cases. Import, package and substrate boundary
tests passed 124 cases. The adapter and tests add 340 lines. Including the
guide, the cumulative delta against `e0aee15` covers 24 non-plan files and
3,217 net Python lines. Focused Ruff, ty, Pylint, DF12 lint, Nose and CodeScene
checks passed. In isolated copies removing invocation comparison failed two
cases. Ignoring extra records failed four cases.

Replaying all four private projections against the separate probe receipts
accepted three complete observations. The first `origin80.71rgtsmb` sample
lacked `_EXE` and failed closed. Swapping the two invocations within each pair
refused all four samples. The replay supplied the completeness flag for decoder
testing only. Journal continuity, supervised kind attribution, authenticated
ownership and cleanup remain unproved.

### EP-M2b3 bounded creation window

At `8c26cfc` all nine gates passed, including 1,956 tests and 11 snapshots.
Hosted lint and action validation passed. Review 8178208480 confirmed the
decoder checkpoint. Request reconstruction, worker dispatch and readiness
persistence remain open.

The architecture review distinguished attribution from completeness. On
29 December 2026 one of two disposable rootless Podman runs lost both
unconfirmed journal markers. Two further supervised probes confirmed a fresh
start marker before creation. Each returned seven selected records and one
matching container creation between markers. Inclusive cursor replay agreed
with the projection. Cross-invocation cursors returned zero or seven records
but neither had the required first cursor. Creation events carried the Podman
executable. Visible markers did not carry an executable. All four units and
containers were verified absent. The leased receipt `fence80.8jSjHCFU/RECEIPT`
has SHA-256 `08f375256a19565f514b2b60b526aa6e6e5a08a58df6544326174cfed72ae967`.

Implement and test the journal reader over the existing Cuprum boundary. Keep
command construction in the adapter. Require a fresh independent pair of
distinct canonical UUID markers and a known supervised invocation. Confirm the
first marker before permitting any effect. Read back inclusively from that
exact cursor after the child exits and the second marker is sent. Select by
invocation only. Request the existing fields plus `KHUFU_FENCE` and never
request message text. Require trusted unit, UID and invocation on markers, with
no executable requirement for markers. Apply the existing decoder to the single
container creation. Do not select by container ID. Reject ambiguous event
types, mixed marker and event fields, duplicate keys, unexpected markers,
duplicate cursors, missing anchors, wrong order, extra creates and unknown
projections. No observation authorizes mutation alone.

Bound each record at 8 KiB and each read at 64 records and 128 KiB before
parsing. Refuse truncation, non-zero status and timeout within five seconds.
Read at most 65 rows so a truncated tail cannot pass. Prove the bounds on the
actual capture path. Do not trust an unbounded captured string sliced after the
process returns. A retained window establishes what was observed. It does not
prove delivery of all journal events. Keep production readiness blocked pending
qualification of that assumption and worker integration.

Use CmdMox to verify argv, deadlines, failures and absence of follow-up calls.
Replay both real shapes with synthetic identifiers. Remove the first cursor
check and the conflicting creation guard separately and require red tests.

```sh
.venv/bin/python -m pytest -q tests/test_creation_window.py tests/test_creation_origin.py tests/test_bootstrap.py
```

Run the nine standard gates. The lead approved up to six further non-plan files
and 660 net Python lines for this reader and its tests, increasing the ceilings
to 35 files and 4,050 lines. Revert the isolated reader and tests on failure.
No storage migration, live kind action or worker wiring belongs here.

### EP-M2b3 implementation evidence

On `d141aa5` the first focused test could not import the new reader. The lead
approved a sixth file to separate shared private journal projection checks from
the existing event matcher. This keeps the command adapter responsible for
bounded reads and leaves event interpretation independent of Cuprum. The
checkpoint adds 633 net Python lines. Against `e0aee15` the cumulative change
covers 28 non-plan files and 3,850 net Python lines.

The focused command above plus `tests/test_package_boundaries.py`,
`tests/test_import_boundaries.py` and `tests/test_substrate_fitness.py` passed
254 cases. CmdMox verified both five-second deadlines and both exact argument
vectors. A real mock child sent 140,000 bytes encoded as 70,000 characters. The
private sink retained 131,073 bytes and refused the read. The successful
boundary cases reached 128 KiB with 16 and 64 records. Separate scratch
mutations removing anchor equality and the second-create guard failed two cases
and one case respectively. Scoped Ruff, ty, Pylint, DF12 lints, Nose and
CodeScene checks passed.

Both confirmed private projections from `fence80.8jSjHCFU` replayed
successfully through the reader with the transport replaced by recorded bytes.
Both refused a shifted cursor. This exercise cannot prove that the journal
delivered every event. The worker must still send fresh markers and establish
trusted process and container identities. No production dispatch, readiness
write or host effect was enabled. Full gates and installed worker qualification
remain open.

### Launcher and worker policy agreement

The formal review of #96 at `05c2a160708147d6e3e0a9c4b7cfa203cd6e4cca` found
that no launched worker could pass its own environment check. The launcher set
`PATH=/usr/bin:/bin` and omitted `HOME`, `USER` and `LC_CTYPE`, while the check
refused the `INVOCATION_ID` that every service receives. Creation uses the same
check, so the defect belongs to this branch. The earlier tests built the worker
from the policy's own mapping and could not detect it. No production command
dispatches creation yet, so no release was affected.

The launcher now derives its variables from `worker_environment`. The check
also accepts a well-formed `INVOCATION_ID` and nothing else.
`tests/test_worker_environment.py` runs the launcher's real `env` command and
gives the resulting environment to the check.
