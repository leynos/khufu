# Capture bounded redacted evidence (2.5.2)

Status: M1 implemented. M2 awaits the live producer.

## Conformance basis

7276369e38fcb6e2ad1b745de4124fdd6f9abe20 docs/roadmap.md 2.5.2 requires 2.5.1.
Follow docs/terms-of-reference.md, docs/khufu-design.md §§9 and 13, and ADRs
0001–0004. Keep every operation local.

## Context and orientation

Use the report branch's khufu/application/diagnostics.py serializer before
returning or persisting any text. Its existing removal of sensitive fields and
credential encodings cannot discover arbitrary unknown free text. Use the
command descriptors in khufu/cli/descriptors.py and bounded wire responses in
khufu/schemas/bounds.py. No repeated budget revision found.

## Constraints

Preserve one application path. No network delivery or unredacted fallbacks.

## Tolerances (exception triggers)

Starting from zero at 7276369e38fcb6e2ad1b745de4124fdd6f9abe20, count net lines
using git diff --numstat 7276369e38fcb6e2ad1b745de4124fdd6f9abe20. Exclude
ExecPlans. Cap implementation and tests at 800 net lines (including 150
contingency), configuration at zero and guide text at 100. Stop if another
schema, dependency, execution path or extra budget is required.

## Risks

Encoded credentials and long records can survive partial sanitization. Scrub
before truncation, refuse oversize unparsed input and test canaries.

## Progress

- [x] 2026-12-30 UTC. Identify common serialization and descriptor surface.
- [x] M1. Build the bounded service and exercise consumer evidence.
- [ ] M2. Verify the installed command against durable run data.

## Milestones and recovery

M1 links §13 to the service and controlled tests below. M2 links §9 to the same
service through generated commands. Stop if required records cannot be
authenticated. Revert additions without deleting user data.

## Verification plan

Use the real serializer under pytest and a generated canary. Demonstrate a
seeded fault causes disclosure assertions to fail. Include one visible safe
witness to reject a blanket empty output. Keep diagnostics bounded. The trust
assumption is that the caller supplies the known credential inventory. No
universal detection claim or Rust proof is appropriate.

Run make fmt, make check-fmt, make typecheck, make lint, make test, make audit,
make markdownlint, make nixie and git diff --check in sequence. Require zero
status throughout. Validate the installed wheel independently.

## Surprises & discoveries

The shared serializer does not promise to recognize unknown secrets.

## Decision log

Keep the existing serializer and apply service-specific narrowing first.

## Outcomes & retrospective

M1 controlled evidence passed. No live collection is claimed.

Revision 1 identifies the dependency and redaction boundary.

## Capture before cleanup

Write khufu/application/evidence.py to project typed observations for events,
Pod status, current and prior container logs, Job results and rendered
manifests. Accept decoded JSON resources or bounded JSON bytes. Extract a
closed set of public resource metadata and phase fields. Drop annotations and
all payloads. Validate each selected identity before reporting it. Keep
collector failures explicit. Cap source bytes, record count, line length and
total encoded bytes. Never split a credential during redaction. M2 needs an
actual authenticated collector and cleanup coordinator. Run khufu logs get
--job "$JOB" --limit 100 --json against a selected run. Verify no evidence is
lost before cleanup starts.

Run python -m pytest -q tests/test_evidence.py first without the service and
then after adding it. Assert parsed redacted bytes, truncation flags, missing
previous data and safe IDs for both application fixtures.

In tests/features/evidence.feature exercise this ordering.

```gherkin
Feature: Bounded evidence
  Scenario: Redact a rendered Secret
    Given a Secret manifest with a generated credential
    When evidence is collected
    Then the public resource name survives without payload fields
```

Revision 2 after expert review. Distinguish current and previous streams with
different safe markers, reject oversized source input before parsing, and
verify wrong resource identity and failed transport never appear as an empty
success. Use a recording cleanup port in the orchestration test to assert
capture finishes before the first deletion. Never claim arbitrary unknown
application text is safe.

Revision 3 (2026-12-30 UTC). The focused suite first failed on the missing
module. Restoring the shared credential inventory after deliberately omitting
it fixed two failures, one per consumer. All 26 cases passed. The quoted log
test uses raw stream bytes, so it reaches aggregate JSON escaping without
parsing the stream as a structured resource. Coverage inspection showed only
the type-checking import unexecuted in the service.

Build tree `639044552e8426643340f66f1879c8fe924eca15` with `uv build --wheel`.
Install the wheel and locked development dependencies with
`uv pip install --only-binary=:all:` under isolated CPython 3.14.7. Wheel
SHA-256 `a7a09bb854549843335a143cd9e9c1dfad89b43087eea906781107e5c1e9805d`
passed all 26 tests with only the tests directory copied outside the checkout.
This checks ordering through acknowledged storage. The actual deletion boundary
remains for 2.5.3. Job and Pod termination diagnostics and installed log lookup
remain open for M2.
