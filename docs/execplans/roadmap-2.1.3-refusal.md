# 2.1.3. Preserve a supervised target refusal across observers

## Purpose and status

This is the durable part of M3 in [the target plan](roadmap-2.1.3.md). A worker
that detects a changed target before dispatch must leave enough evidence for a
later waiter to report exit 6. Today the guard can refuse a controlled command
but its caller cannot distinguish that refusal from another job failure after
restart.

The governing requirements are [roadmap 2.1.3](../roadmap.md), design §8.2, the
job state diagram, the waiting contract in §9 and table 4 in
[the design](../khufu-design.md). The first implementation depends on the
target worker in PR 81 and the version 9 store in PR 89. Combining their source
is an integration step. Live creation, private client qualification and the
real consumer matrix remain required by the parent plan.

## Model and boundaries

A running supervised job has an immutable job identity, an attempt, a current
worker invocation and a control slot. A refusal is a closed reason attached to
one such attempt. The only new durable fact is a refusal alongside the ordinary
running to failed transition. Keep all earlier history, inventory and effects
unchanged. This clarifies the parent plan's ledger preservation rule for
admitted jobs. A pure guard or an unadmitted request still writes nothing.

Only the guard can identify a target mismatch. A matching numeric exit from an
observer or command proves nothing about dispatch. The application owns the
decision, the store owns atomic persistence and the CLI projects the result.
Use existing ports and failure codes. Store no command, observations, caller
strings, credentials, paths or certificate material in the reason.

The linearization point is the commit under the environment lock. Recheck the
same job, execution mode, complete claim, invocation, control row and absence
of pending effects inside the reserved writer. An absent control row is
different from a present row with no requested control. No observer or child
runs inside the transaction. Cancellation or lost ownership takes precedence
over a stale sample, including when observation raises. The same transaction
appends the terminal edge and its matching receipt. A failure at either insert
restores the entire prior snapshot. After commit a competing finalizer cannot
insert a second transition. Pruning must remove the receipt before its parent
and only where ordinary pruning permits it.

## Milestones

1. Reproduce the missing durable classification. Add schema v10 with a strict
   keyed refusal record referencing the matching worker attempt. Validate the
   complete schema and migrate each supported prior version inside the existing
   writer path. Preserve v8 plans and v9 creation records. A reader refuses old
   or future versions without writing. Check malformed schemas, missing
   controls and inconsistent job, attempt and invocation fields. Document the
   representation and reuse boundary in the developers' guide.
2. Connect the supervised target entry under its existing lock, including
   mismatches before observation and at either sample. Exercise real SQLite and
   independent readers. Change one identity field per generated case and
   require zero command calls, no new intent, observation or inventory entry,
   exactly one failed edge and one receipt across reopen. Test takeover,
   control races, pending effects, SQL aborts at both writes and replay. Remove
   each claim and dispatch guard in disposable copies and require its test to
   fail at the intended assertion.
3. Read terminal state and classification in one snapshot, including after
   worker finalization. Plain retrieval succeeds for failed jobs. A waiter
   returns 6 for the recorded refusal and 7 for an ordinary failed job. A
   missing receipt alone cannot establish that an ordinary failed job was a
   refusal. Reject inconsistent retained evidence. Verify concurrent pruning,
   timeouts, command and observer failures with identical codes, bounded JSON
   without decoration, canary absence and unchanged schemas. Document behaviour
   in the users' guide and qualify the installed wheel.

## Verification and rollback

Run these commands sequentially with CPython 3.14 and private test directories
on a supported local filesystem. Retain gate statuses and bounded logs. For
each milestone run the applicable focused tests before the repository gates.

```sh
.venv/bin/python -m pytest -q tests/test_target_worker.py tests/test_target_dispatch.py
.venv/bin/python -m pytest -q tests/test_ledger_schema.py tests/test_jobs_commands.py
.venv/bin/python -m pytest -q tests/test_target_refusal*.py
make fmt
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=1
make test-workflow-contracts
make audit
make markdownlint
make nixie
uv build --wheel --python 3.14 --out-dir "$lease/dist"
sha256sum "$lease"/dist/*.whl uv.lock
```

Use a fresh locked environment outside the checkout for the wheel. Verify its
installed files and import origin, then repeat the database and CLI cases from
a copied test tree. Record exact commands and consumer revisions before
claiming qualification. Do not equate fixture jobs with real cluster evidence.

