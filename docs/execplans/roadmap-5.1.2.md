# 5.1.2. Run an owned foreground job without a user manager

Status: APPROVED. Enable mutations only after 2.2.5 qualification.

## Purpose / big picture

A user without a usable systemd user session can keep a validation process open
until it finishes. Its durable job and report say that closing or losing the
process can interrupt execution. A fresh process can recover a lost attempt
without repeating an uncertain effect. A reachable user manager continues to
provide detached execution and independent observers.

## Conformance basis

Follow roadmap 5.1.2, accepted ADR 0003 (1.1.3), ADR 0002, terms of reference
v0.1 dated 17 October 2026 and Khufu design sections 5, 9, 10.2–10.4, 11.1–11.6
and 13. Inspect the corresponding documents in the qualified predecessor. Draft
observations use roadmap-2.2.4 HEAD `875420a2b78d05f559cd91c9dcc2970d58ac98da`,
staged tree `a448e7c7e33208243299fc46a1b69c832181a8c2` and runtime tree
`8c95596f54aa7a3a3455ce1c3a51d7e164222a21`. These trees are review inputs. The
initial implementation base was PR #76 at
`7e5833d9b223d3ec421055871d2dca4a81cf9abc`. Its runtime tree matches that
reviewed above. All nine local gates and the installed systemd witness passed.
The PR remains open.

The roadmap requires 1.1.3 and 2.2.4. EP-M1 can prepare pure policy and storage
after both qualify. Require qualified 2.2.5 before enabling any mutation or
exercising a foreground effect. Its per-environment lock, cancellation and
observer interfaces are mandatory integration dependencies. EP-M2 and EP-M3
need the actual shared operation from 2.4.2 and report producer from 2.5.1 for
integrated acceptance. Use the same lock and observation API for both execution
modes. Do not construct another engine, lock policy or report format if a
downstream component has yet to land. Keep the core work independently testable
and record the precise missing seam. Task 5.1.3 depends on this work. The
estate manifest is independent.

## Context and orientation

The 2.2.4 draft uses `khufu/application/submission.py` for reservation.
`submit` requires trusted matching manager evidence before touching storage.
`khufu/application/supervision.py` dispatches a newly created receipt only. The
writer commits the reservation before a separate attempt transaction. Replay
can encounter a job with no worker row. That gap cannot establish foreground
ownership. `khufu/ports/supervision.py` exposes the manager probe and worker
store. The concrete probe in `khufu/adapters/commands/supervision.py` currently
returns the same absent value for a bad bus override, root UID, timeout and
missing manager. `khufu/worker.py` verifies cgroup and invocation identity. Its
current production entry refuses to claim successful application execution. The
successful 2.2.4 barrier fixture only exercises supervision.

The v3 ledger records service details. `khufu/adapters/ledger.py` is already
385 lines. Reuse the ledger port and extract cohesive persistence operations if
needed. The existing submission and supervision services total 169 lines. The
worker, supervisory model and four relevant test modules add 765 lines. Earlier
1.3.1 expanded from 100 to 250 code lines for missing workflow checks. No
comparable repeated increase for foreground work was found. Plan for migration,
crash and installed-host witnesses from the outset.

## Constraints

Keep rootless Linux, private local SQLite storage, Cuprum command effects, the
generated registry, a single worker operation and one response writer. Preserve
existing ownership, resource and platform checks. No alternative provider,
daemon, rootful fallback, nested scope, manager manipulation or unapproved
public flag. Do not weaken detached checks or forge a Manager. Read-only
commands never require a manager. Never include a PID, environment dump,
credentials, rejected values or private paths in public diagnostics. Do not
start a second worker after a timeout, lost start reply, denial, identity
mismatch or duplicate submission. Do not modify accepted ADRs.

## Tolerances (exception triggers)

Set BASE to the verified immediate predecessor SHA. Use
`git diff --cached --numstat "$BASE"` with all intended files staged and
`git diff --numstat "$BASE"...HEAD` after committing. Count additions minus
deletions independently by purpose. Exclude ExecPlans. Allow 1,500 code lines
for selection and service integration (300), storage and recovery (300), tests
and installed probes (700) and contingency (200). Allow 120 configuration lines
for fixtures and schema declarations including 30 contingency and 160 prose
lines for the guides, roadmap and design including 30 contingency. Executable
workflow hunks and test harnesses count as code. No generated exclusions. Keep
each code file within 400 lines. Reassess before exceeding a category, adding
dependencies, changing the substrate or weakening a guard. If public selection
semantics conflict with the accepted design, document the decision needed and
continue independent verification.

## Risks

A generic failed probe can turn a configuration error into unintended local
execution. Preserve distinct reasons and fail closed on ambiguous evidence. A
live process can be mistaken for a lost one by a racing reader. Require
exclusive lifetime evidence and a second transactional state check. A process
killed with SIGKILL cannot run a finalizer. Recovery has to occur on a
subsequent explicit reconciliation. Unexpected effect outcomes and missing
reports remain visible. Never claim immediate guaranteed persistence by a dead
process.

## Verification plan

Model a scoped key as mapping to one frozen plan and job. Each attempt has one
immutable execution mode, an owner claim, ordered evidence and job state. The
report reads its mode from the same persisted attempt. Existing jobs without
reliable mode evidence stay explicitly unresolved. No service result or missing
unit implies a foreground attempt.

For a new request, validate the local owner, environment and plan. A reachable
running or degraded user manager selects supervision even without lingering. A
confirmed absent user session allows synchronous foreground execution. Preserve
exit 3 without a queued job for root, unsafe bus selection, ambiguous probe
failures and mismatched owner or environment. Follow the established doctor
contract for distinguishing absence from uncertainty. Never treat a failed
detached start as a fresh mode-selection opportunity.

An atomic reservation publishes the key, job and durable mode together. Mode is
not part of the idempotency key. A repeat with a changed plan returns exit 5.
An exact replay preserves the original mode, history and job identity even
across a manager change. No second effect can follow replay. Confirm these
properties through an independent SQLite reader, racing callers and forced
rollback between writes. Use the existing transaction boundary without nesting
a second writer.

