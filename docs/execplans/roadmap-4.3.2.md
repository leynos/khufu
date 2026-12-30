# Verify four-application coexistence (4.3.2)

Status: Approved for draft implementation.

## Purpose and conformance basis

Design sections 8.5 and 15.2 and roadmap 4.3.2 at
`d9198a33002c6b027b0776abbb883ee528e83674` require one reused environment and
isolation across worktrees. Apply the terms of reference and ADRs 0002 and 0004
at that revision. This test-only increment follows #112. Live qualification
needs 4.1.3, 4.2.3 and 4.3.1.

## Context and orientation

CodeGraph found no coexistence oracle. Reuse `khufu.domain.ingress.hosts` in
`tests/coexistence.py`. The ingress budget included production work. No
comparable test-only budget history was found. Helm at Kubernetes 1.31.0 with
release `kh-APP-a` showed that Episodic and Ghillie use the release as
Deployment name while Corbusier and Wildside append their application name.
Compare release identity independently.

## Constraints

Keep Secret contents out of the model. Never query a cluster from ordinary
tests. No production APIs or installation authority.

## Tolerances (exception triggers)

Use `git diff --numstat d9198a3` for net lines. Stop above 320 test code lines
for the oracle and negative cases, zero configuration or 40 guide lines.
Exclude ExecPlans. Stop for a new dependency.

## Risks

Distinct names can hide a replaced environment. Bind every row to the expected
marker, lock, worktree and application revision. No shape check can
authenticate the caller's receipts.

## Milestones

M1 supplies the collision checks. M2 collects real worker evidence before
teardown on the locked platform and replays each consumer operation. Retain
failures for diagnostics and retry with fresh observations. Revert the
test-only change if its receipt contract changes.

## Verification plan

Write `tests/test_coexistence.py` first and run the focused selection. Expect
missing helper then success after implementation. Parameterized tests map this
behaviour directly to M1.

```gherkin
Feature: Coexistence
  Scenario: Reused environment
    Given two worktrees containing all four applications
    When one Secret UID is reused across worktrees
    Then the inventory is refused
```

```sh
uv run --locked pytest -q tests/test_coexistence.py
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" PYTEST_XDIST_WORKERS=1 || exit 1
done
```

Require eight rows and no omissions, duplicates or aliased namespaces,
releases, tags, Secret UIDs or ingress hosts. Independently swap the source,
marker, lock and route and require rejection. Exercise reversed input order.
Remove the Secret comparison to establish non-vacuity. Finite enumeration
suffices for the fixed dimensions. For M2 require installed Khufu, real image
and chart identities, actual Secret UIDs, verified Traefik routes and
consumer-specific operation outcomes before and after retiring one worktree.
Record cleanup separately. Block on missing consumer operations or receipts.

## Progress

- [x] 2026-12-30 12:37 UTC. Confirm chart shapes and review invariants.
- [x] 2026-12-30 12:41 UTC. M1 test oracle.
- [ ] M2 live observations and application operations.

## Surprises and discoveries

Ghillie's default rule lacks a host. Wildside rejects the observed 1.36.1
candidate. The 1.31.0 render establishes no compatibility approval.

## Decision log

Independent review required the full expected candidate identity and
cross-worktree Secret UID comparison. Keep these separate from live trust.

## Outcomes and retrospective

No application has passed the live coexistence suite yet.

Revision after M1. Collecting before adding the helper raised an import error.
Sixteen cases passed. Removing cross-row Secret UID comparison failed the
shared-UID case and restoring it passed all sixteen. The test model expects a
source revision, worktree digest, full image reference and digest for each
application. M2 must still supply those observations.

The Helm command was `helm template kh-APP-a PATH --namespace kh-APP-a` with
`--kube-version 1.31.0`. Use the chart paths in design section 3.2. The
inspected revisions were Episodic `c34cf2dd`, Ghillie `c5ef8f02`, Corbusier
`063a499f` and Wildside `7365676d`. Only rendered names were compared. No live
consumer claim follows.
