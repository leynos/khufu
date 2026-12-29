# 2.1.3. Test the creation-to-target handover

Status: IN PROGRESS. This increment adds a test-only integration witness for
the handover between a verified creation and the target worker. It does not
wire production dispatch or establish live-cluster acceptance.

Branch: `roadmap-2.1.3-handover`

Roadmap item: `2.1.3`, milestone M3 handover follow-up.

## Purpose and observable outcome

Exercise two distinct jobs against the same SQLite ledger. The first job
creates a test-owned environment through the existing creation worker and
records its readiness. The second job consumes that readiness through the
target worker. A successful handover reaches the controlled dispatch port once
and preserves both jobs' identities and history. Fault cases prove their
specific durable refusal or exception contract before any dispatch.

The first job ID is retained explicitly. Reopen its readiness through
`readiness.verified(...)` in a short transaction. Add a newer unrelated row to
prove that neither a latest-row query nor the target job ID selects the
creation result. Supply the private path separately. In the path mismatch case
change only the observed path. Preserve the recorded provenance and identity.
This is a test-only bridge. The worker's existing identity checks remain
authoritative.

## Context and orientation

The governing plan is `docs/execplans/roadmap-2.1.3.md`, particularly its
M1–M5, acceptance criteria, installed-artefact boundary, and explicit M3
requirement for two marker observations before a mutation. The architecture
review for this handover calls for two distinct jobs sharing one SQLite ledger,
a reopened creation result obtained through readiness verification, a
separately supplied private path, and controlled `TargetWorker` dispatch.

The 2.1.3 M3 live acceptance remains distinct. This plan covers deterministic
application and storage integration plus an installed-copy focused test run. It
does not claim real-cluster acceptance, consumer deployment, publication, or
production mutation.

## Conformance basis

- `docs/terms-of-reference.md` and `docs/context.md` define Khufu's shared
  execution engine, durable intent and outcome records, and consumer boundary.
- `docs/khufu-design.md` §§5, 6, 8.3, 10, 11, and 12 define identity,
  transactional persistence, locking, target verification, and recovery.
- Accepted ADRs 0001–0004 remain fixed. In particular, the substrate and
  supervised worker design do not change.
- Original parent `51d5886` contains PR #90's pure comparison and refusal work.
  Reconcile this plan against the exact parent before implementation.
- The parent M3 contract requires missing or stale identity to refuse before a
  mutating child, with two independently sampled marker UIDs. The handover
  tests must preserve that requirement.

## Invariants and proof obligations

1. Creation and target execution are distinct jobs, with distinct job IDs and
   histories in the same ledger.
2. Reopening creation readiness uses the public readiness verification path
   and a short read transaction. No open transaction spans target observation
   or dispatch.
3. The target's private path is an explicit test input. It cannot be inferred
   from a matching name or whichever row is newest.
4. A foreign environment, changed observed path, or marker mismatch returns
   exit 6, records a FAILED result and an exact attempt refusal, and invokes no
   mutation port.
5. Broken inventory raises `LedgerReferenceError` before dispatch. Cancellation
   during observation raises `TransitionError` and does not record an identity
   refusal. Neither case invokes the mutation port.
6. After preparing each fault, snapshot the explicitly identified creation
   job and its inventory. Reopen the ledger after the case and compare both
   records with that post-injection baseline. A mismatch case may add its
   expected FAILED result and exact refusal for the target attempt. No case may
   alter creation readiness or inventory. Cleanup acts only on test-owned
   records.
7. A successful path invokes the controlled dispatch port exactly once, only
   after both marker samples agree with the recorded identity.

The semantic argument is that readiness verification binds the reopened
creation record to its durable identity, while target verification binds the
current observations to that same identity immediately before dispatch. The
SQLite transaction is used only to read and verify durable state. The external
observation and controlled dispatch occur outside that read transaction. A name
match or “latest” selection cannot establish either relation.

## Scope and non-goals

