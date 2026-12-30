# Gate operator installation and reconciliation (3.1.2)

Status: APPROVED under the roadmap mandate. Branch `roadmap-3.1.2`.

## Purpose

Before Episodic or Ghillie can use PostgreSQL or Valkey, the environment worker
must establish the pinned operators. A Helm return code alone cannot authorize
the first database resource. A second run must observe healthy existing
installations without reinstalling them.

## Context and orientation

At #84, `khufu/platform/lock.py` freezes both charts, controller images and the
two required custom resource definition (CRD) schemas in canonical JSON. The
resource loader in `khufu/platform/resources.py` still refuses every candidate.
The synthetic input at `tests/fixtures/platform/unqualified.toml` exercises
parsing only. The 3.1.1 plan separates static and live evidence. Its lock
budget includes unrelated packaging work and supplies no comparable operator
budget history.

## Conformance basis

Use the terms of reference, roadmap 3.1.2 and design sections 7.1 and 7.4 at
`73991edc16684a9627305df3896cb07896e402ab`. ADRs 0002 and 0004 constrain the
substrate and fixture ownership. M1 implements the reconciliation gate. M2
proves actual readiness against the packaged bundle after 3.1.1.

## Constraints

Keep one worker path, authenticated target and environment inventory. No
application override, implicit CRD upgrade, Helm adoption, synthetic default
lock, independent command launcher or deployment of consumer resources here.
Use the private target and retain uncertain effects for reconciliation.

## Tolerances (exception triggers)

Measure additions minus deletions with `git diff --numstat 73991ed` after
staging. Exclude ExecPlans. Allow 950 code lines for domain, application,
adapter and tests including failure controls, 100 configuration lines for
declarative fixtures, and 150 documentation lines for guides and receipts.
Classify whole files by those purposes. Stop and reassess each excess
separately or if production needs a new dependency or changed lock format.

## Risks

A partial install can look absent. Only authoritative absence of every
component permits installation. A stopped worker may have changed the cluster.
Reobserve under the environment lock before retrying. Never infer ownership
from resource names.

## Verification plan

M1 assumes a trusted adapter binds observations to the authenticated target,
distinguishes missing from indeterminate reads, verifies inventory ownership
and checks every rendered resource. The pure decision must reject drift before
any install, including drift in the second operator. An absent pair must reach
both installs. A healthy pair must reach success with no write. After
installation, fresh matching identities and complete readiness are necessary.
Exercise each failed predicate independently, including stale generation and
zero ready webhook endpoints. A seeded wrong schema must block the first write.
Finite partitions and a recording port test ordering directly. No solver proof
is claimed for external effects.

## Milestones and steps

1. M1 adds a shared operator gate and application coordinator. Write
   `tests/test_operators.py` first. Run
   `uv run --locked pytest -q tests/test_operators.py` before and after the
   implementation. Require missing behaviour first and passing assertions
   afterwards. Use `tests/features/operators.feature` for this contract.

   ```gherkin
   Feature: Operator admission
     Scenario: Existing schema drift blocks a cold sibling
       Given CNPG is absent and Valkey has a different schema
       When the worker reconciles both operators
       Then neither operator is installed
   ```

2. M2 needs the verified packaged lock and production target and worker
   adapters. Bind rendered CRDs, controllers and webhook services to exact
   resources. Persist intent before each Helm installation and record its
   outcome. Recheck ownership and target before writes. Exercise the installed
   wheel against cold and existing rootless kind environments. Record wheel,
   platform and consumer revisions, actual commands, readiness, interruption
   and teardown receipts. Require a blocked webhook to prevent database
   creation and changed CRDs to require an explicit upgrade plan or recreation.
   Define the exact host invocation when the worker lands. Keep the checkbox
   open until both consumer runs pass.

For each implementation milestone run these commands in order and require zero
exits, then inspect the diff for layer or scope changes.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test
make audit
make markdownlint
make nixie
git diff --check
```

M1 rollback reverts only its isolated coordinator and tests. During M2 retain
the inventory and failed environment, collect redacted evidence and resume from
fresh observations. Never uninstall a shared CRD as rollback.

## Progress

- [x] 2026-12-30 12:04 UTC. Verified #84 and its unavailable lock boundary.
- [x] 2026-12-30 12:09 UTC. M1 focused gate passed ten cases.
- [ ] M2. Qualify the live worker and both consumer installations.

## Surprises & discoveries

The packaged loader returns `Never`. Even a valid candidate cannot authorize a
production installation at this revision.

## Decision log

Independent review required the pair preflight and fresh observation after
interruption. A failed read propagates and a retry observes both operators
before writing. Keep the application contract testable ahead of M2 without
wiring an unqualified production route.

## Outcomes & retrospective

No live evidence yet. M2 depends on the qualification receipts from 3.1.1.

Revision 2, 2026-12-30. Added the recording installer and the silent failure
control to distinguish a command return from resource readiness. The focused
suite first failed at the missing application module and then exercised both
installation and retry. M2 remains blocked on the packaged lock.

Revision 3, 2026-12-30. Independent review identified missing provenance at the
installer boundary. Added chart version and immutable chart and schema sources
from the same lock. A focused assertion failed on the omitted source before the
change. M2 must verify the packaged bytes against these pins.

Revision 4, 2026-12-30. Local CodeScene found redundant branching in the
readiness check. Evaluate the four independent predicates together, using zero
as the minimum for absent webhook observations. The same empty-set and
single-defect controls must still fail closed.
