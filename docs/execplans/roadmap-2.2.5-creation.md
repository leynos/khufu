# 2.2.5. Keep interrupted creation pending without readiness

Status: Approved for implementation under the roadmap mandate.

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
- [ ] Reproduce and correct the routing defect.
- [ ] Qualify installed behaviour and submit the increment.

## Surprises and discoveries

The generic path checks step and attempt when no image receipt exists. Creation
and ordinary deployment both use the same effect category.

## Decision log

The planning and architecture reviews independently identified the need to
preserve uncertainty even for a matching failure. Reuse the reserved identity
in the application layer. No provider-specific callback is required.

## Outcomes and retrospective

Implementation and installed qualification remain pending.

### Review refinements

Start with the genuinely open attempt before the child returns. A returned
child can already have an ambiguous outcome. On the parent first prove both
matching callbacks run. After repair require zero calls, `INDETERMINATE`,
`NEEDS_RECONCILIATION`, no new outcome and no readiness. Check each reserved
marker alone. If both are missing there is no intent-level identifier and this
guard cannot establish provenance. Keep the scoped idempotency link in the
missing-request case. Finalize a timeout so active worker retention cannot mask
pruning. A different key for the same environment must fail before dispatch.
Check exact histories and counts after a second resume.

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