If a migration fails, roll back the transaction and retain the original
database. Revert the code before any upgrade or restore a verified pre-upgrade
copy with workers stopped and no later work to lose. Never downgrade a live
ledger, infer a refusal from an exit alone or retry an uncertain effect.

## Progress and decision log

On 29 December 2026 the planning review identified a shared claim check and a
conflict between the renamed public verifier and updated storage guards. Retain
the public verifier over the stricter claim check. The storage review
identified the need to distinguish missing control rows and to read terminal
classification atomically. No live dispatch, command registration, new job
state, general metrics backend or change to accepted ADRs is included.

### Review amendments on 29 December 2026

The proposed integration combines PR 89 `2e7c784` and PR 81 `29aa479`. Check
the repaired storage head's hosted results before starting schema changes. Keep
creation DDL at version 9 while raising the current version to 10. Exercise
migrations from versions 1 through 9, including partially populated and
mislabelled schemas, v8 execution modes and plans, and populated v9 requests
and readiness. Verify that upgrading v9 never replays creation DDL.

Require supervised mode and a present empty control slot even for a matching
target. Delete the slot between matching samples and require zero commands.
Recheck ownership after exceptions. Replaying a refused attempt is idempotent.
A refusal for a prior attempt cannot classify another. Preserve readiness
checks before pruning. Bound a read snapshot to a single poll so a waiter
started before commit can observe the terminal edge. Racing pruning may give
the whole outcome or the existing unavailable response. Ordinary observer
timeouts remain exit 9. Preserve command and observer failure classification
even when their numeric values coincide with policy refusal.

Keep a private wheel receipt with the source tree, lock and wheel digests,
installed member comparison, isolated import location and copied pytest node
IDs and results. Compare the installed CLI's exit and bounded output to the
source assertions. Record only sanitized evidence in this document.

### Integration checkpoint

The comparison branch `roadmap-2.1.3-refusal-base` at
`b13bb4277fed881be19bebebead8452f1f036b9e` joins those two revisions. CodeGraph
comparison with their common ancestor identified a verifier rename and its two
callers. The integrated verifier delegates to the current transactional claim
check. Grouping bootstrap references by module resolved a duplication finding
without a rule exception. All nine local gates passed on tree `7e57fcb4`
including 2,579 tests and eleven snapshots.

PR 89's hosted run 52494292288 passed all 2,459 tests but measured 96.98%
coverage against a 96.99% floor. Integrate the test correction and verify the
new base before implementing the migration. Keep the comparison branch out of
release evidence. The decision to implement the refusal receipt is approved
within the existing roadmap. No owner action is required to proceed.

Storage head `2da369d` passed hosted runs 52497048501 and 52497048641.
Assessment 8181989894 confirmed the three storage milestones on inspection. The
combined base `ee385b6` passed all nine gates with 2,590 tests and eleven
snapshots. This removes the coverage blocker for the migration. Live ownership
and acceptance of the full creation task remain open.

### M1 storage and migration on 29 December 2026

The first 13 storage tests failed on `8cfe02e` with no refusal API or table.
The writer now uses schema v10 and inserts only for a matching live supervised
attempt. Both connections verify the latest attempt, its independently stored
invocation and an intact control row. Finalization preserves the receipt. The
existing discard path removes it before deleting workers. The table itself
identifies the single refusal category. Application policy and terminal state
remain M2 and M3 responsibilities.

The previous future-version control correctly failed once version 10 became
valid. It now distinguishes version 11, mislabelled version 9, missing tables
and altered invocation bounds. The migration suite covers versions 1 through
9. Downgrading a disposable populated v10 fixture to v9 after the upgrade
reproduced its original logical dump exactly. The operator guides carry forward
the upgrade corrections from PR 89 at `f738cbc`.

```sh
.venv/bin/python -m pytest -q tests/test_{ledger_schema,ledger_artefacts,job_migration,worker_supervision}.py \
  tests/test_{foreground_migration,image_receipts,plan_storage,creation_storage,target_refusal_storage}.py \
  tests/test_{target_worker,jobs_wheel,foreground_selection}.py --tb=short
```

