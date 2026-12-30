# Verify application data services in cluster (3.2.4)

Status: APPROVED under the roadmap mandate. Branch `roadmap-3.2.4`.

## Purpose

Require authenticated PostgreSQL identity and a usable Valkey data path. A
successful TCP connection or a PING without a write cannot establish that an
application can use the service.

## Context and orientation

The 3.2.3 binding service describes the destination and observed Secret without
storing credential bytes. Pass those identities to the in-cluster worker. No
application code should own operator installation. Earlier 3.2 plans cover the
renderer and binding boundaries with no repeated increases. This step adds only
the service probe protocol and checks.

## Conformance basis

Use the terms of reference, ADR 0004 and design sections 7.2, 7.3 and 7.4 at
`237c752ca4fafb82e76ca0e4bab431803cee1e89`. M1 traces roadmap 3.2.4 to the
actual observations required by each service. M2 needs 3.2.3 and both installed
operators.

## Constraints

Keep one worker path and explicit identity. No credentials in arguments,
results or errors. No host database client dependency or production endpoint.
Use only a fresh key namespace. Never remove an existing key on collision or
assume a successful delete without evidence.

## Tolerances (exception triggers)

Measure net lines by whole file using `git diff --cached --numstat 237c752`.
Exclude ExecPlans. Allow 650 code lines for application services, ports and
tests, no configuration changes and 100 documentation lines. Reassess each
excess or a new dependency, persistent format or public command.

## Risks

A fixed key could overwrite other jobs. Require exclusive creation, bounded
lifetime and conditional cleanup. A wrong database role may still connect.
Compare returned role and database with the intended binding.

## Verification plan

Assume one authenticated in-cluster session per probe and bounded adapter
calls. Check actual PostgreSQL role and database. For Valkey require PONG, a
fresh namespaced write, matching read, declared transaction replies and
confirmed deletion. Test collision without deletion, failed reads with cleanup,
wrong reply, missing transactional behaviour and cleanup failure. Finite trace
tests establish coordinator ordering. They cannot establish real database
behaviour, which requires M2.

## Milestones and steps

1. M1 writes `tests/test_service_checks.py` first. Execute
   `uv run --locked pytest -q tests/test_service_checks.py` before and after
   the port and application service. Require missing behaviour then passing
   controls. Include in `tests/features/service_checks.feature`.

   ```gherkin
   Feature: In-cluster checks
     Scenario: Existing key
       Given a key already exists
       When the cache probe runs
       Then the probe refuses without deleting the key
   ```

2. M2 needs the installed worker, workload image, packaged lock, private
   target and service credentials. Bind each session to the managed endpoint
   and observed Secret revision. Execute against both installed services and
   application clients. Record exact invocations, pin identities, results,
   teardown and canary checks when available. Keep the roadmap open.

Require zero exits and inspect the staged diff for leaked payloads.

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

Revert M1 as an isolated unit. In M2 retain failed inventory and use the
bounded key lifetime to recover after interruption.

## Progress

- [x] 2026-12-30 12:57 UTC. Reviewed service and cleanup obligations.
- [x] 2026-12-30 12:59 UTC. M1 exercised eight controlled cases.
- [ ] M2. Exercise actual in-cluster services.

## Surprises & discoveries

A successful cache read is insufficient if an application relies on transaction
semantics.

## Decision log

Independent review required database identity, authenticated cache checks,
transaction replies and cleanup after failures.

## Outcomes & retrospective

M2 awaits qualified workloads.

Revision 2, 2026-12-30. Added the authenticated session protocols and service
checks. The focused run failed at the missing application service, then passed
eight cases including failed reads and cleanup. The Redis transaction checks
GET and STRLEN together. Conditional deletion requires script permission, which
M2 must verify against the deployed client role.

Revision 3, 2026-12-30. Added a ninth case that deliberately switches the
transaction key to check the recording session's oracle. Extracted the atomic
cleanup decision after CodeScene identified excessive branching. M2 still needs
real permissions and transaction evidence.
