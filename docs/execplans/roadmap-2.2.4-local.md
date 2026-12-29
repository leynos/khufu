# 2.2.4. Persist a refused local worker start

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: APPROVED (implementation is authorized by the whole-roadmap assignment)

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
`260a4f7185e81e1fa998580c29c4de210ea5516b`, combining #82 at `105b004`
(including #76 at `4184eb4`) and #90 at `e616759`. Exclude all
`docs/execplans/*.md` from counts. Count net lines by purpose with
`git diff --numstat 260a4f7185e81e1fa998580c29c4de210ea5516b...HEAD`. Classify
production and test Python as code, TOML and lock changes as configuration, and
guide/design prose as documentation. No configuration change is planned.

The lead authorized up to 500 net code lines, 60 net guide lines and 20
non-plan files. Enforce each limit independently. Stop before exceeding a limit
or changing the v10 record contract. Historical M6 amendments reserved schema
work only for this follow-up. Integration of #90 initially produced 108
failures and 53 errors because old fixtures supplied untyped observations. The
focused fixture correction restored 445 cases, and the joined tree at `9b963a9`
passed 2,737 tests and eleven snapshots. This evidence supports a bounded
migration and race-test allowance. It does not authorize changing the
supervision architecture.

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
- [ ] Add and verify the atomic schema and worker-port record.
- [ ] Connect local refusal and prove replay and race behaviour.
- [ ] Qualify the installed command and v10 migration.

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
