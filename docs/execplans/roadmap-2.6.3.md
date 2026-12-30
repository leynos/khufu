# Detect escaped canaries across evidence captures (2.6.3)

Status: Approved for draft implementation after review.

## Purpose and conformance basis

At `5a274bbcc8f6ad5304cd281828e62d8f20235f10` the terms of reference, design
§§13 and 15 and the roadmap require proof that collectors never publish test
credentials. ADRs 0001–0004 remain fixed. M1 prepares a test-only scanner on
the diagnostics branch (#63). M2 requires 2.6.1 (#106) and the installed engine
with every standard collector. A working scanner cannot establish that a
collector was exercised.

## Context and orientation

On `roadmap-2.6.3`, reuse the six spellings and protected failure reporting from
`tests/diagnostic_reports.py`. Existing `tests/test_diagnostics.py` covers
strings in memory. Scanning the open ledger and extracted evidence requires
binary matching even across read boundaries. No repeated budget revisions were
found.

## Constraints

Generate a fresh synthetic marker in memory. Never print material from any
input. Accept only the six named surfaces. Require a capture for each and
non-empty evidence except for genuinely silent standard error. Keep source
selection and decompression outside the scanner. No production hook, cluster
change or new command.

## Tolerances (exception triggers)

Use `git diff --numstat origin/roadmap-1.3.3...HEAD`. Allow 250 net test lines
across two files for binary scanning and controls, 45 net lines of guide
changes and zero configuration changes. Exclude ExecPlans. Stop for new runtime
code, dependencies or a budget breach.

## Risks

A partial capture or compressed bundle can hide evidence. The collector must
provide every uncompressed member separately, including live SQLite sidecars.
Record actual capture completeness in M2.

## Verification plan

Assume blocking binary streams starting at offset zero. Retain the last
longest-pattern-length minus one bytes after each bounded read. Any spanning
match ending in the next read begins in that suffix or later. Never carry bytes
between files. Exercise every internal split of each spelling on all six
surfaces. Use independent percent and base64 encoders for negative controls.
Seed the last stream of a multi-file capture, omit each surface, and bypass
serialization once. Report only fixed categories. Use a real serialized
diagnostic with both Episodic and Ghillie database fields. The finite split
enumeration covers the selected patterns only.

Proposed behaviour in `tests/test_evidence_canaries.py`, run through pytest:

```gherkin
Feature: Detect credential exposure
  Scenario: A split encoded credential
    Given a captured ledger containing a percent-escaped marker
    When the read boundary divides that marker
    Then the scan fails without displaying the captured bytes
  Scenario: A missing collector
    Given a run without a bundle capture
    When the scan checks coverage
    Then the missing evidence blocks acceptance
```

## Milestones and recovery

M1 runs
`uv run --python 3.14 --locked pytest -q tests/test_evidence_canaries.py`
before and after implementation. Expect a missing helper then passing controls.
Run the following sequentially. Revert the test increment to withdraw M1.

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
```

M2 exercises the installed engine on a disposable authenticated preview. Seed
each collector with generated inputs and verify receipt through a public
correlation identifier before checking stdout, stderr, plan, ledger, logs and
bundle. On any failure stop publication and reconcile inventory separately.
Missing collectors block this stage.

## Progress

- [x] 2026-12-30 12:26 UTC. Compared diagnostics and real-host prerequisites.
- [x] 2026-12-30 12:31 UTC. M1. Check streaming and diagnostic evidence.
- [ ] M2. Qualify every installed collector.

## Surprises and discoveries

The diagnostics suite already protects failures and generates mixed-case
escapes. Reuse those definitions to prevent drift.

## Decision log

Review required negative controls on each surface and an independent collector
reachability check. Use #63 as the direct code dependency and retain #106 as a
separate live prerequisite.

## Outcomes and retrospective

No installed collector receipt yet. M2 remains outstanding.

### Revision after the stream experiment

The focused test failed on the missing helper, then passed all 14 cases.
Removing the suffix from the search window failed all six surface cases.
Restoring it passed all 14 again. Direct unredacted input failed the logs check
for both consumer bindings. Only the diagnostic serializer exercised real
application code. M2 still requires independent collector witnesses.
