# Check combined-stack retirement evidence (3.3.4)

Status: Approved for draft implementation.

## Purpose and conformance basis

Roadmap 3.3.4 and design sections 12.2, 14 and 15.3 at
`53833c16ef8bf9f7fb884a6272e73bdb7e990131` require one application to survive
the other's deletion, with its data and the shared operators intact. Follow the
terms of reference and ADRs 0002 and 0004. Use the test types and receipt check
from #122 only as a code dependency. Phase 3 has no ingress or phase 4
qualification requirement. Live evidence requires 3.3.2 and 3.3.3.

## Context and orientation

The 4.3.2 inventory oracle in `tests/coexistence.py` already defines Candidate
and Deployment. Reuse them without invoking its four-application route policy.
Its 320-line test budget covered a single snapshot. This increment needs before
and after comparisons. No repeated budget changes were found. Episodic at
`c34cf2dd` needs a persisted application operation after migration. Corbusier at
`063a499f` requires PostgreSQL and Valkey. Its health endpoint cannot prove
either service.

## Constraints

Use public resource identities and digests only. Never read credentials, delete
resources or tag a release in this helper. No shared production code or
simulated qualification.

## Tolerances (exception triggers)

Against `53833c1` run `git diff --numstat 53833c1`. Allow 360 net test lines
for the lifecycle checks and controls, zero configuration and 30 guide lines.
Exclude ExecPlans. Stop for a new dependency.

## Risks

Comparing a snapshot with itself cannot demonstrate a later read. Bind receipts
to expected deployments, separate operation identities and ordered event
positions. Assume authenticated collectors and a complete scoped resource
listing. No receipt shape proves provenance.

## Milestones

M1 supplies a test-only verifier in `tests/combined_stack.py`. M2 runs the
installed candidate under the worker's lock with both applications sharing an
environment and each using its own. Repeat in both retirement orders. Use only
owned disposable resources. Retain all failures and reconcile before retry.
Revert M1 if the observation contract changes.

## Verification plan

Add `tests/test_combined_stack.py` first and expect missing imports. Run the
following sequentially and expect zero after implementation.

```sh
uv run --locked pytest -q tests/test_combined_stack.py
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" PYTEST_XDIST_WORKERS=1 || exit 1
done
```

Enumerate both orders and modes in pytest and exercise the following behaviour.
Change the data digest, operator UID, target, retirement inventory and read
order independently. Remove data comparison to show the tests detect that
defect. This finite set requires no solver.

```gherkin
Feature: Independent application retirement
  Scenario: Surviving data is lost
    Given both applications have completed their declared writes
    When one application is retired and the other reads different data
    Then the combined stack fails qualification
```

M2 requires successful migrated Episodic and authenticated Corbusier
operations, exact image and platform evidence, a fresh surviving read,
unchanged operators, absence of retired resources and final teardown. No
release tag before all real acceptance evidence exists.

## Progress

- [x] 2026-12-30 12:50 UTC. Review the consumer and observation contracts.
- [x] 2026-12-30. M1 lifecycle oracle.
- [ ] M2 live execution.

## Surprises and discoveries

The shared inventory alone lacks before and after data receipts. CodeGraph
found no combined stack helper. The shared receipt assertion in
`tests/coexistence.py` already rejects absent observations.

## Decision log

Independent review required both retirement orders and separate cluster
identities. Keep operator ownership separate from application resources.

## Outcomes and retrospective

The real data-service release remains unqualified.

M1 revision. The test module initially failed to import the missing verifier.
Using constructed observations, permitting the later read to supply its own
expected data broke both service controls. Restoring comparison with the
earlier write caught both defects. The suite compares sorted owned resource
identities, operator UIDs and data digests from the same authenticated
collector. M2 still needs that collector, the installed candidate and actual
migrations, operations and teardown.
