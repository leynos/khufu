# Keep passive Podman observations stable (2.1.1)

Status: Approved after independent review.

Branch: `roadmap-2.1.1-store-metadata`.

## Purpose and conformance basis

[Doctor](../roadmap.md) must read a quiescent store without activating Podman.
At `757064c`, [design §8.1](../khufu-design.md#81-host-preflight) and
[ADR 0002](../adrs/adr-0002-fixed-kind-rootless-substrate.md) require read-only
rootless observations. A first read should find the same driver as a repeated
read on either consumer's host.

## Context and orientation

Run 52751058560 for ingress PR #112 failed in
`tests/test_host_engine.py::test_existing_store`. In an isolated SQLite
fixture, ageing access time made the first observation return no driver. Only
access time changed. The second returned overlay. CodeGraph located
`graph_driver` in `khufu/adapters/host_engine.py`. Its private snapshot uses
full stat equality on both #104 and the diverged #78. Reuse this function. The
earlier doctor plan covers broader probes and supplies no specific budget for
this repair.

## Constraints

Keep the immutable read, matching root, schema, journal and symlink checks. Do
not start Podman, change a real database or weaken ownership checks.

## Tolerances (exception triggers)

Use `git diff --numstat 757064c` after staging. Allow 100 net code lines in the
adapter and its test module for a metadata projection and independent negative
controls. Allow 20 net documentation lines in the developer guide to describe
the guarantee, excluding ExecPlans. Allow no configuration changes. Stop if the
probe needs write access or exceeds these limits.

## Risks

File metadata cannot prove content integrity against a racing writer. Timestamp
resolution depends on the filesystem. Use nanosecond fields where available. A
mount may suppress access time updates, so also supply controlled metadata with
a changed access time.

## Verification plan

Assume Linux stat semantics and SQLite's immutable read contract. Treat two
observations as equivalent when device, inode, mode, link count, ownership,
size, modification and change time agree. Exercise each retained field
independently. A missing second snapshot must also fail. An access-time
difference alone must preserve the observation. Use a real private SQLite
fixture and controlled stat results. No separate solver model is needed for
this finite field comparison.

M1 extends the existing test module. The equivalent feature for
`tests/features/host_engine.feature` is exercised by these pytest cases:

```gherkin
Feature: Observe a quiescent rootless store
  Scenario: First read
    Given a valid private store with an old access time
    When doctor reads the configured driver
    Then the first and second observations agree
  Scenario: Changed store
    Given a private store that changes identity
    When doctor reads the configured driver
    Then the observation is unavailable
```

Run the focused command before and after the repair. Require the initial driver
failure, green cases after the repair and all gates to exit zero.

```sh
uv run --locked pytest -q tests/test_host_engine.py
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" PYTEST_XDIST_WORKERS=1 || exit 1
done
```

Inspect the diff for unchanged admission checks. Stack #112 on this
prerequisite after publication. Port the focused change to #78 separately. If
results disagree, withhold the observation and revert the repair. No persisted
state changes.

## Progress

- [x] 2026-12-30 12:40 UTC. Reconcile failure and review the comparison.
- [x] Reproduced the first-read failure and repaired the comparison.
- [ ] Verify full gates and reconcile the dependent branches.

## Surprises and discoveries

A read changed only stat tuple index seven. Full tuple equality therefore
depends on filesystem access-time policy.

## Decision log

Keep the existing private snapshot and exclude access time alone. Independent
review requested separate negative controls and a resolution caveat. Both are
part of M1.

## Outcomes and retrospective

The focused run failed two cases before the repair. All 20 passed afterwards.
Full gates remain separate. No application deployment is involved.
