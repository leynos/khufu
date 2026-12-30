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
  diagnostic and no effect. Under design §10.3, exit `9` covers both retryable
  observer expiry (`WAIT_TIMEOUT`) and a job that reached its own terminal
  deadline (`JOB_TIMED_OUT`). Read-only `jobs get` and `jobs list` never wait
  for or acquire the mutation lock.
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

### Integrated job controls

Replayed the CLI patch on the merge of
`2605339f97a7b9d7dce0a26b45fb79b3622d8cfc` and
`89329e543c5efa58f5a8c2ed5d2a46dfdb5e3cc2`. The latter incorporates the
independent start receipt and version 4 worker event migration. The control
migration now advances version 4 to version 5. The earlier service-only
checkpoint's version number is superseded.

| Command       | Store and effects                                   | Outcome                                            | Response             |
| ------------- | --------------------------------------------------- | -------------------------------------------------- | -------------------- |
| `jobs list`   | Read-only indexed environment filter and cursor     | 0, invalid 2, stale 5                              | `jobs.list.result`   |
| `jobs get`    | Read-only history and independent wait              | Plain 0, missing 4, wait 5, 7, 9 or 10, SIGINT 130 | `jobs.get.result`    |
| `jobs cancel` | Durable request, verified stop and loss observation | 0 or unconfirmed 10                                | `jobs.cancel.result` |
| `jobs resume` | Lock, plan and scoped key, effect observations      | 0, conflict 5, failure on wait 7, unresolved 10    | `jobs.resume.result` |
| `jobs prune`  | One explicit terminal job, retain orphan candidates | 0, refusal 6 or inspection failure 10              | `jobs.prune.result`  |

Assessment 8175435202 prompted the transition and ownership matrix below.
Integration base `880e050` includes the supervision, profile, context and
protocol predecessors at `4862e97`, `23e441f`, `f4478fe` and `c29894f`. These
are reviewed branch inputs. Landed-parent qualification remains open.

| Operation    | Allowed changes                                                                                                                                          | Owner and checks                                                                                                                    |
| ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| List and get | None, including on wait timeout or observer interruption                                                                                                 | Task 2.2.1 owns ledger reads. Task 2.2.2 supplies the history projection.                                                           |
| Cancel       | Queued or running to cancelled on verified stop with resolved effects, or interrupted with unresolved effects. A pending stop keeps the request durable. | Task 2.2.4 owns invocation and finalizer evidence. Task 2.2.5 rechecks the attempt and prior state.                                 |
| Resume       | Interrupted to reconciling, then failed on definitive failure or indeterminate without sufficient evidence. A reconciling job can resume observation.    | Task 2.2.3 owns submission identity. Task 2.2.5 checks the frozen plan, recovery key and worker loss before recording observations. |
| Prune        | No execution transition. Retain the identity and mark selected terminal detail pruned only after resolving effects and releasing the worker.             | Task 2.2.5 owns retention. An unsafe selector or retained worker refuses with 6. Failed inspection returns 10 without deletion.     |

The registry and shared protocol still own parsing, paging, envelopes and
stream selection. The control integration reuses the observation port from the
supervision predecessor. A missing ledger is never initialized by a read. The
empty prune example remains a deliberate refusal. Without an explicit selector
no retention period can be inferred.

The focused integrated run passed 625 tests and six snapshots. This includes
the job observer behaviour scenario and rejection of key reuse across jobs. The
installed wheel was built from candidate tree
`16a217fe73efe3c9948443e4e10ee28d8ad09e64` with SHA-256
`26fdb5b399d35d2a6f66ee2953deb8000919d0c8c22850fd4ad17d525982eb52`. Using
CPython 3.14.7 and user systemd 257, the observer expired with 9 and a separate
observer received SIGINT and exited with 130. Both checks saw invocation
`1d378afe8a274f7aa9d26c6a9ca499c2` active. After releasing the lock holder, a
fresh process retrieved success and the unit was collected. The installed
console also listed the job, resolved a profile-derived budget, preserved
success on late cancellation, refused implicit pruning and confirmed the
explicit tombstone. The witness removed its temporary state.

Run the following with `scratch` set to the private lease. The installed
fixture modules are test-only and are copied outside the production wheel.

```bash
set -eo pipefail
b="$(mktemp -d "$scratch/jobs225.XXXXXXXX")"
uv build --offline --wheel --out-dir "$b"
uv venv --python 3.14 "$b/.venv"
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --offline --locked --no-dev --no-build --no-install-project
uv pip install --offline --no-deps --python "$b/.venv/bin/python" "$b"/*.whl
sha256sum "$b"/*.whl
fixtures="$b/.venv/lib/python3.14/site-packages/tests"
mkdir "$fixtures"
touch "$fixtures/__init__.py"
cp tests/test_{supervision_wheel,supervision_barrier,jobs_barrier}.py "$fixtures/"
"$b/.venv/bin/python" -I tests/test_jobs_wheel.py "$b"
```

This qualification covers a finite barrier, without a consumer deployment. No
uncertain external effect is replayed. Keep the roadmap open for real consumer
execution, outstanding recovery evidence and full candidate gates.

