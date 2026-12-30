# Guard validation runs against stale inputs and empty observations (2.4.2)

Status: M1 implemented, candidate gates pending. M2 awaits predecessors.

## Purpose

A worker must reject stale plans and must never report success for a selector
matching nothing. A missing required executable blocks its check and fails the
run. Exercise this decision independently before wiring live effects.

## Conformance basis

At b4c5f4a362432c412d511a04492a9ff02e419c3c, roadmap 2.4.2 requires 2.4.1 and
step 2.2. The terms of reference and design sections 7.4, 9 and 12 require
shared headless validation, explicit checks and exit 8. Keep the four
foundational decisions and the supervised worker boundary unchanged.

## Context and orientation

PR #94 projects approved checks in khufu/application/plan_checks.py. The domain
in khufu/domain/plans.py already freezes compatibility and check identities.
Reuse it and the ordered declarations from plan_checks. The projection plan
allowed 700 net lines with no repeated increase found. Its public plan lookup
and command integration remain outstanding.

## Constraints

Keep decisions pure. No shell, credentials, new persistence or alternate
runner. A successful decision confers no authority to target a cluster.

## Tolerances (exception triggers)

Against b4c5f4a use git diff --numstat b4c5f4a HEAD. Exclude ExecPlans. Allow
600 net code lines including tests for two decision boundaries and negative
controls, zero configuration and 50 net guide lines. Stop and reassess each
limit independently or if the worker protocol must change.

## Risks

A partial list may appear healthy. Compare exact identities before accepting
conditions. A check that never ran must never be treated as passed.

## Milestones

M1 adds run decisions in khufu/domain/runs.py and focused tests. Recompute the
frozen digest, require non-empty complete ready resources and endpoints and
current generations, then classify ordered check outcomes. Revert this commit
to recover. This draft cannot establish deployed parity.

M2 requires public plan retrieval and supervised dispatch from predecessors.
Wire run create through the registry and worker, repeat validation immediately
before effects and verify installed Episodic migration and Ghillie report
operations on rootless kind. Interrupt waiting and verify the job continues. Do
not advance the checkbox until both milestones and teardown pass.

## Verification plan

Run uv run pytest tests/test_runs.py before implementation for a missing
module, then after implementation for passing assertions. Generate selector
subsets and remove a required observation from a healthy witness. Check stale
generation, absent endpoints, altered plan and missing required executable. The
lemma is that exact non-empty coverage plus every local readiness predicate
implies no missing or stale required observation. Assume adapters authenticate
identity and supply current observations. Generated examples test this
implication without proving external freshness. Use the existing digest
contract. No separate Rust implementation is warranted.

In tests/features/runs.feature exercise the M1 boundary.

```gherkin
Feature: Validation run decisions
  Scenario: Required executable unavailable
    Given a required application check
    When its executable is unavailable
    Then the check is blocked and validation fails with exit 8
```

Run make fmt, make check-fmt, make typecheck, make lint, make test, make audit,
make markdownlint and make nixie sequentially. Require zero exits. For the
planning checkpoint use only formatting and Markdown gates. On failure preserve
diagnostics, correct the cause and repeat validation.

## Progress

- [x] 2026-12-30 12:04 UTC. Verified #94 and surveyed its planning boundary.
- [ ] M1 decisions and negative controls.
- [ ] M2 installed command and real applications.

## Surprises & discoveries

The projection branch has no qualified public plan retrieval path.

## Decision log

Keep the draft at the worker decision boundary until the predecessor provides a
plan lookup. A substitute plan loader would bypass its authority.

## Outcomes & retrospective

No live acceptance yet. Keep the roadmap open.

## Review and discharge criteria

PR #94 targets roadmap-2.4.1 from roadmap-2.4.1-projection. Its ledger reader
and frozen projection supply evidence for M1, while worker supervision and
public lookup remain unqualified. M2 must recover interrupted operations from
the ledger before retrying and revert the command wiring on regression. Do not
delete an environment during rollback.

For M1, compare expected keys with observed keys for equality and require both
non-empty. Every workload must have ready endpoints, a positive provider
condition and matching generations where exposed. Include a healthy example, an
empty observation and a strict subset without filtering generated examples.
Replace equality with subset inclusion locally and require a failing test
before restoring it. Exercise changed digest and identical digest over a real
frozen projection. Missing required checks and failed dependencies must yield
blocked outcomes and map through Exit.VALIDATION_FAILED. Generate dependency
chains including the missing root and the all-present case. Assume validated,
topologically sorted declarations and trusted typed observations. Tests cannot
establish those external facts.

Add these cases to the same feature.

```gherkin
  Scenario: Empty selector
    Given a planned workload
    When no resources match
    Then readiness is refused

  Scenario: Changed plan
    Given a frozen plan
    When the expected digest differs
    Then admission is refused
```

Revision 2026-12-30 12:05 UTC. Independent review prompted explicit dependency,
rollback, mutation and coverage checks before M1. M2 remains conditional on
qualified predecessors.

Revision 2026-12-30 12:09 UTC. M1 reuses FrozenPlan.matches directly and maps
outcomes through khufu/application/run_results.py. The focused run failed first
on the missing module. With the implementation it passed 12 tests including
Episodic and Ghillie fixture declarations. Weakening exact coverage to subset
inclusion failed on the extra worker observation. Restored equality. These are
source witnesses only. M2 still requires real dispatch.

Revision 2026-12-30 12:38 UTC. Hosted run 52750341745 passed 2,408 tests but
measured 96.95% coverage against a 96.99% floor. Targeted SlipCover identified
twelve unexecuted multiline assertion diagnostic lines. Separate expected and
observed values now support concise assertions. The expanded 17-case suite also
distinguishes an independent optional check from one required by Episodic smoke
for every outcome. No coverage exclusions or threshold changes. Hosted
confirmation remains necessary.
