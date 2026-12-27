# 2.2.5. Coordinate environments and expose job observers

Status: APPROVED. This task serializes mutations per environment and adds the
`jobs get`, `list`, `cancel`, `resume`, and `prune` commands. Success is
observable when two processes cannot mutate one environment at once, waiting
observers do not own execution, and job operations preserve durable state and
never delete clusters as a side effect of pruning.

## Scope and dependencies

Roadmap task 2.2.5 depends on 2.2.4. Follow design §§9, 11.5, 11.6, and 14. The
worker holds an operating-system-backed per-environment mutation lock for the
entire state-sensitive validation run. Read-only observation does not take this
lock. Builds over immutable snapshots may run outside it.

The job command tree must use the shared descriptor registry, generated
Cyclopts parser, stable response envelope, bounded JSON contract, and profile
value provenance established by PR #67 (roadmap 1.4.4) and PR #70 (roadmap
1.4.5). They may be merged or included as verified exact ancestors in the
task's PR stack. Verify their head revisions, stack order, and merge bases
before implementation. PR #67 exposes command metadata and workflow
instructions through the installed dispatcher, but has no execution. PR #70
persists profiles and reports provenance through that response boundary. Do not
fork their parser, writer, or profile resolution. A draft ExecPlan does not
satisfy the dependency. Land the independent service and lock work on the
verified supervision base first. Integrate both reviewed command predecessors
in the task base before exposing their command surface. Keep the PR in draft
until the full installed interface is verified.

Build on typed ledger records, job transitions, scoped submission, and systemd
supervision from 2.2.1 through 2.2.4. Preserve one execution engine. Do not add
a daemon, direct command execution path, arbitrary shell, or test-double plugin
surface.

## Contracts and state invariants

- One environment has at most one holder of its mutation lock. The lock
  identity is the environment's verified ledger identity, not a display name or
  directory basename. The worker acquires the OS-backed lock after its systemd
  unit identity is verified and before its first effect. Acquisition is
  process-safe, bounded, and released after normal exit, exception, signal, and
  process death.
- Lock contention and observer deadline expiry are separate outcomes. A
  mutation that cannot acquire the environment lock within its finite
  acquisition deadline returns conflict exit `5` with a stable retryable
  diagnostic and no effect. Exit `9` means only that a `jobs get --wait`
  observer's `--wait-timeout` expired. Read-only `jobs get` and `jobs list`
  never wait for or acquire the mutation lock.
- Plain `jobs get` succeeds when it retrieves a job, even when that job has a
  failed terminal state. `jobs get --wait` propagates the job's terminal
  outcome. A finite `--wait-timeout` applies only to the observer and returns
  exit code `9` while the worker and job continue. Observer SIGINT is
  independent and returns `130`; it also leaves the worker running.
- `jobs list` is bounded, stable, and filterable. Pagination and ordering use
  persisted sequence or stable identifiers, never map iteration order.
- `jobs cancel` branches on the observed state and unit identity. A queued job
  with verified proof that its worker has not started may transition directly to
  `cancelled`. An unconfirmed start first reconciles the recorded unit
  identity. A live matching worker gets a durable cancellation request and
  bounded stop grace period before reconciliation. A lost unit is reconciled
  from ledger intent and outcome records. Cancellation never writes `cancelled`
  while an external effect intent remains unresolved. It preserves
  `interrupted` or becomes `indeterminate` until observation resolves that
  intent. Cancellation races with completion, unit replacement, or resume are
  serialized by attempt and invocation identity. Cancellation cannot stop a
  replacement attempt or overwrite a completed terminal result. Cancellation is
  not rollback, and terminal results distinguish cancellation from cleanup
  success or failure.
- `jobs resume` reopens the durable job and asks the state machine and
  observers to classify unresolved intents before any replay. It never retries
  solely because the worker or client disappeared. Incompatible, stale, or
  ambiguous state is refused or marked `indeterminate` as defined by the domain
  state machine.
- `jobs prune` removes only eligible terminal job records and artefacts
  selected by explicit retention rules. It retains idempotency-key records so
  an old key cannot create a duplicate job after pruning. Shared plan,
  inventory, and artefact references remain while any retained job or
  environment uses them. It never deletes clusters, resources, or a
  live/uncertain job. Orphan candidates are reported and are never adopted or
  deleted by pruning.
- Every command uses the stable shared machine envelope and exit taxonomy.
  Non-TTY JSON has no prompts, ANSI escapes, or incidental child output. Secret
  canaries do not appear in command responses, events, or logs.

The lock model is a partial map from environment identity to one process owner.
The job model remains the 2.2.2 transition function over ledger history. Prove
by induction that acquisition cannot grant two owners, and that releasing or
process death eventually makes the lock acquirable within the bounded wait
policy. Prove for each command that rejected inputs and read-only operations
leave mutation history unchanged. Use cross-process tests against the real OS
lock and SQLite ledger, Hypothesis state machines for job command sequences,
and fault injection for lock and worker lifecycle boundaries. No formal solver
is warranted for these OS and persistence integration obligations.