A subsequent deterministic manager test used the same observer harness with
separate console processes. The focused SlipCover run passed 29 tests. The
private manager substitute belongs only to that test. The installed witness
above used the real manager. Focused Ruff, ty, Pylint, DF12, interrogate,
Vulture and duplication checks passed.

### Live cancellation and installed consumer controls

Both installed candidates below exercised the pinned consumer archives. The
first wheel was the `26fdb5` candidate recorded above. After the dead-code gate
reported seven unused mixin methods, `SQLiteReader` took direct ownership of
the job queries. The transactional writer now explicitly delegates cancellation
and pruning to `control_records`. The repaired candidate tree
`f29eb9bb88c4cb0c56df0f22a977aaf196c1e219` produced wheel SHA-256
`d1343c9bab45e0b7da3c3469efa8ae2d904ba18e0d5a5a76600eb431900a3ad7`. The
installed observer witness above was repeated with that wheel. Invocation
`36f24d6a45a941d0834a357415e3104d` remained active after both 9 and 130. The
released job succeeded and the unit was collected.

| Archive  | Revision                                   | Contract SHA-256                                                   |
| -------- | ------------------------------------------ | ------------------------------------------------------------------ |
| Episodic | `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` | `e024a7ca58adfe550f9e34bdd368a2b8b23a7a0410151573fe88e64112ab70aa` |
| Ghillie  | `bbdfa6177783d620ec905c1f3171669bdb07c6a1` | `957f560095fc4af35fe84e2537493576f77d147fc694b7872c2aca71d59fa08f` |

The probes supplied each fixture contract as the discovery input. The installed
checkout adapter verified the referenced files against the actual archive. The
frozen input included the Dockerfile, chart and values digests. Episodic
required `existingSecretName`, `DATABASE_URL` and the
`series-profile-create-read` declaration. Ghillie required
`secrets.existingSecretName`, `GHILLIE_DATABASE_URL` and the
`deterministic-report` declaration. Both used the asynchronous PostgreSQL
codec. The declared checks were inspected only. These probes exercised no
application operation, cluster, platform lock, image or release adoption.

The live probes started a finite worker and a disposable child. They checked
the actual child control group and opened a Linux process file descriptor
before cancellation. The first fixture attempt failed readiness because the
synchronous worker entry ran inside an event loop. Moving entry before the loop
fixed the fixture. The bounded finalizer and cleanup checks then passed.

| Wheel prefix | Consumer | Systemd invocation                 | Finalizer event                    |
| ------------ | -------- | ---------------------------------- | ---------------------------------- |
| `26fdb5`     | Episodic | `05773cbb7eec491cb9ec80261ce3b394` | `69bab5a454bd4c3b8a372590d2d03ff8` |
| `26fdb5`     | Ghillie  | `67cb28a7c20046f48877e99b2d834268` | `9f695c2724864afeb3ab11b77f0a3b49` |
| `d1343c`     | Episodic | `31eae24429b6420fae2612fdeedd9877` | `792f805e576b46bfb5b9cfab52458cd3` |
| `d1343c`     | Ghillie  | `6f246f76231b4f3a9334491221bbbae5` | `702e3cb4c8f34d96866bd07a99604016` |

Every run verified listing and retrieval of the running job, observer expiry 9,
live prune refusal 6 and recovery lock conflict 5. Live cancellation returned
0. The child's pinned descriptor confirmed exit and the service recorded
`TERM`. Plain retrieval reported cancelled with 0 and a waiting read returned
7. Repeated cancellation preserved the outcome. The lock was available again
and pruning led to a missing-job response with 4. A repeated submission
retained the original key and job. The manager collected the unit and the probe
removed the test module and temporary ledger.

While the lease is active, each directory holds the scripts, both receipts and
`SHA256SUMS`. Replaying a probe creates fresh invocation and event IDs.

```bash
bash "$scratch/controls225-26fdb5/run.sh"
bash "$scratch/controls225-d1343c/run.sh"
```

### Requalification after the command context integration

Applying the parent delta through `720e082f193ef64c613ccf73e0f160d5f961597b`
produced candidate tree `dd251c0b5c6250c8b7672d47352f1426c114866b`. Reversing
the delta in an independent index reproduced the original staged tree. The
installed wheel had SHA-256
`bd3a4f683b3787faf99a90e24c4b636b0035ac3cd5e2c479a377a6db13ece87b`. The
observer timed out with exit 9 and its replacement exited 130 on interrupt.
Invocation `8c69a13e676848c8a4e03f539109d055` stayed active through both
events, succeeded and was collected. The same pinned consumer fixtures passed
the live cancellation checks above for Episodic
(`a7c0b9de60744befae4c59d09a166716`) and Ghillie
(`057a79d9af72406aaa3e09d5fbff301b`). Both checks confirmed descendant exit,
lock release, retention and pruning. These checks exercised job control only.
The leased receipts and checksums are in `controls225-bd3a4f`.

### Requalification after the contract and supervision changes

