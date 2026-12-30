# Reserve environment mutations without bypassing deletion safeguards (2.4.3)

Status: M1 implemented, candidate gates pending. M2 awaits dispatch.

## Purpose

An agent must be able to preview deletion without changing history and retry a
submission without creating another job. Force cannot confer ownership.

## Conformance basis

At bc7486b262f1312ceb3ee4167091831febc4551d, the terms of reference, roadmap
2.4.3 and design sections 8.3, 9, 11 and 14 retain the four accepted foundation
decisions. PR #108 supplies the 2.4.2 decision increment only. Public run
dispatch and target verification remain prerequisite work.

## Context and orientation

The application submit service already handles replay, conflicts and
transactional reservation. Its Request uses an operation path, an environment
scoped plan and a hashed key. Reuse tests/submission_fixture.py to compare
independent database snapshots. The 2.4.2 plan used a 600 line code ceiling
without an increase for two decisions, tests and a guide update.

## Constraints

Keep admission pure. Accept only trusted policy decisions from authenticated
callers. Never treat a name, label or flag as a credential. The worker must
verify the target again immediately before effects.

## Tolerances (exception triggers)

Use git diff --numstat bc7486b HEAD, excluding ExecPlans. Stop independently
above 500 net Python and test lines for admission plus SQLite tests, zero
configuration or 45 net lines of guide prose. Stop on schema changes.

## Risks

A generic request could replay a different operation. Derive a closed operation
path. A stale target could be deleted after confirmation. Compare the plan's
authenticated identity commitment with a fresh observation and refuse absent or
mismatched ownership independently of flags.

## Milestones

M1 adds khufu/domain/environment_requests.py to produce a preview, refusal or
submission Request. A caller supplies the preallocated environment and frozen
plan, the separately authenticated target evidence for existing clusters, and a
policy decision covering credentials and compatibility. A delete preview
exposes node volume loss. Authorization for actual deletion requires force and
explicit data loss consent. Use the existing submit service and SQLite ledger
in tests. No worker starts. Revert M1 to roll back.

M2 requires qualified 2.4.2, verified cluster adapters and worker integration.
Register create, update, get, list and delete through the shared registry.
Support wait, timeout, idempotency key, dry run and JSON for mutations. Verify
installed commands with Episodic and Ghillie on rootless kind, including a lost
acknowledgement and stale identity. Reconcile interrupted jobs from the ledger
before retry. Roll back command registration without deleting environments.
Leave the roadmap open until then.

## Verification plan

Assume validated manager, immutable plan and trusted fresh independent
observations. The plan producer binds action and target to the digest. A
preallocated identity is stable across retries. A preview is never a Request.
Exercise all flag combinations against ownership, policy and target agreement.
Mutate the identity comparison and require a failing stale-target case before
restoring it. The finite table establishes that no flag can override a failed
check within these inputs. It cannot verify authentication itself. Test
same-key replay, changed-plan conflict and operation separation with real
SQLite. Compare independent snapshots for dry runs and refusals.

Run uv run pytest tests/test_environment_requests.py before the module exists
and after implementation. Expect collection failure then passing cases. Include
tests/features/environment_requests.feature.

```gherkin
Feature: Environment admission
  Scenario: Preview deletion
    Given a registered environment plan
    When deletion is previewed
    Then volume loss is disclosed without submitting a job
  Scenario: Stale cluster
    Given a registered environment plan
    When forced deletion targets a replacement
    Then admission refuses the replacement
```

Run make fmt, make check-fmt, make typecheck, make lint, PYTEST_XDIST_WORKERS=1
make test, make audit, make markdownlint and make nixie sequentially. Require
zero exits. For planning run formatting and Markdown gates only.

## Progress

- [x] 2026-12-30 12:31 UTC. Reviewed reservation scope and predecessor.
- [ ] M1 admission and persistence tests.
- [ ] M2 public commands and live validation.

## Surprises & discoveries

The base contains scoped submission but lacks qualified dispatch.

## Decision log

Independent review required operation separation, explicit volume loss,
preallocated creation identity and refusal on stale evidence. Keep those
requirements independent of confirmation and avoid allocating on retry.

## Outcomes & retrospective

No command acceptance claimed. A reservation is a queued job only.

Revision 2026-12-30 12:35 UTC. M1 implementation reused the submission service
unchanged. The focused run failed first on the missing module, then passed 35
cases. Replacing identity equality with presence accepted a replacement and
failed the stale cluster scenario. Restoring equality passed all cases. M2
still requires real target verification and command integration.

Revision 2026-12-30 12:38 UTC. Added explicit non-destructive previews,
misplaced force, creation collision and foreign-owner negatives. The expanded
focused suite passed 38 cases under SlipCover.
