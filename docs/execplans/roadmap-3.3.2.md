# Rehearse retirement of the Episodic extraction fixture (3.3.2)

Status: Approved for rehearsal after independent review.

## Purpose and constraints

[Roadmap 3.3.2](../roadmap.md) requires 3.3.1 first. Keep the fixture in the
checked-out tree until the CNPG migration proves parity. Exercise the removal
in a disposable copy so a remaining test dependency fails before the switch.
[Design §7.2](../khufu-design.md) keeps CNPG as the shared PostgreSQL
implementation. Follow the [developer guide](../developers-guide.md) and
[extraction plan](roadmap-2.3.4.md) for the temporary fixture boundary.

## Context and orientation

Stack on #87 at `c0874e052d0137d626d46a9f810c4e4e73f79096`. The current public
exclusion and installed package checks prevent selecting the fixture. They
cannot show whether another test needs it. Reuse the Cuprum catalogue and
process assertions in `tests/test_package_boundaries.py`. Never alter a
consumer, publish a wheel, activate a cluster or edit the original fixture.

## Tolerances

Allow one manual pytest module of up to 190 lines and 35 guide lines. No
dependency, configuration or package changes. Stop on any unexpected removal or
unaccounted collection difference.

## Milestones

M1 exercises a disposable tracked export under the worktree build directory.
Collect tests before and after omitting the four helpers, three fixture test
modules, one feature and one bootstrap file. Require exactly the original node
IDs less those three modules, including the public refusal tests. Run those
refusals without the harness. A deliberately introduced surviving import must
fail specifically for the absent module. Compare every wheel member name and
uncompressed byte, including entry points. Check for duplicate members. Both
wheels use the same revision and build settings. Archive timestamps may differ.
Compare full node IDs including parameter variants and require a non-empty
contribution from each removed test module. The rehearsal is an operator check.

M2 requires an authenticated receipt for 3.3.1 on the same Episodic image and
chart. Require repeat migrations to the expected head, database readiness,
writable storage, smoke and profile and template operations. Only then retire
the nine files and the rehearsal, check dependencies, run the surviving suite
and requalify the installed public interface. Do not mark the roadmap complete
or merge the removal on M1 evidence.

## Verification

Run the operator check from the worktree root on an immutable revision.
Demonstrate the missing helper failure. Reject a changed wheel byte and missing
retained test. Repeat after restoring controls. Use the same Python environment
and locked dependencies throughout.

```sh
uv run --locked pytest -q tests/manual/fixture_retirement.py
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" PYTEST_XDIST_WORKERS=1 || exit 1
done
```

## Risks, recovery and rollback

Use isolated imports so an installed test package cannot hide missing code.
Pytest collection detects import-time dependencies only. Late imports require
the full post-removal test suite. On mismatch, preserve bounded evidence and
discard only the owned temporary copy. Revert M1 independently. After M2,
restore the removal commit on a branch if needed and requalify before landing.

## Progress

- [x] Reconcile the existing exclusion tests and removal prerequisites.
- [x] Exercise the rehearsal and compare the two wheel payloads.
- [ ] Await 3.3.1 and perform the actual removal.

## Surprises and discoveries

The production wheel already excludes the temporary harness.

## Decision log

Episodic review requested both a seeded import and a positive survivor check.
Use real pytest collection and wheel builds. Neither requires a solver.

## Outcomes and retrospective

Pending. No CNPG qualification or tracked removal is claimed.

### Rehearsal on 30 December 2026

Initial collection returned one because collection alone never consumes
snapshots. Request warnings only during inventory. The seeded import then
succeeded because the editable installation exposed the original helper even
with isolated mode. Suppress site startup and add only the interpreter's
library directories. The missing import now produces the required failure. The
real rehearsal passed.

The original 2,063 cases yielded exactly 2,022 retained cases. A control
dropping one extra case failed the comparison. Both wheels contained 103
members and had SHA-256
`a25f08b55c2220cf37a8f94c3f326fc1aaa1c116561ddd5a47af2116a99cb634`. Appending
one byte in memory to a returned member failed the distribution comparison.
This is package and collection evidence only. M2 remains blocked.
