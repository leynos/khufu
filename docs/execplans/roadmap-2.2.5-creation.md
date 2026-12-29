# 2.2.5. Keep interrupted creation pending without readiness

Status: The guide and ordinary observation controls passed all nine local gates
at `4e2d08f` with 2,503 tests and 11 snapshots. Both hosted checks passed.
Formal review and qualification after landing remain open.

## Purpose / big picture

A matching step and attempt identify an operation. Neither proves which cluster
exists. Prevent a generic recovery observation from settling creation after an
interruption. This protects both Episodic and Ghillie from a false success or a
false failure that releases an unresolved reservation.

## Constraints

Work on `roadmap-2.2.5-creation` over #89 at
`00e41f0250cdab923195b480c207aca93bcd2b26`. This is the first storage branch
with both the 2.2.5 controls and the 2.1.2 readiness record. See
[design](../khufu-design.md) §§8.2, 11.4–11.6 and
[creation storage](roadmap-2.1.2-storage.md). Qualify this increment again
after the predecessors land. Keep both roadmap entries open.

## Tolerances

Stop for design review if the fix needs a schema change, different public
response, new effect, new port, or changed transition relation. Exclude live
dispatch, automatic replay, adoption, cleanup and release changes.

## Risks and proof sketch

Model one job as an ordered history, owner and optional readiness record. Given
an interrupted creation without readiness, no generic observation may append an
outcome for that attempt. Match either reserved step for the job or reserved
observation discriminator independently of ancillary rows. Dropping either
marker must not permit settlement. Preserve ordinary deploy observations. Only
the typed completion path may publish readiness under the claim and mutation
lock. Compare reopened events and readiness with the baseline, allowing normal
interruption and reconciliation state changes. Exercise this relation on real
SQLite. A solver model alone would omit the routing defect.

## Milestones and verification plan

1. Reproduce the defect at the application boundary with exact matching
   success and failure observations. Assert the intended attempt is reached.
   Include a missing request, repeated resume, timeout finalization, pruning
   and rival creation where applicable. Keep positive ordinary deployment and
   typed completion controls.
2. Share creation identity derivation with readiness. Guard reconciliation
   before any generic callback. Prove refusal survives reopen. Mutate the guard
   in disposable exports and require the specific tests to fail. Update the
   developer guide with the invariant and reuse rule.
3. Exercise an installed CPython 3.14 wheel in a separate environment with
   both consumer inputs. Record source, wheel and lock digests, imports,
   assertions and teardown. No cluster operation is authorized by this test.

Run from the branch root with one test worker. Include any new test module in
the focused selection and record its actual command.