In scope are test fixtures and up to three test files covering the two-job
handover, durable state, controlled observations, and failure cases. Add no
production orchestration path, command, port, dependency, schema, cluster
provider, or application-specific behaviour. Do not claim real-kind, live
consumer, registry, consumer adoption, or production dispatch acceptance.

## Tolerances

Comparison base is `3255233`. Exclude ExecPlan files from all line and file
counts. Count Python production and tests as code, configuration separately,
and prose documentation separately. Limits are net lines, additions minus
deletions. No configuration change is allowed. No non-ExecPlan documentation
change is planned.

- Code: at most 300 net Python lines, across no more than three test files.
- Configuration: zero lines.
- Documentation: zero lines outside this ExecPlan.

Use `git diff --numstat 3255233...HEAD -- khufu tests` for code accounting. Use
`git diff --numstat 3255233...HEAD --` on configuration and documentation paths
to verify their zero budgets. Exclude this plan from counts. Stop and record a
decision if a limit or architecture boundary would be exceeded.

## Risks and recovery

- A test fixture may accidentally use a latest-row query or target ID. Retain
  the first job ID explicitly and add a newer unrelated row.
- Changing both path and provenance can misclassify the refusal. In the path
  case vary only the observed path, while retaining the recorded provenance.
- Mocking above the actual mutation port may make the assertion vacuous. Assert
  the exact port call count and inspect durable records through a reopened
  reader.
- Cancellation may race with observation. Use a deterministic controlled
  observer barrier, cancel at that barrier, then assert no dispatch and a
  retained cancellation control.
- A test that passes without reaching its substantive assertions is not
  evidence. Add explicit reached-state assertions and red controls for the
  important refusal and identity checks.

If a test fails, preserve its isolated ledger and sanitized event summary long
only for diagnosis. Do not retain credentials or unbounded logs. Restore the
fixture and retry against a fresh private SQLite path. Never remove state not
owned by this test.

## Milestones

### M1. Add a red two-job handover witness

Create the first job, retain its exact job ID, close the ledger, and reopen
readiness with `readiness.verified(...)` in a short transaction. Insert a newer
unrelated row and prove selection still names the retained creation job, never
the target job or newest row. Submit a second target job with its separately
supplied private path. Add a red control for bypassed readiness. Implement only
test fixtures and controlled ports. The happy path must prove two distinct jobs
share the ledger and the mutation port is called exactly once.

### M2. Add refusal and cancellation controls

Cover at minimum:

- a foreign environment, with the expected exit 6, FAILED target result, and
  exact attempt refusal;
- a changed observed private path with recorded provenance held constant,
  with the same exit-6 refusal contract;
- a marker mismatch between independent samples, with the same refusal
  contract;
- broken inventory, which must raise `LedgerReferenceError` before dispatch;
- cancellation while the controlled observer is paused, which must retain
  `TransitionError` and must not be rewritten as an identity refusal.

After preparing each fault, snapshot the creation job and inventory. After the
case, reopen the ledger and compare both with that post-injection baseline.
Also assert the exact target-attempt outcome required above and zero
mutation-port calls. A matching control reaches one call. Demonstrate that
removing the second-sample guard and accepting the foreign binding each makes
its corresponding test fail.

### M3. Verify and record the boundary

Run focused tests in the source checkout and again from an isolated installed
copy. Then run format, type, lint, and the repository's full local gates.
Review the final diff against the size limits. Record exact commands and exits,
negative-control results, base and candidate tree IDs, and any host-only or
consumer boundary that remains untested. Keep roadmap M3's live acceptance
unchecked.

## Exact validation commands

Run from the candidate worktree with CPython 3.14 and the repository's locked
environment. Use private temporary directories on local disk, not a shared
ledger path. Replace `tests/test_target_handover.py` with the exact selected
module path if implementation reuses an existing file, and record that path.

```sh
uv run --locked pytest -q tests/test_target_handover.py --tb=short
uv run --locked pytest -q tests/test_target_handover.py tests/test_target_verification*.py tests/test_creation*.py --tb=short
```

