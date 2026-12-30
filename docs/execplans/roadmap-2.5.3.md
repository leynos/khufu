# Decide cleanup from authenticated inventory (2.5.3)

Status: approved for preparatory implementation. The live path awaits durable
capture and target authentication.

## Purpose

After validation, retain failed environments by default. Give the worker an
ordered deletion decision only for recognized resources, with evidence saved
and the data-loss policy satisfied.

## Conformance basis

At 6bca2245880f11fea9422b11ffaffc2e1e950a2f read docs/terms-of-reference.md,
docs/roadmap.md 2.5.3 and docs/khufu-design.md §§8.3, 13 and 14. Preserve ADRs
0001–0004, the shared rootless worker and the deliberate deletion boundary.
Task 2.5.2 is a draft dependency. Its projection does not prove durable
evidence collection.

## Context and orientation

The typed Inventory in khufu/domain/ledger.py binds environment and resource
digests. The ledger lookup alone cannot prove current ownership. Job states in
khufu/domain/jobs.py distinguish failed from indeterminate execution. No
comparable repeated budget revision found. Bound policy size by the small
number of decision stages and the larger cross-product test matrix.

## Constraints

No live deletion adapter, implicit adoption, label authority, finalizer
removal, data-loss override through force, or new public flag. The worker must
revalidate authenticated identity at each effect.

## Tolerances (exception triggers)

Use git diff --numstat 6bca2245880f11fea9422b11ffaffc2e1e950a2f. Exclude
ExecPlans. Starting at zero, cap code and tests at 650 net lines including 150
contingency, configuration at zero and prose at 90. Stop for new policy
authority or budget growth.

## Risks

A resource name can be reused. Bind the authenticated target and resource
identity to the inventoried digest. Orphan reporting cannot authorize deletion.
Failure to collect evidence cannot be treated as absence.

## Progress

- [x] 2026-12-30 UTC. Identify inventory and preservation obligations.
- [ ] M1. Exercise the decision and controlled cleanup effects.
- [ ] M2. Verify durable live execution after capture.

## Milestones and recovery

M1 links §14 to khufu/domain/cleanup.py and tests/test_cleanup.py. Add a
bounded application coordinator only if it can stop after failed settlement and
preserve separate primary and cleanup outcomes. Keep actions in dependency
order with application resources before operators. Revert this increment
without modifying inventory. M2 needs actual target and capture adapters,
durable intent and settlement. Observe an interrupted job, re-query the target
and skip an already absent owned resource.

## Verification plan

Run python -m pytest -q tests/test_cleanup.py before and after the change.
First require the missing decision to fail. Generate orderings of owned and
unrelated resources. The admissible delete set is a subset of the ledger for
this environment intersected with authenticated present observations. Prove by
construction that filtering never adds entries. Reordering cannot change
membership or bypass the evidence gate. Exercise a non-empty valid delete path,
an empty observation, explicit absence, stale identity and a same-name
replacement. Mutate the ownership condition and require rejection tests to
fail. Include unavailable evidence, missing data-loss consent, pre-existing
environments, default failure retention and deliberate retain-never. A stuck
finalizer halts dependent effects. Preserve primary failure and cleanup failure
independently.

Use tests/features/cleanup.feature to exercise these examples.

```gherkin
Feature: Inventory cleanup
  Scenario: Unrecognized replacement
    Given a replacement outside the recorded inventory
    When forced cleanup is requested
    Then the replacement is reported and untouched

  Scenario: Retain on failure
    Given a failed disposable run
    When default cleanup is requested
    Then the environment is retained
```

Trust the authenticated inventory and the worker's observation boundary. A
finite policy table and generated inventory permutations test this Python
logic. They cannot establish actual identity or external deletion. Verify the
installed wheel with the same cases and the two consumer fixtures. Run make
fmt, make check-fmt, make typecheck, make lint, make test, make audit, make
markdownlint, make nixie and git diff --check sequentially. Require each exit
status to be zero.

## Surprises & discoveries

A recorded digest is not a live ownership check.

## Decision log

Keep a separate policy projection. Recheck ownership before each effect. Avoid
implying a forced operation is safe when evidence is unavailable.

## Outcomes & retrospective

M1 pending. M2 remains blocked on the live worker and capture boundary.

Revision 1 incorporates the expert review's independent ownership, ordering and
failure preservation checks.

Revision 2. Require --allow-data-loss independently of --force for any
data-losing plan. Block cleanup for INDETERMINATE and RECONCILING until a safe
disposition exists. Inventory carries two digests only. Never infer an address
or live custody from it. Reject missing observation separately from a
positively observed absence.
