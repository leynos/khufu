# Verify inspector terminal restoration (6.1.2)

Status: Approved after review. Base #107 at `7a32c3a`.

## Purpose and conformance basis

Prove that a user regains a working terminal after leaving the inspector. The
[terms](../terms-of-reference.md), [design §§5.3 and 15.3](../khufu-design.md)
and [roadmap §6.1](../roadmap.md) at the branch point below require detaching
without cancelling supervised jobs under ADR 0003.

## Context and orientation

Build `roadmap-6.1.2` on the inspector branch `roadmap-6.1.1`. Its
[plan](roadmap-6.1.1.md) verifies ledger preservation and rendering with unit
tests. The missing evidence is the real terminal. The predecessor had no budget
revisions. Keep its explicit phase 2 limitations.

## Constraints

Use an isolated pseudo-terminal and private state directory for each case.
Exercise the actual espresso event loop. Never signal an unrelated worker or
the caller's terminal. Do not add a fault-injection interface to production.

## Tolerances (exception triggers)

Measure net additions using `git diff --cached --numstat roadmap-6.1.1`.
Exclude ExecPlans. Limit code in `tests/` and `khufu/` to 360 lines for the
fixture, four cases and any restoration repair. Allow 40 documentation lines
for a developer command and zero configuration lines. Stop for review on a
breach or a dependency change.

## Risks

A fast exit could satisfy a terminal equality test without entering raw mode.
Require the alternate screen entry and changed terminal attributes before
injecting failure. Drain output with a monotonic deadline. Always reap the
child and close both descriptors on assertion failure.

## Verification plan

M1 uses Linux termios attributes and espresso's screen exit sequence as
independent evidence. It assumes the kernel reports the slave device's settings
and that the locked espresso runtime uses alternate screen mode. Start the
installed entry point under a pseudo-terminal, read its initial frame, then
detach or send SIGINT. In a separate child inject an exception during a view
update after entry. For a failed worker, commit a failed job and require the
observer to render that state before quitting. Compare the complete terminal
attributes and require cursor and alternate screen restoration in all cases.
These tests cover the named cases, not arbitrary signals or live cluster
behaviour.

Proposed acceptance scenarios in `tests/test_terminal_restoration.py` use
pytest directly because each checks a real device lifecycle.

```gherkin
Feature: Return the terminal to the caller
  Scenario: Interrupted inspection
    Given the inspector owns a pseudo-terminal
    When the process receives SIGINT
    Then the original terminal settings return
  Scenario: Failed worker
    Given an observed job failed
    When the inspector displays failure and detaches
    Then the original terminal settings return
```

## Milestones and recovery

M1 runs `uv run --locked pytest -q tests/test_terminal_restoration.py`. Require
normal quit, interruption, exception and worker failure to pass. Seed a missing
restoration call during shutdown and require an attribute comparison failure
before removing the fault. Confirm failure is due to the flag, then run the
unmodified tests. If restoration fails repair the inspector lifecycle only.
Revert the test commit on rollback. Check for no changes to the execution path
or ledger before publication.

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

Every command must exit zero.

## Progress

- [x] 2026-12-30 12:16 UTC. Observed real alternate screen and quit on 6.1.1.
- [ ] M1. Prove restoration across four outcomes.

## Surprises and discoveries

The preview can show a failed worker from the durable history without a
cluster. This isolates the terminal contract from operator availability.

## Decision log

Use real pseudo-terminals because mocks cannot establish kernel state.

## Outcomes and retrospective

Pending the predecessor and the four restoration cases.

### Review revision

Use a new child session with the slave as controlling terminal. Keep the parent
slave descriptor open and compare every element from tcgetattr before launch
and after exit without normalization. Require echo and canonical mode disabled
during inspection. Direct SIGINT to the child PID and expect 130. Raise from a
test-only Inspector subclass on a key after the first frame and require a
distinct failure status. For the worker case compare SQLite dumps before and
after observing the failed state. Run pytest parametrization for quit,
interrupt, exception and worker, expecting four passes. Replace the post-exit
fault proposed above with a test-only omission of restoration during shutdown.
Require the exact attribute comparison to fail. The predecessor must be the
verified published 6.1.1 head before implementation.

### Implementation revision

On 30 December 2026 the child returned the protocol's internal error status 70
for the injected exception. The original guess of 1 failed, so assert the
documented taxonomy. This Python build cannot create a session via the spawn
flag. The child calls setsid before claiming its controlling terminal instead.
A test-only replacement of tcsetattr omitted the restore call. The quit case
failed with a terminal state mismatch at index zero. After restoring the
implementation all four parametrized cases passed. The two example scenarios
above map to the interrupt and worker parameters. The worker case represents a
committed failure and does not qualify a live cluster.
