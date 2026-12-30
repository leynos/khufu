# Preserve generated session keys across deployments (4.1.1)

Status: Approved for draft implementation under roadmap authority.

A second deployment must mount the same session key. Losing it invalidates
existing sessions. A Secret with a familiar name alone never authorizes reuse.

## Context and orientation

Branch `roadmap-4.1.1` starts at the operator worker boundary in #104,
`757064cc2b4c042c11c6b0447dc1d6af5d0505ae`. Its 3.1.2 plan separates
application coordination from live admission. No comparable session key budget
revision was found. The contract projection in #94 is independent. Wildside at
`7365676d65d9f83baf639b3cce6b666b6abc3544` mounts the selected Secret
read-only. Its session key rotation runbook requires 64 random bytes, base64
encoded once in the Kubernetes Secret. The local chart expects
`sessionSecret.name` and the file key `session_key`.

## Conformance basis

Use the terms of reference, design sections 8 and 13.2, ADRs 0002 and 0004, and
roadmap 4.1.1 at the base above. M1 prepares the create-only protocol. M2
depends on phase 3, authenticated worker effects and durable inventory.

## Constraints

Keep payloads out of argv, files, reports, plans, diagnostic messages and
receipts. Permit no update, patch, rotation, deletion or adoption. Keep the
public command and schema unchanged. Do not select any application by name.

## Tolerances (exception triggers)

Measure whole files by purpose with `git diff --numstat 757064c` after staging.
Exclude ExecPlans. Allow 650 net code lines for coordination, encoding and
tests including refusal controls, zero configuration lines and 80 net guide
lines for worker assumptions. Reassess any excess or new dependency separately.

## Risks

A concurrent creator or interrupted worker can leave an object without a
receipt. Preserve intent and return to reconciliation. Never retry by silently
drawing a new key. Require authenticated fresh scope and matching ownership.

## Verification plan

Model each request as a fixed target, namespace and Secret name. A worker
holding the environment lock supplies prior inventory and observes the exact
scope. Only confirmed absence with no prior intent permits creation. A matching
recorded UID and correct key permit reuse without generation. A fresh receipt
requires matching post-create observation. Test absence, ambiguous intent,
competing creation, wrong key, wrong scope and changed UID separately. Verify
ordering through a recording worker. Exercise actual anonymous stdin, decode
once and assert 64 bytes. Never snapshot contents. Removing the UID comparison
must make a replacement test fail. Finite partitions cover the decision table.
The worker's atomic intent, secure randomness and Kubernetes create semantics
remain external assumptions. No solver proof is claimed.

## Milestones and steps

1. M1 writes `tests/test_session_keys.py` and
   `tests/features/session_keys.feature` before the application coordinator and
   adapter. Run `uv run --locked pytest -q tests/test_session_keys.py` before
   and after. Require missing behaviour then passing assertions.

   ```gherkin
   Feature: Session key preservation
     Scenario: An existing session survives redeployment
       Given a recorded session Secret with its expected key
       When the worker requests the session Secret again
       Then the original UID is returned without creating a key
   ```

2. M2 binds the port to the authenticated target and durable inventory. Use
   only create via protected stdin. Qualify cold and repeated deployments on
   rootless kind with an installed wheel after phase 3. Confirm Wildside
   retains a working session, and that other consumers receive no extra Secret.
   Capture only resource identities, command outcomes and teardown. Define the
   exact worker invocation once available. Retain the environment on
   uncertainty and reconcile by UID before cleanup.

Run each gate in order. Require success before publishing. Revert M1 as one
change if necessary. No persisted data or active dispatch changes in M1.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=1
make test-workflow-contracts
make audit
make markdownlint
make nixie
git diff --check
```

## Progress

- [x] 2026-12-30 12:34 UTC. Reviewed the consumer and operator boundaries.
- [ ] M1. Prove create-only coordination and protected transport.
- [ ] M2. Qualify live worker integration after phase 3.

## Surprises & discoveries

The consumer runbook uses raw mounted bytes. Encoding the key twice would
change the mounted value.

## Decision log

Wildside review required explicit competing creation, interrupted intent and
wrong-scope controls. Refuse each without adopting the object or replaying
input. Use a single create request and require a matching fresh observation.

## Outcomes & retrospective

Live acceptance remains pending. Keep the roadmap open.

Revision 2, 30 December 2026. Wildside review noted that matching UIDs alone
cannot detect updates in place. Require matching resource versions as well when
verifying either an existing receipt or the result of creation. Add an
independent changed-version refusal to M1. M2 must still prove continuity.

Revision 3, 30 December 2026. The focused run failed first on the missing
adapter. All 25 cases then passed. In a private export, comparing only scope
instead of the complete receipt failed four drift cases across initial creation
and reuse. The input check sends public test bytes through a real pipe and
verifies their decoded length and value. No generated key is stored. Live
worker integration remains pending.

Revision 4, 30 December 2026. Moved receipt verification into the pure domain
and separated the resource and metadata assertions. The recording worker checks
the target with every reply. Outside the checkout, all 25 tests passed against
wheel SHA-256
`35d2e913a5b7fcc1f47f5b9618cd57886847802fc828568c942a81d2c9d1c314`. With the
Wildside chart at the revision above, run the following command from Wildside
and parse the Deployment in memory.

```sh
chart=deploy/charts/wildside
helm template preview "$chart" -f "$chart/values.local.yaml" \
  --kube-version 1.31.0 --set-string sessionSecret.name=web-session
```

The rendered read-only volume at `/var/run/secrets/wildside-session` selected
the generated Secret name and key. Decoding the selected field once from the
installed adapter's anonymous reader yielded 64 bytes. This establishes chart
agreement only. No cluster, qualified platform lock or worker was used.

Revision 5, 30 December 2026. Cover interrupted input at the maximum label
length. The first repository suite reported a flaky package-tree deadline
(339.63 ms, then 19.74 ms on replay against 200 ms). Check that case directly
and repeat the suite with unchanged limits.