Parent `f6c0a8a5554103c1e698a6ed3b13a4a994f85140` and the existing job changes
produced tree `337621d18533dfa8b734da4b935d965a9fc0e71b`. Reversing the parent
delta reproduced the saved tree before integration. The fresh installed wheel
had SHA-256 `92d5477b0fbcd778392a353f53f7b4705903226ba2f1ba2447f818ec592f7b7c`.
The timeout and interrupted observer left invocation
`b0956eb917b646148025dcfaaabbb898` active until successful completion and
collection. The two pinned fixtures passed the live cancellation checks again.
Episodic used invocation `40977cac73ef40738eb1630a8f7a1f7e` and Ghillie used
`abce7b6f1f9d44538cfa5e8717512ab3`. Both descendants exited, both locks were
released and both completed jobs were pruned. The checksummed receipts are in
`controls225-92d547` in the lease. Neither application was deployed.

The updated qualification tests exercise private state removal on success and
failure and require the harness to reap a live observer when attachment fails.
The installed protocol probe now checks two distinct job identities across
successive pages. Repeating the first identity on the second page made the
probe reject qualification. The focused contract and supervision run passed 196
cases and the protocol wheel run passed 13. Overall coverage still requires a
full candidate run.

### Code health review and cancellation race

The first published head `00f422fa2ceeed4797946e589081db5f0907b44a` passed
1,170 tests with 97.0183% SlipCover coverage. CodeScene still identified
complexity in six files. Split mount validation, schema selection, worker
reservation and receipt matching, stop signalling, and cancellation settlement
into local functions. These retain the existing transaction boundaries and
public protocol. A new interleaving test cancels through an independent ledger
connection after a fresh receipt, then resumes the original dispatch. It
requires zero starts, no worker row and a durable cancelled state.

The repaired runtime tree `29640a1b263227f7c9fc240ae5287495d8d1edaa` passed 198
focused tests. The new race case subsequently passed in a 15-test supervision
run. Each affected runtime file scored 10.00. The comparison with
`cs delta f6c0a8a` reported no issues, including the new test.

The installed wheel had SHA-256
`09219742401d9b37954c089df2aedad39f60c0307b1756f5b6003f37881ec0d2`. The
isolated protocol and jobs probes passed. Invocation
`ebb9d296717f4f0a91d18111febd5465` survived observer exits 9 and 130 and
finished successfully. The pinned Episodic and Ghillie fixtures passed live
cancellation and descendant teardown under invocations
`79d606a16a9143f3a39f55ba5226cf1b` and `1c0dced50b4d4d4abb6002d698e09d97`,
respectively. Both repeated cancellations preserved the terminal outcome and
pruning removed the selected job. Checksummed receipts are in the leased
`controls225-092197` directory. This evidence covers supervised job control
without deploying either application.

### Assessment 8127489201 and dependency boundary

