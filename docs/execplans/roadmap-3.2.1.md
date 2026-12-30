# Render isolated CNPG clusters (3.2.1)

Status: APPROVED under the roadmap mandate. Branch `roadmap-3.2.1`.

## Purpose

Episodic and Ghillie need separate PostgreSQL clusters and application users. A
small local render must request one instance, name only the application Secret
and target the managed read-write service.

## Context and orientation

The 3.1.2 worker gate on #104 has no packaged lock yet. The canonical
`PlatformLock.encoding` in `khufu/platform/lock.py` carries a shared fixture
digest, two chart pins and separate schema pins. No existing renderer owns the
local overlay. The 3.1.2 plan provides a comparable worker budget, with no
repeated increases. This pure projection needs less code.

## Conformance basis

Use the terms of reference, ADR 0004 and design sections 7.1, 7.2 and 7.4 at
`757064cc2b4c042c11c6b0447dc1d6af5d0505ae`. M1 traces roadmap 3.2.1 to a small
renderer and the test-only candidate from Nile Valley #213 at
`b6d8df1f0e9ebe132c14a89fa0c81f772c14a34d`. M2 requires 3.1.2 live admission.

## Constraints

Keep one digest-addressed fixture source, no network resolution and no
production lock override. Render only an explicit local shape. Never copy
production Secret values, database names, superuser access or storage class. Do
not implement URI conversion, migration or operator installation here.

## Tolerances (exception triggers)

Use `git diff --cached --numstat 757064c` before committing. Count net lines by
whole file, excluding ExecPlans. Allow 600 code lines for projection, renderer,
behavioural and property controls, 50 configuration lines for the canonical
JSON fixture and 120 documentation lines for guide and provenance. Reassess
separately on excess or a new dependency or public command.

## Risks

A production default can leak into local resources through unrestricted
copying. Reconstruct the small profile and inspect the resulting bootstrap.
Reject invalid labels before deriving names, including suffix overflow. A
schema identity alone cannot validate a live CRD.

## Verification plan

Assume a validated lock and upstream schema validation. Hash the exact fixture
bytes, compare bundle identity, operator version and required group, version
and kind against the lock. A changed byte or rebound wrong identity must fail.
Demonstrate distinct valid names map to distinct databases, owners and
endpoints with generated labels. Verify the one-instance shape, managed
service, Secret and explicit exclusions independently. These are pure
projections over closed inputs. Finite controls and generated names exercise
the relevant relation without a Rust bridge.

## Milestones and steps

1. M1 writes `tests/test_cnpg.py` first. Execute
   `uv run --locked pytest -q tests/test_cnpg.py` before and after adding the
   shared projection and renderer in `khufu/platform/`. Require a missing
   renderer failure then successful assertions. Include the following in
   `tests/features/cnpg.feature`.

   ```gherkin
   Feature: Local PostgreSQL
     Scenario: Application isolation
       Given the pinned candidate bundle
       When Episodic and Ghillie request databases
       Then they have separate owners and managed endpoints
   ```

2. M2 uses qualified packaged schema bytes and 3.1.2 admission. Validate the
   object against the exact CRD, create through the authenticated worker,
   verify application-only Secret reads and managed service connectivity with
   the installed wheel and both applications. Capture revisions, digests,
   teardown and exact live commands when the worker is available. Preserve
   failed inventory. Do not mark the roadmap complete before M2.

Run these gates from the branch root. Check each exit is zero and review the
staged diff for unintended lock changes.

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

M1 has no effects to undo. Revert the isolated renderer changes together with
dependent projections. In M2 resume by inventory after failure and never delete
a database on the basis of its name alone.

## Progress

- [x] 2026-12-30 12:19 UTC. Verified #104 and the Nile Valley input.
- [x] 2026-12-30 12:25 UTC. M1 focused tests passed.
- [ ] M2. Qualify actual provisioning.

## Surprises & discoveries

The candidate production template requests three instances, superuser access
and 50Gi of provider-specific storage.

## Decision log

Independent review required strict derived-name bounds and explicit local
fields. Share digest and identity checks with Valkey in 3.2.2.

## Outcomes & retrospective

M2 remains blocked until the package admits the lock and worker.

Revision 2, 2026-12-30. Added the local renderer and verified 14 cases after
the missing-module failure and the missing resource budget control. The estate
budget survives projection. Prefixed SQL names avoid reserved roles and the
application label limit reserves operator suffix space. The live check still
requires a qualified lock and worker.

Revision 3, 2026-12-30. Hosted coverage on a22f320 fell to 96.94%. Added
missing malformed input partitions. Three new cases exposed that an empty or
wrongly typed resource budget could reach the manifest. The common reader now
refuses that input before either projection.

Revision 4, 2026-12-30. Hosted coverage on f3c6730 was 96.97%, just under the
96.99% threshold. Focused SlipCover reported seven missed lines inside
multiline assertion diagnostics despite successful comparisons. Named the
expected resources and preserved each assertion and failure message. No
threshold or measurement setting changed.