Qualify an installed wheel using a fresh environment and a copied test tree.
The copy must not contain the source `khufu/` package. The isolated import
check must print a module path inside the venv's site-packages before pytest
runs.

```sh
r=$(mktemp -d "$lease/handover.XXXXXXXX")
git checkout-index -a --prefix="$r/src/"
venv="$r/env"
cd "$r/src"
uv build --wheel --out-dir "$r/dist"
UV_PROJECT_ENVIRONMENT="$venv" uv sync --locked --no-install-project --python 3.14
uv pip install --python "$venv/bin/python" --no-deps "$r"/dist/*.whl
sha256sum "$r"/dist/*.whl
mv tests "$r/tests"
cd "$r"
"$venv/bin/python" -I - <<'PYTHON'
import khufu, pathlib, sys
origin = pathlib.Path(khufu.__file__).resolve()
print(sys.executable, origin)
assert origin.is_relative_to(sys.prefix) and "site-packages" in origin.parts
PYTHON
"$venv/bin/python" -I -m pytest --import-mode=importlib -q tests/test_target_handover.py --tb=short
```

Set `lease` to the active scratch directory before running this block. Record
the exact wheel digest, interpreter path, import origin, and focused test
result. The copied focused suite must exercise the installed package, not
import from the checkout. Remove only the private trees created by this
invocation after recording their non-secret evidence.

Then run all repository gates sequentially from the candidate worktree. Capture
each gate's exit status and output separately. A required gate that cannot run
is blocked, never skipped as a pass.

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

## Acceptance criteria

- Two distinct job IDs are created and reopened from the same SQLite ledger.
- Creation is reopened via readiness verification in a short transaction.
- The target worker receives the explicit private path and verifies both
  independent marker samples.
- Matching identity reaches the controlled mutation port exactly once.
- Foreign environment, changed observed path, and marker mismatch return exit 6,
  persist FAILED plus an exact attempt refusal, and call no mutation port.
- Broken inventory raises `LedgerReferenceError` and cancellation raises
  `TransitionError` and retains its control, both before dispatch.
- Each injected case reopens the ledger and compares the creation job and
  inventory against the snapshot taken after fault setup, before dispatch.
- At least the second-sample bypass and foreign-environment controls fail in
  isolated negative controls.
- The code budget and three-file ceiling are respected.
- The installed-copy import resolves inside the fresh venv and the focused
  installed test suite passes.
- All named local gates pass. Evidence remains explicitly test-only.

## Progress and decision log

- (2026-12-29) Drafted and approved for execution as a test-only M3 handover
  follow-up.
- (2026-12-29) M1 and M2 implemented in one 197-line test file. The
  six focused cases passed in a disposable export after restoring the
  mutations. Scoped Ruff, ty, Pylint and CodeScene passed.
- M3 installed checks and repository gates passed. Live acceptance is open.

## Outcomes and retrospective

Reusing the standalone run fixture attempted to register the environment twice
and raised `LedgerUniqueError`. Register only the run plan against the already
created environment. The second job gets its own worker claim. An unrelated job
intervenes before the read by exact creation ID.

Cancellation updates the target control in place. The first expectation of an
additional row failed. Reopening must show the exact target control change, no
identity refusal and no changes elsewhere. The matching case compares the
entire logical dump. Mismatches permit only the two expected refusal records.

For each mutation below run the named case in a fresh source export using
`.venv/bin/python -m pytest -q tests/test_target_handover.py --tb=short` with
the absolute interpreter path and the case appended to the file argument with
`::`. Restore the changed file before applying another mutation.

- Replace the verified read in `_recorded` with the fixture identity.
  `test_missing_inventory` failed because no reference error was raised.
- Limit `_inspect` to one sample. `test_mismatch[marker]` failed because the
  command returned success instead of a mismatch.