```sh
uv sync --locked --python 3.14
uv run --locked pytest -q -n 1 tests/test_creation*.py tests/test_job_controls.py
uv build --wheel --out-dir build/recovery
make fmt
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=1
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

## Recovery and rollback

On unexpected settlement retain bounded evidence and stop publication. Restore
only the disposable fixtures. Never replay a real effect, discard a user ledger
or clear a reservation. Revert the isolated patch if required and keep
production continuation disabled until the invariant is restored.

## Progress

- [x] Compare generic reconciliation and typed creation in CodeGraph.
- [x] Reproduce and correct the routing defect.
- [x] Qualify installed behaviour.
- [x] Run all nine gates and repeat the installed checks.

## Surprises and discoveries

The generic path checks step and attempt when no image receipt exists. Creation
and ordinary deployment both use the same effect category.

## Decision log

The planning and architecture reviews independently identified the need to
preserve uncertainty even for a matching failure. Reuse the reserved identity
in the application layer. No provider-specific callback is required.

## Outcomes and retrospective

On `b801453`, eight creation cases failed at the callback assertion. An
isolated parent export checked that both success and failure callbacks received
the exact intent and persisted the supplied outcome in each variant. The
ordinary control passed.

The repair shares the reserved step and observer with `readiness.intent` and
checks them before looking up an image or calling an observer. The existing
transition relation marks the attempt `NEEDS_RECONCILIATION` on interruption and
`INDETERMINATE` when reconciliation ends without evidence. Both phases remain
unresolved for retention and rival checks. The regression checks these phases
at their respective boundaries and compares reopened histories and event
counts. The installed qualification appears below.

The following focused run exited 0 with 336 tests passing on package tree
`401e26941fc4e77ad224697faadb6041c60bcd6d`.

```sh
uv run --locked pytest -q -n 1 tests/test_creation*.py tests/test_job_controls.py tests/test_job_recovery.py --tb=short
```

In four isolated index exports, verify the import resolves inside the export
and run the following selection with the candidate environment's Python.

```sh
python -m pytest -q tests/test_creation_reconciliation.py tests/test_job_recovery.py::test_observed_resume --tb=short
```

All four mutations exited 1. Removing either marker check failed exactly the
two cases retaining only that marker. Disabling the guard failed all eight
creation cases at the callback assertion. Blocking all deployments failed both
ordinary deployment controls. The typed completion control remains in
`test_creation_readiness.py`.

### Review refinements

Start with the genuinely open attempt before the child returns. A returned
child can already have an ambiguous outcome. On the parent first prove both
matching callbacks run. After repair require zero calls, `NEEDS_RECONCILIATION`
at interruption and `INDETERMINATE` after resume, with no new outcome and no
readiness. Check each reserved marker alone. If both are missing there is no
intent-level identifier and this guard cannot establish provenance. Keep the
scoped idempotency link in the missing-request case. Finalize a timeout so
active worker retention cannot mask pruning. A different key for the same
environment must fail before dispatch. Check exact histories and counts after a
second resume.

With `probe` set to a fresh leased directory outside the checkout, copy only
the test tree and run from the lease. Include both submission witnesses.
Confirm the module path is inside the isolated environment and inspect the
consumer assertions separately from the creation controls.

```sh
UV_PROJECT_ENVIRONMENT="$probe/env" uv sync --locked --no-install-project --python 3.14
uv pip install --python "$probe/env/bin/python" --no-deps build/recovery/*.whl
sha256sum build/recovery/*.whl uv.lock
cp -R tests "$probe/"
cd "$probe"
env/bin/python -I -c 'import khufu, sys; print(sys.executable, khufu.__file__)'
env/bin/python -m pytest -n 1 -q tests/test_submission_consumers.py tests/test_creation*.py
```

### Installed result

Export `dfacf73012a536af978b9c0f89e23357a902e8ad` differed from the M2
checkpoint `25ee8e9b` only in this plan. The isolated CPython 3.14 environment
loaded `env/lib/python3.14/site-packages/khufu/__init__.py`. The wheel SHA-256
was `ecb37e31f505f565aee028850e6388c19296fd1280893e0b3cbe8240d006ad52` with
lock SHA-256
`4e4b4b35d93df7a258d2f3bf944a99801583e5185d4bb58a31bb062e32b09e1c`. The
installed selection passed all 292 cases and two snapshots. The Episodic and
Ghillie submission fixtures produced four distinct job identities for run and
environment creation. The interrupted creation tests separately verified the
absence of generic callbacks and fabricated outcomes. These checks made no
cluster calls and do not establish application parity.

The full duplication gate caught repeated imports missed by the scoped
selection. After qualifying the context manager by module, the original
two-file duplication count fell from one to zero. Repeating the isolated
procedure on `09eae7f0` produced the same wheel and lock digests. Both JUnit
reports contained 292 cases without skips, failures or errors. Both private
exports and probe environments were removed after verification.

The second lint run caught another shared import block, this time with
`test_control_boundaries.py`. The two creation tests now share one SQLite
fixture for removing the request while preserving its scope. It checks the
exact number of readiness rows removed, zero after interruption and one after
success. Running `.tools/nose/nose query --root tests` over 134 files reduced
the two families to one unrelated pair in the existing archive and creation
recovery modules. All 39 focused scope, reconciliation, atomicity and control
boundary cases passed. No suppression was added.

The final shared fixture on tree `18a8bd0b` passed all nine local gates,
including 2,498 tests and eleven snapshots. The isolated procedure produced the
same wheel and lock digests again. All 292 installed cases passed with two
snapshots and zero JUnit skips, errors or failures. The third export and its
probe environment were removed. Hosted checks and review are tracked on the
branch pull request.

### Review amendment for generated creation recovery

On `c3c8f77`, [CI](https://github.com/leynos/khufu/actions/runs/52529270324) and
[Act](https://github.com/leynos/khufu/actions/runs/52529270502) passed.
Assessment 8186996452 correctly identified missing generated coverage. Extend
the existing creation machine with matching success and failure observations
after an open intent is interrupted. Generate orderings around the stop and
resume, force each result deterministically and compare retained history with
the model through a separate reader. Reject every callback, outcome and
readiness write. Disable the guard in a disposable export to prove both
generated and forced paths detect it. Repeat qualification on the new head.

The original generator can now resume any interrupted creation. A second
generator forces recovery in its initial sequence, varying the environment,
key, cancellation and observation before subsequent arbitrary operations. The
deterministic path forces each result, then prunes, replays and resumes again.
The invariant reconstructs the exact declaration from the model, compares all
five committed changes through a separate read-only connection and checks both
event count and readiness absence.

The first command below passed 36 tests. In a disposable export of the same
sources, remove the `requires_readiness` branch in `_observations` and run the
second command with the candidate interpreter from the export root. Confirm
that Khufu imports from that export. This mutation exited 1 with all three
selected tests reporting one forbidden callback each. Hypothesis minimized the
failure to a success observation for slot zero without cancellation. Both
deterministic result cases also failed at the callback assertion.

```sh
f=tests/test_creation_sequences.py
uv run --locked pytest -q -n 1 "$f" tests/test_creation_reconciliation.py tests/test_creation_readiness.py --tb=short
python -m pytest -q "$f" -k 'InterruptedMachine or required_paths' --tb=short
```

The amended state machine at `0a8ff3a6` passed all nine gates with 2,500 tests
and eleven snapshots. The isolated wheel and lock digests remained unchanged.
All 294 installed cases and two snapshots passed without skips, failures or
errors. The isolated export and probe were removed.

### Review amendment for held creation diagnostics

The pre-merge warning identified a silent hold. Architecture and test review
approved a best-effort diagnostic through the existing sink after the writer
commits. This is the only additional effect. A hold moves an interrupted
attempt to `INDETERMINATE`. It cannot prove readiness. Operators must
investigate the original attempt before taking further action.

- [x] Extend the existing reconciliation coverage before changing the service.
  Run `uv run --locked pytest -q tests/test_creation_reconciliation.py`.
  Require one publication attempt for a newly committed hold with either or
  both reserved markers. Replay, rollback and ordinary deployment stay silent.
- [x] Pass the optional sink through the observer context. Publish a fixed
  `creation` event for reconciliation with outcome `held_pending_readiness`.
  Check the complete serialized event and exclude all job and attempt
  identifiers. A refusing or throwing sink must preserve the outcome and
  durable evidence. Never call the generic observer for this hold.
- [x] Document the operator boundary and actual wiring. Do not promise
  delivery across crashes or add a new public output channel. Remove and
  duplicate the publication in isolated controls and require both to fail.
- [x] Repeat the nine gates and installed checks above. Revert this increment
  independently if diagnostics interfere with reconciliation.

On `1931808`, the nine new or extended reconciliation cases first failed
because the observer context lacked the sink. With only that field added, eight
hold cases failed at the missing notification and rollback stayed silent. The
final implementation passed all nine. A separate reader in the handler saw the
committed `INDETERMINATE` state even when the handler rejected the offer or
raised. Repeating resume did not add a notification.

The following focused selection passed another 77 cases, including ordinary
deployments, which retained their observation and emitted no creation event.

```sh
uv run --locked pytest -q tests/test_creation_sequences.py tests/test_creation_diagnostics.py \
  tests/test_creation_readiness.py tests/test_job_recovery.py tests/test_control_boundaries.py --tb=line
```

In an isolated export, remove the `readiness.report_hold` call, repeat it
twice, then move it inside the writer in three separate trials. Each trial
failed all eight hold cases. The failures reported zero calls, two calls and a
still-reconciling ledger respectively. The lease records the controls in
`creationdiag.CIbjKQ3P/mutate.py`, `missing`, `duplicate` and `early`. Scoped
Ruff and ty checks passed. CodeScene scored each changed Python file 10. The
library caller owns the optional sink. No CLI channel was added.

All nine gates exited zero on the amendment staged at `8f97438b` over
`1931808`, including 2,501 tests and eleven snapshots. Only guide and plan
formatting changed during the gates. Repeating the installed selection above in
`installed225.XfFdJt2K` passed 295 tests with two snapshots and zero skips. All
118 installed Python modules matched the export. The wheel SHA-256 was
`75771c956ed8bd7dd665b0bc01cd25b1c376b030dcb4ac15d3c18a6bbb4e1d89`. The lease
retains the receipt and JUnit results. The private source export and
installation were removed.

The [hosted tests](https://github.com/leynos/khufu/actions/runs/52538000338) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/52538000314)
passed at `237e9cb`. Review identified missing operator guidance. The
[users’ guide](../users-guide.md) now explains exit 10, inspection of the
original attempt and why generic evidence cannot settle creation.

### Ordinary observation coverage

At `91e616c` both hosted checks passed. Clarify that reconciliation follows
resume and that a plain read succeeds even when the waiter returns 10. Extend
`test_observed_resume` to cover successful deployment and migration
observations. The observation is retained once. Without a continuation the job
remains indeterminate. No creation diagnostic is emitted.

`uv run --locked pytest -q tests/test_job_recovery.py::test_observed_resume`
passed all six cases. In a private export, forcing the readiness hold for every
deployment failed exactly the three deployment cases, including the success
case at the unexpected diagnostic assertion. The three migration controls still
passed.

At `4e2d08f6b65cff532cb37e11e9836e91416f94f9` against `00e41f0`, hosted run
`52544745056` passed lint and tests. Run `52544745151` passed workflow
validation. The installed witness remains the earlier package described above.
The review warning about missing user documentation referred to `237e9cb`.
Commit `91e616c` added the interrupted creation guidance.