## Acceptance criteria

- Two independent processes submitting mutations against the same environment
  serialize. A second environment proceeds independently. Read-only observers
  can inspect state while the lock is held.
- Lock ownership survives only with its owning process. A killed holder does
  not leave a permanent lock. Mutation lock acquisition timeout returns conflict
  `5` with a retryable diagnostic and no worker effect. Observer
  `--wait-timeout` returns `9`, and observer SIGINT returns `130`; both leave
  the worker running. Negative controls distinguish these outcomes.
- An installed CLI `jobs get --wait-timeout` test proves exit `9` while the
  supervised worker remains alive and later completes. This test terminates
  only the observer and checks the final state through a new process.
- Plain `jobs get` returns exit `0` for a retrieved failed job.
  `jobs get --wait` propagates the job's terminal outcome. SIGINT and
  `--wait-timeout` remain independent observer controls and neither cancels the
  worker.
- Cancellation tests cover queued, unconfirmed start, live matching worker,
  lost worker, already terminal, and repeated cancellation. Race cancellation
  with completion, unit replacement, and resume. Queued cancellation requires
  verified proof the worker did not start. No case reaches `cancelled` with
  unresolved intent. Only the matching attempt and invocation may be stopped,
  and cancellation cannot overwrite a completed result.
- Resume tests cover unresolved intent before/after effect, stale plan or
  target identity, absent external resource, completed external effect, and
  ambiguous observation. A missing observer result never authorizes blind retry.
- Prune tests prove eligible terminal rows and selected artefacts can be
  removed, while active, interrupted, uncertain, foreign, and non-terminal rows
  remain. Idempotency-key records remain so old keys cannot create duplicate
  jobs. Shared plans, inventories, and artefacts remain while any retained
  record references them. A generated cluster sentinel remains present through
  every prune case.
- Hypothesis coverage assertions reach every job state class and each command
  outcome class, including conflicts, lock busy, observer timeout,
  cancellation, resume reconciliation results, and prune refusal. Every
  rejected transition leaves persisted history unchanged.
- Installed-wheel tests exercise command descriptors, response schema, bounded
  output, exit codes, pagination, and actual profile-derived configuration
  through the shared console and writer from PRs #67 and #70.
- All command examples pass against the installed candidate. No production
  cluster or production application is used for acceptance.

## Non-goals

This task does not add GitOps, a web API, a Khufu-owned daemon, foreground
execution, Flux, arbitrary command execution, automatic orphan adoption, or
cluster deletion through pruning. It does not weaken unit identity or target
verification. It does not change accepted ADRs or add a new public output
protocol.

## Milestones

### M1. Confirm dependency integration and map existing contracts

Verify PR #67 and #70 are merged or included as exact, verified stack
ancestors. Record their SHAs and inspect the shared command descriptors,
dispatcher, response writer, profile provenance model, storage port, job state
machine, and systemd supervision boundary through CodeGraph. Map each job
command to existing application services and typed Cuprum effects. Identify the
lock primitive and location from design §11.6, and confirm the ledger's
canonical environment identity. Escalate a concrete missing contract instead of
duplicating a descriptor, writer, parser, or worker path.

Acceptance: a command/port/effect table records all five commands, their
read/write behaviour, allowed state transitions, exit codes, response schema,
and predecessor ownership.

### M2. Add red lock and observer tests

Use separate processes and a test-owned IPC barrier to test same-environment
serialization, independent-environment progress, observer access, release on
normal exit, and release after process death. Add installed command tests for
read-only get/list, failed-job get semantics, wait result propagation, wait
timeout `9`, and SIGINT `130`. Use a finite held worker fixture, not a fake
service result, for the later installed acceptance milestone. Test that
mutation lock contention maps to conflict `5` and cannot be mistaken for either
observer outcome.

Acceptance: negative controls fail if the lock is per-process only, observers
take the mutation lock, observer SIGINT or timeout cancels a worker, mutation
contention is mapped to observer exit `9`, or process death leaves a stale
lock. Tests assert unit identity verification precedes lock acquisition and
lock acquisition precedes the first effect.

### M3. Add red cancel, resume, and prune state tests

Test each command over every applicable domain state and boundary. Inject
failure before and after the systemd cancellation request and each
reconciliation record. Race cancellation against successful completion,
replacement attempt creation, and resume. Assert queued, unconfirmed, live, and
lost-worker paths separately. Prove cancellation never reaches terminal
`cancelled` while an intent is unresolved. For pruning, create terminal,
active, interrupted, uncertain, and foreign fixtures plus a real sentinel
representing an external cluster. Prove idempotency records and shared
references are retained and only policy-eligible terminal rows are selected.
The sentinel must remain untouched. Add Hypothesis rules for command/state
sequences and coverage assertions for all state and result classes.

Acceptance: negative controls detect stopping a mismatched unit, blindly
replaying an unresolved effect, pruning a non-terminal record, or deleting a
cluster sentinel.

### M4. Implement lock and application command services