### Ownership and lock order

Use a stable, private, per-job Linux advisory lock to establish the lifetime of
a foreground owner. Open descriptor-relative with no symlink following. Check
file type, owner and permissions. Never unlink the lock underneath a contender.
Neither lock descriptor passes to children. A PID or process group number alone
proves no identity. Keep both locks distinct from the SQLite writer reservation.

For every path requiring multiple locks acquire the job lifetime lock first,
the 2.2.5 environment mutation lock second, and only then a short ledger writer
transaction. Release in reverse order. A path needing only a subset keeps that
order. Never acquire or wait for an OS lock while holding a database
transaction. Never hold a transaction across external effects, probes, process
waits or cancellation grace periods. Use finite deadlines. Read-only observers
acquire neither OS lock.

1. For a new foreground candidate allocate a prospective job identity through
   the existing identity source. Acquire its lifetime lock, then reserve the
   job, key and mode in a short writer transaction with no environment effect.
   Confirm the committed ID matches the locked identity. On replay or conflict
   release the unused claim. A replay never starts a worker.
2. Keep the lifetime lock through terminal commit. Before state-sensitive
   execution acquire the environment lock and recheck the attempt and any
   cancellation request in a short transaction. Hold the environment lock for
   the entire state-sensitive run, including outcome recording and
   reconciliation. Before accepting a new effect, check for unresolved prior
   work in the same environment. Refuse or defer a conflicting mutation pending
   reconciliation even if a dead owner released its OS locks.
3. Recovery reads a snapshot, releases the reader, and tries the original
   lifetime lock non-blockingly. On contention the owner may still be alive. On
   success obtain the environment lock, then re-read the attempt, mode and
   state in a short writer transaction. Only a matching nonterminal foreground
   attempt can be marked interrupted. Permission errors, missing evidence or
   lock timeouts prove no loss. Never resolve a different job while holding
   this job's claim. Release and restart in canonical order.
4. An owner may die while its children or accepted external operations
   survive. Establish descendant identity through the existing 2.2.5 ownership
   mechanism and re-observe external effects. Stop only verified owned groups
   with bounded grace. Ambiguous identities forbid signalling or replay.
   Preserve indeterminate evidence and block unsafe mutation. Cancellation
   first commits the durable request in a short transaction. Let the live owner
   respond without waiting on its own lifetime lock. Reconcile a lost owner
   through step 3. Cancellation never authorizes deletion or implies rollback.

Assume cooperating local writers, private stable directories, OS lock release
on process exit and SQLite atomicity. A fork that inherits a lock invalidates
the loss argument. Exercise descriptor inheritance with a surviving child.

The worker transitions queued to running, commits intent before effect, and
records the observed result before terminal completion. Successful execution
implies a durable outcome, never merely a process exit. Losing a queued or
running owner records interrupted via legal transitions. A reader alone never
mutates history. Recovery preserves pending intents and enters reconciliation
before any retry. The two histories on either side of an unrecorded effect are
indistinguishable until the real observer reports evidence. Preserve
indeterminate outcomes for unsafe replay. A stale completion cannot alter a new
attempt. These invariants follow by checking every legal transition and
preserving ownership across commits. Hypothesis explores sequences. Real
process tests exercise the OS assumptions. A solver over simulated locks would
not establish the external guarantees.

## Plan of work and milestones

### EP-M1. Select and persist ownership through the existing submission path

Before editing, verify the qualified 2.2.4 base and inspect its execution,
storage and reporting seams through CodeGraph. Reconcile this plan with any
changes. Start with failing selection and replay tests. Refine the probe's
typed outcomes, keeping session effects in the adapter and the selection rule
pure. Share the scoped reservation decision across modes. Persist the mode in a
forward migration with strict fields, preserving existing service rows,
histories and pending jobs. Exercise v3 reopen, interrupted migration, unknown
future versions and independent reads before and after commit.

Use a finite matrix of manager conditions and required refusals. Run the
existing supervised witness unchanged. Inject a defect that equates every probe
failure with session absence. Require the unsafe-override case to detect the
incorrect reservation. Remove mode from the transaction in a temporary copy and
require the fresh-reader invariant to fail. Restore both. Record the migration
evidence, coverage and remaining integration seams.

### EP-M2. Exercise owner loss and shared reporting

Add failing tests in `tests/test_foreground_recovery.py` before connecting the
existing worker body to the invoking process. Never put a test fixture entry
point into production. Exercise process death after reservation, after intent,
after the external effect but before observation, and after terminal commit. A
controlled effect writes one marker under a private test directory. Use a
bounded Cuprum child with an explicit barrier. Terminate only the exact test
child. Reopen the ledger from another process and verify state before and after
explicit reconciliation. A live control must retain its claim. Run two recovery
contenders and require exactly one interruption on confirmed owner loss.
Demonstrate a child alive after the parent dies using a test-only marker and
bounded release barrier. Prove neither descriptor is inherited, a competing
mutation cannot pass unresolved work, and unrelated processes remain untouched.
Check queued and running cancellation, repeated requests, bounded graceful stop
and an ignored stop requiring escalation under 2.2.5. Verify an interrupted
cancellation reconciles before retry. Test same-key repeats while live, after
interruption and after completion. Kill the owner immediately after terminal
commit but before returning to the caller. Reopen and reconcile twice. The
original terminal outcome, events, report fields, job ID and effect count must
remain unchanged. During an unresolved effect the count cannot increase until
policy and observation permit a new attempt. Run a concurrent supervised worker
against the same environment and require serialization. An unrelated
environment can proceed within global limits. Disable the lifetime check
temporarily and require a live-owner test to fail.

