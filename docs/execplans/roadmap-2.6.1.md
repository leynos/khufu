# Verify an Episodic preview through a profile operation (2.6.1)

Status: M1 implemented after review. M2 awaits live acceptance.

## Purpose and conformance basis

At Khufu `bf4d5c35825d6f0ea357abf00ff3b38db3ac83be`, the terms of reference,
design §§3.1, 8.3, 12.2 and 15.3, ADRs 0001–0004 and roadmap 2.6.1 require a
real rootless preview. The [baseline](roadmap-1.2.1.md) found that health can
succeed while profile creation fails. M1 extracts the application witness. M2
needs steps 2.1–2.5. Run and report drafts lack the public command loop.

## Context and orientation

Branch `roadmap-2.6.1` starts on main for this isolated test fixture. It
imports no candidate internals. Episodic
`c34cf2ddf0368b010cbeff3f5fae5d5911ec686b` still mounts writable temporary
storage and maps the required bearer token from the local Secret in
`charts/episodic/values.local.yaml`. Its
`tests/steps/source_intake_api_helpers.py` creates a profile with unique slug
and idempotency key. The 1.2.1 plan already records a small readback program.
No comparable budget revisions were found.

## Constraints

Keep this single application operation under tests. No production hook, cluster
selection, credential transport or release change. Read credentials inside the
pod only. Use fixed IPv4 loopback, bounded replies, finite timeouts and no
redirects. Never expose a raw response or exception. Print only a validated
public profile identifier. Require a disposable namespace and prevalidated
ownership. Ghillie retains its own report-domain operation.

## Tolerances (exception triggers)

Use `git diff --numstat origin/main...HEAD`. Allow 350 net test lines across
three files for the witness, controls and server, 70 net guide lines and zero
configuration changes. Exclude ExecPlans. Stop for new dependencies, a new
runtime surface or wider budgets.

## Risks

A partial list may omit the created profile. Fail closed on omission. If a
write may have committed, preserve the environment and reconcile the operation
before a retry. The fixture cannot prove migrations or image identity alone.

## Verification plan

M1 assumes Episodic honours the documented HTTP status codes and returns a
public profile UUID. Exercise a controlled loopback HTTP server. Require both
health results, authenticated POST with status 201, then authenticated list and
detail with status 200 and exact membership. Warm reads issue no POST. Reject
absent credentials, redirects, malformed bodies, missing IDs and oversized
responses. Seed a wrong listed ID despite healthy responses. This falsifies a
health-only implementation. No unbounded proof is required for this external
HTTP interaction.

Suggested behaviour in `tests/test_episodic_operation.py`, exercised by pytest:

```gherkin
Feature: Observe the Episodic preview
  Scenario: A profile survives reconciliation
    Given the cold preview created and listed a profile
    When the same identifier is checked after reconciliation
    Then the listing contains it without another write
  Scenario: Healthy application with a broken database
    Given both health requests succeed
    When profile creation fails
    Then the witness fails without exposing the response
```

## Milestones and recovery

M1 runs `uv run --locked pytest -q tests/test_episodic_operation.py` before and
after adding the fixture. Expect missing implementation then passing controls.
Run the following sequentially. Revert the test increment to withdraw it. No
operational resource is created by ordinary gates.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=1
make audit
make markdownlint
make nixie
```

M2 requires an installed wheel with real command and cleanup support. From the
pinned consumer, run `khufu plan create --app episodic --suite smoke --json`
then `khufu run create --plan "$plan" --wait --json` with the returned plan.
Repeat against the recorded existing environment. Require image, schema,
migration, writable mount, health and application receipts plus exact source,
lock and wheel identities and inventory-backed teardown. Stop on lost
ownership. Preserve primary failures separately from cleanup. Missing commands,
chart inputs and host capabilities block acceptance.

## Progress

- [x] 2026-12-30 12:18 UTC. Compared current chart and API with the baseline.
- [x] 2026-12-30 12:24 UTC. M1. Qualify the application witness.
- [ ] M2. Exercise installed commands and teardown.

## Surprises and discoveries

The preview already supplies the credential directly to the pod. No export to
the host is necessary.

## Decision log

Review added direct detail retrieval to list membership and required fixed
failure output. Keep the witness outside the installed Khufu package.

## Outcomes and retrospective

No live receipt yet. M2 remains blocked on the installed plan and run loop.

### Revision after the HTTP experiment

The initial import failed with the witness absent. On CPython 3.14.7 all nine
loopback cases passed, including a healthy API returning a different profile, a
failed write and an oversized but otherwise valid JSON reply. M1 now has
controlled HTTP evidence. Live cluster and installation evidence remain
outstanding in M2. No host credential was needed.

The HTTP fixture now explicitly registers its request handlers. The missing
credential case covers both cold and warm runs. The full suite passed 289 tests
with one worker. The audit excluded the unpublished local package.

### Revision after hosted collection

The generated profile UUID leaked into a parameter identifier. Different
workers collected different names. The following two-worker control reproduced
the mismatch before explicit cold and warm IDs, then passed all nine cases.
Keep this control alongside the resource-bounded single-worker gate.

```sh
uv run --python 3.14 --locked python -m pytest -n 2 -q tests/test_episodic_operation.py
```
