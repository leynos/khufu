# 2.2.4. Supervise durable workers with systemd user services

Status: M6a through M6h implemented. The integrated worker at `5c19502` passed
local and hosted gates. M6i is tracked in #91. Keep 2.2.4 open for combined
qualification on the landed parents, including the waiting command.

This task lets a committed job continue when its invoking process exits.
Success is observable when an isolated installed Khufu worker runs in a
transient systemd user service, a separate observer can disconnect, and restart
reconciliation never invents or adopts an unowned worker.

## Scope and design traceability

Roadmap task 2.2.4 depends on 2.2.3 and 1.1.3. It commits the job before
starting the unit, records and verifies the unit identity, and reconciles the
commit-to-start crash window by unit name.

Follow accepted
[ADR 0003](../adrs/adr-0003-systemd-user-service-supervision.md) and
[design §11.3](../khufu-design.md#113-supervision). The unit must be a
transient user service started by `systemd-run --user`, service type `exec`, and
`--collect`. It must never use `--scope`, `--pty`, `--pipe`, or `--wait`. Unit
names are `khufu-job-<job-id>-a<attempt>.service`; the worker writes its
`InvocationID` to the ledger. An `ExecStopPost=` finalizer records
`$SERVICE_RESULT` and `$EXIT_STATUS`. Recovery reads `LoadState`, `ActiveState`,
`Result`, and `InvocationID`.

Use the pure job and attempt state machine from 2.2.2 and durable submission
from 2.2.3. Use the existing typed Cuprum command catalogue and application
execution engine. Unit start, inspect, and finalizer operations cross explicit
ports with typed requests. The adapter owns argv and environment construction.
There is no production arbitrary-shell command or test-double extension point.

This task implements worker supervision only. It does not claim that later
public `jobs get`, `list`, `cancel`, `resume`, or `prune` commands exist. Those
belong to 2.2.5. It does not implement application environment operations or
production cluster effects. Its real worker uses a test-only bounded task
fixture and never contacts a production service.

## Invariants and proof sketch

- A mutating application precondition verifies a usable user manager before
  any job persistence. Failure returns exit code `3` and leaves no queued job.
- The committed job and attempt identity exist before `systemd-run` is called.
  A successful start records the manager-reported `InvocationID` and verifies
  it against `systemctl --user show` before the worker is treated as owned.
- The worker receives systemd's `INVOCATION_ID` and durably records it before
  any worker effect. The value is checked against the start observation and
  unit properties. The finalizer also carries the attempt and invocation IDs.
- The deterministic unit name binds one job ID and attempt. A matching unit
  is never enough to prove ownership. Recovery requires the recorded invocation
  identity, job/attempt association, and bounded manager result details. A
  similarly named unit with missing or mismatched identity is an orphan
  candidate and must not be signalled, adopted, or cleaned up.
- A definite start failure after durable job commit follows the legal
  `queued -> interrupted -> reconciling -> failed` path, with the start result
  recorded and exit code `7`. There is no direct `queued -> failed` transition.
  If the start reply is lost, the outcome is uncertain. Reconcile the
  deterministic unit name and identity before classifying it as failed or
  recording a running worker.
- The worker environment is explicit and minimal. Credentials and ambient
  tokens are excluded. Worker subprocesses stay in the worker cgroup except
  rootless Podman cluster containers in their documented scopes.
- A waiting process is an observer. Killing it does not stop the worker.
  Unit disappearance, logout, and reboot follow the recovery state machine
  without claiming detached durability beyond ADR 0003's guarantees.
- The finalizer records the service result and exit status using the same
  typed ledger port, with bounded redacted fields and idempotent finalization.
  An atomic duplicate guard checks job, attempt, invocation identity, and
  finalizer event identity. Stale duplicate finalizers cannot overwrite a newer
  attempt. Missing status fields are recorded as absent, never inferred as
  success. Immediate `--collect` unit disappearance is reconciled from these
  durable records.

The abstract model is a committed job attempt, deterministic unit name,
optional invocation identity, and a manager observation tuple. The
representation relation maps these values to ledger rows and transient unit
properties. By case analysis, start may produce no unit, one unit with a
verified identity, or an ambiguous/mismatched unit. Only the verified case
establishes worker ownership. Recovery maps `not-found` to the ledger-based
outcome, matching live identity to observation, and mismatched or incomplete
identity to an orphan or indeterminate result. Hypothesis explores these tuples
and fault-injection tests cover commit/start/identity boundaries. This is a
finite state and identity proof obligation; a separate Verus model is not
warranted.

## Acceptance criteria

- A real Linux user-manager test starts a transient service from an isolated
  installed wheel. It verifies exact unit type, flags, deterministic name,
  explicit environment, cgroup placement, service result, and invocation ID.
- The real witness uses a fixture-only IPC hold/release barrier. It waits until
  the worker has persisted and verified its invocation identity, confirms the
  worker is held, terminates only the owned observer process, proves the worker
  remains active, releases it, and verifies the finalizer result from a newly
  opened ledger connection.
- The test fixture is finite, local, and effect-safe. It writes only a
  test-owned marker in a private temporary directory. It cannot run arbitrary
  shell, contact production, or mutate a Kubernetes cluster.
- A second observer reads committed state independently. Terminating only the
  observer leaves the worker active and the ledger intact. The test waits for
  the worker to finish and verifies finalizer fields from a reopened ledger.
- Fault injection at job commit, before unit start, after start before
  invocation recording, and during finalization yields the declared states.
  Reconciliation by deterministic unit name verifies the invocation identity
  before observing or acting on a unit.
- Missing and degraded managers are tested separately. Missing manager fails
  before persistence with exit code `3` and no queued job. A degraded but
  reachable manager is not treated as absent. Lingering status emits the
  documented warning without repair. This acceptance criterion depends on
  integrating and verifying the 2.1.1 diagnostic. It remains open. A reachable
  manager that denies start is tested after commit and yields the legal
  interruption/reconciliation path to failed with exit code `7`.
- A similarly named foreign unit, a unit with missing invocation identity,
  and a unit with mismatched identity are each reported as orphan/ambiguous.
  Tests prove Khufu neither signals nor adopts them.
- A Hypothesis state machine covers each manager/unit result and interruption
  class, including `not-found`, active, inactive, start failure, matching,
  mismatched, and absent invocation identities. Coverage assertions require
  every category to be reached.
- Supervision retries and commands have explicit finite budgets. The test
  asserts configured manager probe, start, inspect, and finalizer deadlines,
  bounded start attempts, and terminal behaviour after exhaustion.
- An isolated CPython 3.14 install of the built wheel runs the real service
  witness. Record the wheel digest and systemd version. A checkout import is
  not acceptance evidence.

## Non-goals

This task does not add a Khufu-owned daemon, synchronous scope, foreground
execution, `--wait` observer CLI, public job commands, environment create or
run commands, arbitrary shell, rootful fallback, or alternate supervisor. It
does not deploy to production or claim user services survive logout or reboot.
Foreground execution remains deferred to 5.1.2.

## Tolerances for review corrections

The current integrated implementation records 2,469 net Python lines against
`63a4e8e`. The approved five-finding correction ceiling is 22 additional
non-plan files, up to 1,000 net Python/test lines, and up to 220 guide/document
lines. The budget allows separate tests and narrow seams for worker
composition, domain/adapter normalization, the existing #63 diagnostic
boundary, and the installed-witness guide; shared files count once. The lead
approved this budget for the correction. Do not add a parallel logger, service,
store, dependency, or schema. Recount against the exact review base before
implementation and stop for lead review if any ceiling or retained contract
would be exceeded.

## Milestones

### M1. Map engine, ledger, and accepted unit contract

Inspect the existing typed Cuprum catalogue, application execution engine,
2.2.2 state transitions, and 2.2.3 submission boundary. Record the exact ledger
methods and typed records used for commit, invocation identity, and finalizer
result. Derive systemd argv and environment from ADR 0003, including the fixed
unit name and exact forbidden flags. Inspect environment inheritance without
logging inherited values. Pass only the required XDG runtime and user bus
values, locked runtime selection, and explicitly declared safe worker values.
Confirm 1.1.3's manager precondition implementation is present. If any
dependency cannot express the accepted contract, describe the exact gap for an
independently reviewed predecessor correction. Do not fork the engine or create
an alternate command path.

Acceptance: a boundary table traces manager check, job commit, unit start,
identity verification, finalizer, and recovery read to their ports and
persisted fields.

### M2. Add red typed command and boundary tests

Use CmdMox to assert exact systemd-run and systemctl argv, environment,
stdin/stdout/stderr, exit, timeout, and cancellation behaviour. Assert
forbidden flags are absent. Test that the verified manager check precedes all
writes, commit precedes start, and the worker records `INVOCATION_ID` before
its first effect. Test illegal queued-to-failed rejection. Add failure controls
for every crash boundary and for foreign or mismatched units. Test duplicate
and stale finalizers with an atomic compare-and-insert guard, including absent
`$SERVICE_RESULT` or `$EXIT_STATUS`, and verify immediate collection does not
erase the durable outcome.

Acceptance: tests fail for start-before-commit, unverified invocation ID,
ambient environment inheritance, manager failure after a write, foreign unit
signalling, duplicate finalizer overwrite, and the illegal queued-to-failed
transition.

### M3. Implement transient service supervision and reconciliation

Implement the application service and typed systemd adapter using the existing
engine. Commit job/attempt first, start the unit detached with the accepted
flags, record and verify invocation identity, and persist the finalizer result.
The worker must persist manager-provided `INVOCATION_ID` before any effect.
Guard finalizer persistence atomically by job, attempt, invocation, and event
identity. Implement reconciliation reads only as required for commit/start
recovery; do not expose later job observer commands.

Acceptance: unit tests and controlled command tests prove all ordering,
identity, exit taxonomy, and orphan-control invariants.

### M4. Prove real user-systemd and installed-wheel behaviour

Build the locked wheel and install it into a clean isolated CPython 3.14
environment. From that installation, run a test-owned finite worker under the
current user's systemd manager. Hold the worker at a fixture-owned IPC barrier
after it persists and verifies its invocation identity. Terminate only the
owned observer, prove the worker remains active, release it, then verify the
service, invocation identity, finalizer result, and ledger after process
reopen. Exercise each documented unit absence and identity mismatch case. Keep
logs bounded and redact private paths or values that could contain credentials.

Acceptance: systemd and wheel evidence is from the exact digest tested, the
test-owned marker is cleaned up, no foreign unit was acted on, and no
production effect occurred.

### M5. Run repository gates and document guarantees

Update user/developer documentation only for behaviour that exists in this
task. Document observer independence and honest logout/reboot limits. Do not
document later jobs commands as available. Run all repository gates in order.

Acceptance: docs match the implemented service and every required gate passes.

### M6. Close assessment `8176525130` in five reviewable checkpoints

This amendment addresses all five findings in order. Keep the current testing
repair isolated while the other agent owns its tests; coordinate through the
shared interfaces and do not overwrite that work. The exact review was prepared
against base `63a4e8ec25a415046165f6ca6c14970b695571ec` and head
`f4ab3d295611293911cadf1629809c79ad203818`. Earlier gate evidence is not fresh
evidence for the corrected tree. The prior 83-case installed witness observed
service survival and collection, but did not simulate logout.

#### M6a. Make the supervision tests detect the claimed defects

Complete the testing fix already in progress in
`tests/test_supervision_state_machine.py`. Add a direct classification case for
an owned, inactive observation with `Stop("success", "7")` and another non-zero
exit status; both classify as `Verdict.STOPPED`. Add exact checks that
`valid_invocation("0" * 32)` is false, an all-zero claim plus matching all-zero
manager observation is rejected without a running transition, and a worker plus
loaded all-zero observation classifies as `ORPHAN`. Cover sanitization of
invalid `Stop` results, including `Stop("bogus", "0")`,
`Stop("success", "bad status!")`, and invalid `SERVICE_RESULT` followed by
classification. Invalid data cannot produce `COMPLETE`.

After the assertions pass normally, apply each proposed mutation separately in
a leased scratch copy: make every `success` result complete, remove the
non-zero invocation guard, and retain invalid `Stop` fields. Record the exact
test and substantive assertion that fails for each mutation, restore the
implementation, and rerun. The earlier assessment did not run mutations; these
are proposed controls until their results are recorded.

Acceptance: each invalid-input case reaches its intended assertion, all three
mutations fail for the expected reason, and the repaired focused suite passes.
No change to exit taxonomy, worker identity, or finalizer semantics is allowed
in this checkpoint.

#### M6b. Separate worker composition from claim and finalization behaviour

Refactor `khufu/worker.py` so argument parsing and the composition root remain
at the entry edge while claim/run and finalization are named operations with
explicit inputs. Isolate or inject the cgroup reader, monotonic clock, sleep
function and stop-event ID factory. Keep real filesystem, ledger, process and
UserServices wiring at the outer edge. Put exit-status mapping in one visible
place and preserve fail-closed worker behaviour.

Replace call-order mocks in `tests/test_supervision_processes.py` with seam
fakes. Assert returned claim decisions, persisted stop records, receipt
deadlines and process exit status. Add read-only contract tests for
`Worker.classify`, recovery, and `Supervisor.inspect`; prove these paths do not
call `save_worker`, `record`, or `insert`. Keep UserServices calls outside
ledger writer transactions.

Acceptance: process behaviour and persisted receipts remain equivalent for
valid and invalid claims, timeouts, cancellation and finalization. A negative
control that moves manager I/O inside a writer transaction must fail the
read-only/transaction-boundary assertion. Do not change exact finalizer replay
semantics or unit ownership checks.

#### M6c. Normalize systemd values at the domain boundary

Move deterministic systemd unit-name construction out of `Attempt.unit` and
into the adapter boundary while preserving the name format and cgroup ownership
check. Translate `LoadState`, `ActiveState`, and `Result` into bounded domain
concepts before classification. Parse service result and exit status at the
boundary. Missing, malformed, or unknown values become uncertain; they cannot
imply ownership or completion. Isolate `InvocationID` format validation at the
boundary or use a domain identity value object that retains the format and
non-zero checks. Verify receipt, worker environment and manager identities
independently.

Resolve the start mapping mismatch so local `ValueError` input failure and
explicit manager authorization denial have distinct, tested classifications;
preserve definite denial versus uncertain launch. Exact finalizer replay is
idempotent only for the same event ID and payload; a new invocation gets a new
event ID. Document that the caller-verified manager snapshot is rechecked
transactionally before claim, while all manager I/O stays outside the writer
transaction.

Acceptance: focused boundary and regression tests cover every changed mapping,
stale observations, invalid/missing identity, denial and uncertain launch.
Import-boundary tests pass. No orphan is signalled/adopted and no uncertain
start is redispatched.

#### M6d. Add bounded observability through the existing diagnostic boundary

Recheck PR #63's exact candidate and interface. When its private
`DiagnosticSink` and serialization boundary are present, reuse them; do not
introduce a competing logger or publish diagnostics as durable delivery.
Classify start outcomes with stable reason codes for local argument failure,
explicit denial, timeout/unavailable reply, non-zero manager exit and invalid
receipt. Classify worker refusal for cgroup mismatch, receipt deadline and
refused claim, preserving the existing exit-code-7 mapping. Add stable
diagnostics for stale/rejected finalizers, identity mismatch, orphan
observations and unknown reconciliation, including stale inspection.

Emit only bounded operation, attempt, state and reason fields. Exclude stderr,
environment values, private paths, credentials and unbounded exception text. Do
not label metrics with job, attempt or invocation identifiers. A diagnostic
publication failure must not change job outcomes or be described as durable
delivery. If PR #63 is unavailable or cannot express this contract, record the
specific integration blocker instead of adding a second sink.

Acceptance: each reason code is reached by a positive test and the diagnostic
redaction test rejects canaries in every serialized field. Sink failure leaves
the job outcome unchanged. Reuse the 2.1.1 lingering diagnostic on the
integrated candidate and keep its warning separate from manager availability.

#### M6e. Document the installed witness and refresh exact-head evidence

Add an installed-wheel witness subsection to `docs/developers-guide.md`. Name
`tests/test_supervision_wheel.py` as the manual installed-wheel witness;
explain that the process observer is a real child but mocks the manager
boundary. State prerequisites: locked CPython 3.14, reachable local systemd
user manager, required delegation and a private scratch directory. Missing
prerequisites block the real-manager witness; they do not justify skipping or
substituting a mocked result.

Copy the exact build, isolated install, digest, barrier-module, and witness
commands from the `Installed user-service witness` section above into the guide
and mark which run under `make test` versus as a separate manual gate. Document
bounded unit/timer teardown, read-only `systemctl --user show` and
`journalctl --user -u` inspection, and safe verification without private paths
or credentials. State that the prior combined witness covered 83 cases and one
snapshot, observed service survival and collection, and did not simulate logout
or change lingering policy. It does not qualify landed parents.

Acceptance: every documented command is checked against this plan and the
installed-witness implementation; documentation gates pass. Repeat the
installed real-user-service witness against the exact integrated parents and
wheel digest. Record current systemd/host limitations without calling a blocked
host test a pass. Run the required repository gates sequentially after all five
checkpoints and bind results to the tested head.

## Exact validation commands

From the Khufu repository root in the locked CPython 3.14 environment, capture
each command's full output under `/tmp` and retain the exit status.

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

Run the focused tests added during M2, M3, and the M6a testing correction,
preserving separate process, command-adapter, and state-machine cases.

```sh
uv run --locked pytest -q tests/test_supervision_state_machine.py
uv run --locked pytest -q tests/test_supervision_processes.py
uv run --locked pytest -q tests/test_systemd_commands.py tests/test_worker_supervision.py
```

The real-systemd test must assert the user manager and required delegation are
available before invocation, then fail as blocked if the host cannot provide
them. Do not skip it and do not substitute a mocked service result. Every
manager probe, unit start, identity inspection, barrier wait, worker hold, and
cleanup has a finite deadline. Bound start attempts to the ADR's attempt
identity range. Record systemd version, wheel digest, exact installed
interpreter, unit name, invocation identity, result, observer termination,
worker survival, and fixture teardown. Inspect required inherited manager
environment keys without logging their values.

## Failure handling and rollback

If the manager is unusable, verify the prerequisite probe and stop before
ledger writes. Do not start a scope or foreground process as fallback. If
`systemd-run` returns a definite error after commit, move through `interrupted`
and `reconciling` to the declared failed state. Never write an illegal
`queued -> failed` transition. If the start reply is lost, treat it as
uncertain and reconcile the deterministic unit name. If start succeeds but
identity recording fails, verify the worker's `INVOCATION_ID` against the
manager before any action. If identity is missing or differs, report an
orphan/indeterminate result and take no action on the unit.

If the finalizer fails, keep the prior durable intent and mark the outcome
unresolved for reconciliation. Duplicate finalizer events are idempotent only
when attempt and invocation identity both match. A stale finalizer is ignored
with a stable diagnostic and cannot overwrite current state. Never infer
success from absent status or a missing finalizer. Do not delete units or
ledger entries automatically as recovery. Unit and ledger evidence must be
retained for diagnosis within bounded redacted limits.

Rollback means reverting service code without deleting jobs or changing their
ledger history. Do not change the accepted ADR or unit naming contract. Any
schema change must be a forward migration with reopen and recovery evidence.

## Completion record

Update this plan during implementation with exact predecessor and candidate
SHAs, worker unit and invocation IDs where safe, isolated wheel digest, systemd
version, observer and crash-boundary results, orphan-control results, gate
evidence, and known host limitations. Do not include credentials, unbounded
logs, or sensitive per-user paths.

### Implementation evidence

The planning checkpoint was `875420a2b78d05f559cd91c9dcc2970d58ac98da` above
submission `2dc4a7e`. The branch lacked the command catalogue. An isolated
staged overlay of `khufu/adapters/commands/__init__.py` from
`23f94bdd25834f4be181a4752a64059596d6b3bd` supplies this prerequisite. Its
binary patch in the leased `khufu-224-probes` experiment has SHA-256
`2bb32c9c733139aea981d8ae769f262f1ae4842bd5d6235528ec51fcc0d0a3a6`. The actual
catalogue edits are separate from that patch. Requalify after integrating the
prerequisite. CmdMox 0.2.0 adds one development declaration and 24 lockfile
lines. It is absent from the runtime install.

| Boundary | Port or service                               | Durable evidence                                     |
| -------- | --------------------------------------------- | ---------------------------------------------------- |
| Manager  | `Supervisor.probe`                            | None before the local owner matches                  |
| Commit   | `submit` and `WorkerStore.save_worker`        | Scoped receipt then attempt intent                   |
| Start    | `Supervisor.start`                            | One start per newly created receipt                  |
| Worker   | `claim` and `Supervisor.inspect`              | Invocation and running transition in one transaction |
| Stop     | `finalize`                                    | First stop event under the same writer reservation   |
| Replay   | `WorkerStore.worker` and `Supervisor.inspect` | No dispatch, including the gap between commits       |

Version 3 adds a strict workers table. A version 2 migration and reopen test
retains a registered plan and the new attempt. The service component is the
64-digit digest since the display prefix would exceed ADR 0003's limit. A
current worker record with no confirmed invocation remains uncertain on a fresh
accepted dispatch. Reads of unverified units report an orphan. A missing
finalizer or absent status remains uncertain. The worker's service result
cannot substitute for application evidence.

The initial focused test failed during import of the absent supervision module.
The schema check subsequently caught the version change. Its new independent
column list verifies the complete worker declaration. The fixed manager probe,
start and inspect deadlines are 5, 15 and 5 seconds. The finalizer has a
10-second stop budget. The barrier expires after 30 seconds. CmdMox covers the
complete service argv, discarded client output, degraded manager, denial,
incomplete properties and lost reply. Cancellation and timeouts use a
controlled Cuprum call. The state machine and independent identity matrix
exercise live, foreign, absent and inactive observations.

### Installed user-service witness

Use a fresh private directory inside the scratch lease for the test. The test
installs its finite task solely in the isolated verification environment and
replaces the worker module name only in the launching test process. Both the
worker claim and finalizer come from the wheel.

```sh
set -eo pipefail
b=build/supervision
scratch="$(git rev-parse --git-common-dir).scratch/experiments/khufu-224-probes"
uv build --wheel --out-dir "$b"
uv venv --clear --python 3.14 "$b/.venv"
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$b/.venv/bin/python" "$b"/*.whl
sha256sum "$b"/*.whl
cp tests/test_supervision_barrier.py "$b"/.venv/lib/python3.14/site-packages/
"$b/.venv/bin/python" -I tests/test_supervision_wheel.py "$scratch"
```

CPython 3.14.7 at `build/supervision/.venv/bin/python` loaded wheel SHA-256
`b0c56f25ae36d4ed16560da1990eb373485945bb1333f4a2c3c2d9de9c159a1b`. Systemd 257
was reachable and degraded. The installed probe verified memory and process
controller delegation, type `exec`, collection mode `inactive-or-failed`, the
worker cgroup and the clean environment. Service
`khufu-job-2cb341dd4ae44625bc54da1bddd8e664ef7efd1937c4c8e6bab73fdb6aee5d18-a1.service`
retained invocation `26d6c8e1e6d54384a411bfd306b9509e` after observer exit
`-15`. The reopened ledger contained `success` and `0` after release. The unit
was collected and the fixture directory removed. No cluster, image, published
package, application operation or consumer adoption is claimed. This witness
does not verify the lingering warning. That acceptance criterion remains open.

### Initial focused checks

The focused run below passed 239 tests. In a separate process, replacing
`Observation.matches` with a load-state-only check made
`test_lost_reply_and_collection` fail at the orphan assertion. The controlled
defect reported a live worker based on the unit name alone. Focused Ruff, ty,
Pylint, DF12, interrogate, duplication and Skylos checks passed. CodeScene
reported 10.00 on every changed Python file.

```sh
.venv/bin/python -m pytest -q tests/test_worker_supervision.py tests/test_systemd_commands.py \
  tests/test_supervision*.py tests/test_ledger*.py tests/test_submission*.py tests/test_job*.py \
  tests/test_step_intents.py tests/test_import_boundaries*.py --tb=short
```

### Verification on the prerequisite merge

The implementation now uses base `c41ecb5ab57e00fcc2180dbaefe19c865e47b441`,
merging catalogue PR 61 (`23f94bdd25834f4be181a4752a64059596d6b3bd`) and
submission PR 75 (`712f43deb430ca3765a9ec97572babb2bdea8bb2`). This replaces
the earlier catalogue overlay. Before the evidence update, the staged tree was
`57701cc8327b12f7ed020eae1db58809303767ba`.

The missing-manager test initially failed with an attribute error when the
supervisor tried to obtain a job from a refusal. Supervision now returns the
domain `Refusal` directly and leaves formatting to the CLI. A separate
unregistered-plan control also proves that the supervisor never dispatches on
refusal. Both failed-migration controls still check the exact diagnostic for
version 3 and verify rollback. The generated lifecycle test runs through
Hypothesis explicitly. A deterministic interruption sequence verifies that a
stale identity cannot replace the original service.

The initial focused command with `tests/test_command_builders*.py` added passed
284 tests. Repeating the installed user-service witness with
`b=build/supervision-c41ecb5` produced wheel SHA-256
`120ce36fcdc19d037ec522cdbb4cde94f8804ca635a99c0da9683ea93876a702`. The
isolated CPython 3.14.7 process started
`khufu-job-a611322b43a012a599502deb50581e0a455adb2b4dec52498a4be93e43a78e83-a1.service`
with invocation `9fff79d02a744edfa6c01e956a9c168c` under systemd 257. The
initial uncertain observation resolved to a verified active worker. The worker
survived observer exit `-15`. The reopened ledger reported `success` and `0`,
the service was collected and fixture teardown passed. The commands below then
passed 109 installed tests against that wheel, including both consumer
submission fixtures.

```sh
b=build/supervision-c41ecb5
git archive "$(git write-tree)" tests | tar -x -C "$b"
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --locked --no-build --no-install-project --inexact
cd "$b"
unset PYTHONPATH
touch tests/__init__.py
printf '[pytest]\n' > pytest.ini
.venv/bin/python -c 'import khufu,sys; assert khufu.__file__.startswith(sys.prefix)'
.venv/bin/python -m pytest -c pytest.ini -q tests/test_worker_supervision.py tests/test_systemd_commands.py \
  tests/test_supervision*.py tests/test_job_migration.py tests/test_ledger_schema.py tests/test_submission*.py \
  tests/test_command_builders*.py --tb=short
```

For the staged integration of `875420a` with `c41ecb5`, all nine local gates
passed. The first lint run identified duplicate command setup. The corrected
test uses a generated canary. Format checking, type checking, lint and tests
passed again with 704 tests and five snapshots. The logs are
`/tmp/<target>-khufu-pr60-22-4-integrated-actual.out` and
`/tmp/<target>-khufu-pr60-22-4-dup-repair.out`. A separate earlier run against
the prerequisite tree alone is excluded from this result.

The service witness uses the test barrier to exercise claim and finalization.
No application executor is wired into the production entry point yet. A worker
without an operation fails closed with exit 7. The next integration must
preserve the ownership checks before invoking any application effect.

### Review corrections after integrating 24cf19d

Assessment 8125081240 identified four gaps. A red test reproduced unauthorized
self-claim with the right manager properties but no accepted start. The
launcher now requests the JSON start receipt, validates its unit and invocation
and records the latter while the job remains queued. The worker waits at most
16 seconds for that receipt and rechecks the live manager identity before
recording the running transition. Lost or malformed receipts confer no
authority.

Schema version 4 adds a finalizer event table keyed by job and attempt. The
migration preserves version 3 workers without manufacturing historical event
identities. An exact replay requires the same event, invocation and bounded
payload. A verified stop or confirmed disappearance interrupts an unfinished
job through the existing transition model. Application recovery must still
reconcile uncertain effects. The lifecycle model now varies manager results and
exercises every service verdict under a deterministic coverage check.

The isolated CPython 3.14.7 wheel with SHA-256
`b49d0356b4b9b5a909270eba1a392a4430ed8d1ecc4ae615848ac5cfe71352cc` passed the
real systemd 257 witness. Invocation `8b5313dd59b34755a905612d0048947e`
remained active after observer termination. The finalizer persisted event
`ea358b93826f4933adb3344028ef4a6e` with success and status zero. The test
confirmed collection and removed its temporary ledger. This verifies
supervision only. Consumer deployment is still pending.

The focused supervision, systemd command and migration run passed 73 tests.
Ruff, ty, Pylint, DF12, interrogate and the duplication check passed. The full
gates and hosted assessment must be repeated for the repaired candidate.

### Verification of dispatch identity and finalizer replay

The combined candidate on `3f81788` passed all nine Make gates with 761 tests
and five snapshots. The local instrumentation also ran 761 cases. Its explicit
source root includes unimported files, so the percentage cannot substitute for
the hosted coverage comparison. The earlier stale migration assertion and
unused mock attribute both failed before repair. The real user service evidence
above applies to the installed worker, independently of the observer's process
lifetime.

### Coverage controls after integrating 083fda7

The parent `083fda7f62ed929382b41f95498f5bcfc747bac2` requires fresh
qualification. The service record tests check the declared types of receipt,
attempt, observation, stop and durable worker fields. They resolve type-only
names with Python 3.14 forward references and pin the supervisor capability set
to probe, start and inspect. The initial type checks raised `NameError` for
type-only imports until the tests used forward-reference resolution.

The controlled witness now rejects missing memory or process delegation before
probing the manager. With both controllers available, a failed probe must
prevent dispatch. The observer script refuses a queued job, and an observer of
a committed running job takes its normal return path. A second child disconnect
case persists exit status 7 and must fail the witness at the stop-result
assertion. These tests use private storage and a controlled manager. The
installed real-service check remains separate.

```sh
files="tests/test_supervision_processes.py tests/test_systemd_commands.py"
.venv/bin/python -m pytest -q $files tests/test_worker_supervision.py tests/test_supervision_state_machine.py
uv run --offline --no-sync --with slipcover==1.1.0 python -m slipcover \
    --xml --out build/reg224-control.xml -m pytest -q $files --tb=short
cs delta --staged 083fda7
```

All 69 focused tests passed. SlipCover passed 39 tests with one pytest
assertion rewriting warning. The focused report covers the targeted record
annotations and wheel lines 117–120, 167–168 and 179. The standalone script
test reaches the queued-state assertion through `runpy`, but the report still
marks its module entry line 188 as missed. CodeScene found no issues. Repeat
project coverage and all gates on the final staged candidate.

The full SlipCover run on tree `14c1a152` subsequently failed in the import
loader when `runpy` requested `get_resource_reader`. The queued observer test
now starts a real child with closed stdin and a five-second timeout. It
requires status 1, empty stdout, the precise running-state assertion on stderr
and no readiness file. The child entry point is outside the parent
instrumentation. Repeating the focused SlipCover command with `--branch`,
`-n 2` and output `build/reg224-child.xml` passed 39 tests with the same
rewriting warning. Recheck full coverage on the merged tree.

### Observer process coverage

Integrating `083fda7` exposed a SlipCover loader failure while importing
`runpy`. Run the actual observer as a bounded child instead. Confirm the
queued-job refusal, then exercise a running worker, wait for the observer
handshake, time out and reap the observer. The intermediate suite passed 808
tests but covered only 8,164 of 8,424 project lines. Naming expected values
keeps the assertions readable and separates checks from their failure text. The
revised focused run passed 70 cases. The full coverage gate remains
authoritative.

### Assessment 8126858120 on 27 December 2026

At `87280971d65625367b228b2abcd57989ffff71bf` the integrated local gates
reported 809 tests and five snapshots, with 97.32% instrumented project
coverage. Hosted [CI](https://github.com/leynos/khufu/actions/runs/52147870177)
and [Act validation](https://github.com/leynos/khufu/actions/runs/52147870167)
passed on this head. Those results precede the following repair.

Bind each observation to both the attempt record and the job state before
inspection. Revalidate under the writer reservation before recording loss. A
claim can leave the worker row identical while moving the job from queued to
running. Never hold the reservation across a manager call. Persist a definitive
denial in the existing version 4 flag before inspection. Only a confirmed
absence authorizes the legal failure transitions. Unavailable or foreign
observations do not authorize a new dispatch, claim or signal.

Generate all declared service results and interruption categories and require
their coverage. Verify rejection of inconsistent identity against an actual
held service. The lingering diagnostic belongs to 2.1.1. Draft PR #78 has
separate source evidence only. Keep that warning acceptance outstanding until
its behaviour is verified on the combined tree.

### Review repair evidence

The three regression cases failed at `8728097`. Both delayed absence reads
interrupted the winning claim, including the case with an unchanged worker row.
Replay after an unavailable inspection lost the denial. The repaired runtime
tree `793be18c2d7d034c872369ada9480290795cb907` kept the winning job running
and retained the denial across reopen, a foreign observation and eventual
collection. Version 4 needs no migration.

The following focused command passed 78 cases. The state machine generates the
full state and identity matrix, all declared service results, missing and
partial events, manager loss and denial in each example. Removing failed units,
signal results or lost finalization independently trips its coverage assertions.

```sh
uv run --locked pytest -q tests/test_worker_supervision.py tests/test_supervision*.py tests/test_systemd_commands.py
```

Repeat the installed user-service witness above with
`b=build/supervision-review` and a private directory in the marathon lease.
CPython 3.14.7 loaded the isolated wheel with SHA-256
`02011487093e1bfa2bee5d94c76fbb29a874c3afc7c98c2f038606daf155d68e`. The first
witness passed but removing its outer directory failed because using it for the
build left an empty uv lock. Remove that owned lock after uv exits and keep the
build temporary directory separate. The repeat on systemd 257 passed through
collection and directory removal. Service
`khufu-job-aa459bf9191be48a3b6c8d130e47e20090b7f57355daa042bf0ce1e74b4b6b3a-a1.service`
retained invocation `9a87cf1005994e27920a0e04cb1b146a` after observer exit
`-15`. The real held unit was observed against deliberately missing and
conflicting receipts. Both classifications were orphaned and both attempted
finalizations were rejected without changing the running job. No foreign
service was created or signalled. Reopening confirmed event
`67ec2027a4a24fdc910500d1ae897d82` with success and zero status.

Independent checks on the separate draft PR #78 at head `e684f9a` with staged
tree `7f187abedf1eef377d7e7bc3b886cc6d7131a433` passed four doctor cases and
one snapshot. They cover the `loginctl` query, a degraded reachable manager
with lingering disabled and a successful result with one warning. This is
source evidence only. Integrated and installed warning evidence remains open.

### Assessment 8127321274 and outstanding integration

The published candidate `fe98db4f7698abc2e8da83cd17c40a471becafde` passed all
nine local gates with 817 tests and five snapshots. The dependency audit
excluded the unpublished local project. Hosted
[CI](https://github.com/leynos/khufu/actions/runs/52151156116) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52151156181) both
succeeded on that head. Those results precede the following repairs.

Four regression cases failed at that head. A replay without a worker record
skipped inspection entirely. It now inspects the deterministic first attempt
once. An absent unit or unavailable inspection gives `UNKNOWN`. A present unit
without a receipt gives `ORPHAN`. No case authorizes a start, adoption, signal
or ledger write. The tests compare the complete logical database before and
after replay and check the manager calls.

A competing observer also demonstrated that loss can commit `INTERRUPTED`
without changing the worker row. Returning `LIVE` now requires both the same
worker and the same running job state inside one transaction after inspection.
The external manager call stays outside the transaction. This preserves the
version 4 ledger format.

The focused supervision suite passed 81 tests. The repaired tree
`0670a94c0ed264082c70213fda3969ed9b0c452d` produced wheel SHA-256
`3049da35c4a2fde7778b26f6e819a4c45116c7dc8e3c2e93ff50fcd14825143c`. CPython
3.14.7 loaded the isolated installation for 20 passing replay and worker tests.
The installed user-service witness rejected missing and foreign receipts.
Invocation `d1a0fb2b262a4ae481fcd111e890ea11` remained active after observer
termination, recorded successful exit zero with finalizer event
`703cac86535e49019cb24f8ead58b563` and was collected.

The lingering warning still requires an installed combined candidate with
[PR 78](https://github.com/leynos/khufu/pull/78). Keep the roadmap task open
until that check and the repaired candidate gates have passed.

### Assessment 8127581041 and manager identity controls

Local tree `d2c0c1a63f91786077d390fc6e0d85bcf04eb2fe` passed the nine gates
with 820 tests and five snapshots. The audit excluded unpublished local
`khufu-cli` 0.1.0. Only this plan differed from the published head
`296267268d8f359808d02226bdbd09bcc2a08585`, where both
[CI](https://github.com/leynos/khufu/actions/runs/52152911062) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52152911134)
succeeded. Those results precede this repair.

On that head a second connection committed a receipt and claimed the worker
during inspection. Replay incorrectly returned `ORPHAN`. After the external
read, a short transaction now verifies that the worker is still absent. A
concurrent receipt yields `UNKNOWN` without retrying dispatch or changing the
claim. The lead approved 2,450 net Python lines for these controls. The
comparison with `083fda7` uses 2,445.

The isolated wheel procedure above ran offline with CPython 3.14.7 and systemd
257. Test tree `6b5a266d9d1dc41522c6ac4380cafa694f51504a` exercised wheel
SHA-256 `625d187fe338554e6c5053938303630a1059db6cd4b02ae097fd28a979eda25b`.
Invocation `f33a1cc0037440cc82a6028d04ca5bd0` remained active after observer
exit by signal 15. Finalizer event `95f97cdd4bfa4641b08dcaa959d8b9de` recorded
success and exit zero. The service was collected.

After confirming absence of both service and timer names, the test created a
transient four-second timer for a three-second sleep under the exact service
name. Replay returned `ORPHAN` for the pending service with an empty manager
identity and again for active invocation `9fbe2475547e44809244e8f47cd9a12d`.
The original receipt survived unchanged. Both units expired without signals and
the witness verified their absence. No other unit was modified.

The 82 focused tests passed, including the formerly failing receipt race. Ruff,
ty, Pylint and the DF12 checks passed on the four edited Python files.

The combined installed lingering warning with PR 78 remains outstanding. Keep
the roadmap checkbox open pending that evidence and fresh gates.

Nose identified duplicate replay assertions in the installed witness. A shared
assertion now calls replay afresh for each observation. The final comparison
uses 2,450 net Python lines. Nose, both observer tests, Ruff and ty passed. The
same installed wheel repeated both real identity checks with test tree
`6ac0eca521ff5f9aa92ea767843bcd6b79184876`. Invocation
`3b8eb12abae74b49abd970e7373f56e6` survived observer termination. Event
`501019a6cc904ade8f2b66e3278947e2` recorded successful exit zero. The pending
service and replacement `8ecf8b918eec4ebcbb07ed5bd6c59fd2` were both classified
as orphans. The service and timer were collected.

### Assessment 8127939914 and the existing-intent race

The local gate record for `ec267138171ec6289b67ea2b526b05c17bfb27f4` reports
nine successful gates, 821 tests and five snapshots. The audit excluded the
unpublished local project. Hosted
[CI](https://github.com/leynos/khufu/actions/runs/52155076821) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52155076819) both
succeeded on that head. These results precede this repair.

Run the paired control with the following command.

```sh
uv run --locked pytest -q tests/test_supervision_replay.py -k receipt_during_inspection
```

At the assessed head the missing-record case passed. The existing intent
returned `ORPHAN` after a competing connection had committed the matching
receipt and claim. The manager read still occurs outside the transaction.
Classification now follows the transactional worker and job-state recheck. Both
interleavings return `UNKNOWN`, preserve the winning receipt and single running
transition, and issue no further start.

Tree `0ba73e5f0fd78fce88898c79a4c9dcb18544328a` passed 83 focused SlipCover
tests. The isolated wheel had SHA-256
`9e9e456759f4a28224fc8a93a447cd6859b00937b519b094a6ba0132f9c2aa60`. All 22
installed replay and worker cases passed. The user-service witness kept
invocation `a2f1a2fd6ef946d9afebcf7ceda998ce` active after observer termination
and recorded successful exit zero with event
`ac960f8bed5a41778f8aaa377545625a`. The service was collected. The separate
replacement service `71eceb7c08bf4bc7bb69e711e2349d94` exercised rejection of
empty and conflicting identities. Combined lingering-warning verification and
fresh full gates remain outstanding.

### Integrating the updated submission and command base

The lead approved raising the 2,450 net Python line ceiling to 2,455 to retain
the paired orphan race controls for missing and existing worker intents. The
staged comparison against `63a4e8ec25a415046165f6ca6c14970b695571ec` uses 2,455
net Python lines. The first run exposed a missing artefact index import. The
next run caught a version 2 expectation on failed creation. The rollback
control now requires the exact version 4 error and an empty database. Versions
1 through 4 require the original event index. The version 2 history and later
worker migrations remain additive.

Tree `0c5f3ae9bd2a36422701b6168bf84dbd79a10259` passed focused Ruff and ty
checks, 191 tests and both consumer snapshots with the following test command.

```sh
uv run --locked pytest -q -x tests/test_supervision*.py tests/test_worker_supervision.py \
  tests/test_systemd_commands.py tests/test_ledger*.py tests/test_job_migration.py tests/test_submission*.py
```

The offline installed witness above used `build/supervision-63a4e8e`, CPython
3.14.7 and wheel SHA-256
`6945d60d3f4d1ebb48a2403e87e19b87beb185ba3e2b492c562d07909131d68f`. Invocation
`453e57da1f3d40f598b86b90fcf8ea19` survived observer exit by signal
15. Finalizer event `a03adbc5c5bc400598393e2cc8f1d82f` recorded success and
exit zero. The service was collected. The replacement probe rejected empty and
conflicting identities for invocation `a09501e29e0c4386a773890ba333d86f`. The
scratch directory was removed. All 22 replay and worker tests passed against
the isolated installation. Full gates and the combined PR 78 warning witness
remain outstanding.

### CodeScene review and combined doctor witness

The lead recorded nine successful local gates with 1,003 tests for
`637cff5ff71b86beda9d0afa8b65681339e363b3`. CodeScene compared that head with
`63a4e8e`. It identified two nested blocks in `_migrate` and complexity nine in
`verify`. The lead approved a revised ceiling of 2,485 net Python lines for
extracting the initial schema creation and the expected declarations for a
recorded version. Keep transaction ownership and the exact schema comparison at
the existing boundaries.

A separate private integration applied the doctor changes from
`bd5da77ce7f3f788e38a00f6818fffbfadae385f` to the staged PR 76 tree
`543152fa1b11071e86d926e95d4335511d047fd1`. The first combined catalogue exposed
`systemd-run` to the doctor project. The installed probe test rejected the
extra authority. Keeping that command in the supervision project and sharing
only the existing `systemctl` binding preserved both allowlists. The combined
guides and locked dependencies yielded tree
`4666484886f18a5c2b0b30314eacd6bfb9da48a4`. Its lock SHA-256 was
`8ba0c4abcdd325940dcbaf4c96265c10af4b1e45bf572407e38d342d4ee4954f`. The
isolated CPython 3.14.7 wheel SHA-256 was
`e20f41d4a7bbf6ec90f5f67eb071b6518f0854f0e2ac241a3428bbefc67e0d0a`. The
installed doctor, replay, worker and systemd suites passed 90 tests and one
snapshot.

With closed stdin, `khufu doctor --json` returned 43 findings and empty stdout.
The real manager was reachable. Lingering remained enabled before and after the
run. Redirecting only the marker directory inside the installed process produced
`LINGERING_DISABLED` for absence and `LINGERING_UNAVAILABLE` for inaccessible
metadata, both warnings. A regular marker and the real host produced
`LINGERING_OK`. Every run exited 3 because forwarding was disabled and four
kernel modules were unloaded. No logout or host policy change took place. The
installed service retained invocation `b32ad068eb3446a3ab48b25d0a035f95` after
observer termination. Finalizer `15b0164a98414ab79edd69ad479b8fee` recorded
success and exit zero. The service was collected. Replacement invocation
`ffc582628fa844bcb33a06dcafad18ad` was rejected. This private combination is
separate from the published branches. Repeat against the eventual integrated
candidate before qualification.

The private integration used Git 2.52.0 with the recursive common base of
`4f0f1c61` and `23f94bdd`. The marathon lease retains the combined patch, probe
scripts and receipts under `wit7678-543152fa`. In an unused alternate Git
index, read the staged tree above with `git read-tree`, apply `combined.patch`
with `git apply --cached` and compare `git write-tree` with the recorded
combined tree. This reproduction matched. Run `uv lock --check` and
`uv build --wheel --out-dir ../b` in the archived source, then run
`bash repeat.sh` from its parent with fresh fixture directories.

The focused refactor adds 14 net Python lines for 2,469 against `63a4e8e`. The
two helpers remain private to SQLite initialization and verification. Tree
`13d8ed9c036fa1e321dffda717a73cb0e4f15ca0` passed the 191 focused tests above
and both snapshots. Ruff formatting, Ruff checks, ty and
`cs delta --staged --error-on-warnings` passed. Direct `cs review` scored both
ledger modules 10.0 without findings. The earlier full gates and combined wheel
predate this refactor.

### Repeat after the ledger refactor

Revision `4862e97` passed the nine local gates with 1,003 tests and hosted runs
52453919109 and 52453919097. The temporary creation base combined doctor
`4286a13` with job controls `ed3f6fa`, which includes this refactor. The
installed probe used tree `2556782d01dc5800b79b493653066d4a5603dbc5`. Tree
`81fe2953` changed only a console test afterwards. Build from the staged files
with `uv lock --check` and `uv build --wheel`. The wheel SHA-256 was
`b63ee6709ed28073e96e7d74235cd34e3f526847056d245811b029f5b4d95711`. All 78
installed modules matched. A separate locked environment passed 83 focused
cases and one snapshot using that wheel outside the checkout.

The test service remained active after its observer received SIGTERM. Stopping
the service returned zero. The service and timer were collected. Missing or
foreign receipts and conflicting manager identities were refused. Lingering
remained enabled. The missing and inaccessible marker controls used isolated
paths. Doctor returned exit 3 with 43 findings and empty stdout. The initial
storage and Podman version failures cleared on retry. IPv4 forwarding and four
unloaded modules still prevented host qualification. No logout or host
configuration change occurred. Repeat the test against the landed parents
before treating this as final integrated evidence.

### M6a review controls on 29 December 2026

The four test modules add 62 net Python lines against `f4ab3d2`, bringing the
total against `63a4e8e` to 2,531. All 85 focused tests passed. Ruff, ty and
both pinned Pylint configurations passed. Three isolated mutations failed as
intended. Accepting successful stops with non-zero status broke both
`test_nonzero_success` cases. Allowing a null invocation broke the identity,
owner and claim assertions. Retaining malformed fields broke both
`test_invalid_stop` cases and the invalid finalizer scenario. The restored
implementation matched the original bytes. No mutant is part of the change.

The diagnostics prerequisite is PR 63 at `d58b9dd`. Integrate it through the
shared comparison base before M6d. Keep the manager snapshot outside the ledger
writer and recheck ownership within the transaction. Neither worker admission
nor successful launch authorizes a cluster mutation.

### M6b worker composition and observation controls

On 29 December 2026 the integration tree `b75f7e2b` included the diagnostic
prerequisite through `0153298`. The worker revision before this note is tree
`79a52a95d8e0611a5c9e79e828af51c25f4773fb`. It adds 231 net Python lines.
Together M6a and M6b use six non-plan files and 293 net Python lines against
`f4ab3d2`, excluding the separately reviewed diagnostic prerequisite.

The entry point retains the installed `enter()` API. It composes cgroup and
event identity readers with the ledger and manager. The receipt wait uses a
clock and sleep callback. A claim alone still exits 7. A successful finalizer
exits zero, and only the same event and payload can replay. The controlled
worker tests use virtual elapsed time and a fixed cgroup reader independent of
constructor call order.

The following focused run passed 91 cases. Ruff, ty, both pinned Pylint
configurations and individual CodeScene checks passed for the three changed
Python files. A separate `python -m khufu.worker run "$state" invalid 1`
process returned 7 with both streams empty.

```sh
.venv/bin/python -m pytest -q tests/test_worker_entry.py \
  tests/test_supervision_processes.py tests/test_worker_supervision.py \
  tests/test_systemd_commands.py tests/test_supervision_state_machine.py \
  --tb=short
```

In an isolated checkout of that tree, moving the manager inspection inside
`with store.transaction()` failed `test_claim_writer_boundary`. The independent
zero-timeout connection could no longer acquire `BEGIN IMMEDIATE` during
manager I/O. The restored worker matched the staged bytes. Another test checks
that the real inspection adapter with a controlled command response,
classification and recovery leave all three writer methods untouched. This is
controlled evidence. The full gates and installed witness remain separate.

### M6c manager evidence and ownership

On 29 December 2026 the lead extended the file ceiling from 12 to 22 to move
unit naming into the command adapter and update all controlled callers of the
typed observation API. The line ceilings remain unchanged. The Python revision
before this entry is tree `007bb6fb20974414a51ef4f2025d6f3e0c24ac86`. It adds
309 net Python lines against `cc758ed`. M6a to M6c together use 13 non-plan
files, 624 net Python lines and 14 guide lines against `f4ab3d2`, excluding the
diagnostic prerequisite. This includes the M6b duplication repair.

Three cases of `test_unowned_stop` returned `COMPLETE` before the validation
guard. Missing, zero and uppercase identities now give `UNKNOWN` after unit
collection, even with a success record. Receipt, worker and manager checks
remain independent. The unit name format and stored stop fields are unchanged.
The claim checks the durable attempt after reading manager properties outside
the writer. The adapter distinguishes local construction failures from explicit
denial and transport uncertainty.

The following run passed 225 cases. Ruff, ty, both pinned Pylint
configurations, Nose and the staged CodeScene check passed. Repeat the
installed witness and full gates independently. When restacking jobs and
foreground work, migrate stop commands to `unit_name` and construct controlled
supervisor observations with the domain enums.

```sh
.venv/bin/python -m pytest -q tests/test_supervision_{processes,replay,state_machine,wheel}.py \
  tests/test_systemd_commands.py tests/test_worker_{entry,supervision}.py \
  tests/test_import_boundaries.py tests/test_ledger_schema.py --tb=short --maxfail=4
```

### M6d private supervision observations

On 29 December 2026 PR #63 remained open at
`d58b9ddaffe09e00b01e7ce117415a2bf8349c0b`, the exact second parent of
`0153298`. Its serializer, publication service, sink port and adapter matched
the integrated files. Python tree `7bca4cf612d16813c14e28da6ad44f310ac20804`
adds 325 net lines against `4bc9fff`. Across M6a to M6d the correction uses 15
non-plan files, 949 net Python lines and 48 guide lines against `f4ab3d2`,
excluding the diagnostic prerequisite. This includes the final formatting of
the M6c guide.

The application owns the reason vocabulary. Two internal start classifications
distinguish non-zero manager exit and invalid receipt from transport loss. All
three remain uncertain. The adapter takes only a directory. Callers bind a
private sink to the service or worker entry. With no sink the ordinary
functions remain silent. The ordinal is bounded and scoped to one job. There
are no metric labels or durable diagnostic receipts. See the developers' guide
for reasons and exit mapping.

The following run passed 305 tests. Ruff, ty, both pinned Pylint
configurations, Nose and the staged CodeScene check passed. The cases exercise
all 15 reasons, including stale inspection with and without a reserved worker.
A raising sink preserved definite denial and uncertain starts on replay without
redispatch. A rejecting sink received no generated path, stdout or stderr
canary and left both process streams empty.

```sh
.venv/bin/python -m pytest -q tests/test_supervision_{processes,replay,state_machine,wheel}.py \
  tests/test_systemd_commands.py tests/test_worker_{entry,supervision}.py \
  tests/test_import_boundaries.py tests/test_ledger_schema.py \
  tests/test_diagnostics{,_bdd,_properties}.py --tb=short --maxfail=4
```

In five separate staged-tree copies of the reporter, substituting the generated
`SERVICE_RESULT` canary for each of the four fields and then the message failed
`test_private_worker_refusal` at its handler assertion. Restored reporter bytes
matched the staged file. The previous combined 2.1.1 witness distinguished
lingering warnings from manager availability. It simulated no logout. Repeat
installed qualification after integration. These tests do not establish it.

### M6e installed wheel on the supervision candidate

On 29 December 2026 a private checkout of staged tree
`23136b3576236cd2e08d90a518eccf5ec16cf7f4` used package tree
`ba69af04ad58f6f0e8018d34a9d95eea5192c934` and lock SHA-256
`8ba0c4abcdd325940dcbaf4c96265c10af4b1e45bf572407e38d342d4ee4954f`. The
installed witness commands above used a new private scratch directory inside
the lease. CPython 3.14.7 loaded wheel SHA-256
`eba3451debad4e7affcaac2d431c97d15873bf75cbaadad162dcf92377d372f6`. All 48
Python modules matched across the source, wheel and isolated install.

Systemd 257 was reachable and degraded. The witness verified delegation,
service type, cgroup and collection mode. Service
`khufu-job-f7ec34f1e657a87a5c8dc6284eee5440816b7f86777554caa534e187b63e134e-a1.service`
retained invocation `9eca41d6c61d45f1a973aff1969e33be` after observer exit
`-15`. The reopened ledger showed success and exit zero for event
`e5e2458d605747199f3dd1f03ce6d991`. Missing and foreign receipts, an empty
manager identity and replacement invocation `6027146f3c07489cbcaf286ccf70b182`
were rejected. The witness exited zero and removed the fixture. The guide's
read-only commands confirmed both service and timer absent and inactive. The
bounded journal query counted three records.

Lingering was enabled before and after the test. This run did not exercise
doctor, change policy, simulate logout or qualify landed parents. The separate
combined doctor evidence above still requires repetition after integration.

The subsequent Vulture repair on the replay tests changed no package,
dependency or witness files. The throwing sink is configured at construction
and the noisy launch checks that the command boundary was awaited once. All 12
replay tests, pinned Vulture, both Pylint configurations, Ruff, ty, Nose and
the staged CodeScene check passed. The complete M6 correction uses 15 non-plan
files, 951 net Python lines and 99 guide lines, excluding the diagnostic
prerequisite.

### M6f definite local refusal and private finalizer diagnostics

On 29 December 2026 the lead authorized up to 260 additional net Python lines
and four additional non-plan files for the two findings on `e29949c`. These
cover the transactional guard, process composition, restart and competing
writer controls, and a real installed rejection test. The changed Python files
add 214 net lines. Across M6 the 15 non-plan files and 1,165 net Python lines
fit the revised ceilings of 26 and 1,260. The guide ceiling remains 220.

The unsupported-path replay test initially reopened an empty history. A ledger
directory may contain spaces even when systemd command construction rejects
them. The diagnostic remains `LOCAL_ARGUMENT`. The writer records `INTERRUPTED`,
`RECONCILING` and `FAILED` together only while the original intent and queued
state still match. No earlier preflight would cover all command construction
failures. No marker occupies a stop field that an older writer could replace. A
concurrent receipt or interruption wins. Unavailable inspection stays uncertain
and a foreign unit still cannot establish ownership. A crash before committing
the rejection still leaves uncertain intent. Do not retry dispatch on that
basis.

The M6e wheel returned 7 without the required stale diagnostic. The new
installed witness uses a separate, bounded second-attempt service to invoke the
private finalizer. Only that process mode owns the existing diagnostics
adapter. Machine streams remain separate. A throwing handler still closes and
preserves exit 7. The witness captured empty standard output and one
`FINALIZER_STALE` event without the generated environment value or private
path. The original worker record survived unchanged.

Python tree `2716e868d37fd249afaddd96f212619a45e262e5` supplied package
`239f00f324c2d032f041ea5a392452b87498a801`. The M6e build and witness commands
on CPython 3.14.7 yielded wheel SHA-256
`0c166ffb8316d7fb38def7078f7a4f500535387770ffa30c04f4b1d1fbf83317`. All 48
installed modules matched. Invocation `ea7508ad5a9e4062b973e75d1113dd94`
survived observer exit `-15`. Finalizer event
`c9132c8b2a204ba18273584852b126eb` recorded success and zero. Replacement
`07e09d3573524d1387e7925da4d70f03` was rejected. Both services and the timer
were absent and inactive afterwards. The fixture was removed. No logout or
lingering policy change occurred.

Against the real manager the installed wheel and a fresh process both returned
`STOPPED` for the same unsupported-path job. Between those reads the M6e wheel
observed `UNKNOWN` for the service and the same failed job history. All three
retained the same intent without an invocation. The later test and guide
changes preserve the package and installed witness. The M6d focused command
passed 310 cases. Pinned Vulture, both Pylint configurations, Ruff, ty, Nose
and staged CodeScene checks passed.

### M6g deterministic coverage of the private witness

Hosted coverage on `fd90e8d` failed at 96.81%. Local `build/check76.xml`
reported 10,197 of 10,534 lines (96.80%). The separate installed check had
exercised the stale finalizer. The ordinary suite had missed its call site and
all executable lines from 207 through 255 of `test_supervision_wheel.py`. The
lead authorized up to 100 more net Python lines above the M6f ceiling for a
deterministic test. The additional test module uses 129 lines, bringing M6 to
1,294 net Python lines in 16 non-plan files against ceilings of 1,360 lines and
26 files. No exclusion or threshold changed.

The controlled test uses a real private ledger and CmdMox to require both
service inspections and the complete isolated finalizer command. It supplies
the first worker and controls the installation and delegation prerequisites.
The negative cases reject an occupied unit before launch, exit zero, machine
output, a leaked environment canary, a missing diagnostic and an incorrect
event. These tests run under `make test`. They cannot qualify a wheel or the
user manager. Keep the M6f installed witness separate.

```sh
uv run --offline --no-sync --with slipcover==1.1.0 python -m slipcover \
  --branch --xml --out build/check76-focused.xml -m pytest -q \
  tests/test_stale_finalizer_witness.py tests/test_supervision_processes.py \
  tests/test_supervision_wheel.py --tb=short
```

On tree `0c8e8c7a7ec3d8c662b32eae4c646478bde0425b` all 23 focused cases passed
with one SlipCover assertion rewriting warning. The witness covered 254 of 256
lines, up by 48. The new module covered 91 of 92 lines. Only the typing imports
and the witness script entry remain uncovered in these two files. Ruff, ty,
both pinned Pylint configurations, Vulture, Nose and staged CodeScene checks
passed. Repeat full coverage and hosted checks on the final head before
crediting the gate.

### M6g verification on 29 December 2026

All nine targets under “Exact validation commands” passed on
`06b588a835721ef8003fb7f571190407b5d47880`, tree
`f07cd62bdc0610b6a77dabc438d78b97a883a5b2`. The test gate passed 1,142 cases
and seven snapshots. The isolated SlipCover run passed the same counts with one
assertion rewriting warning. Its `build/check76.xml` reported 10,338 of 10,626
lines (97.29%). Both hosted checks passed on that head,
[lint-test](https://github.com/leynos/khufu/actions/runs/52475567381) and
[act-validation](https://github.com/leynos/khufu/actions/runs/52475567389). The
package tree still matches M6f. These receipts cover neither later edits nor
the combined doctor and supervision candidate.

### M6h private worker refusal diagnostics

For
[assessment 8178586857](https://github.com/leynos/khufu/pull/76#issuecomment-8178586857),
reuse the private `Diagnostics` lifetime in `khufu.worker._process_exit` for
`run` and `finalize`. Preserve the existing silent library defaults, invalid
command handling, clean service environment, public machine streams and exit
codes. Replace the test expecting no run sink with process controls that prove
closure even on refusal or sink failure. No new logger, option or dependency is
needed. Receipt waiting and manager inspection stay outside the writer.

Run the following focused command and repeat the installed user-service witness
above. Require the exact wheel and delegated real user manager.

```sh
uv run --locked pytest -q --tb=short tests/test_worker_entry.py tests/test_supervision_processes.py \
  tests/test_stale_finalizer_witness.py tests/test_supervision_wheel.py tests/test_import_boundaries.py
```

- Run the installed private module outside its expected cgroup. Expect
  `CGROUP_MISMATCH`. In separate test-owned units use a missing receipt for
  `RECEIPT_DEADLINE` and a conflicting valid receipt for `CLAIM_REFUSED`.
  Require a real property read for the last case. The 16-second receipt wait
  needs a longer test budget than the stale finalizer. Use a 25-second unit
  lifetime and 30-second client deadline for that control alone.
- Require exit 7, empty standard output, one exact bounded event, no canary
  or private path, no acquired claim and unchanged ledger history. Check
  collection and remove only the fixture. The previous wheel should fail
  specifically at missing diagnostics. With a rejecting or throwing sink
  require the same refusal and status. Retain the successful finalizer and the
  separate stale-event control.

Estimate 120 to 180 net Python lines across four to six files including
deterministic command checks. The M6g allowance leaves 66 lines. Review the new
estimate with the lead before implementation.

### M6i proposed durable start evidence after the joined ledger changes

The present writer records a failed job but cannot recover `LOCAL_ARGUMENT`
after restart. The diagnostic publisher offers redacted data to a transient
sink. Acceptance is not persistence. The state-history constraints reserve
evidence for effect outcomes and an effect intent requires a running job. A
local refusal occurs before that state. An unfinalized worker result can be
overwritten. Setting the denial bit would misreport manager action and change
older retention decisions. Do not repurpose those fields or infer a cause from
an old failed history.

Use a separate linked 2.2.4 follow-up. The examined stack adds controls in
version 5 (`a64abae`), images in 6 (`dc92a52`), execution modes in 7
(`54fdac5`) and plan bodies in 8 (`f817ef4`). Preserve the next two migration
slots for creation and readiness, then target refusal. Sequence local start
evidence after those changes unless a separate review accepts a shared typed
refusal record. Confirm the exact joined declarations before assigning any new
version. The follow-up requires a revision of the no-schema tolerance. The
version 4 supervisor remains compatible with its dependants. The earlier
failure transition alone does not satisfy the evidence requirement.

- Extend the existing ledger and worker port with one typed, insert-only
  local start refusal per job and attempt. Use a strict table referencing the
  existing worker key and a closed reason constrained to `LOCAL_ARGUMENT`. Keep
  the existing manager-denial representation. Do not store paths, exception
  text, process output, identity substitutes or finalizer events.
- Inside the existing writer recheck queued state and exact untouched intent,
  then insert the receipt and all three legal transitions atomically. Reject
  replacement by an invocation or stop. On replay read the typed evidence
  without dispatch. Old failures without a receipt retain an unknown cause.
  Keep foreign-unit, stale-inspection and conservative pruning checks intact.
- Test an interrupted write between the receipt and transition sequence,
  duplicate and conflicting writes, a concurrent claim, unavailable manager,
  genuine denial and lost reply. Require rollback without partial evidence.
  Reopen from another process with diagnostics disabled. Remove the insert in
  an isolated copy and require failure at the recovered reason assertion.
- Exercise fresh creation and migration from each supported predecessor,
  preserving worker, control, image, mode and plan rows. Refuse mismatched
  declarations before writing. Older readers must reject the new schema without
  mutation. Restore a verified pre-upgrade backup for rollback.
- Use the installed 2.2.5 command on the same failed job under an isolated
  `XDG_STATE_HOME`. Submit with an unsupported private path and prove that no
  manager launch occurs. Set `job` to the wire identifier recovered by looking
  up the original submission key. `khufu jobs get "$job" --json` must succeed
  and show failure. `khufu jobs get "$job" --wait --json` must return 7 with
  `JOB_FAILED` and a single bounded error envelope. The internal
  `Verdict.STOPPED` is not a process exit code. This check can run before the
  schema follow-up and must be repeated against its wheel.

Estimate 220 to 350 net Python lines across eight to twelve files for the
ledger change, replay checks, migration matrix and command evidence. Recount on
the selected integration base. Run all nine gates and isolated coverage on each
resulting candidate. Repeat installed qualification with the landed doctor and
supervision changes, keeping logout outside the evidence.

### M6h reviewed limits and acceptance

The lead authorizes 180 additional net Python lines and up to six additional
files for the private diagnostic change and its controls. This raises the M6
ceilings to 1,540 lines and 32 non-plan files. Recount against the same base.
Keep the existing guide limit and defer M6i to a separate storage increment.

Prove the manager returned active properties for the actual invocation. Vary
only the persisted receipt. Require a matching control to acquire the claim
even though both paths exit 7. Isolate refusal units from finalizer writes or
compare history before finalization. Inspect the private worker's stderr
directly, excluding wrapper output. For the later durable record, verify worker
disposal and pruning before selecting a foreign key.

### M6h implementation evidence on 29 December 2026

On `893250d` the process test saw no sink call. The preceding M6f wheel failed
all three installed refusal controls specifically at the missing diagnostic
assertion. Its matching control still acquired the claim. The revised process
opens the same private handler for either recognized operation and closes it
even on refusal. An injected rejecting handler preserved exit 7. The focused
command above passed 128 cases. Ruff, ty, both pinned Pylint configurations,
Vulture, Nose and staged CodeScene checks passed.

Python tree `7f3c29c46655c8c1da914558ec3dfcae421a580e` supplied package
`9f9916187ef38180e94d44f77c494043d4569216`. The M6e build commands with a fresh
private scratch directory on CPython 3.14.7 yielded wheel SHA-256
`25ecdd8bfe33b35d43981f906b9d36b7fe05370741efa01dbc96fa4601b6c427`. All 48
installed modules matched. Run both manual controls against that installation.

```sh
"$b/.venv/bin/python" -I tests/test_worker_refusals.py "$scratch"
"$b/.venv/bin/python" -I tests/test_supervision_wheel.py "$scratch"
```

Four separate units ran the installed module without a finalizer. The cgroup
control used a different attempt in the unit name. The other three required
active properties and a valid manager invocation before varying the receipt.
Only the matching receipt produced `RUNNING`. All four exited 7 with empty
standard output. The three refusals each emitted one exact bounded diagnostic
without the canary or private directory. The matching claim emitted none. The
test read files attached to the worker streams, independently of wrapper output.

Invocation `75318bb089ab4fe4963467b051beb63c` survived observer exit `-15`.
Finalizer event `512e5579ee5c48a4bed97fef331d3226` recorded success and zero.
Replacement `492275a527a748818e04a15acd562bca` was rejected. The separate stale
finalizer exited 7 with its diagnostic. All six service names and the timer
were absent and inactive afterwards. Private fixtures were removed. Lingering
remained enabled. No logout or doctor qualification occurred.

M6h adds 178 net Python lines in three Python files and updates the existing
guide. Across M6 the 17 non-plan files and 1,472 net Python lines remain within
the reviewed limits, excluding the diagnostic prerequisite. M6i is unchanged
and remains separate.

### Integrate command, diagnostics and submission updates

Merge `ccb2492` into `4184eb4`. The joined base includes #63 at `453de91`, #61
at `8b2c6df` and #75 at `82d7b39`. The zero-context patch ID for `khufu` and
`tests` remains `0cbfec25abfcd2a940967f68c738d859247b691b`. Repeat all nine
gates. The earlier real systemd receipts apply to their respective wheels. Keep
local rejection evidence in the separate M6i branch.

Local gates on `2f39cd1f` passed, including 1,276 tests and seven snapshots
with one worker. The formatter updated this plan.

The published revision `5c19502` differs from the local gate tree only in this
plan. Its package tree is `272c8ae72b59bda8b0e0b4672a55db53bdb9b8f6` and its
test tree is `bb8f1d9643333df7941578060238b62410aaf21d`.
[CI](https://github.com/leynos/khufu/actions/runs/52529021870) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52529021802)
passed. The M6i branch at `2e81875` separately records local refusal,
absent-manager replay and installed observer evidence. Its version 11 storage
depends on intervening migrations and is outside this revision.

### Cross-version observer handover

With CPython 3.14.7, the installed worker from `515ec07` matched 49 files. Its
wheel SHA-256 was
`176f6d26b223a509b16f2f3574e5f087aaca0de2052040a38999a98ec0892826`. The
[recovery procedure](https://github.com/leynos/khufu/blob/62dae35/docs/execplans/roadmap-2.2.5.md)
on the downstream branch at `62dae35` records the other wheel and checks. The
version 5 observers refused version 4 before migration. Migration preserved the
worker, job and history. Timeout left the queued job unchanged. Explicit
cancellation produced `JOB_CANCELLED`. No dispatch occurred. Both isolated
environments and private state were removed. This does not qualify the later
v11 writer.

### Integrate the schema snapshot repair

The merge of `911c17e` into `2993b9b` produced implementation tree
`6b7d4c20e5869589bb75e0c9b7e8906b425e8226`. Preserve the parent's read snapshot
and borrowed transaction handling around the worker branch's version-specific
declarations. The competing migration test now requires an independent
connection to see version 4 before the original opener checks the declarations.
The version 1 rollback diagnostic also uses the current schema version.

The first command passed ten cases. The second passed 146 in a private export,
including the version 2 dispatch upgrade and version 3 worker finalization and
reopen checks.

```sh
uv run --locked --no-sync pytest -q tests/test_job_migration.py tests/test_job_state_machine_hypothesis.py
python -m pytest -q -k 'migration or upgrade or worker or ledger'
```

In that export, bypassing snapshot acquisition made both reader and writer
cases of `tests/test_job_migration.py::test_snapshot` fail. Restoring the
source passed both. Repeat the full gates and retain the prior published head
if integration fails. These checks do not qualify a live manager.

### Worker schema snapshot verification

The following sequential commands each exited 0 on the candidate with index tree
`580c640181e98b5bd16aaed247dbb27e2caa2b33`. The test suite passed 1,292 cases
and seven snapshots with one worker.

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
`caf5bf09c48ba96b9a7a7f070c57d69fc78d5070` at
`5cb7ab45e656d3530dbd2030db96ec10047b70fa`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52582212232) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52582212343)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.
