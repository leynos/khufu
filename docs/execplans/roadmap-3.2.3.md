# Bind application URIs to observed Secret revisions (3.2.3)

Status: APPROVED under the roadmap mandate. Branch `roadmap-3.2.3`.

## Purpose

An application must receive a URI whose credential bytes survive parsing
without changing the host or path. The worker must recognize a replaced Secret
even when its resource version is reused. Logs and receipts must identify the
binding without storing the URI.

## Context and orientation

The 3.2.1 and 3.2.2 renderers project application Secret names. Their internal
contracts do not deliver credentials. Reuse those names, the domain dependency
rule and the existing diagnostic redaction contract. The earlier renderer
budgets covered both delivery and failure tests without repeated increases.
Allow for two independent codecs and refresh state here. The exact client
witnesses are recorded below.

## Conformance basis

Use the terms of reference, ADR 0004 and design sections 6.2, 7.2, 7.3 and 13.2
at `1f25acd0b9ec9b48d5c187052d2b52fad9e618c9`. M1 traces 3.2.3 to credential
encoding and refresh decisions. M2 needs 3.2.1 and 3.2.2 provisioning.

## Constraints

Keep credentials out of object representations, logs, receipts, persisted
plans, command arguments and errors. Only the ephemeral application write may
receive payload bytes. Never read a superuser Secret. Do not install client
drivers into the host or change consumer repositories in this PR.

## Tolerances (exception triggers)

Measure net lines by whole file using `git diff --cached --numstat 1f25acd`.
Exclude ExecPlans. Allow 650 code lines for both codecs, refresh, controls and
tests, zero configuration lines and 100 documentation lines. Escalate each
excess or any new dependency, public command or persistence change.

## Risks

URI delimiters in usernames or passwords can silently change the target.
Validate the destination separately. A failed workload restart after a write
can leave an inconsistent receipt. Record completion only after both operations
succeed. Retry only after fresh observation.

## Verification plan

Model a component as a sequence of bytes. Unreserved ASCII bytes map to
themselves, other bytes to a percent sign and two uppercase hexadecimal digits.
The two forms are disjoint and decoding preserves concatenation. Exhaust all
single-byte inputs and generate longer sequences. Independently split the
resulting URI and recover credentials with a standard decoder. Reject malformed
targets and empty passwords. Exercise first binding, unchanged metadata,
changed version and replacement UID. A generated canary must never occur in
receipts or representations. This tests Khufu's projection. Actual client
acceptance requires M2.

## Milestones and steps

1. M1 writes `tests/test_bindings.py` first. Execute
   `uv run --locked pytest -q tests/test_bindings.py` before and after the
   domain codec and application refresh service. Require a missing module
   failure then successful controls. Include this specification in
   `tests/features/bindings.feature`.

   ```gherkin
   Feature: Binding refresh
     Scenario: Secret replacement
       Given an application bound to a previous Secret
       When a new UID appears at the same version
       Then the worker writes and restarts the workload
   ```

2. M2 needs the installed worker, private target, packaged lock, existing
   application credentials and consumer images. Check application-specific
   chart wiring, restart on a deliberate rotation and verify the actual
   operation through each consumer. Record exact invocations, image and
   platform identities, teardown and canary checks once available. Never mark
   this task complete without the live receipts.

Run each gate from the branch root. Require zero exits, no new credential
routes and no unintended configuration changes.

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

Revert M1 as one isolated unit. In M2 retain failed inventory and resume from a
new authenticated read. Never restore a plaintext payload from logs.

## Progress

- [x] 2026-12-30 12:48 UTC. Reviewed codec and restart contracts.
- [x] 2026-12-30 12:51 UTC. M1 exercised URI and refresh controls.
- [ ] M2. Verify real application bindings.

## Surprises & discoveries

Corbusier at `063a499f1702e4cdcfc9f6a2bc4286df3e76d30c` consumes `VALKEY_URL`
using Redis syntax with an empty username and no path. Its PostgreSQL binding
uses the application Secret URI. Ghillie at
`8f767cf1a99b032be5012a1a6660a02daa2e5b4e` needs `GHILLIE_DATABASE_URL` and an
asynchronous driver. Its legacy Valkey helper cannot establish Redis
compatibility.

## Decision log

Independent review required namespace, name, UID, version and destination in
receipt comparisons. Preserve the restart boundary explicitly.

## Outcomes & retrospective

M2 awaits qualified application workloads.

Revision 2, 2026-12-30. The #94 contract projections specify
`postgresql-asyncpg-uri` for Episodic and Ghillie and `postgresql-uri` for
Corbusier. Use both PostgreSQL schemes and the Redis scheme. Their declared
owner and database names also differ from the default prefixed names in #109.
Accept explicit validated SQL identifiers in the CNPG projection and use the
same pair for bindings. Test with the three actual declarations. Reject
reserved roles and avoid changing the public CLI.

The consumer declaration witness is Khufu #94 at
`b4c5f4a362432c412d511a04492a9ff02e419c3c` under `tests/fixtures/contracts/`.
Exercise those exact inputs outside the checkout after the focused tests. These
fixtures establish source compatibility only.

Revision 3, 2026-12-30. Added ephemeral URI delivery and an explicit
application identity for CNPG. Focused tests failed at the missing module, then
covered every byte, replacement, rotation, interruption and canary retention.
M2 still requires real application and Secret observations.

Revision 4, 2026-12-30. An external source check loaded the three #94 contracts
and verified all four generated bindings against their declared keys, endpoints
and schemes. The two asynchronous clients use port 5432, Corbusier uses
PostgreSQL on 5432 and Redis on 6379. No application was launched or deployed.
Split query and fragment assertions and simplified the component checks after
lint and CodeScene feedback.