Implement the OS-backed per-environment lock adapter and application
operations. Keep state transitions in the pure domain and systemd interactions
in typed Cuprum adapters. Use the shared descriptor registry, console, response
writer, and profile provenance from the integrated predecessor branches. Ensure
`wait-timeout` bounds only observation and returns `9`. Keep pruning limited to
records and artefacts permitted by the design.

Acceptance: all focused tests pass and command execution follows the existing
dependency direction without a second path.

### M5. Verify installed consumer and real host boundaries

Build and install the exact wheel in a clean CPython 3.14 environment. Run
bounded command contract tests and the real-user-systemd observer/worker
witness. Exercise lock serialization with two separate processes and the same
installed candidate. Use Episodic and Ghillie installed contract fixtures to
prove profile provenance and command response shape without deploying an
application. Record candidate digest and consumer revisions.

Acceptance: observer timeout does not stop the worker, mutation serialization
holds, read-only access remains available, pruning leaves the cluster sentinel
untouched, and installed commands satisfy schemas and exit contracts.

### M6. Run repository gates and update documentation

Update user and developer guides for job commands, wait semantics, lock
behaviour, cancellation and prune safety. Test all published examples against
the installed candidate. Run the full repository gates in sequence.

Acceptance: docs match the implemented descriptors and installed examples, and
all required gates pass.

## Exact validation commands

Run from the Khufu repository root using the locked CPython 3.14 environment.
Capture output under `/tmp` and retain each exit status.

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

Focused tests added in M2 through M5 should use the existing test layout. The
following names identify responsibilities and can be adapted to colocated
modules without weakening coverage.

```sh
uv run --locked pytest -q tests/test_environment_mutation_lock.py
uv run --locked pytest -q tests/test_jobs_commands.py
uv run --locked pytest -q tests/test_jobs_stateful.py
uv run --locked pytest -q tests/test_jobs_wheel.py
```

The host integration test must report blocked if the actual user systemd
manager or required delegation is unavailable. It cannot pass by skip or by
replacing the worker with a mock. Every barrier, lock wait, observer deadline,
worker shutdown, and cleanup step has a finite timeout. Record wheel digest,
systemd version, consumer SHAs, assertions, and teardown result without
recording credentials.

## Failure handling and rollback

If the lock backend is unavailable or the filesystem cannot provide the
accepted cross-process semantics, fail before starting a worker. Do not
substitute a process-local mutex. If a lock holder is stale, use the
OS-reported ownership state and bounded recovery; never unlink a lock solely
because its timestamp looks old.

If cancel cannot verify unit identity, do not signal it. Record the request and
report an orphan or indeterminate condition. If resume cannot determine whether
an external effect occurred, preserve the intent and require reconciliation
rather than replay. If prune selection is ambiguous, keep the record and report
why it was retained.

Rollback of this code must preserve job, step, intent, outcome, and ownership
history. Do not remove active jobs or clusters. Any schema change is a separate
reviewed forward migration with process-reopen evidence.

## Completion record

Update this draft during execution with exact predecessor #67 and #70
integration SHAs, task base and head, wheel digest, user-systemd witness,
cross-process lock results, state-machine coverage, consumer fixture revisions,
gate outcomes, and remaining limitations. Never include secret values or
unbounded logs.

## Progress and decision log

- [x] 2026-12-27. Reviewed the supervision candidate
  `7e5833d9b223d3ec421055871d2dca4a81cf9abc` in PR #76. The installed service
  retained its verified invocation after observer termination. The 704-test
  local run passed. Formal review remains open.
- [x] Incorporated independent planning and design review. Retain
  idempotency records after pruning, separate observer expiry from lock
  contention and verify attempt ownership before signalling.
- [ ] Complete the service, control and integration milestones above.

Keep the command integration based on the verified stack. The first checkpoint
may exercise locks, state transitions and process boundaries without the CLI.
This does not satisfy command or consumer acceptance.

### Service checkpoint on planning revision 6eb96bb

The version 4 control migration, private environment lock, independent observer
and lifecycle services have focused coverage. A spawned holder prevented a
competing reservation and released the lock on process death. A second
environment remained available. A disposable process received SIGTERM through
its pinned descriptor only after the second identity check. The manager reply
tests used CmdMox. Real manager qualification is pending.

Two in-memory negative controls failed as intended. Disabling lock reservation
made the independent observer test detect an unprotected worker. Ignoring
unresolved effects produced a false cancelled state and failed the intent
assertion. The queued cancellation test also caught an unclaimed attempt
reaching the stop callback. Unclaimed workers now consult the durable marker
when claiming the job.

Command wiring, installed wheel and consumer evidence remain open. Resume
establishes the reconciliation barrier only. The effect owner still has to
observe each uncertain result before allowing any replay.

The focused ledger, job, submission, supervision, import boundary and lock run
passed 217 tests. After simplifying the stop guard, the 18 stop and control
tests passed again. Focused Ruff, ty, Pylint, DF12, interrogate and Vulture
checks passed. Full candidate gates remain pending.