Use the shared 2.5.1 report model and actual job observation service. Agree the
field names with the integrated producer before changing the public schema.
Proposed fields are `execution.mode = "foreground"` and
`execution.detached = false` on both job and report, with the stable warning
`FOREGROUND_PROCESS_LOSS` explaining that losing the invoking process
interrupts the job. Reuse equivalent existing fields if present. Assert the
same job ID and recorded attempt, the exact typed values and warning in
canonical JSON and corresponding JUnit properties. Read the stored report from
a separate process after a manager state change. Compare both successful and
failed outcomes. Do not invent a successful report for a killed job. If
completion already persisted before the crash, retain its terminal result.
Remove the warning temporarily and require the report assertion to fail.

### Observer and owner behaviour

Design sections 9 and 10.3 bind exit 130 to SIGINT interrupting a client while
the worker continues. Exercise this with a detached observer and a separate
observer of a foreground job. Verify the same worker still progresses. An
independent `jobs get --wait --wait-timeout 1s` must exit 9 without cancelling,
changing execution deadlines or terminating either worker. Exercise `--timeout`
separately as the actual execution deadline. Use the existing bounded
single-document channels on all observable outcomes.

A foreground owner remains until completion. It cannot truthfully acknowledge
detached submission or stop waiting while still running in the same process. On
owner SIGINT preserve committed intents, reconcile owned children and record
interrupted work when possible. A subsequent waiting observer sees exit 10 for
interrupted or indeterminate work. SIGKILL itself returns no Khufu envelope. A
later recovery process establishes the interruption.

The design does not specify how a submitting foreground owner should honour an
explicit observer-only timeout, or the immediate exit of an owner interrupted
by SIGINT. First check whether the integrated 2.2.5 interface already settles
these cases. Prefer a synchronous foreground submission and an explicit
pre-effect input refusal for an incompatible observer deadline. For a caught
owner interruption prefer exit 10 when work is interrupted. Use 130 only for a
client interruption with a surviving worker. If the existing public contract
instead requires a detached return or 130 for the owner, record the exact
conflict and request owner adjudication before changing those semantics. No
such decision is needed for storage or for independent observer tests.

Add `tests/features/foreground.feature` with bindings in
`tests/test_foreground_bdd.py` and keep these scenarios synchronized.

```gherkin
Feature: Foreground execution without a user manager
  Scenario: Complete in the invoking process
    Given a verified local session without a user manager
    When the caller submits a valid job and remains alive
    Then the job and report identify the same completed attempt
    And both record execution.mode as foreground and execution.detached as false
    And the report warning FOREGROUND_PROCESS_LOSS explains interruption on process loss

  Scenario: Preserve the terminal commit when the reply is lost
    Given a foreground job with a committed successful result
    When its owner dies before replying and the same key is submitted again
    Then the original job and result survive without another effect

  Scenario: Expire a separate wait
    Given a live foreground job and an independent waiting observer
    When the observation deadline expires
    Then the observer exits 9 and the same foreground owner continues

  Scenario: Cancel a live owner with a surviving child
    Given a foreground job with an identified running child
    When the caller requests cancellation twice
    Then a durable request precedes the bounded stop and reconciliation
    And unrelated processes remain untouched

  Scenario: Lose the owner with an unresolved effect
    Given a foreground owner holding a committed step intent
    When the owner dies and a fresh process reconciles the job
    Then the job is interrupted and the intent remains available for observation

  Scenario: Retain a detached worker after observer loss
    Given a reachable degraded user manager and a verified running service
    When the waiting observer exits
    Then the same service invocation continues

  Scenario: Distinguish an observer signal from owner loss
    Given a live foreground job and a second process waiting for completion
    When the waiting process receives SIGINT
    Then the observer exits 130 and the foreground owner continues
```

### EP-M3. Qualify the installed wheel and report on real sessions

Identify an already authorized Linux runner or session through the host
inventory. Record the runner identity, account authority, isolation policy and
access route without credentials. Prefer a provisioned CI runner with a
documented non-login execution context and no user manager. Verify that the
runner has an approved local filesystem for the ledger, CPython 3.14, the
locked dependencies and the tools required for the chosen workload. Use the
normal job or session interface only. Do not log into another account, modify a
service or session, transfer private repository contents to an unapproved host,
or remove environment variables to force absence. If no approved candidate
exists, report the missing runner and request an authorized ephemeral non-root
runner without user systemd. Proceed with the local fault matrix and managed
control independently.

Run the following checks within that job before the installed probe. Capture
only the non-secret status, UID classification, socket-presence booleans and
manager result. Corroborate manager absence with the runner's provisioning
contract or a read-only observation of the matching user service on this host.
A failed client call alone is inconclusive.

```sh
set -eu
test "$(id -u)" -ne 0
test "$(uname -s)" = Linux
test ! -S "/run/user/$(id -u)/bus"
test ! -S "/run/user/$(id -u)/systemd/private"
if command -v systemctl >/dev/null; then
  rc=0
  timeout 5 systemctl --user is-system-running >/dev/null 2>&1 || rc=$?
  test "$rc" -ne 0
  test "$rc" -lt 124
fi
```

A timeout, unexpected socket, conflicting observation, stale local override or
degraded but reachable manager disqualifies this absence witness. Verify the
classification again after the test. The commands observe a specific runner
configuration and do not define production selection policy.

Use an authorized non-root Linux account without a usable user systemd session.
Independently establish manager absence and verify the actual adapter decision.
A mocked manager, clearing bus variables on a managed host, hiding systemctl,
or a deliberately invalid address does not qualify. Never disable a manager,
edit lingering or disrupt another session. A rootless container without systemd
can supplement absent-session coverage for the isolated process fixture. Do not
present it as validation of host cluster prerequisites. If no qualifying host
is available, record the specific missing witness and keep acceptance open.

Build a wheel and run its installed code from outside the checkout with no
source import path. The probe must use the shared service, actual session probe
and real ledger. Require proof the process executing the bounded job is the
invoking process, zero transient starts, completed work and an independent read
of the recorded mode and warning. Repeat with an interrupted owner and exercise
a managed-session control against the same wheel. Bound each child wait to 30
seconds and the local witness to 180 seconds. Bound actual consumer runs by the
reviewed frozen plan deadlines. A timeout blocks acceptance.

