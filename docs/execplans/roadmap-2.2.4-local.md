# 2.2.4. Persist a refused local worker start

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: Joined repair verified at `547c8c9`. All nine local gates, instrumented
coverage, installed qualification and both hosted workflows passed. Formal
review and qualification after the predecessors land remain open.

Branch: `roadmap-2.2.4-local`

Roadmap item: `2.2.4` in `docs/roadmap.md`, M6i linked follow-up.

## Purpose / big picture

When local argument validation rejects a private argument before Khufu sends a
request to `systemd-run --user`, the job can be recorded as failed but the
specific `LOCAL_ARGUMENT` cause is lost after the diagnostic process exits. Add
a private, durable receipt tied to the exact reserved worker attempt. On
replay, a reader can identify this refusal without starting another worker. A
previously failed job without the receipt remains an unknown failure.

The observable result stays the existing failed-job protocol.
`khufu jobs get --wait --json` returns exit 7 and one bounded `JOB_FAILED`
envelope. The private receipt lets the application and later diagnostics retain
the precise local cause. It does not claim that the manager denied or accepted
a start.

## Constraints

- Follow accepted ADR 0003 and design sections 11.3 and 12.1. Preserve the
  shared systemd user-service supervisor and its existing ownership checks.
- Use one v11 STRICT, insert-only relation for the closed `LOCAL_ARGUMENT`
  reason. First inspect the joined schema declarations. Preserve the v9
  creation and readiness rows and v10 target refusal rows.
- A v10 target refusal requires a verified invocation. A local start failure
  occurs before an invocation exists. Do not reuse the target refusal record,
  manager-denial bit, process output, paths, exception text or old job history.
- Recheck under the existing writer that the job is supervised and queued, the
  exact worker attempt is still the untouched reservation, its environment
  matches the job, its control is present and open, and cancellation has not
  been requested. Insert the receipt and all three legal failure transitions in
  one transaction. Reject a competing claim, denial, invocation, stop or
  replacement.
- After a local refusal commits, reject a late manager acknowledgement, a
  later denial and a later attempt in the same writer. A cancellation that
  commits first must preserve pending recovery, create no local receipt and
  permit no second launch. Exercise reconciliation in both orders.
- Pruning must refuse while a reservation remains, even if its unit is
  observed absent. A direct discard or rollback must leave neither partial
  deletions nor a dangling receipt.
- Replay reads a matching durable receipt and never dispatches a second
  worker. A failed history without a receipt never implies `LOCAL_ARGUMENT`.
- Keep Python 3.14, the locked dependencies, SQLite boundary and existing
  application/port/adapter dependency direction. No new dependency, public
  command, transport or test production hook.
- Implement storage and its caller in the same code commit so no new port
  method is left unused.

## Tolerances

