# Verify pairwise estate coverage (4.3.3)

Status: Approved for draft implementation.

## Purpose and conformance basis

Apply design sections 14 and 15.2, roadmap 4.3.3, the terms of reference and
ADR 0002 at `878d32de6560dd172cb03621f3b5ec71db81b295`. Distinguish the full
contract product from the smaller live run budget. Every omitted live cell must
appear in exclusions. Parent 4.3.2 supplies the consumer list. Its real
coexistence run remains a prerequisite for live acceptance.

## Context and orientation

CodeGraph showed no Khufu combinatorial harness. Reuse `tests/coexistence.py`
and add a test-only matrix in `tests/estate_matrix.py`. The parent budget
covers only the receipt oracle. No prior matrix budget applies. The four charts
rendered at 1.31.0 in the parent worktree. Wildside has no minimum data
services. Ghillie's report remains a separate operation from health and
Episodic needs migration evidence. Do not infer any operation result from a
matrix selection.

## Constraints

Keep contract and smoke as separate suites. Keep ingress off and on distinct.
Vary disposable and reused environments and requested cleanup between
retain-on-failure and retain-never. A reused environment always survives.
Neither request authorizes deletion. No production changes, live jobs or
release approval.

## Tolerances (exception triggers)

Against `878d32de6560dd172cb03621f3b5ec71db81b295`, use `git diff --numstat`
with that revision. Allow 320 net test lines for enumeration, pair selection
and controls, zero configuration and 30 guide lines. Exclude ExecPlans. Stop
for a new dependency or an altered coverage promise.

## Risks

Counting planned rows as passes masks missing execution. Independent review
requires candidate-bound evidence, stable cell identifiers and negative cases
that reject omissions. Live support also needs all four consumer smoke runs in
disposable environments.

## Milestones

M1 supplies deterministic enumeration and checks observed coverage. M2 connects
real contract and smoke receipts to the oracle. Preserve failed receipts and
repeat only after diagnosis with the exact candidate. Revert the test helper if
the dimension contract changes.

## Verification plan

Write `tests/test_estate_matrix.py` first. The first run must fail on the
missing module. Use finite enumeration for all 64 requested cells. Compare
pairs with an independent projection of the product. Remove a required pair and
require failure. Show that missing offline cells, foreign receipts, repeated
receipts and missing disposable smoke runs fail. Check exclusions equal exactly
the unobserved live product. The tests exercise this scenario with pytest.

```gherkin
Feature: Estate coverage
  Scenario: Incomplete execution
    Given a complete plan and one missing offline result
    When the verifier checks the receipts
    Then it refuses the incomplete product
```

```sh
uv run --locked pytest -q tests/test_estate_matrix.py
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" PYTEST_XDIST_WORKERS=1 || exit 1
done
```

Require zero exits after restoration. The runner must independently
authenticate job outcomes, source revisions, installation and cleanup. M2 must
exercise contract checks across the full product and live checks against each
selected combination. Record each exclusion, the 4.3.2 reused coexistence run
and actual application outcomes separately.

## Progress

- [x] 2026-12-30 12:41 UTC. Review legal dimensions and required evidence.
- [x] 2026-12-30 12:48 UTC. M1 matrix checks.
- [ ] M2 actual contract and live executions.

## Surprises and discoveries

Requested cleanup and effective cleanup differ on reused environments.

## Decision log

Retain every requested combination and make the preservation rule explicit so
selecting retain-never cannot silently exclude reused environments.

## Outcomes and retrospective

No live matrix qualification yet.

Revision after M1. The initial focused invocation failed on the missing matrix
import. The greedy selector chose ten live cases from 64 requests. With
constructed outcomes the verifier reports 54 live exclusions. Removing the pair
check allowed an otherwise complete set without Ghillie ingress to pass.
Restoring it rejected that case. The separate disposable smoke rule catches a
missing three-factor combination even when all pairs are present. M2 must still
supply real receipts with a candidate digest binding the environment, installed
artefact, platform and consumer sources.