- Remove the worker's environment check. The initial empty mock iterator
  raised `StopIteration`, so the revised control raises an explicit
  `Foreign observation` assertion. `test_mismatch[environment]` failed there.

Each mutant exited 1. The restored selection of six exited 0.

## Verification plan

The proof obligation is the conjunction of durable identity agreement and two
current marker observations before the effect. Tests will observe the public
readiness verifier, the explicit private-path input, exact mutation-port call
counts, and reopened ledger state. Negative controls will remove the second
sample check and substitute a foreign environment. No formal proof is proposed
because the obligation is an integration of existing Python contracts and
SQLite transactions, not a new unbounded algorithm.

## Revision note

Revised after architecture review. The handover now retains an explicit first
job ID, injects a newer unrelated row, and tests path mismatch without changing
provenance. Each case compares reopened creation and inventory state with its
post-injection snapshot. Identity refusals, broken inventory, and cancellation
retain distinct outcomes. Added an isolated installed-wheel focused test run.
The three-file and 300-net-Python limits remain unchanged.

### M3 installed handover on 29 December 2026

The broader selection passed 325 cases. The installed copy passed all six cases
before and after the mock configuration change. Vulture rejected the direct
attribute assignment. Configuring the child mocks at construction cleared the
finding and brought the test file to 198 lines. The second export used tree
`2bef7d9542f7b6e02f2d8b1d3db504e30800032b` and wheel SHA-256
`3435f772c181293a096bb1f2917a6434fb748c1aa8c240adb1e5ea4bb236adbd`. The
isolated interpreter resolved Khufu inside
`env/lib/python3.14/site-packages/khufu/__init__.py`. The six copied tests
passed in 2.19 seconds on CPython 3.14.7. Observations remained controlled.

The full type gate rejected the dotted constructor keywords. Attaching named
child mocks with `attach_mock` preserved the call order assertion and passed
scoped Ruff, Vulture and ty. Export `dfa83b8a4258c74f2bc43d06aa171d9e4c442d71`
reproduced the wheel digest and passed all six isolated cases in 2.24 seconds.

### Final local handover verification

Pylint required a match statement for the injected fault. The duplication gate
then identified a repeated block of imports. Reuse the target worker fixture
with its existing environment lock and retain the independent job-ID assertion.
The resulting 198-line test file passed all six cases against the same wheel in
1.95 seconds. All nine local gates passed on
`7e633156bb81604744ed11735cb12708acd0b697` with 2,696 tests and eleven
snapshots. Logs use `/tmp/<gate>-khufu-roadmap-2.1.3-handover-7e633156.out`.

### Evidence reconciliation for assessment 8185708474

The original comparison base `51d5886585227693817349a4561e6f18a4dea3cf` has tree
`a047883f37257c653c5b99437ead6b65d24a6c46`. The assessed commit
`679f22d1eae35d5d60cb9def2c50f51d0d936f04` has published tree
`a6a21d1dd7aa80ffb125fb137e512e37ac292900`. Verify with:

```sh
git rev-parse 51d5886^{tree} 679f22d^{tree}
git rev-parse 679f22d:tests/test_target_handover.py
```

The published test blob is `0d07bc3ec917d85ccf4538eace0ac575caa04e3c`. The
local comparison with `7e633156:tests/test_target_handover.py` returned that
same ID. The six installed cases in 1.95 seconds used this test version.
`git diff --stat 7e633156 679f22d` changed this plan alone, adding 11 lines and
deleting one to update M3 status and record the final local checks. The local
tree is an index snapshot and need not exist in a remote clone.