Comparison base is the joined branch `roadmap-2.2.4-local-base` at
`83be47d4775a48e9982a6a82c1cf404e20ac067e`, combining #82 at `d5b04eb`
(including #76 at `5c19502`) and #90 at `3255233`. Exclude all
`docs/execplans/*.md` from counts. Count net lines by purpose with
`git diff --numstat 83be47d4775a48e9982a6a82c1cf404e20ac067e...HEAD`. Classify
production and test Python as code, TOML and lock changes as configuration, and
guide/design prose as documentation. No configuration change is planned.

For review 8185626442 the lead raised the original 500-line code ceiling to 640
and the 20-file ceiling to 22 non-plan files. This repair can add at most 140
net Python lines. The 60 net guide line ceiling is unchanged. Enforce each
limit independently. Stop before exceeding a limit or changing the v10 record
contract. Historical M6 amendments reserved schema work only for this
follow-up. Integration of #90 initially produced 108 failures and 53 errors
because old fixtures supplied untyped observations. The focused fixture
correction restored 445 cases, and the joined tree at `9b963a9` passed 2,737
tests and eleven snapshots. This evidence supports a bounded migration and
race-test allowance. It does not authorize changing the supervision
architecture.

## Risks

- Migration order or an incorrect predecessor could lose v9 or v10 records.
  Mitigate by testing fresh schema and each supported prior version with
  preserved rows and older-reader refusal.
- A lost manager response may be mistaken for a definite local argument
  rejection. Persist only the explicit typed local result. Keep timeout,
  malformed response, uncertainty, unavailable manager and denial distinct.
- A competing cancellation or worker claim may race with receipt storage.
  Revalidate all authority inside the same writer transaction and test both
  orderings.
- SQLite transaction failure may leave partial history. Inject failures at
  every write boundary and require rollback to the untouched reservation.

## Context and orientation

`khufu/application/supervision.py` owns reservation and manager dispatch.
`_dispatch` has the explicit `Start.INVALID` result for a definite local
argument failure and `_reject_local` currently commits failure transitions.
`khufu/application/lifecycle.py` supplies the legal `fail_start` transition
sequence. `khufu/adapters/ledger_schema.py` owns schema declarations and
migrations. `khufu/adapters/ledger.py` owns the writer transaction. The worker
store port and SQLite adapter expose typed worker and refusal evidence.
`khufu/application/job_observation.py` and `khufu/cli/jobs.py` project stored
history to waiting readers. The CLI's `--wait` mapping is public, so acceptance
must verify its existing exit-7 envelope from the installed wheel.

The new table must relate to the exact worker key. The writer is the
linearization boundary: either the receipt and three transitions all commit, or
none do. A second process reading after commit is the persistence witness.

## Invariants and proof sketch

Let the abstract state be `(mode, control, worker, history, receipt)`. The
representation relation requires any receipt to reference the latest exact
worker attempt and the literal `LOCAL_ARGUMENT` reason. Preconditions for a
write are supervised mode, queued history, open non-cancelling control and an
untouched reserved worker with no invocation, denial or stop. The postcondition
is one receipt and transitions `INTERRUPTED`, `RECONCILING`, `FAILED` in order.

The transaction invariant is all-or-nothing receipt plus history. Competing
writers serialize, so a cancellation or claim either precedes the validation
and causes refusal, or follows the committed failure and cannot replace it.
Replay returns the retained reason without dispatch. Legacy failure without a
receipt remains unknown. Tests must exercise each precondition independently,
then demonstrate that removing each corresponding guard fails at its own
assertion. SQLite integration and independent-process reads are proportionate
proof evidence. Verus adds no useful proof at this storage boundary.

## Milestones

1. **Storage and caller.** Add v11 STRICT storage, closed reason validation,
   foreign-key relation and typed read/write capability. Connect only
   `Start.INVALID` to the typed insert and legal failure sequence. Deliver
   schema and caller in one atomic code commit so no new port method is unused.
   Test fresh creation, v10 migration and every supported predecessor. Preserve
   worker, control, image, mode, plan, creation and readiness rows, plus a
   legacy failed reservation. On migration failure, assert unchanged schema
   version and unchanged populated v9 and v10 rows. Corrupt declarations and
   rows to prove rejection before writes. An old reader must reject v11 without
   mutating the database.
2. **Race, replay and pruning.** Test rollback after each write,
   duplicate/conflicting receipt, replacement, concurrent claim, cancellation,
   denial, unavailable manager, lost reply and repeat submission. Reject late
   acknowledgements, denial and later attempts after local refusal. If
   cancellation wins first, keep pending recovery and prove no local receipt
   and no second launch. Reconcile both orderings. Refuse pruning while the
   reservation remains even when its unit is absent. Direct discard and
   rollback must leave no partial deletion or dangling receipt. Reopen through
   another process with diagnostics disabled and verify exact `LOCAL_ARGUMENT`.
   Legacy unknown failures stay unknown. For each guard, remove only that
   predicate in a private copy and require its paired assertion to fail. Cover
   supervised mode, queued state, exact untouched attempt, matching
   environment, open control, no cancellation, no existing invocation, no
   denial and no stop. Remove the receipt insert separately and require the
   independent reader's recovered-reason assertion to fail. The complete
   schema, caller and race implementation remains one code commit.
3. **Installed command.** Build and install the exact wheel outside the source
   tree with the supported interpreter. Check import origin, wheel digest and
   payload hashes. Set `XDG_STATE_HOME="$r/local refusal"`. Pass the exact
   unsupported path, including its literal space, through `worker_argv` and
   assert `Start.INVALID` before the launch adapter is called. Recover the wire
   job identifier from the idempotency key. `jobs get --json` must show failure.
   `jobs get --wait --json` must return 7 with one bounded undecorated
   `JOB_FAILED` envelope on stderr and empty stdout. Repeat v10-to-v11
   migration and relevant M6h supervision checks against the wheel. Record
   unit, state-home and scratch teardown.

## Verification plan

Run commands from the branch root with the repository's managed environment.
Use private leased temporary directories outside the checkout. Do not run gates
in parallel in one candidate worktree.

Red tests come first. Add one test for a local refusal persisted and reopened
with diagnostics disabled, plus a competing cancellation case. Run
`uv run --locked pytest -q tests/test_local_start_storage.py` and confirm the
expected missing-receipt or lost-race assertion fails. Then implement the
schema and caller together and rerun that command.

Run focused migration and supervision suites:

```sh
uv run --locked pytest -q tests/test_local_start_storage.py tests/test_ledger_schema.py
uv run --locked pytest -q tests/test_worker_supervision.py tests/test_supervision*.py tests/test_target_refusal*.py
```

Run each repository gate sequentially and capture its output separately:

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

`make test` must reach the substantive new assertions. A required check that
cannot run is blocked, never skipped as a pass. For isolated coverage, build a
fresh candidate environment, install SlipCover 1.1.0, and run:

```sh
"$r/coverage/bin/python" -m slipcover --branch --xml --out build/local-start.xml -m pytest -v -n 1
```

Meet the repository's coverage floor without exclusions. Capture the waiting
command status explicitly so exit 7 is asserted rather than hidden by shell
pipeline behaviour.

```bash
status=0
"$r/env/bin/khufu" jobs get "$job" --wait --json >"$r/wait.stdout" 2>"$r/wait.stderr" || status=$?
test "$status" -eq 7
test ! -s "$r/wait.stdout"
test "$(wc -l <"$r/wait.stderr")" -eq 1
"$r/env/bin/python" -I -c 'import json,sys; assert json.load(sys.stdin)["error"]["code"] == "JOB_FAILED"' \
  <"$r/wait.stderr"
```

Build the wheel with
`uv build --offline --wheel --no-sources --out-dir "$r/dist"`, install the
locked runtime outside the checkout, and run the installed migration and CLI
commands in Milestone 3. Record exact base/head, package tree, wheel digest,
commands, exit status, migration predecessor, tests, and cleanup result.

## Constraints on recovery and rollback

Take a consistent copy of the isolated test database and SQLite side files
before migration experiments. If an injected write fails, reopen the same copy
and prove the prior version, worker, control and history are intact with no
receipt. Do not manually edit `user_version`. If an installed probe is
interrupted, inspect unit and private state ownership before cleanup. Retain
ambiguous resources and report the unresolved identity rather than deleting by
name. To undo a failed migration test, restore its verified test backup and
rerun from a fresh private state directory.

## Progress

- [x] Reconcile the v9, v10 and supervision branches and review the local-only
  failure cause.
- [x] Add and verify the atomic schema and worker-port record.
- [x] Connect local refusal and prove replay and race behaviour.
- [x] Qualify the installed command and v10 migration.
- [x] Verify replay without a manager and reject conflicting worker events.
- [x] Assert both predecessor versions directly after migration failure.
- [x] Requalify the repaired wheel.
- [x] Run the complete verification sequence on the repaired candidate.

## Surprises & discoveries

The first joined integration failed 108 tests and raised 53 errors because
fixtures still used untyped observations. Updating them to the shared enums
restored 445 focused tests. The complete join at `9b963a9` passed 2,737 tests
and eleven snapshots. These are integration baseline results, not M6i evidence.

## Decision log

The v10 target refusal cannot represent `LOCAL_ARGUMENT`, because it requires
an authenticated invocation. Use a separate typed v11 record. Keep the manager
denial bit reserved for an actual denial. This preserves old failed records
without inventing a cause.

## Conformance basis

- ADR 0003, `docs/adrs/adr-0003-systemd-user-service-supervision.md`, requires
  systemd user services and verified process identity.
- Design §11.3 defines supervision and verified invocations. Section 12.1
  defines durable jobs, idempotency and recovery.
- Roadmap 2.2.4 M6i specifies a durable local start refusal and installed
  waiting-command behaviour.
- Roadmap 2.2.3 defines durable submission and refusal semantics. Roadmap 1.1.3
  defines supervised worker identity.
- The prior task plan's M6i section is superseded only for sequencing: v9 and
  v10 already exist on this joined base. Its refusal contract remains governing.

## Decision and review record

The planning review selected one strict v11 local refusal record after
confirming the current v10 target receipt needs an invocation. The community
review required rechecking the exact queued attempt and control under the
writer, writing receipt and transitions atomically, retaining unknown causes
for historical failures, and proving replay does not dispatch. This plan
contains those constraints and a per-guard mutation matrix. Changes beyond the
authorized tolerance require stopping and recording a decision before coding.

## References

- `docs/roadmap.md` task 2.2.4.
- `docs/khufu-design.md` sections 11.3 and 12.1.
- `docs/adrs/adr-0003-systemd-user-service-supervision.md`.
- `docs/execplans/roadmap-2.2.4.md`, M6i proposal.

## Joined candidate evidence

The final joined tree `df65881a35d40dc4d891577447c4fdff0b31fc86` passed all
nine gates with 2,760 tests and eleven snapshots. The v10 observer test uses
typed observations. The installed v4 to v5 witness established that failures
use standard error. The v11 check retains that distinction.

## M1 and M2 focused evidence

On `69ab649` both initial cases failed. The independent connection lacked
`local_refusal`, and the first cancellation still allowed all three failure
transitions. The combined code and test tree
`e3164fec8762f8690f3295226abec3b981ce226a` passed 287 tests with the following
command, including the independent spawned interpreter, fault injection after
each insert and populated v10 migration rollback.

```sh
uv run --locked pytest -q tests/test_local_start_storage.py tests/test_ledger_schema.py \
  tests/test_worker_supervision.py tests/test_supervision*.py tests/test_target_refusal*.py \
  tests/test_creation_storage.py tests/test_foreground_migration.py tests/test_image_receipts.py \
  tests/test_plan_storage.py --tb=short
```

The two access modes share one eligibility query. The application checks queued
history inside the same writer. Readback checks the last three transitions and
the exact worker and control in one snapshot. The receipt binds a job and its
attempt before any invocation exists. A retained reservation prevents an
attempted direct discard before any control update.

In separate copies of that tree, weakening only the mode, pending cancellation,
pruning, environment, invocation, denial, finalized flag, result, status or
latest-attempt predicate failed one eligibility case each. Relaxing the attempt
comparison to mere presence failed two cases. Removing the queued check failed
the interrupted reservation case. Omitting only the receipt insert failed the
child assertion `Lost local reason`. The unmodified cases passed. Logs and
mutation commands are under the leased `start.SopkVnYY` directory in `red`,
`final`, `mutate.py` and `mutants2`.

M1 and M2 use 414 net Python lines, 22 net guide lines and 17 non-plan files.
The v10 reader against a v11 database and installed CLI remain explicit M3
checks. The isolated fixture downgrades use disposable copies only.

### Explicit refusal adapter bindings

The first full lint stopped because Skylos could not trace the read and write
methods inherited through two mixins. The reader and writer now implement those
methods directly and delegate to the same module-level SQL operations. No
exception was added to the lint policy. Tree
`8f060f9587d254b70a39803f90f770440d5281c6` passed the same 287 focused cases,
Skylos, scoped Ruff, ty and a three-file Nose check. The revised increment uses
409 net Python lines. Repeat the installed checks on these bindings.

### M3 installed and supervised evidence

The first full lint rejected an unused mock assignment in
`tests/test_local_start_storage.py`. Configuring the mock directly cleared
Vulture. The duplication gate then identified overlapping store protocols.
Extracting the narrow `LocalRefusals` protocol fixed the family without a
suppression. The resulting tree uses 414 net Python lines and 17 non-plan
files. All nine repository gates passed with 2,791 tests and eleven snapshots.
Logs are under `/tmp/<gate>-khufu-2.2.4-local-d598333c.out`.

Tree `d598333c2aa961beb073e04a10e1574c063f4373` contains package tree
`d6668e0b6e029ee6a98b76320c548fecd75f533c`. On CPython 3.14.7, the installed
wheel SHA-256
`7a806c2b2a0710a778b2a60bd8fd456109e7c82aa6c2d80fc72a5bb577d65f86` matched 127
package files. The v10 predecessor wheel from `260a4f7` had SHA-256
`bea0ae047df64bb831cbed5c4b74192ce5ef252aad6e42f0acc32b6943b7d3ef` and matched
126 files.

The independent reader recovered `LOCAL_ARGUMENT` for the literal-space
refusal. The legacy cause remained unknown. Submission and replay dispatched
nothing. Plain get exited 0 with failed state. Waiting exited 7 with one
256-byte `JOB_FAILED` envelope on standard error. The v10 reader refused v11
with exit 6. Database and write-ahead log hashes remained unchanged. SQLite's
transient shared-memory file changed.

The initial supervision probe timed out because the test-only barrier module
was absent. Repeating with that module alongside the installed package passed.
Four workers exited 7. Only the matching invocation claimed the job. The others
returned cgroup mismatch, claim refusal and receipt deadline. Invocation
`feaecc6ff1d7448a9083286f2923d9fa` remained active after observer exit -15.
Finalizer event `496d5b5d2c4540a5a026df21adcab1b4` recorded success and status
zero. A stale finalizer exited 7. All six service names and their timers were
absent and inactive after collection. Both environments, source archives and
private state were removed.

### Instrumented reopening

The first isolated SlipCover 1.1.0 run passed 2,790 cases and failed
`test_reopen` when the spawn context imported `runpy`. The report counted
27,489 of 28,344 lines. Neither the failed run nor its coverage qualifies.
Preserve the independent process, exercise the readback assertions directly,
and repeat the full gates and isolated measurement without exclusions.

### Instrumented verification after the reader repair

Launch the independent reader with the candidate interpreter and invoke the
readback checks in the parent as well. This avoids the failing spawn import
while preserving the process boundary. The 32 focused cases passed normally and
under instrumentation. Tree `3e6a94458a10f99d627008f76f739f5d1547b8ab` retains
package tree `d6668e0b6e029ee6a98b76320c548fecd75f533c`. It uses 497 of 500 net
Python lines. All nine gates passed, including 2,794 tests and eleven
snapshots. Logs use `/tmp/<gate>-khufu-2.2.4-local-3e6a9445.out`.

The first full instrumented run after this repair missed one worker loss
boundary and timed out in another test. Its coverage does not count. In the
fresh isolated environment, with private temporary and Hypothesis directories,
the 16 worker loss cases passed. The full command above then passed 2,794 tests
and eleven snapshots with one warning. SlipCover counted 27,570 of 28,405 lines
(97.06%) and 3,137 of 3,424 branches (91.62%). Neither timeouts nor coverage
exclusions changed. The recheck logs are
`/tmp/slipcover-focused-khufu-2.2.4-local-3e6a9445.out` and
`/tmp/slipcover-full-rerun-khufu-2.2.4-local-3e6a9445.out`.

## Review repair obligations

[Review 8185626442](https://github.com/leynos/khufu/pull/91#issuecomment-8185626442)
identified two missing guards and a gap in migration evidence. The absence
return precedes the retained reason lookup. The event foreign key allows a row
even if the worker has no stop fields. SQLite dumps omit the schema version.
Keep the v11 schema and eligibility rules for dispatch unchanged.

First require an absent-manager replay to report the retained local reason once
while keeping its original receipt and unknown observation. Refuse all manager
effects and compare stored rows before and after replay. Inject a worker event
for the same attempt before and after refusal. Admission must leave no history
or receipt, and readback must reject conflicting evidence. Check the recorded
v9 and v10 versions through fresh connections immediately after each injected
failure. In disposable copies, advance only the version after rollback to
require both assertions to fail. Run the focused cases, the existing
supervision selection and then the original verification plan.

## Outcomes & retrospective

At `31e521c`, replay with a confirmed absent manager emitted no local reason.
With an inconsistent event, the admission test showed three new history rows
and a receipt. The reader also accepted a stored contradiction. All three new
cases failed before the repair. The two explicit version checks passed on the
existing implementation.

The repaired supervisor checks supervised ownership before replay. A retained
local reason needs no live manager. The worker verdict remains unknown during
manager absence and the test checks both manager call counts and the unchanged
database. Both ledger paths now reject a finalizer event for the same worker
key. No schema change was needed.

Package tree `01118597b013a58a365ec6d9fa5dbb64ff7fec2e` passed the 287-case
command above with `tests/test_foreground_selection.py` added to the selection,
for 314 passing cases including the new tests. In a disposable copy, setting
only the recorded version to 11 after each failed migration caused both
predecessor assertions to fail. The logical dump alone would have missed this
change. The original fixtures were untouched. Logs in the M1 lease are
`review-red`, `review-mutants` and `review-tests`.

The duplication check identified repeated migration rollback tests. The shared
`require_version_rollback` fixture now checks each version independently of its
logical snapshot. All 86 cases in the three storage modules passed. Advancing
just the version after failure in a disposable copy failed all five predecessor
checks from v6 through v10. Scoped Nose reported zero duplication families. The
review increment adds 70 net Python lines for a total of 567 against `260a4f7`
with 28 guide lines and 17 non-plan files.

### M3 after review

Lease receipt `m3local4.nuUfC5ov/RECEIPT` records the installed CPython 3.14.7
wheel SHA-256
`4999c83b3c37aabf0c41c7cdc15806c644a2c766302d36c5f6fecd6b24764f15` for package
tree `01118597b013a58a365ec6d9fa5dbb64ff7fec2e`. The repaired absent replay
emitted one signal and preserved the unknown verdict without dispatch or
inspection. The earlier failed job still had no stored cause. The v10 reader
refused v11 with exit 6. The database and WAL were unchanged although the
shared-memory sidecar changed. Plain inspection returned exit 0 with the failed
state. Waiting returned one 256-byte `JOB_FAILED` envelope and exit 7. All six
service names and the timer were absent and inactive after the controls. Both
environments, source archives and isolated state were removed. The subsequent
fixture refactor left this package tree unchanged.

Local gates on `36606cf4` passed through audit with 2,797 tests and eleven
snapshots. Markdown lint then found a repeated blank line in this plan. Remove
it and repeat the documentation gates.

The four documentation gates passed after the repair. SlipCover 1.1.0 on an
isolated export of `36606cf4` passed 2,797 tests and eleven snapshots with
97.08% line coverage against the 96.99% threshold. Only this plan changed after
that export.

### Refresh the joined refusal and recovery base

The updated comparison moved from `260a4f7` to `83be47d`. The two integration
steps passed all nine gates with 2,881 and 2,908 tests respectively. The
zero-context patch ID for `khufu` and `tests` remains
`4a0210f30f00bbdacddaa8e9349a9b94cbba02e0`. The increment still adds 567 net
Python lines. Recheck all gates and repeat the installed v10 to v11 handover on
this comparison. Prior live receipts apply to their original inputs only.

The installed handover on `5ba49f7c` verified 127 package files for the v10
predecessor and 128 for the v11 candidate. Their respective wheel digests were
`8f507f63c8741381cea8c5c1362b04bc82fecedd83a0984ed7ae3b2b9e821ebb` and
`489569a7f226e13060f548989e21f65a87e41993abe51506397be87632283ebc`. All nine
refusal and CLI traces showed no dispatch. The v10 reader refused v11 with exit
6 without changing the database or WAL. The shared-memory file changed. The new
reader returned 0 for inspection and 7 for waiting. Separate live controls left
no active service or timer. The lease retains the receipt in
`evidence/khufu-91-5ba49f7c-wheel`.

Type checking and test collection exposed an obsolete capture import in the
local storage test. Switch it to `tests.protocol_child.capture` and require the
full run to include that module. This changes only the test harness.

### Joined qualification on 29 December 2026

At `547c8c9960ed6d90d8797a7b39d751669189d240` against `83be47d` all nine local
gates passed with 2,945 tests and 11 snapshots. Hosted runs `52545626508` and
`52545626494` passed. The first isolated SlipCover run passed 2,944 tests but
timed out after 20 seconds running the installed protocol probe. That result
failed qualification. The isolated test passed in 8.94 seconds on replay
without changing the deadline.

Repeat the coverage command above using a fresh locked environment outside the
checkout with SlipCover 1.1.0, one worker and no exclusions. The full replay on
the unchanged revision passed all 2,945 tests and 11 snapshots in 263.14
seconds, including the installed probe. Pytest reported one plugin rewrite
warning. The XML at `build/check91isolated-replay.xml` reported 28,455 of
29,302 lines (97.11%) and 3,203 of 3,491 branches (91.75%). Formal review and
requalification on the landed parents remain outstanding.