All 164 focused cases passed. In separate disposable copies, removing the
invocation equality or control lookup failed the corresponding corruption case.
Replaying creation DDL on v9 failed the populated migration case. Each mutation
failed one of 15 storage cases. The lease `graph.bCFyhCGP` retains the focused
selection and mutation results. Scoped Ruff, ty, Pylint, DF12 lint and
CodeScene delta passed. Full gates remain separate.

### M2 supervised refusal on 29 December 2026

The M1 gate rejected unused storage methods in Skylos. Gate M1 and M2 together
so the supervised writer exercises both the insertion and its readback. This
avoids a lint exception. The standalone guard and supervised dispatch share a
check that distinguishes mismatches from returned failures. Under the lock,
recheck the claim and control after blocking observations and before dispatch.
On mismatch, reserve the writer again and recheck authority before recording
the failed edge and receipt together. A failed readback aborts both writes.

The initial focused run produced 18 failures and eight passes. The expanded
selection passed 290 cases, including all 21 individual identity changes,
control races, lost claims, pending effects, SQL aborts, replay and pruning.

```sh
.venv/bin/python -m pytest -q tests/test_target*.py \
  tests/test_{ledger_schema,ledger_artefacts,job_migration,worker_supervision,foreground_migration}.py \
  tests/test_{image_receipts,plan_storage,creation_storage,jobs_wheel,foreground_selection,job_controls}.py --tb=short
```

In separate copies, omitting the open control check failed four of 50 cases,
calling the command on mismatch failed 36 and dropping the receipt write failed
23. Logs in the M1 lease are `m2authority`, `m2command`, `m2write` and
`m2selection4`. Waiting and installed qualification remain M3 work.

### M3 observation and installed evidence on 29 December 2026

Five of the first seven bounded tests failed on `c543a47`. Ordinary failure hid
the refusal, including across concurrent pruning. Inconsistent evidence was
accepted or timed out. Use one read snapshot per poll, including the
classification, then release it before the observer sleeps. Keep the existing
state-only observer on the same polling loop. Reject a receipt for a failure
entered from reconciliation.

Review comment 8182963358 identified two further gaps. Ten tests reproduced
stale ownership after an observer raised `OSError` and two reproduced an
unrelated environment in a control row. Recheck the claim in `finally` and join
the control to the job by both identity and environment for inserts and reads.
A still-authorized observer propagates its original exception.

The private lease `graph.bCFyhCGP/m3/qualified` records source and installed
node IDs, hashes, member comparisons and subprocess results. The staged tree
before documentation was `5e54aa897b5ffe4ce639669496e8891ff0742367` with
package tree `bc7ba33bf1b02e4cb8d630640580159f683fa183`. SHA-256 digests were
`3435f772c181293a096bb1f2917a6434fb748c1aa8c240adb1e5ea4bb236adbd` for
`khufu_cli-0.1.0-py3-none-any.whl` and
`4e4b4b35d93df7a258d2f3bf944a99801583e5185d4bb58a31bb062e32b09e1c` for
`uv.lock`. With a fresh absolute lease path, reproduce the copied selection
from a staged candidate as follows.

```sh
mkdir -p "$lease/candidate" "$lease/run"
git checkout-index -a --prefix="$lease/candidate/"
cd "$lease/candidate"
uv build --wheel --python 3.14 --out-dir "$lease/dist"
UV_PROJECT_ENVIRONMENT="$lease/venv" uv sync --locked --no-install-project --python 3.14
uv pip install --python "$lease/venv/bin/python" --no-deps "$lease"/dist/*.whl
cp -a tests "$lease/run/"
cd "$lease/run"
"$lease/venv/bin/python" -m pytest -vv tests/test_target_refusal*.py tests/test_target_{worker,dispatch}.py \
  tests/test_jobs_commands.py tests/test_job_{controls,recovery}.py tests/test_ledger_schema.py --tb=short
"$lease/venv/bin/python" -m pytest -vv tests/test_agent_context.py::test_wire_schemas \
  tests/test_protocol.py::test_schema_controls tests/test_protocol.py::test_success_schema --tb=short
```

All 192 cases passed at source and from the installed package on CPython
3.14.7. Eight additional installed schema checks passed. The public schema tree
remained `8aff9e8cfc48d87ccad8c9ec91b0e3a906528868`. Isolated import resolved
under the fresh environment. All 129 wheel payload files matched the installed
bytes and hashes, excluding the regenerated record index itself. Four
additional private checks invoked the installed executable. Plain reads,
recorded refusals, ordinary failures and observer expiry returned 0, 6, 7 and 9
respectively. A process already waiting at commit saw the refusal. Every
response occupied one channel and a single line of at most 365 bytes without
terminal decoration. No invocation canary appeared.

