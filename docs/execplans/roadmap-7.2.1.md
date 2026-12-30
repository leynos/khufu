# Evaluate TLS and external Secret delivery (7.2.1)

Status: approved for preparatory evaluation only. The decision awaits phase 5
and owner ratification.

## Conformance basis

At bf4d5c3, read docs/terms-of-reference.md, docs/roadmap.md task 7.2.1,
docs/khufu-design.md §8.5 and §12.1 and the four accepted architecture decision
records (ADRs 0001–0004). Preserve the single rootless kind engine, user jobs
and shared fixture ownership.

## Context and orientation

Use the design's consumer snapshot table for Wildside and Ghillie. The roadmap
already defines the question. A short evaluation alongside the design can
record a decision criterion without editing the product contract. No comparable
budget revision was identified for this question.

## Constraints

Keep the roadmap open. Publish no credentials, deployment or new interface.

## Tolerances (exception triggers)

Against bf4d5c3 use `git diff --numstat bf4d5c3`. Exclude ExecPlans. Allow one
documentation file up to 100 net lines for evidence, alternatives and a future
experiment including contingency. Allow zero code and zero configuration
changes. Stop on scope growth.

## Risks

Historical examples may no longer match estate pins. Repeat the comparison at
the prerequisite revision before deciding.

## Progress

- [x] 2026-12-30 12:03 UTC. Identify the design boundary.
- [x] M1. Prepare the evidence and recommendation.
- [ ] M2. Reassess after the prerequisite and record the owner's decision.

## Milestones and recovery

M1 writes docs/evaluation-7.2.1.md. Compare the current path with the
extension, identify costs and specify what would reverse the recommendation. M2
requires an actual consumer result and ratification before any change in scope.
Restore the previous text by reverting the affected documentation commit if the
evidence is invalidated.

## Verification plan

Check claims against the cited source and design. Ensure the current path
cannot be counted as extension coverage. Apply this negative control to the
proposed acceptance rule during review.

Reject the wrong hostname and stale Secret projection independently.

The external interface and recorded consumer snapshots are assumptions. This
prose introduces no executable invariant or formal lemma. Manual review checks
decision logic. Live validation remains outstanding for M2.

Run sequentially from the worktree root and require zero exit status.

```sh
make fmt
make check-fmt
make markdownlint
make nixie
git diff --check bf4d5c3
```

## Surprises & discoveries

The prerequisite has no completed acceptance record on this base.

## Decision log

Separate preparatory analysis from authority to graduate an extension.

## Outcomes & retrospective

M1 recommends continued deferral. No runtime evidence claimed.

Revision 1 records the initial evaluation boundary.

## Review criteria for 7.2.1

Apply §8.5 and §12.1 to M1 as follows.

Compare direct Secret binding with provider reconciliation separately from
ingress certificate verification. Charge for trust distribution and rotation.
Require both a matching hostname and the expected value version.

Record a recommendation with source evidence and the cost of each option. On
paper start with every condition satisfied, then substitute the failing case
above. Record both verdicts in the evaluation. If both succeed, revise the rule
before publication. In M2 repeat on the pinned estate and attach redacted
observations to the decision. Inspect formatter changes and reject unrelated
edits before staging.

Revision 2 adds the expert review's comparison and rejection criteria.

Revision 3 records the M1 recommendation on 2026-12-30 UTC. M2 remains open.
