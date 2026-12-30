# Verify abrupt observer death against a supervised worker (2.6.2)

Status: Approved after independent review. Live effect coverage pending.

## Purpose and conformance basis

At `7a932eba022e708cefd2d27ee6550d038feb75ac`, the terms of reference, design
§§11.3–11.6 and 15.3, ADR 0003 and roadmap 2.6.2 require waiting clients to
have an independent lifetime. M1 adds abrupt death to the existing installed
observer witness in #82. M2 needs 2.6.1 (#106) and real effect boundaries
before it can qualify interruption during a preview.

## Context and orientation

Branch `roadmap-2.6.2` builds directly on the jobs witness. The
[predecessor](roadmap-2.2.5.md) records the real systemd service, test-only
mutation barrier, verified worker claim and temporary wheel environment.
`tests/test_jobs_wheel.py` already reaps owned observers and checks SIGINT and
wait expiry. Neither exercises the loss of all CLI cleanup handlers. No earlier
budget increases were identified for this witness.

## Constraints

Signal only the direct observer subprocess created by this invocation, after it
has opened the exact private ledger. Refuse an absent ledger or an unrelated
descriptor. Do not select by name, touch unrelated units, change supervision
policy or add a runtime test hook. Keep the supervised test worker bounded.
Preserve the existing cancellation tests.

## Tolerances (exception triggers)

Against `origin/roadmap-2.2.5`, use `git diff --numstat` for 110 net lines of
tests in two files and 35 net guide lines. Zero configuration changes. Exclude
ExecPlans. Stop for new production interfaces or a budget breach.

## Risks

A scheduled child can exit before the signal. Require negative SIGKILL return
status and empty channels. A restarted worker could conceal coupling. Compare
the immutable owner including invocation and attempt before and after each
observer. Require the same live unit. The existing finite barrier can expire
under load. Report that as a failed witness.

## Verification plan

Assume Linux procfs, Python child handles and the systemd user manager. An
observer with an open descriptor on the ledger has reached the reader. Check
the descriptor against the regular database file. Force SIGKILL and assert the
original worker remains live. Retain the successful terminal read through a
fresh process after release. Replace SIGKILL with SIGINT in an isolated export
to demonstrate rejection. The witness verifies the real process relationship
with a controlled effect only.

Acceptance in `tests/test_jobs_wheel.py` uses the installed test harness:

```gherkin
Feature: Waiting client independence
  Scenario: Abrupt observer death
    Given a claimed service is holding a mutation
    When the attached reader is killed without cleanup
    Then the same service remains live and subsequently succeeds
  Scenario: An observer exits normally
    Given a reader was selected for abrupt termination
    When it instead returns a normal response
    Then the interruption witness fails
```

## Milestones and recovery

For M1 use a fresh private build directory outside the checkout, with `b` set
to its absolute path. Run the new expectation before the signal change and
require failure. Then repeat after the change. Use a user session with
delegation and the locked CPython 3.14 wheels.

```sh
umask 077
unset PYTHONPATH
uv build --offline --wheel --python 3.14 --out-dir "$b"
uv venv --python 3.14 "$b/.venv"
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --offline --locked --no-dev --no-build --no-install-project
py="$b/.venv/bin/python"
uv pip install --offline --no-deps --python "$py" "$b"/*.whl
sha256sum "$b"/*.whl uv.lock
fixtures="$b/.venv/lib/python3.14/site-packages/tests"
mkdir "$fixtures"
touch "$fixtures/__init__.py"
cp tests/test_{supervision_wheel,supervision_barrier,jobs_barrier}.py "$fixtures/"
"$py" -I tests/test_jobs_wheel.py "$b"
```

Run `make fmt`, `make check-fmt`, `make typecheck`, `make lint`,
`make test PYTEST_XDIST_WORKERS=1`, `make test-workflow-contracts`,
`make audit`, `make markdownlint` and `make nixie` in order. Release the
barrier in finally, verify collection and revert the tests if invalid. M2 must
kill an authenticated disposable worker at intent, effect and record, then
resume and reconcile exactly once or report indeterminate. No such deployment
is authorized by the M1 test itself.

## Progress

- [x] 2026-12-30 12:31 UTC. Reviewed the installed witness and dependencies.
- [x] 2026-12-30 12:34 UTC. M1. Demonstrate abrupt reader death.
- [ ] M2. Exercise real application effect boundaries.

## Surprises and discoveries

The existing observer waits for descriptor attachment before sending SIGINT.
Reuse this signal point and strengthen its identity check.

## Decision log

Review required stream silence and repeated owner checks after SIGKILL. Use the
existing test-only service instead of a separate simulated engine.

## Outcomes and retrospective

Live preview interruption still requires public plan and run commands.

### Revision after the installed observation

Built the unchanged package at `8e353be` under CPython 3.14.7. The wheel
SHA-256 was `91110f61268b9fcbd8c7fca6879d81f9ef0b125380e828f8a74e5bc5a3516957`
and the lock SHA-256 was
`8ba0c4abcdd325940dcbaf4c96265c10af4b1e45bf572407e38d342d4ee4954f`. The initial
run sent SIGINT to the third reader. It failed with exit 130 where the test
required -9. Sending SIGKILL instead passed. The same service invocation
remained active after each attached reader left:

```plaintext
9 3e3219428af143249cf6ce62fdefba13 active
130 3e3219428af143249cf6ce62fdefba13 active
-9 3e3219428af143249cf6ce62fdefba13 active
```

A new reader saw success. Both the competing unit and the original unit were
collected. The terminal record was pruned and absence confirmed. This real
observer experiment used a controlled worker effect. M2 still requires
application-level interruption during the installed run loop.

### Revision after the negative control

The first failed observation removed the private ledger before the worker saw
the release marker. The service reached its 30-second limit and the finalizer
recreated an empty directory. Move the service collection wait into the release
path so it also runs when assertions fail. On a fresh private directory the
SIGINT substitution again failed with (130, -9). After restoring SIGKILL,
invocation `cded1688207a486491173f7eb223726f` survived all three observer exits
and completed. Both the negative and restored directories were empty afterwards.