Removing snapshot protection failed the pruning test with exit 7. Dropping
refusal projection failed three tests. Omitting the prior running state check
misclassified the reconciliation control. Scoped lint and CodeScene checks
passed. Full gates remain separate.

The warm candidate references are Episodic
`341e56ad06451a4de0db609b59e72045fc82ee04` and Ghillie
`fcd348bb52c7dd934aeca7973ce43e4a443657ae`. These controlled ledger checks did
not run either application or qualify a live cluster, platform lock,
publication or adoption. Keep the parent roadmap task open.

### Guard mutation evidence on 29 December 2026

At `e6167597652e3a4b57cc0dae16108d089eb9a1ec` all nine local gates listed above
passed, including 2,681 tests and 11 snapshots. Hosted runs
[CI](https://github.com/leynos/khufu/actions/runs/52506312361) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52506312335) both
succeeded at that head. These results precede the following test repairs for
[review 8183438706](https://github.com/leynos/khufu/pull/90#issuecomment-8183438706).

Two mutants initially survived. C10 reached an independently illegal failed
edge when the observer returned no sample. Supply matching samples and require
zero reads with pending work. C22 reached the final authority check after
comparing a stale second sample. Count comparisons as well as dispatches.
Supply a spare valid sample to expose continued dispatch after first-sample
drift. Verify that neither a later storage error nor a missing insert can
satisfy an earlier authorization or rollback assertion.

The following selection passed all 159 cases both at source and in a copy
without the source package using the M3 wheel. The production package tree is
unchanged. All nine local gates passed with 2,690 tests and eleven snapshots on
tree `e638e2a6df75b74f587aa03e414aa65d72399d97`. The audit excluded the
unpublished local project. At `63329a5d5338c1cb64cd3ad9b5ab777b1a22abe9`,
[hosted tests](https://github.com/leynos/khufu/actions/runs/52509864740) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/52509864949)
passed. CodeScene found no issues against `ee385b6`.

```sh
.venv/bin/python -m pytest -q tests/test_target_refusal*.py tests/test_target_{worker,verification}.py \
  tests/test_control_boundaries.py tests/test_job_controls.py --tb=short
```

For each receipt below, start with a disposable copy of that production tree
and the indicated test, remove the named check or introduce the stated dispatch
fault, then run `python -B -m pytest -q --tb=short` with that single node. Each
of the 69 final runs exited 1 at the stated assertion. The private lease
`graph.bCFyhCGP/perguard` contains the exact substitutions, individual logs and
node index `matrix.log` with SHA-256
`c970f34dca58a6b91ca986c9ae1db56839d7944a85ec1b21be25f4509293d648`. Numbers
grouped below correspond in order to the listed checks and cases.

#### Claim, lock and persistence boundaries

- C01 removed the local stop check. `test_terminal_owner` detected a worker
  query before rejection. C02 and C04 removed worker equality and running state
  respectively. `test_stale_worker` admitted a wrong invocation and a stale
  worker.
- C03 removed cancellation and C05 bypassed the first claim.
  `test_cancel_before_lock` admitted a cancelled owner and opened a lock after
  cancellation respectively. C06 skipped the second identity check.
  `test_job_replaced_while_waiting` admitted a changed plan. C07 omitted the
  lock. `test_exclusion` acquired a competing descriptor.
- C08 and C09 omitted supervised mode and open control checks. `test_race`
  lost the expected `TransitionError` on mode replacement and control deletion.
  C10 removed pending-effect detection. `test_pending` lost that exception. C19
  removed the first authority check. The same test detected a read.
- C11 and C22 omitted sample revalidation. `test_race` compared stale first
  and second samples after control deletion. C20 checked only normal returns.
  The second observation's `OSError` masked ownership loss. C21 bypassed the
  claim recheck and a finalized worker escaped rejection on sample two.
- C12 and C13 removed the last command and refusal checks.
  `test_last_writer_race` lost `TransitionError` after a matching comparison
  and detected a stale write after drift.
- C14 removed receipt readback. `test_readback_failure` lost
  `TransitionError`. C23 removed receipt insertion. The same test recorded zero
  saves. C24 omitted the failed edge. The history trigger in
  `test_atomic_abort` no longer raised `LedgerError`. C25 bypassed refusal
  persistence and C26 dropped its return value. `test_replay_and_prune`
  detected a missing receipt and missing failure respectively.
- C15–C17 removed denial, invocation presence and job presence separately.
  `test_claim` lost `TransitionError` for each corresponding case. C18 ignored
  complete job equality. `test_changed_job` accepted another plan.

#### Dispatch and identity boundaries

- D01 skipped the environment digest. `test_wrong_environment` attempted a
  foreign operation. D02 sampled only once and D07 dispatched twice.
  `test_exclusion` rejected both operation sequences.
- D03 and D10 accepted missing first and second observations respectively.
  `test_missing` lost the refusal. D04 and D05 ignored returned failures in
  inspection and dispatch respectively. `test_forward_failure` counted one
  command instead of zero. D06 dispatched on mismatch. `test_replay_and_prune`
  detected the forbidden command.
- D08 omitted node verification. `test_single_disagreement` dispatched after
  independent administrator marker UID drift. D09 omitted comparison with
  recorded readiness. `test_decoded_replacement` admitted a coherent UID
  replacement. D11 and D12 bypassed client matching. `test_locked_drift`
  detected dispatch after fingerprint drift at either sample.
- F01–F03 removed client path, environment and fingerprint equality one at
  a time. Each corresponding `test_single_disagreement` counted a command.
- P01–P07 made `test_invalid_record` accept a relative path, double root,
  root parent, embedded NUL, wrong basename, traversal and noncanonical
  spelling respectively. P01 removed both absolute-path predicates together
  because a single slash root already implies an absolute POSIX path.

#### Receipt integrity

- S01–S06 removed the read checks for a clear control, supervised mode,
  matching environment, invocation, attempt and newest worker respectively. S20
  allowed denial. Each corresponding `test_inconsistent_read` lost its expected
  `LedgerReferenceError`.
- S07–S12 removed the write checks for a clear control, supervised mode,
  matching environment, invocation, live worker and newest attempt. S19 ignored
  zero inserted rows after control deletion. S21 allowed denial. Each
  `test_inconsistent_write` lost `LedgerReferenceError`. The two denial
  fixtures inject an otherwise impossible row on a separate test connection to
  distinguish the query guard from the table constraint.
- S13 and S16 accepted a wrong attempt and denied caller in
  `test_invalid_owner`. S14 and S15 accepted matching invalid invocation values
  on write and read in `test_invalid_invocation`. S17 accepted a stopped caller
  in `test_stopped_owner`. All five lost `LedgerReferenceError`. S18 permitted
  insertion outside a transaction in `test_record`, losing the required
  `LedgerError`.

### Integrate the revised creation ledger

Merge `00b28e1` into `51d5886`. The updated base includes #89 at `00e41f0`.
Retain the schema 10 diagnostic, reader range and refusal table alongside the
version 9 upgrade notes. The zero-context patch ID for `khufu` and `tests`
remains `d065694589e096cd228b7d75de8018fe6aa382af`. Repeat the nine gates on
this combination. Earlier installed receipts apply to their respective wheels.
Keep the v11 local refusal increment separate.

The merged tree `885929e3` passed 2708 tests and 11 snapshots. Lint failed on a
similar block of typing imports in `job_controls.py` and `job_console.py`. The
console now names the repeated settings callback type once in its typing block.
Its three consumers share the private alias. This changes no command or runtime
dependency. The earlier patch ID applies only before this adjustment.

Running `.tools/nose/nose query --root khufu all` found one family before the
repair and none afterwards. Scoped Ruff, ty, Pylint and DF12 checks passed. The
following focused selection passed all 65 cases. Repeat the full gates against
the repaired tree.

```sh
uv run --locked pytest -q tests/test_jobs_commands.py tests/test_job_controls.py tests/test_job_recovery.py --tb=short
```

All nine gates passed on `9876fa74` with 2,708 tests and eleven snapshots. The
CPython 3.14.7 installed wheel SHA-256 was
`0cf63cab0e654296e3358fec5a3c49a6e72d58f3b3f26cda38a8a333dbbf1a9e`. The lock
digest was `4e4b4b35d93df7a258d2f3bf944a99801583e5185d4bb58a31bb062e32b09e1c`.
All 129 installed files matched. The same 240 source and installed cases
passed, including eight schema and three consumer contract checks. Four more
installed CLI cases returned 0, 6, 7 and 9 with one JSON line each of at most
365 bytes. The waiting process observed refusal. All private exports, tests,
wheel directory and environment were removed.

### Reproduce the integrated wheel selection

The `0cf63cab` wheel used staged tree
`9876fa74f40933c0112ce8461885948132f37fa7`. Comparing that tree with published
commit `2157bbce8d8508d7e12ef54da77460409391412d` showed only this plan
changed. The package tree was `2da909891e0a240eeb5449e0c21ba6be7fad83dc` and
the schema tree was `8aff9e8cfc48d87ccad8c9ec91b0e3a906528868`.

The private marathon lease retains `refusal90.f35tWGJQ/requal.izWh9YT2/RECEIPT`
and the adjacent `source`, `main`, `extras` and `cli` logs, JUnit XML and sorted
`.nodes` files. The 229 main cases and 11 extras matched all 240 source
identifiers exactly. The SHA-256 of `source.nodes` was
`b3747f48ab5637cffe8e40e579db60b963f2366b579274a4609516b7114eb96e`. The four
additional subprocess cases are in `cli.nodes`. All four reports had zero
skips, errors or failures. Each 240-case run passed two snapshots.

The three cases in `test_submission_consumers.py` checked contract scopes,
refusal channels and acknowledgement. The scope test used the following Khufu
inputs at the published commit under `tests/fixtures/contracts/`.

- [Episodic](../../tests/fixtures/contracts/episodic.toml)
  had SHA-256
  `e024a7ca58adfe550f9e34bdd368a2b8b23a7a0410151573fe88e64112ab70aa`.
- [Ghillie](../../tests/fixtures/contracts/ghillie.toml)
  had SHA-256
  `957f560095fc4af35fe84e2537493576f77d147fc694b7872c2aca71d59fa08f`.

These inputs produced four distinct job identities across environment and run
creation. No consumer checkout was used. The earlier warm candidate revisions
remain separate from this fixture evidence.

From a clean index at `2157bbc`, use Bash with `lease` set to a fresh absolute
directory and `receipt` set to the retained receipt directory. The private
`verify.py` checks isolated import origin, installed bytes, wheel and installed
record hashes, and matching package sources. The private CLI harness invokes
the executable beside the interpreter. The following commands group the
original arguments into arrays for reuse.

```bash
set -eo pipefail
unset PYTHONPATH
export UV_OFFLINE=1
mkdir "$lease/candidate" "$lease/run"
git checkout-index -a --prefix="$lease/candidate/"
cp "$receipt/verify.py" "$lease/"
cd "$lease/candidate"
uv build --wheel --python 3.14 --out-dir "$lease/dist"
UV_PROJECT_ENVIRONMENT="$lease/venv" uv sync --locked --no-install-project --python 3.14
py="$lease/venv/bin/python"
uv pip install --python "$py" --no-deps "$lease"/dist/*.whl
sha256sum uv.lock "$lease"/dist/*.whl tests/fixtures/contracts/{episodic,ghillie}.toml
cp -a tests "$lease/run/"
cd "$lease/run"
"$py" -I "$lease/verify.py"
main=(
  tests/test_target_refusal*.py tests/test_target_{worker,dispatch,verification}.py
  tests/test_control_boundaries.py tests/test_jobs_commands.py
  tests/test_job_{controls,recovery}.py tests/test_ledger_schema.py
)
extras=(
  tests/test_agent_context.py::test_wire_schemas tests/test_protocol.py::test_schema_controls
  tests/test_protocol.py::test_success_schema tests/test_submission_consumers.py
)
"$py" -m pytest -vv "${main[@]}" --tb=short --junitxml="$lease/main.xml"
"$py" -m pytest -vv "${extras[@]}" --tb=short --junitxml="$lease/extras.xml"
cp "$receipt/test_installed_cli.py" .
"$py" -m pytest -vv -s test_installed_cli.py --tb=short --junitxml="$lease/cli.xml"
cd "$lease/candidate"
"$py" -c 'from pathlib import Path; import khufu; assert Path(khufu.__file__).is_relative_to(Path.cwd())'
"$py" -m pytest -vv "${main[@]}" "${extras[@]}" --tb=short --junitxml="$lease/source.xml"
```
