# Inspect durable runs from an interactive terminal (6.1.1)

Status: Approved for draft implementation after review.

## Purpose and conformance basis

On branch `roadmap-6.1.1`, inspect a job from an interactive terminal, refresh
its state and detach without stopping it. This draft builds on #82 at
`7a932eba022e708cefd2d27ee6550d038feb75ac`. At that revision the
[terms](../terms-of-reference.md), [design §§5.3 and 9](../khufu-design.md) and
[roadmap §6.1](../roadmap.md)
require a lazy espressoTUI observer. ADR 0003 leaves execution with supervised
workers. Phase 2 remains outstanding.

## Context and orientation

The predecessor exposes job listing and queries. Read its
[plan](roadmap-2.2.5.md). Reuse those services for the first live view. The
locked espresso package supplies Program, Model, KeyMsg and quit_app. A command
returns a message for the next update. An observer must never invoke a worker.
Real logs, checks and artefacts require phase 2 observation services. Leave
unavailable data explicitly unavailable. Do not invent successful checks.

## Constraints

Keep the existing descriptor registry. Never prompt machine clients, pass
untrusted control sequences to the terminal or import espresso on ordinary
command paths. Do not read worker files or invoke shell commands from a view.

## Tolerances (exception triggers)

Compare staged changes using `git diff --cached --numstat 7a932eb`. Count net
additions in whole files excluding ExecPlans. Allow 800 code lines for model,
dispatcher, queries and tests including failure cases, zero configuration lines
because espresso is locked and 100 documentation lines for both guides. No
comparable repeated budget increases were identified. Stop and record a
decision before crossing any limit or changing the execution contract.

## Risks

A stale screen could suggest a run is still healthy. Replace failed reads with
a bounded diagnostic. Interactive terminal restoration needs the separate 6.1.2
pseudo-terminal suite. A synthetic view cannot qualify real workloads.

## Verification plan

M1 requires all navigation and quit paths to preserve durable state. The only
effect available to the model is a read. Compare durable observations before
and after detaching. Exercise a non-empty list, an empty list and a failed
refresh. A seeded cancellation must break the preservation test. Test the
installed parser in a fresh process with an import trap for espresso. The
positive control must detect a real espresso import. Trust CPython import
semantics and the locked Program interface. No unbounded proof is required.

Proposed behaviour in `tests/features/inspector.feature` follows.

```gherkin
Feature: Observe jobs without owning them
  Scenario: Detach
    Given a durable job
    When the inspector detaches
    Then the job is unchanged
```

## Milestones and recovery

M1 starts with failing tests in `tests/test_inspector.py`. Run
`uv run --locked pytest -q tests/test_inspector.py` before and after wiring.
Require failures for missing behaviour followed by successful assertions. Run
these commands sequentially and require exit zero throughout.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test
make audit
make markdownlint
make nixie
```

M2 requires real Episodic and Ghillie runs, check details, bounded logs and
artefact browsing against phase 2. Compare with machine observations for each
run and verify no new job appears. Keep the roadmap open until that passes.
Revert the affected commit to roll back. No ledger migration is required.

## Progress

- [x] 2026-12-30 12:06 UTC. Verified #82 and the espresso runtime interface.
- [ ] M1. Add the read-only inspector and verify the lazy import boundary.
- [ ] M2. Verify all phase 2 observation surfaces.

## Surprises and discoveries

The base is a draft with a usable query service. Full phase 2 is pending.

## Decision log

Use the verified job predecessor to exercise independent inspector behaviour.

## Outcomes and retrospective

Pending implementation and verification.

## Review revision and acceptance map

The predecessor plan names the installed dispatcher, job listing, queries,
worker and ledger tests. Treat all changes in `khufu/` and `tests/` as code,
the guides under `docs/` as documentation, and manifests and lockfiles as
configuration. Count additions minus deletions separately per category. The
code allowance reserves 300 lines for the model, 150 for parser wiring and 350
for tests. The guides have 50 lines each. The predecessor explicitly required
integration with the descriptor and profile branches. Preserve that integration
without introducing an observer-specific argument parser.

M1 evidence E1 is `test_detach` in the focused module above, using pytest-bdd
to bind the feature. Compare the job identifier, state and step progress before
and after pressing q. In an isolated test copy, replace quit with a
cancellation request and require the state or request assertion to fail. E2 is
`test_lazy_import`, which must fail if ordinary help loads espresso. E3 is
`test_unavailable`, bound to the second scenario below.

```gherkin
  Scenario: Observation failure
    Given the job query fails
    When the inspector refreshes
    Then a bounded diagnostic replaces the run list
```

Expect a missing inspector module during initial collection, then all three
named tests passing with no skips. Verify that only query operations are
reachable and that TTY refusal leaves the machine protocol unchanged. Restore
the clean predecessor on failure without touching live data.

M2 includes implementation and evidence. Use the 2.4.2 run service for check
outcomes, 2.5.1 reports for artefact identities and 2.5.2 logs for a bounded
scrollable viewport. Until these services exist each dependent surface is
blocked. For each consumer, compare a real failed check and its artefacts with
the report. Scroll past the first log page and compare with the corresponding
bounded log query. Reject stale or missing observations. Revert M2 separately
if the inspector disagrees with machine output. This review revision separates
the available step projection from those three outstanding dependencies.

### M1 implementation revision

A missing inspector module failed collection before implementation. The three
focused tests passed after wiring. The ledger already records check effects and
evidence digests, so M1 includes both in the bounded attempt history. Full
report browsing and raw log access still require M2. Preserve the static
package rules by resolving the optional client at the composition root only
after machine and terminal policy. The read-only snapshot test compares every
ledger row including control requests.

On 30 December 2026 a private copy injected a committed cancellation request
immediately after detach. The snapshot assertion failed on the changed controls
row. The original source passed 146 focused tests, including the boundary
cases. A real pseudo-terminal displayed the empty state and restored the
complete termios attributes after q and SIGINT with exits 0 and 130
respectively. The first lint pass required diagnostic assertions and a
non-trivial initial model state, so the first frame now indicates loading.

### Coverage revision

Hosted run 52749850254 recorded 96.92% against a 97.99% baseline with a
one-point tolerance. Add a committed pending-to-failed check and a real console
dispatch test with the terminal loop intercepted. Require the exact evidence
digest and the observed failure result. Substituting an effect for the result
in a private copy must fail that assertion. The focused module now passes eight
cases. Keep the existing coverage threshold.
