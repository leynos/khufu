# 2.3.2. Require supervised ownership for archive publication and recovery

Status: Approved for implementation after integration review.

Branch: `roadmap-2.3.2-recovery`

## Purpose / big picture

A retained worker row supplies an attempt and invocation. It does not grant a
migrated or foreground job authority to use a supervised effect. The ordinary
lifecycle control checks the ledger mode. Apply the same rule to the
application mutation guard and to archive recovery before any inspection or
change. This prevents a stale worker from authorizing a transfer for either
Episodic or Ghillie.

## Constraints

Follow [the design](../khufu-design.md) sections 8, 9 and 10 and the
[archive plan](roadmap-2.3.2.md). Keep the existing execution modes, typed
ledger and lock. No migration, ownership inference, alternate provider,
automatic import, command dispatch or foreground enablement. Keep the
pending-reader guard and the independent finalizer and waiting observer. A
confirmed worker loss still does not prove that the archive has no readers.

## Context and orientation

The comparison branch `roadmap-2.3.2-recovery-base` joins #91 at `c011da0` and
PR #93 at `6f9774b` through `0158bda`, then #83 at `6c52834`. The latter
contains PR #77. The combined ledger includes #90 and the mode work through
`54fdac5`. It does not include #86 at `9352a1c`. Base `78006b2` contains all
three candidates. The combined tree passed all nine gates with 3,133 tests and
11 snapshots. These are unmerged candidates. Tasks 2.3.1 and 2.1.3 remain
prerequisites for live acceptance. Keep 2.3.2 open.

CodeGraph traces `archive_cleanup.managed` through `job_controls.mutation` and
`verified_job`. Recovery separately consults a retained worker through
`recover_cleanup`, then `_locked_recovery` and `ArchiveJournal.verify`. The
ledger reader returns a worker independently of execution mode. Reuse the
existing supervised predicate from lifecycle if its dependencies permit. Keep
the query near the claim checks. Do not duplicate the mode vocabulary.

## Tolerances

Allow 450 net Python lines, 50 guide lines and ten non-plan files over the
combined parent. Reassess unexpected caller changes before extending this
budget. Keep all code files within 400 lines. No additional dependencies.

## Risks

A legacy fixture that omits its mode may reject before reaching the intended
control. Use an otherwise coherent worker, receipt, intent and attempt. Do not
globally label migrated jobs supervised. Changing the mode during a test must
use the private test ledger only. Keep the writer transaction short and never
wait for the manager under it.

## Conformance basis

For every admitted effect, the persisted mode at the claim and locked recheck
must be supervised. For every journal write, the same invariant holds inside
the transaction. An absent mode is unknown. The environment lock serializes
cooperating workers but does not confer ownership. A non-supervised job with an
otherwise matching attempt must not reach manager inspection, archive
publication or cleanup. Recheck after observation and lock acquisition. An
invalidation before settlement cannot create a successful outcome. Existing
comparison, cancellation and pending guards remain necessary. A finite state
matrix and induced interleavings test these implications directly. No solver or
runtime extension is needed.

## Milestones and plateaus

- [ ] Reproduce the missing check on private SQLite storage. Compare a
  migrated job with unknown mode and a foreground job against the same
  supervised history. Capture calls and reopen storage for each comparison.
- [ ] Enforce ownership before observation, before acquiring the mutation
  lock, on entry under lock and before journal writes. Preserve existing
  transition errors for rejected claims and a negative result for ineligible
  recovery. Confirm stale observations cannot authorize publication.
- [ ] Repeat installed and repository checks. Document the shared guard and
  report the remaining host boundaries.

## Acceptance criteria

Require a real supervised success through the same fixture, including lock and
publication. A positive recovery must reach its observer and retain the
unresolved descriptor intent. Require unchanged durable records and no effect
for each ineligible case. Inject loss of eligibility at lock entry and at
completion. Remove each new guard in isolated exports and require a specific
assertion to fail. Do not accept collection failures or skips.

Also verify a committed supervised replay and reject a non-supervised replay. A
malformed mode is a ledger error. Do not convert an unrelated verification
failure into a normal refusal. Check before the first manager inspection, again
after loss observation before taking the lock, and under the lock before
transition. Refuse publication before the anonymous file is created. Recheck
before reserve, evidence and completion. Preserve the primary exception if
settlement fails. Distinguish the existing supervised worker claim from any
future foreground effect. Audit all callers before modifying the shared claim.
If a valid non-supervised caller exists, isolate the guard at the supervised
archive boundary instead.

## Verification plan

Run the focused cases on both sides of the fix. In an isolated checkout-index
export, install the locked wheel into a private external environment and verify
the imported package path and all module bytes before the same tests. Use the
normal managed compiler environment. Run gates one at a time.

```sh
uv run --locked pytest -q tests/test_archive_mode.py
uv run --locked pytest -q tests/test_archive*.py tests/test_job_controls.py
make fmt && make check-fmt && make typecheck && make lint
PYTEST_XDIST_WORKERS=1 make test && make test-workflow-contracts
make audit && make markdownlint && make nixie
```

Record the exact commands for the private installation with the receipt. Do not
claim live execution. Confirm the full hosted checks and review, then requalify
after the parents land.

## Recovery and rollback

Revert this increment as a unit on an incompatible storage or command change.
Keep production dispatch disabled. Do not change any unknown mode or delete
unresolved inventory. Leave private failed cases in the scratch lease until
their evidence is recorded.

## Progress

- [x] Reconcile the candidate call paths and distinguish mode from invocation.
- [ ] Execute the controls and record the results.

## Surprises and discoveries

The shared mutation guard verifies the worker independently of the mode. The
lifecycle gate alone cannot protect separate archive entry points.

## Decision log

Keep a single policy for supervised ownership. Preserve the existing
application, port and adapter direction.

## Outcomes and retrospective

Pending focused, installed, gate and hosted evidence.
