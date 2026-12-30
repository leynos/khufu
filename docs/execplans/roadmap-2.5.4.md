# Keep feedback local (2.5.4)

Status: implemented on the report draft, repository gates pending.

## Conformance basis

7276369e38fcb6e2ad1b745de4124fdd6f9abe20 docs/roadmap.md 2.5.4 requires 2.5.1.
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
- [x] M2. Verify the installed command against durable run data.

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

Both milestones have local wheel evidence. Report adoption remains pending.

Revision 1 identifies the dependency and redaction boundary.

## Local feedback

Write khufu/application/feedback.py with a bounded message and optional
validated job or command references. Read the message from a bounded stdin
stream, never a secret-bearing argument. Use a protected local store outside
the ledger under the state directory and the descriptor-relative private file
helpers. Validate stored records before reuse. Prefer immutable records and
generated identifiers, refusing collisions. Return bounded pages through the
existing page type. Verify feedback create, get and list using the same
generated command parser and prohibit any upstream client.

Run python -m pytest -q tests/test_feedback.py first without the service and
again after adding it. Restart the process before reading the stored record,
reject bad references, oversized notes, private path redirects, unknown
identifiers and malformed persisted data. Confirm pagination returns each valid
record exactly once over an unchanged collection. For M2 pipe a safe note to
khufu feedback create --json and retrieve its identifier with khufu feedback
get and khufu feedback list --json.

In tests/features/feedback.feature exercise local persistence.

```gherkin
Feature: Local feedback
  Scenario: Keep a redacted note
    Given a note referring to a validation command
    When feedback is stored and read again
    Then the note references the command without the known credential
```

Revision 2 after expert review. The application receives known credentials out
of band from its caller. Use an injected disposable canary in the service test.
CLI feedback without a bound credential inventory can scrub structured URLs but
cannot recognize arbitrary free text. Warn against entering secrets. Exercise a
safe note, compare job counts across creation and install a failing network spy
to reject attempts at transmission.

Revision 3 (2026-12-30 UTC). The focused suite first failed on the missing
adapter. Removing the supplied credential inventory then failed the redaction
scenario. Restoring it passed all 20 tests. A real pending job retained its
entire SQLite snapshot across feedback operations. A network connection spy and
two distinct pages cover the local-only and pagination boundaries. The
application examples identify Episodic and Ghillie. They do not prove a running
cluster.

Tree `eff33cd59dd9511599aa5f5a060d048357c6a38e` produced wheel SHA-256
`139325cc4ad8bd0ff9b3aa454f5e66ce255471320652d44768f66e1914ea8839`. Build with
`uv build --wheel`, then install with locked development dependencies and
`uv pip install --only-binary=:all:` in a fresh Python 3.14 environment. Run
the focused suite with only the tests copied outside the checkout. All 20
passed on CPython 3.14.7. The first command rehearsal refused a directory
inheriting mode 2700. Repeating in a fresh mode 0700 state root passed the user
guide's create, get and list examples in separate processes, including exact
message and command assertions. Keep the existing strict directory policy. No
runtime release or live application is claimed.

Revision 4. Integrate the updated report base at 89bc330 and reuse its private
regular-file check. CodeScene flagged the original read method's complexity.
Separate descriptor-bound reads from identity validation and prove a
replacement between stat and open is refused. The prior candidate passed all
local gates, 2,455 tests and 12 snapshots. The same isolated wheel checks,
including 21 focused tests and separate command processes, passed on tree
`a343690892c7d70ef2a2e74bb0e976086d055cbb` with SHA-256
`b0a78913647dd82617a65a1add2dd16aba76288798de409d68deedc73650835b`. Recheck the
integrated candidate against 89bc330.
