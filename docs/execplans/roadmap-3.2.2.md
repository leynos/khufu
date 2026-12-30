# Render the locked Hyperspike Valkey topology (3.2.2)

Status: APPROVED under the roadmap mandate. Branch `roadmap-3.2.2`.

## Purpose

The local renderer must reject a clustered endpoint when an application expects
a single primary. Reviewers can see the exact resource identity, password
Secret reference and storage request without starting a cluster.

## Context and orientation

The 3.2.1 draft owns target validation, digest admission and a test-only
candidate from Nile Valley #213 at `b6d8df1f0e9ebe132c14a89fa0c81f772c14a34d`.
Reuse those boundaries. The CNPG projection used less than its initial 600-line
allowance without revision. The second renderer adds no fixture data.

## Conformance basis

Use the terms of reference, ADR 0004 and design sections 7.1, 7.3 and 7.4 at
`50340557c11f022eabd44edfc47764831b2ab573`. M1 traces the 1.2.3 group and
topology hazards to negative controls. M2 needs the 1.2.3 evidence and 3.1.2
worker admission.

## Constraints

Keep one Hyperspike implementation. No arbitrary replica override, anonymous
authentication, TLS graduation, raw StatefulSet or controller substitution. The
input carries Secret names only. Keep live qualification separate.

## Tolerances (exception triggers)

Measure net lines by whole file using `git diff --cached --numstat 5034055`.
Exclude ExecPlans. Allow 400 code lines for renderer and behavioural tests,
zero configuration changes and 90 documentation lines for usage and
limitations. Escalate each excess or any changed lock schema separately.

## Risks

A Boolean can compare equal to an integer. Require exact integer counts. Leave
endpoint discovery to the worker after live qualification.

## Verification plan

Assume the 3.2.1 shared reader enforces immutable bytes. Independently alter
each part of the resource identity, rebind the synthetic digest and require
refusal. Test valid one-node, zero-replica input, swapped counts, Boolean
counts, absent password references and anonymous authentication. Explicitly
exercise a caller asking for a clustered service. These finite partitions cover
the decision without pretending to prove operator semantics.

## Milestones and steps

1. M1 writes `tests/test_valkey.py` first. Execute
   `uv run --locked pytest -q tests/test_valkey.py` before and after adding
   `khufu/platform/valkey.py`. Require a missing renderer failure then passing
   assertions. Include this in `tests/features/valkey.feature`.

   ```gherkin
   Feature: Valkey topology
     Scenario: Declared clustered client
       Given the single-primary fixture
       When a clustered client requests Valkey
       Then the topology is unsupported
   ```

2. M2 requires 3.1.2. Verify exact schema bytes, storage, image, service
   selection, certificate requirements and authentication on a real host. Use
   the installed candidate to perform authenticated PING, namespaced write,
   read and delete and application multi-key checks. Record exact invocations
   when the worker lands, pins, results and teardown. Keep the roadmap
   unchecked until the required clients pass.

Run each gate from the branch root. Require zero exits and confirm the diff
touches only renderer, tests and guidance.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=1
make audit
make markdownlint
make nixie
git diff --cached --check
```

M1 rollback reverts only this pure projection. In M2 retain failed inventory
and resume after fresh observation under the mutation lock.

## Progress

- [x] 2026-12-30 12:30 UTC. Verified parent and Nile Valley candidate.
- [x] 2026-12-30 12:32 UTC. M1 focused controls passed.
- [ ] M2. Qualify deployment and client behaviour.

## Surprises & discoveries

The production candidate uses one node and zero replicas. A replica count alone
cannot identify this topology.

## Decision log

Independent review required strict topology controls and a mandatory password
reference. Reuse 3.2.1 to avoid a second fixture reader.

## Outcomes & retrospective

M2 remains blocked pending operator and lock qualification.

Revision 2, 2026-12-30. Added the Hyperspike projection and tested each
identity component, Boolean counts, authentication and clustered clients. The
first run failed on the missing renderer. M2 still requires the live operator
and client checks.

Revision 3, 2026-12-30. The duplication gate identified the identical resource
envelope in both renderers. Share canonical encoding while keeping
operator-specific field selection inside each renderer. Both suites now
exercise the shared boundary.

Revision 4, 2026-12-30. Incorporated #109 at f3c6730 after malformed budget
tests identified an acceptance gap. Recheck both renderers against the
strengthened shared reader. The original plan checkpoint remains in history.

Revision 5, 2026-12-30. Incorporated the CNPG coverage repair. Use named
expected Secret and storage objects so multiline diagnostic text does not
obscure exercised assertions in the Valkey suite either.
