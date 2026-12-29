# 2.1.3. Verify private kubeconfig and mutation target

Status: M2 selection and the controlled M3 lock boundary are implemented. M1,
live M3 dispatch, durable refusal recording and M4–M5 remain pending.

This task binds every Kubernetes mutation to the exact fresh rootless kind
environment recorded by Khufu. Success means a correct target works through an
installed candidate, while each wrong or stale identity is refused with exit
`6` before a mutation command runs.

## Governing contracts and dependency

Roadmap 2.1.3 requires a per-environment kubeconfig with mode `0600`, explicit
path and context on every Kubernetes operation, and verification before each
mutation of node container identity, API-server CA fingerprint, and marker UID.
Wrong ambient context, a similarly named cluster, stale marker, changed CA, and
wrong Podman connection each refuse with exit `6`.

Follow Khufu design §§4.1, 5, 8.1–8.3, 9, 10.2–10.4, 11, 13.3, 14 and 15.1,
terms of reference §§5–8, and context definitions. Preserve accepted ADR 0002
and the fixed Linux/rootless Podman/kind/kubectl/Helm substrate. Do not alter
accepted ADRs.

The branch starts at `ee2008f` on
[PR 80](https://github.com/leynos/khufu/pull/80), targeting doctor at
`060b956`. The predecessor is task 2.1.2 and
[its current ExecPlan](roadmap-2.1.2.md). The positive rootless host
qualification in that plan remains open. Record the exact predecessor head,
base, PR state, review and check results, and host qualification receipt before
relying on its environment identity API. A draft or simulated result does not
satisfy the dependency. Safe independent work includes pure typed identity
comparison, command argument tests, and negative-control fixtures that do not
access a cluster. Do not merge those results into an end-to-end pass while the
2.1.2 qualification remains open.

The 2.1.2 creation API context from the parent describes
`khufu.domain.bootstrap.confirm_agreement` returning a typed `Identity` with
`Creation`, `Backend`, container and image identities, manifest digest,
`Marker`, and endpoint. `Backend` records UID, storage and connection SHA-256
fingerprints, and rootless-local status. `Marker` records CA fingerprint and
namespace UID. Reconcile this exact interface with the landed predecessor using
CodeGraph before binding to the live service. The marker is the authenticated
Kubernetes object recorded by UID. Bind it to fresh environment creation. Do
not enrol an existing cluster or create a separate marker object, since that
would require an unverified mutation before ownership is established. The 2.1.2
plan records the baseline namespace UID as marker.

## Contract and invariants

- Create and own one private kubeconfig per environment with file mode `0600`
  and owner-only parent directory. Use atomic creation and reject symlinks or
  unsafe existing files. Never read, modify, merge, or infer configuration from
  `~/.kube/config`.
- Use the private `--kubeconfig` for both clients, with kubectl `--context` or
  Helm `--kube-context`. Reuse the creation checks against insecure TLS, remote
  references and executable credential plugins. If a caller explicitly supplies
  a conflicting context, refuse with exit `6`. Never inspect ambient kubeconfig
  to decide which context the caller intended. Before sanitizing the submitted
  environment, reject a non-empty inherited `KUBECONFIG` other than the exact
  private path or a conflicting `HELM_KUBECONTEXT`. Do not open the selected
  foreign file or include its value in diagnostics.
- Before every mutation, compare the live target with the authenticated
  creation identity: local rootless Podman connection fingerprint, exact node
  container ID, qualified node image identity, effective configuration and
  platform fingerprint, endpoint and CA fingerprint, explicit context, and
  marker UID. Verification and mutation use the same private path, context,
  connection and engine invocation boundary.
- Refuse when any identity component is absent, stale, or mismatched. Names,
  labels, prefixes, namespace presence, and a similarly named cluster are not
  ownership proof. Do not create a marker as part of the verification path.
- Target mismatch maps to exit `6` and a bounded redacted error. Invalid
  input remains exit `2`; missing host prerequisite remains exit `3`; other
  infrastructure and policy outcomes retain their own taxonomy.
- A failed target check invokes no mutating child process and leaves inventory
  unchanged. Retain the required durable refusal record for an admitted job. If
  target identity can change between verification and effect in a way the fixed
  tool boundary cannot bind, fail closed before mutation.

The abstract target is a typed tuple of authenticated environment ID, Podman
connection fingerprint, node container ID, node image identity, effective
configuration/platform fingerprint, endpoint, CA fingerprint, explicit context,
and marker UID. The representation relation maps these fields to 2.1.2's
creation identity and authenticated live observations. The proof obligation is
simple component equality before mutation. Generate tuples that differ in
exactly one component and establish that the mutating port is never called. Use
a real fresh rootless kind environment to establish the real boundary. This
finite identity comparison does not warrant Verus.

## Acceptance criteria

- File tests prove atomic `0600` creation, private parent permissions,
  symlink refusal, and no interaction with `~/.kube/config`.
- Every Kubernetes and Helm command includes the recorded private kubeconfig
  and explicit context. A conflicting caller-supplied context is rejected
  without reading ambient config. CmdMox captures argv and sanitized
  environment and proves there is no ambient fallback.
- Hypothesis varies each recorded/live identity component independently.
  Every mismatch returns exit `6`, calls no mutation port, and preserves ledger
  and inventory history. Coverage assertions require every mismatch class to
  run.
- Real acceptance uses a newly created test-owned rootless kind environment.
  It does not enrol an existing cluster. The authenticated marker is bound to
  the fresh creation identity and verified by UID before the test mutation.
- E2E negative controls independently exercise each foreign inherited selector
  with no explicit conflict, conflicting explicit context, similarly named
  decoy cluster, stale/replaced marker UID, changed CA fingerprint, wrong
  Podman connection, node container replacement, and image identity mismatch.
  Each refuses before mutation with exit `6`.
- The valid target test proves a harmless authenticated read and a bounded,
  test-owned mutation, then revalidates exact marker and node IDs before
  cleanup. Teardown confirms only the owned cluster is removed.
- Use pinned Episodic and Ghillie application contracts. Khufu supplies each
  fresh private target and its identity. Keep application-specific tests
  intact. Record exact consumer SHAs, Khufu candidate or wheel digest, platform
  lock digest when available (use the immutable 2.1.2 inputs until task 3.1.1),
  image identities, commands, assertions, failures, and teardown. Source-level
  fixture evidence, installed-candidate evidence, and real-kind evidence are
  distinct.
- Acceptance runs from an installed wheel. If publication has not happened,
  label this installed-candidate evidence and do not claim registry
  publication, pinned adoption, or completed migration.

## Non-goals

This task does not create clusters, deploy application charts, add providers,
support Docker or k3d, expose arbitrary kubeconfig selection, enrol existing
clusters, create an independent marker, or adopt unrecognized resources. It
does not substitute for 2.1.2 rootless host qualification or prove full
consumer application parity.

## Milestones

### M1. Reconcile predecessor and identity API

Record exact 2.1.2 branch/head/base/PR and qualified host receipt. Through
CodeGraph, inspect the landed `Identity`, `Creation`, `Backend`, `Marker`, and
`confirm_agreement` API along with ledger fields and command ports. Map each
identity component to its recorded value and live observation. Confirm that the
marker is the fresh creation namespace UID. If a necessary field is absent,
coordinate the smallest typed migration with the predecessor owner. Do not
invent a dedicated marker creation mutation.

Acceptance: a table maps each identity field to its creation source, ledger
representation, live verification command, and refusal behaviour. Until the
positive rootless 2.1.2 receipt exists, M4 and final host sign-off remain
blocked while pure M2 work can proceed.

### M2. Add red file, pure comparison, and command tests

Test file permissions, atomic creation, path safety, private context, and
conflicting explicit context. Build a pure comparison over typed creation and
live identity values. Use Hypothesis to vary one tuple component at a time. Use
CmdMox to assert explicit kubeconfig/context, sanitized environment, classified
exits, and zero mutation calls on any mismatch.

Acceptance: negative controls fail for each identity field independently,
ambient config reads, missing explicit context, and mutation-before-check.

### M3. Implement verification at the mutation boundary

Use the typed 2.1.2 identity and existing application/port structure. Load only
the private environment kubeconfig. Verify connection, node, image,
configuration, endpoint/CA, context, and fresh marker UID immediately before
each mutation. Pass the same private kubeconfig, context, and verified
connection into the typed mutation command. Refuse missing or stale identity
before invoking a mutating child. Hold the shared environment lock from
observation through the effect and use one controlled local user. Compare the
node-admin and private-client UIDs independently with the persisted fresh
`kube-system` UID. Repeat the check immediately before dispatch. A lock
serializes cooperating workers only. Do not promise atomicity against a hostile
same-UID process or external backend replacement after dispatch.

Acceptance: M2 tests pass and every mismatch maps to exit `6` without an
inventory change or external mutation.

### M4. Prove real rootless-kind consumer boundaries

After the 2.1.2 dependency and qualified host are ready, install the exact
Khufu candidate wheel in a clean CPython 3.14 environment. Use a newly created
rootless Podman kind cluster and fresh authenticated creation identity. Run the
valid target test and each negative control. Exercise actual Episodic and
Ghillie chart inputs against Khufu-owned targets without replacing their own
tests. Before teardown, verify exact marker UID and node container ID; then
remove only that owned cluster and confirm it is absent.

Acceptance: valid target proceeds, every mismatch refuses before mutation, and
teardown is proved. For each case first run a passing control that creates and
removes a unique test ConfigMap. Inject replacement before the final check,
count zero mutation calls and verify both clusters unchanged. Vary only the
expected UID for stale-marker controls. Never replace the live namespace.
Without 2.1.2's host qualification receipt, report this milestone blocked
rather than simulated or passed.

### M5. Verify installed artefact and repository gates

Build/install the wheel and bind the complete test evidence to its digest. Run
all repository gates. Update user and developer documentation only for verified
private kubeconfig and target behaviour. Record exact consumer and platform
identities, and distinguish installation from publication/adoption.

Acceptance: exact installed candidate passes the unit and real rootless-kind
boundaries with all negative controls reached, and all available mandatory
gates pass. A required unavailable check is blocked.

## Exact validation commands

From the Khufu repository root and locked CPython 3.14 environment, capture
each gate's output in `/tmp` and retain exit status.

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

Focused tests should follow actual predecessor module names. These paths
describe responsibilities and may adapt to the existing test layout without
weakening assertions.

```sh
uv run --locked pytest -q tests/test_private_kubeconfig.py
uv run --locked pytest -q tests/test_target_verification.py
uv run --locked pytest -q tests/test_target_verification_hypothesis.py
uv run --locked pytest -q tests/manual/target_verification.py
```

Run the real-kind test as a distinct host integration command, outside ordinary
mocked test collection. If rootless Podman, kind, required delegated
user-systemd, or network access is unavailable, the host command fails as
blocked. It may not skip into a passing result. Check that the generated
test-owned cluster identity is fresh and not used by another process before
creation. The test owns its kubeconfig, node IDs, namespace UID, and teardown.

## Failure handling and rollback

If the predecessor identity contract or positive host receipt is missing,
continue only pure/test work and keep real integration blocked. If kubeconfig
creation is interrupted, remove only the private partial file created by that
attempt and verify it is absent. Never repair, read, or modify `~/.kube/config`.

On mismatch, do not invoke the mutation adapter. Keep bounded redacted
diagnostics and no credentials. If identity may have changed during an
operation, preserve an uncertain result for reconciliation; never retry through
ambient context. Before cleanup, reverify exact marker UID and node container
ID. If either differs, retain the environment and report the mismatch. Do not
delete similarly named or unrecognized clusters. Code rollback must not rewrite
identity records or weaken verification.

## Completion record

Update this plan with the 2.1.2 dependency receipt, exact branch/base/head,
wheel digest, platform lock digest, consumer SHAs, Podman connection/node/image
identities, CA and marker UID, kubeconfig permissions, every negative-control
result, command assertions, failures, and teardown. Keep credentials and
unbounded logs out of the plan.

### Independent M2 and M3 file and selector evidence

The initial file test failed at import before implementation. On the staged
integration of `7f492db7c707d66ebdd6a4b4925926dade4a04ed`, the focused private
kubeconfig command above passed 18 tests. Fixtures contained inert bytes only.
File checks covered owner and modes, symbolic and hard links, a pipe,
publication barriers, interruption and substituted staging files. The
conflicting-selector property refused each foreign value before opening any
file. CmdMox intercepted both read-only clients and checked explicit arguments
and the selector projection for Episodic and Ghillie names.

An in-memory control removed the hard-link check, bypassed selector rejection
and changed the Helm context flag. Each corresponding test failed (exit 1). The
restored tests passed. This does not qualify command execution against a
cluster, validate the contents of a real configuration, prove the remaining
mutation boundary or satisfy task 2.1.2. No live host was touched.

### Independent guard evidence on 6d8d8d1

The application check uses the creation identity from the integrated bootstrap
policy. The following table maps the required observations to the proposed
readiness record. Its live reads are obligations for the eventual adapter. None
was executed against a cluster here. The ledger mapping and worker lock
integration remain unverified.

| Readiness field                | Creation source                                                     | Required fresh observation                                                                                                  |
| ------------------------------ | ------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| Environment ID and fingerprint | Frozen creation request                                             | Recompute effective configuration and platform inputs for this environment.                                                 |
| Backend                        | Rootless engine owner and local storage and connection fingerprints | Check the selected local Podman connection and compare fresh `podman info` observations.                                    |
| Container                      | Full creation-correlated container ID                               | Inspect that exact container with `podman container inspect`.                                                               |
| Image and manifest             | Container image ID and qualified platform digest                    | Compare `podman image inspect` results for that image and the repository pin.                                               |
| Private path and context       | Owned environment file and kind environment name                    | Repeat private selection and require the explicit client context.                                                           |
| Endpoint                       | Loopback address and mapped API port                                | Match the client endpoint to the observed node port.                                                                        |
| Marker CA                      | Node CA and authenticated client CA                                 | Independently check the node CA and private client trust before reading the marker.                                         |
| Marker UID                     | Two authenticated views of the fresh namespace                      | Read `kubectl get namespace kube-system` through the private client and separately through the recorded node administrator. |

Every mismatch above refuses with exit 6. The typed observer must return no
observation for missing evidence. The guard checks the first and final reads
against authenticated readiness, including internally consistent decoys. The
application now admits a single command through `dispatch`. A controlled port
records commands and models ledger and inventory changes.

The first focused run failed to import the missing application guard. Three
additional invalid path controls failed before tightening the lexical check.
Replacing two reads with one in memory defeated all four selector cases.
Bypassing equality with the recorded identity defeated five consistent decoy
cases. Each negative-control run exited 1. The restored command passed 87
tests, including a separate property over both observation positions for each
of 21 evidence fields.

```sh
uv run --locked pytest -q tests/test_target_verification*.py tests/test_bootstrap.py tests/test_private_kubeconfig.py
```

This does not establish M1, M3 live integration, M4 or M5. Before any real
effect, bind observation and dispatch to the same worker lock, private client
and backend. Persist the admitted job's refusal without changing inventory.
Keep these obligations open until the ledger and real host receipts exist.

### PR 81 assessment 8127102022

The pre-repair controls failed for two writable ancestor modes, file sync, link
and directory sync. The application lacked a dispatch boundary. Verify
ownership and sticky protection at every ancestor on selection and publication.
Classify unsafe paths and collisions as exit 6, other pre-link I/O failures as
exit 7 and uncertainty after linking as exit 10. A directory sync fault leaves
a complete destination that a retry must preserve.

The focused command above passed 91 tests after repair. For each changed field
at both observation positions the application refused before issuing a command.
The deterministic port retained its seeded ledger and inventory. Matching
observations issued exactly one bound command and changed both histories.
Discarding the guard refusal in memory caused the environment ID property to
fail on unexpected dispatch (exit 1). These histories are test models. Durable
recording, real mutation and host qualification remain open.

### PR 81 assessment 8127482412

The nine local gates passed for `49b9af2e92f2f8900fc9425e49bb6af860114531`
against `e35f9e9aeff8733caebaea3d4170f9d1b4db5c17`, including 1,070 tests. Logs
are `/tmp/<target>-khufu-pr76-roadmap-2.1.3-e35f9e9.out`. Hosted Act validation
52152077766 and CI 52152077746 passed.

An injected `EIO` opening a valid private file initially returned exit 6.
Selection now separates policy failures from unrelated operating system errors,
which return a bounded `SELECTION_FAILED` with exit 7. Check the same private
file again after removing the fault.

Exercise all twelve independently variable recorded fields and 21 live fields.
A recorded request's platform digest, node and configuration are fixed by the
creation constructor. Its fingerprint is derived. Exercise changed effective
fingerprints on the live side. The command scenarios intercept both clients
with CmdMox. Read the marker UID from each kubectl response, then require zero
Helm invocations and unchanged model effect history on first or second drift.
Matching reads must reach exactly one intercepted Helm dry run. The remaining
observation fields are fixtures. No production mutation wiring, durable ledger
or cluster is exercised.

The focused run passed 82 tests in the existing project environment.

```bash
.venv/bin/pytest -q --tb=line tests/test_target_dispatch.py tests/test_private_kubeconfig.py \
  tests/test_target_verification*.py
```

This includes rejection of a foreign ancestor on both paths, preservation of an
observer failure and the selector test dispatching through the command port.
Ruff, ty, Pylint, DF12 lint and Nose passed. The behaviour scenarios assert
exact read counts. A single ordered CmdMox handler supplies each successive
UID, avoiding overlapping expectations on identical arguments.

In a disposable copy, ignoring the guard refusal failed both marker drift
scenarios and the recorded endpoint control. The matching scenario still
passed. See `/tmp/81-bypass-bdd.out`, `/tmp/81-selection-red.out` and
`/tmp/81-target-focused-bdd.out`. Rerun the full gates on the final revision.

### Predecessor integration after hosted run 52154326384

The lead reported 1,088 local tests passing for
`5b5a03a2b724d077c0ec5e63513bce4a7f6562d8`. Hosted type checking failed on two
calls to the obsolete `authenticate` name. Integrate the 2.1.2 predecessor
`86a7de09f8c7ccfafe310378736beba74f182516` from PR 80. Keep its
`confirm_agreement` API and the requirement for prior absence on fresh
creation. Preserve independent backend and container validation inside the
shared identity comparison. The subsequent `recheck` path uses the recorded
identity without manufacturing prior absence.

The integrated code reproduced both ty errors before updating the calls. Ruff
and ty then passed. Adding `tests/test_bootstrap.py` to the preceding focused
command passed 109 cases. These include the CmdMox drift controls, the matching
dry run and the existing selection fault injection. Verified that unrelated I/O
failure yields exit 7 and unsafe paths retain exit 6. Full gates and hosted
checks must run on the integrated revision.

### Assessment 8174210230 and private client checks

Integrated PR 80 `227d77dda5cfeb76075a691d3590a42ee436ab63` into
`1837a0d3a49609226b1892030b849b48d0ab99d7`. Corrected the creation API
reference. M1 still requires a qualified creation receipt and its durable
representation. M3 still requires the live observer, locked mutation and
durable refusal. M4 and M5 consumer and fresh-cluster receipts remain open.

Before the selection change all 19 document substitutions succeeded
unexpectedly. After the change those cases refused with exit 6. Exact size and
one-byte-over checks passed. Replaced opaque positive fixtures with inert
embedded bytes. The following focused command passed 138 tests.

```sh
.venv/bin/python -m pytest -q tests/test_target_verification*.py tests/test_bootstrap.py \
  tests/test_client_document.py tests/test_private_kubeconfig.py \
  tests/test_target_dispatch.py tests/test_runtime_wheels.py
```

Staged tree `bd6342254bb25cbb709e5b84f09829dd0dc20929` before the final test
fixture correction built wheel SHA-256
`c767834376c2b5ac4d135532d266a2cc00e7f84622dd3a8e2bf672575be6b146`. The lock
SHA-256 was `09b25c01adff3d9d1583c28e3fcf87577cd7e71ab78ff8eb33cfa830165f4631`.
Pinned PyYAML 6.0.3 for bounded event parsing. The offline CPython 3.14.7
runtime installation with builds disabled succeeded. In leased directory
`81-227d77d-installed`, `.venv/bin/python -I check.py` verified wheel origin
and rejected insecure TLS, remote server, executable provider and duplicate
keys after a successful control. The shared scratch ancestor refused private
publication, so the temporary fixture used an owner-only directory under sticky
`/tmp`. The fixture was removed. No client or cluster was contacted.

### M3 controlled worker verification on 29 December 2026

At `dda9fb3`, the shared mutation service was available from PR #82.
`TargetWorker.dispatch` takes its lock only once. The existing worker entry
already owns the same lock, so the controlled path runs independently. The
ledger checks the running job, worker invocation and cancellation before and
after acquisition. Match the submitted environment to the SHA-256 digest of the
ASCII creation name, as in the preview fixture. Repeat the durable claim checks
after each blocking observation. Keep the lock through one controlled command,
including exceptional exit. An external replacement or cancellation after the
final check cannot be excluded.

The first focused test could not import the absent worker. Run these checks
from the repository root in the locked environment.

```sh
.venv/bin/pytest -q tests/test_target_verification*.py tests/test_target_worker.py \
  tests/test_environment_mutation_lock.py tests/test_job_controls.py \
  tests/test_private_kubeconfig.py tests/test_client_document.py tests/test_bootstrap.py --tb=short
```

All 156 cases passed. In an isolated copy all nine new cases passed intact.
Removing the lock failed the exclusion and contention cases. Omitting the job
environment comparison allowed a foreign observation. Removing the claim
recheck let cancellation during either sample pass through. In an independent
process probe a fresh interpreter tried the same environment lock with zero
timeout during each read and during the effect. All three attempts reported
contention and the caller reacquired the lock afterwards. The refusal cases
compared the entire SQLite dump before and after the guarded operation. Focused
Ruff, ty, Pylint, DF12 lint, Nose and CodeScene checks passed.

A durable refusal remains blocked. The ledger records step intent and outcome.
A target mismatch occurs before either event. Recording a failed effect would
invent an attempt, and a generic failed job cannot preserve the policy
classification. Add a typed pre-dispatch refusal tied to the admitted job and
attempt when the ledger contract supports it. Keep the inventory unchanged. No
schema change, real client operation, public wiring or host qualification is
included. A qualified creation receipt, live observation and the remaining
consumer checks are still required. To roll back, revert the controlled entry
and its tests together. No stored records need conversion.

### Decoded identity at the worker boundary

The merge of PR 80 `f41b5b56661ddf00df0e1cf7cf04364fdddd4e11` into
`be4f5590d94deab3c399f24ed3650a7b8e485b18` supplied the canonical identity
codec. The staged merge tree was `2c8f37a4a0d5263dd42729f40d6e3c5bc151cce4`.
The worker tests reuse the seven coherent replacement observations from the
codec tests. A decoded identity authorized one controlled command after two
matching reads. Keeping the environment and fingerprint fixed, each node,
engine, image, manifest, endpoint, CA or namespace UID replacement produced
exit 6 at the guard. Introducing that replacement only on the second worker
sample gave the same refusal, no dispatch and an unchanged ledger.

```sh
.venv/bin/python -m pytest -q tests/test_target_worker.py tests/test_target_verification*.py \
  tests/test_target_dispatch.py tests/test_identity_codec.py --tb=short
```

All 143 cases passed. In an isolated copy, removing the second read failed all
eight new cases. Removing the identity recheck failed all seven replacement
cases while the matching case still passed. Focused Ruff, ty, Pylint, DF12
lint, Nose and CodeScene checks passed. This exercises the decoded value in
memory. Storage, live authentication and host qualification remain outstanding.