On that local snapshot, `make fmt`, `make check-fmt`, `make typecheck`,
`make lint`, `make test`, `make test-workflow-contracts`, `make audit`,
`make markdownlint` and `make nixie` each exited 0. Both hosted checks reported
success for the published head,
[Act Validation](https://github.com/leynos/khufu/actions/runs/52520943665) and
[CI](https://github.com/leynos/khufu/actions/runs/52520943645).

### Completed readiness decoy

The original unrelated claim lacked a readiness record. Requiring its readback
failed with `LedgerReferenceError`. Complete it after the intended creation,
using distinct container, client context, endpoint and marker observations.
Delete inventory only for the intended environment in the damage case. Leave
the decoy inventory intact. The increment now uses 224 net lines in two test
files against `51d5886`.

The following controls used test blobs
`896a7d415678a6d67249c6563a19b90ad7fb2281` (handover) and
`1c01d8df73838c9cc5ebf1a9a956f36df502babb` (creation readiness). To reproduce
in an isolated export, read the newest job bytes in `_recorded` before the
verified read. Replace the explicit job with the corresponding stored ID:

```python
with closing(sqlite3.connect(root / "ledger.db")) as db:
    latest = db.execute("SELECT job FROM readiness ORDER BY rowid DESC LIMIT 1").fetchone()[0]
    job = next(item for item in store.job_ids() if item.value == latest)
```

An initial mutant hashed those bytes again and was discarded. With the actual
newest ID, `test_matching` returned exit 6 instead of success and
`test_missing_inventory` failed to raise the required reference error. Running
the two cases together exited 1. Repeat the three earlier mutations separately
on the same export. Each exited 1 at the expected marker, foreign observation
or inventory check. Restoring the original files passed all six cases. The
broader focused selection passed 325 tests with exit 0. Repeat installed and
full gate qualification against these revised blobs before accepting M3.

The revised blobs above were present in tree
`05fd0f41f07a7bcca98962275348e1d1dd28647a`. All nine local gates passed,
including 2,696 tests and eleven snapshots. All six handover cases passed in a
fresh CPython 3.14.7 installation of wheel SHA-256
`3435f772c181293a096bb1f2917a6434fb748c1aa8c240adb1e5ea4bb236adbd`. The import
resolved from the isolated environment's site-packages. This qualifies the
explicit handover with controlled observations only.

The isolated wheel check on tree `05fd0f41` reported the following interpreter
and import origin relative to the lease root
`$HOME/.lody/repos/github---leynos---khufu/bare.git.scratch` under
`active/marathon-bb12e9bc/handover.gHfenvVw`:

- `env/bin/python`
- `env/lib/python3.14/site-packages/khufu/__init__.py`

Both hosted workflows passed at `e5736a0`.

### Integrate the updated v10 reader

Merge #90 at `2157bbc` into `1001960`. The zero-context patch ID for `khufu` and
`tests` remains `dca6706512397153a3d2dfeb97605fbbd70c61db`. The isolated export
`f87fe9d3` produced the same wheel digest as #90,
`0cf63cab0e654296e3358fec5a3c49a6e72d58f3b3f26cda38a8a333dbbf1a9e`. All six
installed cases passed. Under the same lease root above, replace
`handover.gHfenvVw` with `handover.sixC6P3t` for this run. The interpreter and
import paths within the lease were unchanged.

The comparison moved from `51d5886` to `3255233` to include the updated v10
reader and its refusal receipt from #90. Against that parent, `85a8a9b` adds
228 Python lines and removes four across two test files (224 net).

All nine gates listed above exited zero on the integration candidate staged as
`2cfcf131`. The tests passed 2,714 cases and eleven snapshots. Formatting the
handover plan was the only change before publishing `3ab07ea`. The parent
receipt then changed only the refusal plan. Formatting, format checking,
Markdown lint and Nixie each exited zero on tree `9bc7cb34`, published as
`85a8a9b`. Both hosted workflows passed there. Compared with the installed
export `f87fe9d3`, only the two plans differ.

Verify the updated qualification with
`git rev-parse 3255233^{tree} 85a8a9b^{tree}`. The base tree is
`9277b369a2a8a73c10c6b213c4af8be43746c868` and the candidate tree is
`9bc7cb346a85cbd9b4ea33cc08187279c9de9efd`. Both hosted workflows also passed
on the subsequent plan-only update `5956084`.
