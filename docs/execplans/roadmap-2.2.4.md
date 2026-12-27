# 2.2.4. Supervise durable workers with systemd user services

Status: APPROVED. This task lets a committed job continue when its invoking
process exits. Success is observable when an isolated installed Khufu worker
runs in a transient systemd user service, a separate observer can disconnect,
and restart reconciliation never invents or adopts an unowned worker.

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
  documented warning without repair. A reachable manager that denies start is
  tested after commit and yields the legal interruption/reconciliation path to
  failed with exit code `7`.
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

Run the focused tests added during M2 and M3, adapting paths to the established
test layout while preserving separate unit, Cuprum, and state-machine cases.

```sh
uv run --locked pytest -q tests/test_worker_supervision.py
uv run --locked pytest -q tests/test_systemd_commands.py
uv run --locked pytest -q tests/test_supervision_state_machine.py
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
