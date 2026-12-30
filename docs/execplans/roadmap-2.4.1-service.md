# Read scoped plans through the installed command (2.4.1)

Status: Approved draft increment under the roadmap assignment.

## Purpose

An agent should be able to inspect a committed, verified plan after its source
changes. Missing observations must never yield a fabricated preview. Supply the
application operation for preview and persistence and connect the public reader
while the production evidence resolver remains unqualified.

## Conformance basis

At b4c5f4a362432c412d511a04492a9ff02e419c3c, the terms of reference, roadmap
2.4.1, design sections 5, 6, 9 to 11 and 13 and the four accepted foundation
decisions require a single command registry, a redacted immutable projection,
bounded output and no deployment during planning. This draft targets PR 94
beside PR 108, which reuses the same FrozenPlan digest. Neither draft qualifies
the underlying PR 68 trust or PR 85 deployment evidence.

## Context and orientation

The 2.4.1 and projection plans introduced Ledger.save_plan, SQLiteReader
plan_body and khufu/application/plan_projection.py. The writer needs the
registered environment and the projection. The reader needs both hashes. The
existing descriptor accepts one positional identifier. The design calls
plan_7e4c illustrative and prescribes no digest-only grammar. Encode both full
lowercase hex values in one opaque plan reference, with plan digest first and
an underscore before the environment digest. Never match prefixes.

Use khufu/console.py dispatch, the existing ledger directory and read-only
opener and the shared envelope and bounds modules. Reuse consumer snapshots in
tests/test_plan_bindings.py. The projection plan allowed 700 net lines and the
earlier persistence increment 780, with no repeated increase found.

## Constraints

Do not change storage, descriptor paths, flags, job semantics or trust policy.
The creation service accepts only a resolved trusted projection. No alternate
resolver, plug-in or test bypass. Dry runs receive no writer. Never show
command strings or untrusted exception details.

## Tolerances (exception triggers)

Against b4c5f4a use git diff --numstat b4c5f4a HEAD. Exclude ExecPlans. Stop
independently above 660 net Python and test lines for console, service and
two-consumer checks, zero configuration or 80 lines of guide and design prose.
Stop on schema changes or conflicting identity conventions.

## Risks

A digest may exist under more than one environment. Always look up both. A body
may fit storage and exceed delivery limits. Preflight the complete encoded
success including the standard request ID and newline before writes. A missing
source fact may tempt an inferred default. Refuse creation while the resolver
cannot supply qualified lock, image and chart evidence.

## Milestones

M1 supplies the bounded preview and transactional commit operation and public
plan get. Use the existing projection and owner-bound SQLite lookup. Refuse
unqualified public creation explicitly. Validate with controlled Episodic and
Ghillie inputs, then install the wheel and read a private ledger outside the
checkout. Revert this increment to roll back. Committed plans remain readable
through the original ledger interface.

M2 requires a single authenticated snapshot of consumer contract, settings,
compatibility, overlays, image receipt and trust evidence. After qualification
connect public plan create to the same M1 operation and revalidate the source
at the write boundary. Retry from a fresh snapshot after drift. Confirm
installed preview, commit, lookup and stale refusal against both consumers. Do
not mark the roadmap complete until these witnesses exist.

## Verification plan

Assume trusted input resolution, the ledger's canonical body checks and the
standard 16-digit request nonce. Preview and commit must expose identical
content and digest. Verify SQLite state by independent snapshots and reopen the
reader. Compare returned bytes by canonical re-encoding. Reject wrong scopes,
malformed references, corrupt data and oversized responses. Mutate the scope
comparison or replace the stored body and require a failing positive witness or
a classified refusal. A read must never initialize an absent ledger. The finite
partitions and actual transactional checks target adapter interactions. No Rust
proof would establish external resolution.

Run uv run pytest tests/test_plan_service.py before implementation for a
missing module, then require passing tests. Include
tests/features/plan_service.feature.

```gherkin
Feature: Immutable plan lookup
  Scenario: Inspect a committed plan
    Given a committed Ghillie plan
    When its scoped identifier is requested
    Then the stored projection is returned unchanged
  Scenario: Reject the wrong scope
    Given a committed Ghillie plan
    When another environment is requested
    Then no plan is disclosed
```

Run make fmt, make check-fmt, make typecheck, make lint, PYTEST_XDIST_WORKERS=1
make test, make audit, make markdownlint and make nixie sequentially. For
planning use formatting and Markdown gates only. Build with uv build --wheel,
install with uv pip install into a fresh Python 3.14 environment and invoke
khufu plan get with XDG_STATE_HOME pointing at the test ledger outside the
checkout. Require one bounded JSON document and no standard error. Require a
classified refusal for plan create.

## Progress

- [x] 2026-12-30 13:12 UTC. Verified PR 94 and reviewed identifier scope.
- [ ] M1 persistence and installed inspection.
- [ ] M2 qualified production resolution.

## Surprises & discoveries

The canonical storage bound exceeds the wire limit. Preserve that storage
contract and refuse oversized publication without truncation.

## Decision log

Independent review required checking ID grammar and ambiguity before exposing a
reader. The registry examples are illustrative. A scoped ID avoids a new query
and cannot accidentally select another environment by plan digest.

## Outcomes & retrospective

No installed acceptance yet. Keep the existing roadmap checkbox open.