The nine gates at `1722f328ac1cb7ed7df007c45c89be30fa0c9dd0` passed with 1,171
tests and eight snapshots. The audit excluded the unpublished project. Hosted
[CI](https://github.com/leynos/khufu/actions/runs/52152103261) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52152103251)
passed on this head. Neither run includes the subsequent changes.

The assessed base was `f6c0a8a5554103c1e698a6ed3b13a4a994f85140`. A fresh
`git merge-base --is-ancestor` check returned 1 for the following heads against
the assessed head. Restack and requalify before marking the task complete.

- PR 67, command registry and agent metadata,
  `5ab3ce142409e43203a726c57c430572a458ba79`.
- PR 70, profile resolution and deadlines,
  `d7485437177525e6f8d270e5e1d68de2c46fe4a8`.
- PR 76, worker receipt and finalizer reconciliation,
  `296267268d8f359808d02226bdbd09bcc2a08585`.

The production worker now enters the verified mutation context after claim. The
second worker in the installed probe uses the production module without an
entry override. The first is a controlled barrier, so the second must report
conflict before any operation. Without an operation registered by the
application slices, an uncontended worker still fails closed with exit 7.

### Recovery rules and induction argument

For each environment the initial set of holders is empty. The only acquisition
step uses exclusive non-blocking file locking on a validated private inode. A
successful acquisition requires the prior owner to have released its
descriptor. Failed acquisition changes no effect history. Scope exit closes the
descriptor, and the kernel closes it on process death. Khufu never unlinks an
active lock. This preserves at most one holder by induction. The deadline
bounds each attempt, without promising fairness among waiters.

The initial job state is queued. Each accepted history extension uses a
permitted edge or a matching step observation. Plain reads, previews, malformed
requests and refused pruning preserve the prior history. The tests compare
complete SQLite snapshots for these cases. A cancellation persists the request
before a verified stop. A missing invocation authorizes inspection only. A
collected or matching inactive service permits settlement only when the prior
job and attempt still match. Any unresolved effect forces interruption. A
foreign unit prevents pruning with `JOB_ORPHAN` and exit 6.

Resume requires the same plan and environment, ownership of the mutation lock
and evidence that the old service cannot still run. The writer retires the old
cancellation marker when entering reconciliation. Typed effect observers run
outside the writer transaction. The writer compares the worker and history
again, then records matched evidence and the terminal decision together. A
definitive failure can end in failure. An unavailable observer or ambiguous
effect remains indeterminate. No application executor or external observer
exists for the future deployment operations. This task cannot demonstrate
successful continuation of those operations.

Version 5 remains unpublished. Its indexed control row distinguishes SQL `NULL`
for no request, 0 for cancellation and 1 for a tombstone. A creation or prune
advances the list revision. The first draft of version 5 is rejected unchanged.
The environment filter takes `env_` and 64 lowercase hexadecimal digits.
Removing the visibility indexes exhausted a 500-step SQLite budget over 596
tombstones and four visible rows for filtered and unfiltered pages. The shared
descriptor examples now use complete job identifiers.

The generated command histories exercise all nine states, vary observation and
command ordering, and require lock refusal, independent expiry, cancellation,
uncertain recovery, pruning and refusal. A foreign-service negative control
reproduced deletion on the old retention path and now proves unchanged storage.
Replacing the worker during an effect observation leaves the new attempt
untouched. A service exit cannot certify external effects.

### Installed qualification after the recovery review

Tree `b0e01fcfb16f10f9ca3c25c5d379e59bb51159dc` produced wheel SHA-256
`5916d377c5022255a26285b732418be0521e96d8e07dbdde61414073c9274553`. Repeat the
isolated jobs witness above, followed by
`"$b/.venv/bin/python" -I tests/protocol_wheel.py`. The lock holder was
invocation `816c9be906b54e08bd891cbd3c12afb0`. A second submission in the same
environment ran the production worker under invocation
`381dff4c82884c06a85ae8ae0c3db375`. Its finalizer recorded exit 5 and the
installed waiting CLI returned retryable `JOB_BUSY`. The holder remained active
through observer exits 9 and 130 and then succeeded. Both services were
collected. The protocol probe passed paging, framing, help, invalid input and
both consumer parser bindings.

Both pinned checkouts passed live group cancellation, descendant teardown, lock
release and pruning. The Episodic and Ghillie invocations were
`1d1894786b4b4d208ec8b4feaeebb94d` and `53e97a0c0d6745cd8a2304f3c4c8aba4`. The
lease holds their verified checksums in `controls225-5916d3/SHA256SUMS`. The
scope remains job control with fixture operations. No application deployment is
claimed. The focused SlipCover job and worker run passed 166 tests. The
separate listing and registry run passed 204 tests and three snapshots. Full
gates, predecessor integration and fresh review remain open.

### Assessment 8128040546 and retention safety

At `e81c33a365ec3f5c7216be62c117928d68c629a6` the local record reports nine
green gates, 1,194 tests and eight snapshots. The audit excluded the
unpublished local project. Hosted
[CI](https://github.com/leynos/khufu/actions/runs/52155597632) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52155597609)
succeeded on that head. These results precede the following changes.

On the old head, an eligible terminal job was deleted when service inspection
returned no result. The paired foreign-service control already refused
deletion. Both now preserve an identical logical database snapshot. Missing
inspection returns retryable `JOB_INSPECTION_UNAVAILABLE` and exit 10. A
positive foreign observation keeps `JOB_ORPHAN` and exit 6.

The generated controls now require the exact set of 19 outcomes in every
history. A successful response contributes a checked command or durable state.
Each failure contributes its actual public diagnostic after checking the exit
and output channels. This distinguishes observer expiry, a terminal deadline,
lock contention, conflicting resume keys, definitive failure, ambiguous
recovery, refusal, cancellation and retention. The model checks storage before
and after read-only operations and rejected writes, including stale key reuse.
The focused SlipCover run passed 167 tests. After extracting the refusal
diagnostic, all 19 command cases passed again. CodeScene reported no new issues
relative to `f6c0a8a`.

### Installed upgrade and live qualification

Tree `a5d1b738c8b5c6d8be088945968c9021cfdc05d9` produced wheel SHA-256
`ba8e9411ab82aa6dc62adabbc44dc6dcff8b37acdf8f35a3afcec344219c263e`. The
isolated witness now verifies an unchanged version 4 database after a refused
read, opens the writer and runs all five published job examples against the
migrated job. The protocol probe also passed.

A second run used the actual supervision wheel with SHA-256
`9e9e456759f4a28224fc8a93a447cd6859b00937b519b094a6ba0132f9c2aa60` to create a
queued job in a separate private directory. The initial fixture inherited a
set-group-ID bit from scratch and failed the owner-only permission check.
Recreating the test directory with mode 0700 resolved that fixture issue.
Before upgrade, all five installed commands returned `JOB_STORAGE` and exit 6
without changing the database bytes. The
[operator procedure](../users-guide.md#upgrade-a-version-4-job-ledger) ran
twice. The same job remained visible and queued, resume preview succeeded,
cancellation and pruning succeeded, and the final lookup returned exit 4. The
fixture directory was removed. The leased receipt is
`qualification82-retention/upgrade.log`.

The production contender `46487ef334034aeabbd5f150cc9d0f30` reported conflict 5
while invocation `332d1d96f9224704bff35c82628f144a` survived exits 9 and 130
before completing successfully. Both units were collected. The pinned Episodic
and Ghillie control fixtures passed live cancellation and descendant teardown
with invocations `0929bce5139e48c7bc558e28b5e62a8a` and
`25abe5e0527a4c129585a602c7e53ab2`, respectively. The lease contains
`controls225-ba8e94/SHA256SUMS`.

Application-specific effect observation and successful continuation still
require the future application operations. Cancellation cannot prove ownership
of a legacy running job without a worker record. It records the request, leaves
the state running and reports uncertainty. Predecessor integration, fresh gates
and review remain open.

## Hosted control history timeout

Hosted run `52449213037` on `98d2119` interrupted the generated controls at the
30-second pytest timeout. The four histories shared a single test budget. The
resulting Hypothesis failure included the timeout during command execution.
Preserve each history and the real CLI and ledger boundary. Partition the cases
by the first read operation. Each of get, list and preview now starts a
separate case with two generated histories. Both permutations of the remaining
reads and every state order remain possible. This raises the total from four
histories to six while retaining all nine states, the exact 19 outcomes and the
original transition and snapshot checks in each history. Neither timeout nor
Hypothesis deadline settings changed.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml --out build/r82-history.xml \
  -m pytest -n 2 -q tests/test_jobs_stateful.py --durations=3 --tb=short
```

All three cases passed locally in 47.02 seconds overall. The individual call
times were 17.90, 17.81 and 16.43 seconds. SlipCover emitted one assertion
rewriting warning. See `/tmp/r82-history.out`. Ruff and ty passed. CodeScene
rated the test module 10.00. Full local gates and hosted verification remain
pending.

## M3 follow-up for assessment 8174787601

Head `a74f3a7e3c6dddec14a59179570c047e2578386c` against
`f6c0a8a5554103c1e698a6ed3b13a4a994f85140` passed the nine local gates with
1,197 tests and eight snapshots.
[CI](https://github.com/leynos/khufu/actions/runs/52451687726) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52451687580)
passed on that head. Those results supersede the pending hosted check above and
predate the following repairs.

Keep the six complete histories and all 19 outcomes per history. Add six
isolated histories that mix cancellation, repeated cancellation, resume,
listing and retrieval on one queued job. Check every reopened prefix against
the expected history, then prune the cancelled job. Verify the cluster marker
across refusals and successful deletion. With two jobs referencing one digest,
remove both selected references and verify the other job retains its copy.

Interleave resume on a separate connection during a cancellation stop. Require
the late caller to return the committed reconciliation decision. Inject
interruptions on either side of the cancellation marker, stop call, settlement,
reconciliation barrier, effect evidence and final decision. Reopen the ledger
and verify the committed prefix before retrying.

The domain permits a retry only after a retryable failure during execution. A
success followed by a retry therefore requires a refusal test. Cover both legal
replacement outcomes, retain both observations and verify the durable decision.
Counting every historical failure in a separate process made the
failure-then-success control report failure instead of uncertainty, while the
repeated-failure control passed. See `/tmp/r82-mutation.out`.

The earlier inspection warning described a superseded implementation. The
assessed head already refused unknown inspection without deletion. Name all
three ownership results explicitly and preserve that behaviour. Use one
injected clock for observation and finalization, and separate the resume result
from the caller's optional wait.

The installed probe above ran against staged tree
`5d18b4ff7f363fc19a0e6746d5e9710adeb4c28c` with wheel SHA-256
`2791ac05846faba93c0b9cb680164328b201069035ea40532e2b1b7361d4bad6`. The version
4 upgrade and five examples passed. The contender invocation
`942a3fc7940544d28ea388de25905b36` reported lock conflict. Invocation
`0100e5bb8c1c4302b30da7e4148f7eae` survived exits 9 and 130 and the fixture
completed. Both units were collected. Pruning retained the cluster marker and
the final lookup confirmed absence. See `/tmp/r82-wheel.out`.

Successful application continuation and real application effect observation
remain pending the application operations. Integrate the reviewed predecessors
and repeat full local gates, installed qualification, hosted checks and review
on the integrated candidate.

The focused command below passed 86 tests in 44.11 seconds, with one SlipCover
assertion rewriting warning. The longest case took 10.80 seconds. Ruff, ty,
Interrogate, Pylint, DF12, Vulture, Skylos, Nose and the staged CodeScene
comparison passed. Logs are `/tmp/r82-final-m3.out` and `/tmp/r82-qual.out`.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml --out build/r82-m3.xml \
  -m pytest -n 2 -q tests/test_{jobs_stateful,job_recovery,job_controls,control_boundaries}.py \
  tests/test_{jobs_commands,job_listing,job_queries}.py --durations=6 --tb=short
```

## Recovery histories for assessment 8176219424

The integrated `ed3f6fa` revision passed all nine local gates, with 1,449 tests
and ten snapshots. The queued cancellation history alone did not exercise
recovery on one evolving job. Keep that test and the complete state matrix. Add
a separate history for each definitive observation, with up to six generated
examples per case. Each history starts a job, records up to two failed attempts
with explicit retries, interrupts the latest attempt and permutes a read and
two resumes. Reopening the ledger checks the exact attempt evidence and state
after each command. Only the pending attempt may reach the observer, exactly
once. A successful effect alone cannot certify job completion.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml --out build/recovery.xml \
  -m pytest -q tests/test_job_recovery_sequences.py --durations=2 --tb=short
```

With a leased XML destination both cases passed under the existing pytest
timeout in 0.19 and 0.17 seconds of call time. SlipCover emitted one assertion
rewriting warning. An isolated copy returning no observation instead of the
matching evidence failed both cases. Ruff, ty, both pinned Pylint passes and
the duplication check passed. Repeat full gates before publication.

### Integrate the typed supervisor and diagnostics on 29 December 2026

Merged prerequisite `2152b8e0186eb043764fc6247afc04816bd89030` into
`4733714e9e4325e07356f7b4670832eb764e1381` in the worktree without committing.
Retain the worker entry checks from 2.2.4 M6c, then acquire the mutation lock.
Use `unit_name` in the stop adapter. Keep raw manager strings at the adapter
and use typed samples in controlled supervisors. Only an explicit denial or a
verified receipt changes launch intent. A local invalid start or uncertain
reply preserves the intent and repeated submission cannot dispatch again.

The first stop and job control run reported 12 failures and 12 setup errors
because unit construction and controlled observations still used the old API.
Three further controls exposed premature retention release after unverified
stop records. Missing, zero and uppercase identities now preserve history. Only
a queued launch without a claim can settle on absence alone. The tests also
check lost workers, pending cancellation, stale inspections, replay and
conflicting locks.

The focused run passed 366 cases on tree `6d35948f`. Repeat with the following
command from the repository root.

```bash
uv run --locked pytest -q --tb=short \
  tests/test_{supervision_processes,supervision_replay,supervision_state_machine,supervision_wheel}.py \
  tests/test_{systemd_commands,worker_entry,worker_supervision,import_boundaries,ledger_schema}.py \
  tests/test_{control_boundaries,environment_mutation_lock,job_controls,job_listing,job_recovery}.py \
  tests/test_{job_recovery_sequences,jobs_commands,jobs_processes,jobs_stateful,jobs_wheel}.py \
  tests/test_{service_stop,submission_idempotency}.py
```

DF12 flagged a test constant alias. Importing it directly passed all 29
recovery cases again. Focused Ruff, ty, Pylint, DF12 lint, Nose and CodeScene
checks passed. Repeat full gates and installed qualification before crediting
the new candidate. Application recovery still needs operation-specific
evidence. Diagnostic publication remains independent of durable state.

### Integrate durable local refusal and finalizer diagnostics

On 29 December 2026 the merge of PR #76 at
`fd90e8d8f1f8ed66b75e1a3ead00bfcb2f7dc554` into PR #82 at
`3d67127402446cae9fe1cde3ec6ae874e9437976` used common base `4bc9fff`. Four
overlapping files required resolution. Keep cancellation checks at reservation
and claim. Pass the finalized worker to `lifecycle.interrupt` so verified stops
can settle cancellation. Use `lifecycle.fail_start` in the writer for both
definite local refusal and verified denial. Only the latter stores a denial.
The worker keeps the bounded mutation lock and contention exit 5. The private
finalizer owns its diagnostic stream independently.

A local invalid command now leaves a failed job with the untouched intent. A
lost reply or malformed receipt remains uncertain. In a separate two-process
source probe against the real user manager, an unsupported directory with a
space returned `STOPPED` on submission and replay of the same job. Both reads
showed only interruption, reconciliation and failure. Cancellation left the
terminal result unchanged without signalling a unit. Prune retained the
unverified intent. A failed job alone cannot establish service ownership.

Tree `413f79ae7dc971ddb3c100591654cbc76457671c` passed 383 cases using the
preceding focused file list with
`.venv/bin/python -m pytest -q --tb=short --maxfail=4`. Focused Ruff, ty, both
pinned Pylint configurations, Nose and staged CodeScene checks passed. Repeat
full gates and installed qualification for this integration. The standalone PR
76 wheel does not cover the merged lock and cancellation paths.

### Confirm cancellation across the start call

Assessment 8178146383 exposed an interleaving reproduced on tree `0adbb317`.
While the host was accepting a start, a second writer recorded cancellation and
observed an absent unit. The ledger returned cancelled before the start receipt
arrived. The isolated repair kept the job queued with cancellation requested,
refused the late worker claim and recorded one terminal transition. The
integration passed 1,588 tests before this repair.

Use the existing owner-aware observation predicate in settlement. Require a
persistent cancellation request, no premature stop or terminal transition and a
refused late claim. Retain immediate cancellation without an owner. Replace the
old premature-terminal expectation. Run the following tests and the nine
standard gates. Revert the change as a unit if replay or ownership regresses.
Keep this milestone open until installed and landed integration passes.

```sh
.venv/bin/python -m pytest -q tests/test_supervision_replay.py tests/test_job_controls.py
```

At `a53f6c4`, `test_cancel_during_start` failed with premature cancellation.
After sharing the owner-aware loss predicate the same test retained the queued
state and pending request across the late receipt. The worker claim was refused
and exactly one cancelled transition appeared. The three unconfirmed
observations retained the request without sending a stop. The focused run
passed 84 tests, and scoped Ruff formatting, lint and ty checks passed.

```sh
.venv/bin/python -m pytest -q tests/test_{supervision_replay,job_controls,job_recovery,worker_supervision,jobs_stateful}.py
```

### Worker integration on 29 December 2026

The prior candidate `2c287af` passed 1596 tests. Before integrating `4184eb4`
we installed each revision separately under CPython 3.14.7. All 48 worker and
69 recovery package files matched their respective revisions. The worker wheel
had SHA-256 `25ecdd8bfe33b35d43981f906b9d36b7fe05370741efa01dbc96fa4601b6c427`.
The recovery wheel had SHA-256
`3121b1acf578fad43e7742a7f5b634595ba5b5f5b71ce0dd4560c60f113ba84c`.

The read-only observer refused schema v4 with exit 6 before writer migration.
After migration to v5, get returned the same failed job with exit 0. Waiting
returned one non-retryable `JOB_FAILED` response of 256 bytes with exit 7.
Neither observation dispatched work. The probe removed its private state. These
results cover the two input wheels. The integrated worker now opens its
diagnostic sink for both run and finalize. Live continuation remains open.

### Integrated wheel on 29 December 2026

At `f335693b01a7701083afd48c373f20ffeccca622`, all nine gates passed with 1597
tests and ten snapshots. Hosted
[lint-test](https://github.com/leynos/khufu/actions/runs/52482660971) and
[Act](https://github.com/leynos/khufu/actions/runs/52482660991) passed. All 70
installed files matched package tree `c6ab17b` on CPython 3.14.7. The wheel had
SHA-256 `31300b5ea2b4454623234309dd03d983112f107bed30d757d28df5fb08422315`. The
lock had SHA-256
`8ba0c4abcdd325940dcbaf4c96265c10af4b1e45bf572407e38d342d4ee4954f`.

The isolated handover in `82-f335693-evidence/RECEIPT` recorded two
`JOB_STORAGE` refusals with exit 6 before migration. Migration preserved the
job, worker and history. Get succeeded and waiting returned terminal
`JOB_FAILED` with exit 7. A second queued job survived observer timeout (exit
9) unchanged. Explicit cancellation succeeded. A subsequent wait returned
terminal `JOB_CANCELLED` with exit 7. Both terminal errors were non-retryable.
No worker was dispatched. The probe removed the private state and installation.
This leaves live effect recovery and predecessor integration open.

### Refresh supervision and profile prerequisites

Merge `85a1c72` into `105b004`. The two common ancestors are `2152b8e` and
`4184eb4`. A comparison with only the former incorrectly counts the worker
diagnostics as a recovery change. Run
`git merge-tree --write-tree 2152b8e 4184eb4` to obtain the clean comparison
tree `5623a3d6`. The zero-context patch for `khufu` and `tests` against that
tree and the integrated patch against `85a1c72` share stable ID
`08a6ff8dbd939c4f0a70cd3a7a2691fad55016a4`. Repeat all nine gates. The
creation-specific readiness guard requires the later storage layer and is
tracked separately in #93.

All nine gates passed on `9081bbae`, including 1,717 tests and ten snapshots.
The CPython 3.14.7 cross-wheel procedure above matched 49 files for #76 at
`515ec07` and 71 for this integration. The respective wheel digests were
`176f6d26b223a509b16f2f3574e5f087aaca0de2052040a38999a98ec0892826` and
`cf95aa264a0724a82e0a2652b54e3762cc13b2f722483ca27be3482eb05cc108`.

Both observer queries refused version 4 with exit 6. The version 5 writer
preserved the job, worker and history. Get returned 0 and wait returned 7 with
`JOB_FAILED`. Timeout returned 9 without changing the queued job. Cancellation
succeeded and wait returned 7 with `JOB_CANCELLED`. No dispatch occurred. Both
installations, exports and private state were removed.

### Absent effect on resume

Review 8187383282 identified missing application coverage for an absent
resource. The new test resumes an interrupted, safely retryable intent twice
through independent ledger opens. The observer supplies `Result.ABSENT` once.
The stored attempt retains that exact observation and remains `PENDING` for a
safe retry. The job remains `INDETERMINATE`. Reopening after each resume finds
only the original intent and no worker.

```sh
.venv/bin/python -m pytest -q tests/test_job_recovery_sequences.py tests/test_job_recovery.py tests/test_job_controls.py
```

All 48 focused cases passed. In a separate export, dropping all observation
writes failed the absence evidence assertion. Classifying safe absence as an
indeterminate attempt failed the retry eligibility assertion. Each mutation
exited 1 and was restored. The lease records both in
`82absent.lyzSXFww/mutants`. This is a controlled observation against the real
ledger. Live effect recovery and verification after the predecessor lands
remain open.

### Live worker recheck for review 8187383282

The independent archive of `62dae35e0874acb0bac93f986496664d27f79c96` contained
package tree `d1cd3b4de0262df70df781b64e0785ac17e0ba6f`. The isolated CPython
3.14.7 import resolved under the private environment's
`lib/python3.14/site-packages/khufu`. All 70 Python source files matched. The
wheel SHA-256 was
`cf95aa264a0724a82e0a2652b54e3762cc13b2f722483ca27be3482eb05cc108` and the lock
SHA-256 was `8ba0c4abcdd325940dcbaf4c96265c10af4b1e45bf572407e38d342d4ee4954f`.

Use the private marathon lease as `scratch` with the two pinned archives from
the live cancellation section. Run from the repository root in Bash. The
private probe checks the wheel digest before dispatch. The injected modules
belong only in this temporary test environment.

```bash
set -eo pipefail
umask 077
unset PYTHONPATH
export UV_OFFLINE=1
receipt="$scratch/worker82.96QH5S4e"
probe="$(mktemp -d "$scratch/worker82.XXXXXXXX")"
b="$probe/build"
mkdir "$probe/src" "$b"
chmod 700 "$b"
git archive 62dae35e0874acb0bac93f986496664d27f79c96 | tar -xf - -C "$probe/src"
cd "$probe/src"
uv build --offline --wheel --python 3.14 --out-dir "$b"
uv venv --python 3.14 "$b/.venv"
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --offline --locked --no-dev --no-build --no-install-project
py="$b/.venv/bin/python"
uv pip install --offline --no-deps --python "$py" "$b"/*.whl
sha256sum "$b"/*.whl uv.lock tests/fixtures/contracts/{episodic,ghillie}.toml
fixtures="$b/.venv/lib/python3.14/site-packages/tests"
mkdir "$fixtures"
touch "$fixtures/__init__.py"
cp tests/test_{supervision_wheel,supervision_barrier,jobs_barrier}.py "$fixtures/"
"$py" -I tests/test_jobs_wheel.py "$b"
"$py" -I tests/protocol_wheel.py
cp "$receipt/barrier.py" "$fixtures/test_controls225.py"
cp "$receipt/probe.py" tests/fixtures/contracts/{episodic,ghillie}.toml "$probe/"
"$py" -I "$probe/probe.py"
```

The first jobs witness exited 1 while awaiting the finalizer receipt. The
contender exited 5 but both finalizers reported `INVALID_IDENTITY` and exited
7. The holder expired at its 30-second bound. Both units were collected.
User-manager reloads overlapped this failure. Their causal role remains
unproven. The instrumented diagnostic run does not count towards acceptance.

Two subsequent unmodified jobs runs passed. In the last run the production
contender `0cc265e1bbf242268fcef639841aa1ff` reported retryable `JOB_BUSY` with
exit 5. The fixture holder `4b5dbb0f74514a95a26b952b7a093f1a` remained active
through observer timeout 9 and SIGINT 130, then succeeded after release. Both
units were collected. Pruning and the missing-job check passed. The protocol
witness passed both consumer parser checks and wire boundaries.

The first consumer attempt encountered an obsolete `attempt.unit` in the
private probe. Its finite fixture exited. Using `service_argv.unit_name` in
that probe preserved the cgroup check. Both consumer file and contract digests
matched the earlier `controls225-ba8e94` evidence. The following invocations
passed group cancellation, descendant exit, lock release, replay and pruning.

- Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` ran under
  `43d08157275042b3bd17f010815a38ee`.
- Ghillie `bbdfa6177783d620ec905c1f3171669bdb07c6a1` ran under
  `b7ba69d19af4435a9ac7434bfb4de05c`.

The lease retains `worker82.96QH5S4e/RECEIPT`, `SHA256SUMS`, both consumer JSON
reports and the failure evidence. Check collection of all owned units before
deleting the private export and environment. These were removed along with the
job state and wheel. The production worker has no application handler and
public resume has no effect observer. This qualifies job controls only. Live
application continuation, cluster parity and qualification on the landed
predecessors remain open.

### Integrate the ledger location and snapshot repairs

Merging `0c91cc4` into `d5b04eb` produced implementation tree
`530a2222d32c5ff5824cc1612a661ef2faea4c46`. Keep the mount classifier in
`ledger_mount` and the existing ancestor walk in `ledger_location`.
Coordination files still use `verify_directory` without creating a database.
Use a single database existence check and report a competing exclusive creation
as busy. Keep the parent snapshot wrapper around the version 5 schema checks. A
version 4 job survives migration without gaining an invented control or
cancellation. Version 6 remains a downstream concern.

The first selection passed 301 cases and two snapshots. In a private export,
adding another existence check before creation made both inspection races open
the winner. The two exclusive collision cases still passed. Restoring the
source passed all 55 cases in the second selection.

```sh
uv run --locked --no-sync pytest -q -k 'ledger or migration or worker or control or recovery or submission'
python -m pytest -q tests/test_ledger_locations.py tests/test_ledger_observer.py \
    tests/test_job_migration.py tests/test_ledger_schema.py
```

Repeat all gates before publication. Retain the previous branch on failure.
These controls do not establish live cluster behaviour.

### Location complexity follow-up

After `3b4370d`, share the private file check between the database and its
sidecars. Keep exclusive creation and its busy error together. The original
inspection still determines whether to create the database. Running
`cs delta -f khufu/adapters/ledger_location.py` raised the score from 9.38 to
10.00 and cleared the overall complexity finding.

In a private export, repeating the existence check again failed both inspection
races. Independently bypassing sidecar inspection failed the `-wal`, `-shm`, and
`-journal` alias cases. Each mutation exited 1. Restoring the source and
repeating the four-file pytest command above passed all 55 cases with exit 0.

All nine sequential gates passed on `b2b8bf36` with 1,734 tests and ten
snapshots using one worker. This repeats the `3b4370d` suite after the ledger
location refactor. The earlier supervised runs remain evidence for their
original candidate only.