Use the existing pinned Episodic and Ghillie contracts to check independent
identities, the top-level and nested Secret bindings and their distinct
functional check declarations. Keep contract observations separate from
successful live application operations. For the downstream integration witness,
use the existing installed plan/run and report flow from tasks 2.4.2 and 2.5.1
against a qualified consumer. Record the exact consumer commit, platform lock
digest, image identities, operation, status, report digest, recovery and
teardown. If that path requires an unavailable host capability, preserve the
concrete refusal and do not manufacture a passing report.

## Concrete steps

Use the verified task worktree. Record the initial failing assertion before
each implementation. Run applicable focused tests after each repair. Set the
private, absolute scratch lease path in `lease` from the active run. Keep build
output outside /tmp. Run gates one at a time through the designated scrutineer,
preserving exit statuses and bounded logs for each milestone.

```sh
set -eo pipefail
export UV_PYTHON=3.14
git branch --show-current
git status --short --branch
git rev-parse HEAD
uv sync --locked
uv run --locked pytest -q tests/test_foreground_selection.py tests/test_submission*.py
uv run --locked pytest -q tests/test_foreground_recovery.py tests/test_foreground_bdd.py
uv run --locked pytest -q tests/test_worker_supervision.py tests/test_supervision_state_machine.py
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

Create `tests/test_foreground_wheel.py` as a directly invoked qualification
harness with a main guard. Follow docs/scripting-standards.md. Resolve its
absolute path before leaving the checkout. Use a fresh private directory for
each invocation. Install the same hashed wheel and locked runtime closure on
each qualifying host. Verify the wheel digest again after transfer.

```sh
: "${lease:?set the private lease directory}"
b=$(mktemp -d "$lease/foreground.XXXXXXXX")
probe="$PWD/tests/test_foreground_wheel.py"
uv build --wheel --out-dir "$b"
sha256sum "$b"/*.whl
uv venv --python 3.14 "$b/.venv"
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$b/.venv/bin/python" "$b"/*.whl
(cd "$b" && env -u PYTHONPATH timeout 180 .venv/bin/python -I "$probe" --require-absent-manager "$b")
```

On the managed control host repeat the 2.2.4 installed-service witness from its
ExecPlan with this same wheel. Reuse the operative plan/run/report examples
below after checking the integrated descriptor spellings. Supply the exact
verified plan and report IDs from the preceding response, using the isolated
consumer workspace and an unused non-sensitive request key.

```sh
khufu plan create --app episodic --suite smoke --json
khufu run create --plan "$plan" --idempotency-key "$key" --wait --json
khufu report get "$report" --deliver stdout --json
```

Require exit zero, one JSON document and empty stderr on success. Never infer
report content from the job alone. Verify the installed executable origin
before using these commands. Record any changes to example syntax and actual
host setup before claiming acceptance.

## Validation and acceptance

Only mark 5.1.2 complete after a real foreground job, actual report with weaker
durability, abrupt process loss, replay safety, detached control, and gates
have succeeded. Keep consumer smoke evidence separate. Confirm no credential
canaries in public output, ledger or retained evidence. Update the design, user
and developer guides to describe the actual selection and recovery rules, then
update the roadmap. Keep ADR 0003 unchanged.

## Idempotence and recovery

Reuse a caller key only for its original scoped plan. After interruption read
the committed mode, owner and intent before any new action. Confirm ownership
independently before cleaning up a test target. Do not replay a migration,
delete an uncertain resource, signal another job, erase history or downgrade a
ledger. Retain the compatible reader and use a reviewed forward migration for
any correction. Roll back the code in reverse dependency order and retain all
user records.

## Progress

- [x] 2026-12-27 15:55 UTC. Read the accepted decision, roadmap, design and
  staged 2.2.4 supervision and submission contracts. Drafted in leased scratch.
- [x] 2026-12-27 15:57 UTC. Revised the draft after peer review to require
  2.2.5 before mutations and separate owner loss from observer interruption.
- [x] Reviewed the verified predecessor runtime and incorporated independent
  design review before the planning checkpoint.
- [x] 2026-12-27 16:12 UTC. EP-M1 storage and selection verified with focused
  tests and managed witness. The gate receipts follow below.
- [x] Record the gates for `dc67787` and integrate `a587dc6` locally.
- [x] Record full gates and hosted checks on `f67c4b4`.
- [x] Verify explicit session replay and integrate `ada2a94` locally.
- [x] Record gates on `27ad910` and test supervisor replay with controlled
  session absence and migrated job controls.
- [ ] Repeat gates and qualify manager-change replay through the live path.
- [ ] EP-M2. Verify loss and report semantics.
- [ ] EP-M3. Qualify real sessions and the integrated report.

## Surprises & discoveries

The original session probe conflated absence with unsafe and inconclusive
outcomes. The 2.2.4 real worker test verifies a finite fixture while the
production entry has no connected application operation. A foreground fixture
alone cannot close report acceptance.

## Decision log

Keep a single execution engine. Distinguish the foreground lifetime claim from
a systemd invocation identity. Persist mode at reservation time so a missing
service row cannot select an execution mode. Treat integrated report delivery
as a concrete acceptance dependency without postponing independent ownership
and storage work.

## Outcomes & retrospective

EP-M1 starts at planning commit `dd44d96`. The selection tests initially failed
collection without the domain vocabulary. With that vocabulary present, nine
tests failed against the missing adapter and storage operations. The first
focused integration exposed a stale v2 fixture retaining the new table.
Removing that table when constructing v2 restored the actual legacy shape.

The staged runtime tree `45691e88a1e96d465ec7e1710c1f5303ae964bf6` passed Ruff
format checks, Ruff lint and ty on the changed Python files. These focused
tests exited zero with 151 passes.

```sh
uv run --locked pytest -q tests/test_foreground_selection.py tests/test_submission*.py tests/test_ledger*.py \
  tests/test_job*.py tests/test_systemd_commands.py tests/test_worker_supervision.py \
  tests/test_supervision_state_machine.py
```

A disposable copy selecting foreground for every failed probe failed five
cases, including both bus overrides. Omitting the mode insert failed the
independent reader assertion. Both controls exited 1. The unchanged candidate
passed the same assertions. A failed v3 upgrade preserved history and worker
rows through retry. Queued legacy jobs retained their key without a guessed
mode. Conflicting plans, busy writers and replays retained the existing
submission guarantees.

Repeated the installed 2.2.4 witness from outside the checkout with a new
leased build directory, the locked runtime and CPython 3.14.7. Wheel SHA-256
`f6f0ba1fec6b925681f97a24dce67220c2ccd00ee0897c62c1c3e7f1d3d0c9cf` passed. Unit
`khufu-job-61c0b3f9f616084288bd17feb8fefe9c274269924fac829d2da7a9b53e51b6c8-a1.service`
retained invocation `05d682e0dabc4d468b1389e9ab80c696` through observer exit
−15, finalized with success and status zero, and was collected. The harness
removed its private fixture and exited zero. This proves detached supervision
only. No foreground effect, live consumer or actual report was exercised.

The initial candidate used a development version 4 mode table. That layout is
superseded by the version 7 integration below. Its database must remain
separate. A version 4 database containing execution modes instead of worker
events is incompatible and must be refused without mutation.

## Revision note

Recheck the integrated session policy and exact host commands before EP-M3.

Peer review added a single lock order, surviving-descendant and post-commit
crash controls, explicit report assertions, and the runner selection procedure.
Validate the integrated CLI semantics before publication.

### Predecessor integration on 27 December 2026

Integrate published 2.3.1 commit `46b9e81d077f087caf311815fa101361b8286e8a` into
`641b2267b540121170c0c83e4c0b500929afbf7a` with
`git merge --no-ff --no-commit origin/roadmap-2.3.1`. Retain worker events at
version 4, cancellation at version 5, image receipts at version 6 and execution
modes at version 7. Check failure before committing the new mode table, retry,
and prove preservation of worker, image and cancellation evidence. Refuse an
incompatible development database without migration.

This is an integration checkpoint against draft PR #77. Restack after the
pending PR #82 control index changes land in 2.3.1, then verify the exact
predecessor and repeat the migration and installed checks. Preserve the
internal policy boundary. No foreground dispatch or acceptance is authorized by
this checkpoint.

All five conflicts are resolved. The schema adapter now owns the ordered
migration and rechecks the source under the writer reservation. The existing
read-only adapter decodes stored modes and refuses damaged values. The shared
legacy fixture removes later tables before exercising old worker layouts. The
initial focused run passed 146 tests. The broader run passed 311 tests before
the final session helper and legacy fixture refactor.

```sh
uv run --locked pytest -q tests/test_foreground*.py tests/test_ledger*.py tests/test_image*.py \
  tests/test_job*.py tests/test_supervision*.py tests/test_worker_supervision.py tests/test_submission*.py \
  tests/test_systemd_commands.py
```

The version 3 and 6 controls inject invalid mode DDL and compare complete
logical snapshots after rollback. Reopening retains worker history. The version
6 case additionally preserves the cancellation request and typed image receipt
from a controlled build. Neither case invents a legacy mode. A damaged mode and
an obsolete mode-only version 4 shape are refused. The test-only build did not
invoke Podman.

Runtime tree `f0a01bc63ecc078ff88187af2978174e62b0f9ce` produced wheel SHA-256
`5aef49296eb8919abf1e1d6df9d2f9c74eafadf351707d197c7b6722d03a18fe`. The first
isolated run could not resolve archived test helpers. Bind only the test
namespace to the archive after verifying the installed runtime path. The repeat
passed 80 tests on CPython 3.14.7. Reproduce in a fresh private directory `b`
under the lease.

```sh
uv build --wheel --out-dir "$b"
uv venv --python 3.14 "$b/.venv"
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --locked --no-build --no-install-project
uv pip install --no-deps --python "$b/.venv/bin/python" "$b"/*.whl
sha256sum "$b"/*.whl
git archive "$(git write-tree)" tests | tar -xf - -C "$b"
cd "$b"
.venv/bin/python -I - <<'PY'
import sys
from pathlib import Path
import khufu
import pytest
assert Path(khufu.__file__).is_relative_to(sys.prefix)
assert not Path("khufu").exists()
sys.path.insert(0, str(Path.cwd()))
import tests
tests.__path__ = [str(Path.cwd() / "tests")]
raise SystemExit(pytest.main([
    "-q", "tests/test_foreground_migration.py", "tests/test_foreground_selection.py",
    "tests/test_image_receipts.py", "tests/test_systemd_commands.py", "tests/test_worker_supervision.py",
]))
PY
```

This candidate uses 414 net Python lines and 28 guide and design lines against
`46b9e81`. The installed tests establish migration and selection only. They do
not establish foreground execution, consumer parity, report semantics or
qualification of the pending predecessor fixes.

### EP-M1 assessment 8174220624 and image integration

Published head `dc67787ca009436bbfe22f309d1674e5912466c6` passed the nine local
gates with 1,277 tests and eight snapshots. The isolated suite passed 80 tests.
[CI](https://github.com/leynos/khufu/actions/runs/52156525797)
and [Act Validation](https://github.com/leynos/khufu/actions/runs/52156525801)
passed on that head. These results precede the integration below.

Merged the image predecessor `a587dc6383efc86403be3039caa5758750542a59`
locally. Retain the version 7 mode table and the read-only image queries on the
same observer. Both upgrade cases now check the receipt through a new read-only
connection and require the writer method to be absent. Removing `ImageQueries`
from the reader in an isolated copy failed both cases at
`observer.image_receipt`. The version 3 path expects no receipt. Version 6
retains its confirmed identity alongside the cancellation and worker history.

Repeated the offline installation procedure above with
`tests/test_image_recovery.py` added to the pytest arguments. Test tree
`cacd259636290b12811b3c1588f9ceb03d8bcda7` produced wheel SHA-256
`789a8dd084ed40839bad8f1b80f20897914f13516e64f352c7f5988036c2dbdc`. All 88
isolated tests passed on CPython 3.14.7. These include the concurrent receipt
and history snapshot, required files below ignored directories, ambiguous class
refusal and preservation of uncertain dispatch after a missing image ID. Ruff
and ty passed on the merged reader and receipt and migration tests. The
CodeScene delta was clean. The comparison with `a587dc6` uses 417 net Python
lines.

Foreground execution stays disabled. Submission still refuses an unavailable
manager before replay. EP-M2 must address replay across manager changes,
ownership, locking, loss and cancellation before enabling mutations. The open
PR 82 controls at `e81c33a365ec3f5c7216be62c117928d68c629a6` are absent from
both parents. Repeat migration checks after they land. EP-M3 still requires a
real manager-absent host, the managed control and integrated consumer and
report evidence.

### Assessment 8174908898 and version 5 controls

Head `f67c4b4cef9300110d16ac484d702c11894b21fb` passed the nine local gates
with 1,286 tests and eight snapshots, plus 88 installed checks.
[CI](https://github.com/leynos/khufu/actions/runs/52452339756) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52452340209)
passed. The review withdrew the four image findings on that revision.

Integrated `ada2a949679e037c3bcd1d8ffb6d0fec2a49ab0c` from PR 77, including the
PR 82 controls. Validate only the version 5 table and indexes against the
stored schema. Execute the additional population statement only during
migration from earlier versions. Keep version 6 image receipts and version 7
modes. Drop the mode table when constructing the version 4 jobs fixture.

Before the repair, passing a session directly to the manager-only interface
could be mistaken for reachability. Legacy replay also reached inspection. The
typed submission path now accepts an explicit session. Confirmed absence with
matching local identity permits exact replay or a conflict without authorizing
a new job. Missing and unsafe evidence still refuses admission. A replay
retains the committed ID and mode. Competing callers now verify one supervised
mode row for the winning job. The read-only port declares the mode query.
Without a persisted mode, even a worker receipt cannot establish the original
execution policy. The supervisor returns uncertainty without inspection,
dispatch or mutation.

The focused ledger, migration, job and image tests passed 102 cases. Nose
detected duplicate type imports. Reusing the existing ledger model namespace
resolved the finding. Tree `2a9357f792d1e10d165f5934e6b25fb6301899bf` produced
wheel SHA-256
`49df0c3493cc2d81c8b24fabe19a17f6e088492b735e2b85a4c3e1164915bd4e`. The
preceding isolated procedure passed 91 tests. Use the separate runtime-only
installation from the 2.2.5 plan for the jobs witness because the development
environment already contains a tests package.

The same wheel passed the installed version 4 upgrade, all five published jobs
examples and the lock contention control. Observer exits 9 and 130 left
invocation `e3f43cf4b8674503b44e7dd24085390e` active. The worker succeeded and
was collected. The focused foreground and submission race run passed 25 tests.
The change uses 478 net Python lines against `ada2a94`.

Foreground execution remains disabled. The detached probe does not convey
confirmed absence. Live replay across manager changes, foreground lifetime
ownership, process death, cancellation, report and consumer qualification
remain outstanding under EP-M2 and EP-M3. Repeat gates on this integration.

### Assessment 8175401061 and legacy job controls

At `27ad9107a291c0016570a8dfbf9c099c1ef601db` the nine local gates passed with
1,313 tests and eight snapshots. The CodeScene delta was clean.
[CI](https://github.com/leynos/khufu/actions/runs/52455481316) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52455481292)
passed. These receipts precede this repair.

Three new controls initially failed. After migrating a version 6 job with a
worker receipt, cancellation and resume treated missing systemd evidence as
worker loss. Both now require a persisted supervised mode before using the
service. Otherwise they preserve the current state without recording a
cancellation, binding a resume key, inspecting a unit or attempting a stop. The
tests compare complete logical snapshots. Recovery tests that exercise
supervised ownership now reserve a supervised job explicitly.

The third control submitted an exact replay through the supervisor after
simulating a missing canonical runtime directory without overrides. The adapter
previously discarded confirmed absence. It now passes the verified session to
submission and keeps unknown and unsafe evidence distinct from confirmed
absence. The supervisor returns uncertainty after recovering the original job
without dispatch or inspection. The stored mode and job identity are unchanged.
This test controls the filesystem observation. It does not qualify a real
manager-absent host.

The broader job and supervision suite passed 190 tests before the final helper
extraction. The following focused run passed 90 on test tree
`b2d451e16e8ec8021c2f3e4b67c1f2a6fe746134`.

```sh
uv run --locked pytest -q tests/test_foreground*.py tests/test_job_{controls,recovery}.py \
    tests/test_worker_supervision.py tests/test_systemd_commands.py --tb=short
```

Ruff, ty, Nose and CodeScene passed. The task uses 590 net Python lines against
`ada2a94`. Foreground execution stays disabled. The live host, ownership,
interruption, cancellation and integrated reporting obligations remain open.
Repeat all gates on the repaired candidate.

### Image recovery after integrating 825b65d

[CI](https://github.com/leynos/khufu/actions/runs/52458785073) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52458785084)
failed on the hosted merge for `48ae6e5c8322d706975fbabb13baa142579781e4`. The
CI lint and type checks succeeded. Both runs failed the same two image resume
cases and the concurrent recovery test. The tests need a supervised job to
enter recovery. Their fixture inserted a bare job with unknown ownership, so
the legacy guard correctly refused to inspect evidence.

After integrating `825b65dae9907c4b34e87dff83de69d75a92ae8e`, the image
recovery file reproduced all three failures alongside 15 passes. Reused
`enqueue_supervised` in the image worker fixture. The ownership guard remains
unchanged. The following run passed 158 tests including the migrated-job
refusal controls on tree `af40f0ffdd4e84415adb0c0775a1db6694f04d44`.

```sh
.venv/bin/python -m pytest -q tests/test_image*.py tests/test_frozen_images.py \
    tests/test_foreground*.py tests/test_job_{controls,recovery}.py --tb=short
```

Ruff and ty passed on the fixture. The change remains at 590 net Python lines
against the new parent. Foreground execution remains disabled. Full gates and
hosted checks on this integration are outstanding.

### Integrate the split generated controls and updated supervisor

On `fcdd8007d1cce06d3358ef96e8b4eb7d7e25f6b9`,
[Act Validation](https://github.com/leynos/khufu/actions/runs/52460137506)
passed but [CI](https://github.com/leynos/khufu/actions/runs/52460137507) timed
out in the combined generated controls. Integrated predecessor
`8812501c3dc09ee799cf64a31377a865e2a3f6c2` with its split tests unchanged. No
deadlines or example counts were overridden.

Keep the artefact index in fresh storage and the exact schema check. Retain the
version 5 controls and population step, version 6 image receipts and version 7
ownership. Preserve the predecessor's scoped key assertions, broken-reference
refusal and worker rechecks after inspection. Check the persisted mode and
session before dispatch or inspection. Jobs with unknown ownership remain
protected. Foreground execution stays disabled.

The merged submission path exceeded the return limit. Extracted session
selection and reused the controls module for the clock type and default. On tree
`1c35bf8efc25e084de68d7bb9786a4c8e338a6f4`, the focused runs below passed 169
tests with two snapshots and four instrumented cases respectively.

```sh
.venv/bin/python -m pytest -q tests/test_foreground*.py tests/test_ledger_schema.py \
    tests/test_worker_supervision.py tests/test_supervision_replay.py tests/test_submission*.py \
    tests/test_job_{controls,recovery,listing}.py tests/test_image_recovery.py --tb=short
uv run --locked --offline --with slipcover==1.1.0 python -m slipcover --branch --xml \
    --out "$d/86-881/final.xml" -m pytest -q tests/test_jobs_stateful.py --durations=8 --tb=short
```

Here `d` is the leased scratch root. SlipCover reported one assertion rewrite
warning. The get, preview, list and evolving job cases took 12.81, 10.09, 8.86
and 6.25 seconds. Ruff, ty, pinned Pylint and DF12, Nose and CodeScene passed.
No Python file changed against either parent exceeds 400 lines. The task uses
594 net Python lines against the new predecessor. Repeat the full gates and
hosted checks before accepting this integration.

### Preserve the receipt through supervision

The merged rollback test still patched the old index declaration. Retargeting
the fault to the schema module restored its failed migration and retry checks.
Tree `92679fab43f423ce372d6f80388c94c329777f4d` passed the nine local gates
with 1,580 tests and ten snapshots. The CodeScene delta and both hosted jobs
passed for `8c86141ca71ce41ecae3f8eaf33e8f9c7610c2af`. Those results predate
the repair for assessment `khufu-86-8c86141-whole`.

The replay control first failed because the supervisor exposed only a verdict.
Use `supervise_with_receipt` for callers that need the committed identity and
keep `supervise` as a projection of that same operation. The control checks the
client acknowledgement directly, including the original job ID, accepted status
and false creation flag. It also checks the unknown service verdict, unchanged
ledger and absence of dispatch and inspection. No public command or foreground
execution was enabled. The user upgrade procedure now covers the read-only
refusal and writer migration from version 6.

Integrate #86 first with version 7 for execution modes. On the actual joined
base, #88 must add plan bodies at version 8. Test migration from the actual
predecessor and identify any stores created by the competing version 7 plan
branch before integration. Keep incompatible stores isolated and preserve
backups. Never change version markers by hand. This sequence is a decision, not
evidence of a completed migration.

The following run passed 102 tests with two snapshots. Scoped Ruff, ty, Pylint
and DF12 checks passed. The task uses 635 net Python lines against `8812501`.
Repeat full gates, hosted checks and the installed replay on a manager-absent
host. EP-M2 and EP-M3 remain outstanding.

```sh
.venv/bin/python -m pytest -q tests/test_foreground*.py tests/test_supervision_replay.py \
    tests/test_worker_supervision.py tests/test_submission*.py tests/test_ledger_schema.py \
    tests/test_ledger_artefacts.py --tb=short
```

### Integrate the generated recovery sequences

[Act Validation](https://github.com/leynos/khufu/actions/runs/52466881413)
failed both generated recovery cases. Merging `d90ec59` into `899a8ba`
reproduced both failures on tree `1173852cafbc215943d1bc6dfaa9b706d3ea2843`.
The fixture inserted a legacy job without a recorded owner, so resume correctly
preserved the interrupted state. Use `enqueue_supervised` for these sequences.
Keep the legacy refusal tests and all recovery assertions, including the single
observer call and the exact evidence sequence across repeated opens.

Ruff and ty passed. The first command passed 54 tests. The second passed both
cases with one SlipCover assertion rewrite warning. The task remains at 635 net
Python lines against `d90ec59`. Repeat full gates and hosted checks.

```sh
.venv/bin/python -m pytest -q tests/test_job_recovery_sequences.py tests/test_job_recovery.py \
    tests/test_foreground*.py --tb=short
uv run --locked --offline --with slipcover==1.1.0 python -m slipcover --branch --xml \
    --out "$d/86d90/recovery.xml" -m pytest -q tests/test_job_recovery_sequences.py --durations=2 --tb=short
```

### Retain migrated terminal jobs without an execution owner

Assessment `8177426108` followed the nine local gates, 1,595 passing tests,
clean CodeScene delta and both successful hosted jobs at `2523f02`. Those
results precede this repair. Two new controls reproduced the loss. Given a
migrated terminal job without a worker, the command returned success after a
missing service observation. Direct pruning also discarded the job detail.

Require supervised ownership before inspection and recheck it inside the
deletion transaction. Missing ownership yields a policy refusal with
`JOB_RETAINED` and exit 6. Retrying a manager query cannot recover ownership.
The command test checks the refusal and zero service inspections. Both tests
check the step artefact after reopening and compare logical ledger snapshots.
Existing supervised cases cover successful pruning, shared artefact retention,
foreign units and temporary inspection failures.

The following run passed 99 tests including the generated controls. Scoped
Ruff, ty, Pylint and DF12 checks passed. Against `d90ec59`, net additions are
253 implementation lines, 443 test lines and 65 guide and design lines, within
the approved tolerances.

```sh
.venv/bin/python -m pytest -q tests/test_foreground*.py tests/test_jobs_commands.py \
    tests/test_job_controls.py tests/test_jobs_stateful.py tests/test_job_recovery*.py --tb=short
```

Repeat gates and hosted checks on the integrated revision. The public
submission response, live replay and remaining foreground milestones are still
outstanding. Foreground execution remains disabled.

### Verify both installed retention outcomes

The full test run on `a3c31257` exposed one stale wheel expectation.
`test_observers_end_independently` expected pruning to succeed for a migrated
version 4 job. This fixture intentionally has no recorded owner. The installed
command now has to return non-retryable `JOB_RETAINED` with exit 6 and a
subsequent read must recover the successful outcome. The separately supervised
job must return a positive pruning receipt and become unavailable to lookup.

The focused process test and scoped Ruff, ty, Pylint and DF12 checks passed.
Repeated the offline wheel procedure in
[the job control plan](roadmap-2.2.5.md) with the test fixtures installed
separately. On test tree `957878822d49c910578632927df82109cdc7d01f`, the wheel
SHA-256 was `9312c8547988068e9201f5c0837def62d84650cfb454da122c0afa0385e05347`.
The isolated Python 3.14.7 run of `tests/test_jobs_wheel.py` passed both
retention cases on the real user manager. The two observers exited 9 and 130
while the same worker remained active. Both test services were collected and
the temporary state removed. This run does not qualify manager absence. The
task uses 699 net Python lines against `d90ec59`.

### Integrate the supervised worker and image predecessor

Merged predecessor `ae6c9108` (tree `3aefc48c`) into `54fdac5` for local
verification. Kept the version 6 image receipts and the version 7 execution
mode migration. Both supervision entry points now share the same receipt and
observation method, including the private diagnostic sink. A rejected local
launch retains its failure transition. A reserved start without an invocation
stays pending on cancellation even after an absent unit observation. The
managed mode guard precedes inspection, recovery, cancellation and retention
decisions. A restored manager cannot claim foreground work.

The integrated Python changes total 693 net lines against `ae6c9108`. Scoped
Ruff and ty passed. Pylint caught excessive locals in a migration test. Using
the service module for typed observations cleared that finding. Focused Pylint
and DF12 checks passed. Running `.venv/bin/pytest -q --tb=short` over the
changed tests and the job, supervision, worker, cancellation, submission and
stale finalizer test families passed 338 tests and two snapshots. This source
run leaves the full gates and installed qualification outstanding.

### Next independent repair for review 8178003819

A mount namespace can hide the canonical runtime directory while the host
manager remains active. First demonstrate that a missing directory with no
session variables currently admits exact replay. Then require corroboration of
manager absence before treating this case as confirmed. Without independent
evidence return unknown and verify no dispatch, inspection or ledger change.
Retain the positive control for a confirmed absent session and the reachable
manager control. Repeat the installed probe on a provisioned host with
independent absence evidence. Keep foreground admission disabled throughout.

### Corroborate manager absence on the local system bus

On `dced3ab`, two controls failed. An unavailable system manager left the
session classified as absent. Hiding the runtime directory also admitted replay
while the matching user service was active. The adapter now requires a bounded
read through the existing command catalogue. It never starts a manager. The
supported observation assumes the local system manager controls this UID. A
runner without a readable system manager cannot supply this evidence.

```sh
systemctl --system show "user@$(id -u).service" --property=Id,LoadState,ActiveState,SubState,MainPID,Job,Result --all
.venv/bin/pytest -q --tb=short tests/test_{foreground_selection,foreground_migration,systemd_commands}.py \
  tests/test_{supervision_replay,worker_supervision,submission*}.py
```

CmdMox verifies the exact command and inactive service case. A conflicting
state, missing or duplicate property, pending job, system bus override, failed
command or diagnostic output leaves the session unverified. The focused run
passed 153 cases and two snapshots. Scoped Ruff, ty, Pylint, DF12 and pinned
Nose passed. The Python delta against `ae6c9108` is 813 net lines, including
543 test lines.

The offline wheel procedure above on tree `270ec4e2` produced SHA-256
`41a93dd1b33ec2ffbe28e5a9a2e0a3605f3d591044da9ca96460490eb76e1a56`. CPython
3.14.7 loaded the installation in isolation. All 79 modules matched. The real
managed replay recovered
`job_88c4f21aee1e342a54fb089ed513db5cdf4926cf9ff870968bfd4d84994fe7ca` with
`created=false`. With session variables cleared and only the directory
observation simulated as missing, the real system manager reported an active
user service. Replay returned `USER_MANAGER_UNAVAILABLE`. The logical ledger
snapshot and supervised mode were unchanged. The process trace showed only
status and property reads and no launch. The private state was removed.

Fresh foreground work remains disabled. Repeat on a provisioned account with a
genuinely inactive user service before qualifying absent-session replay. The
managed control cannot discharge this acceptance condition.

### Coverage integration on 29 December 2026

At `974916f`, 1786 tests passed locally. Hosted run 52482430558 exercised the
newer parent and failed four worker-loss cases before their assertions.
SlipCover could not load resources in the multiprocessing bootstrap. Parent
`2002737` reproduced the failure under SlipCover 1.1.0 and repaired the startup
path. All four cases passed and the ownership mutation still failed. Integrate
that repair here. It does not change foreground eligibility.
