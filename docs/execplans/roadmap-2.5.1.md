# Render and deliver validation reports (2.5.1)

Status: approved for implementation. Live retrieval awaits the producer.

## Purpose

Turn assessed run outcomes into canonical JSON and JUnit XML without exposing
bindings. File export preserves an existing report on failure before rename and
never traverses a symbolic link.

## Conformance basis

At bc7486b262f1312ceb3ee4167091831febc4551d, docs/terms-of-reference.md,
docs/roadmap.md 2.5.1 and docs/khufu-design.md §§9 and 13 require one
observation path. Follow ADRs 0001–0004. Task 2.4.2 has typed decisions but no
live run producer yet.

## Context and orientation

Reuse khufu/domain/runs.py Outcome, khufu/domain/plans.py FrozenPlan and
khufu/domain/plan_shape.py canonical_plan for the frozen image, chart, lock and
source identities. CodeGraph found no report export adapter. The archive
directory helper pins only the parent. The plan-digest witnesses combine
historical image evidence with synthetic compatibility and selections. No
repeated comparable budget change surfaced.

## Constraints

Keep pure projection independent of storage and transport. No credentials,
generic metadata bags, untrusted destinations from application output, new
dependencies, new execution route or migration.

## Tolerances (exception triggers)

Against bc7486b count additions minus deletions using git diff --numstat
bc7486b. Exclude ExecPlans. Starting at zero, cap code at 950 net lines for
model, two codecs, export and tests including 200 contingency, zero
configuration and 100 prose lines in guides. Stop if a budget or architectural
boundary would be crossed.

## Risks

A mismatched check set can falsely inflate coverage. Bind outcomes to frozen
IDs and plan digest and reject missing or extra results. Worker provenance
remains a caller obligation. Pin each directory by descriptor and use private
temporary files to avoid following redirected paths.

## Progress

- [x] 2026-12-30 UTC. Survey predecessor and designs.
- [ ] M1. Build report projection and delivery with consumer witnesses.
- [ ] M2. Bind report get to durable live run evidence.

## Milestones and recovery

M1 links §13 to khufu/domain/reports.py, khufu/application/reports.py and
khufu/adapters/report_file.py. Replay tests/test_reports.py against installed
code with isolated consumer witnesses. Leave an old export untouched on failure
before rename. Remove only owned temporary files. Revert this pure addition if
necessary. M2 links §9 to generated command dispatch. After durable report
references exist, run khufu report get with the published run ID and --deliver
stdout and file destinations. Compare output to the same worker evidence and
verify unknown IDs fail. Keep the task open until installed CLI evidence exists.

## Verification plan

Before implementation run python -m pytest -q tests/test_reports.py and
establish the missing service. Repeat after implementation. Parse JSON and XML,
compare every outcome, reject plan drift and vary map order. Require blocked
checks to remain distinct from skips. Seed a redirected ancestor and final link
with a canary, simulate rename failure and inspect metadata and modes after
success. An unsupported scheme must list stdout and file before any write.
Trust Linux descriptor-relative operations and same-directory rename on a local
filesystem. These are integration claims, with no unbounded proof or runtime
Rust requirement.

In tests/features/reports.feature exercise this boundary.

```gherkin
Feature: Report delivery
  Scenario: Reject an unsupported destination
    Given a validation report
    When delivery selects an unknown scheme
    Then the supported destinations are returned without writing

  Scenario: Distinguish an unavailable check
    Given a validation report
    When both representations are rendered
    Then the blocked check is an error in JUnit and blocked in JSON

  Scenario: Reject a redirected report
    Given a validation report
    When the destination is a symbolic link
    Then the original target is untouched
```

Run make fmt, make check-fmt, make typecheck, make lint, make test, make audit,
make markdownlint, make nixie and git diff --check in sequence. Require zero
status throughout. Validate the installed wheel independently.

## Surprises & discoveries

The plan stores declaration commitments without required flags. Use the
predecessor's assessed outcomes and do not infer validation success.

## Decision log

Keep the report projection closed. A valid JSON report cannot establish that
the selected workload ran on a node.

## Outcomes & retrospective

Pending focused tests and gates.

Revision 1 records the consumer witness and live producer boundary.

Revision 2 maps independent review findings to M1. In test_plan_binding vary
the digest and selected IDs separately and require rejection before rendering.
In test_rename_failure inject a failed replacement and compare old bytes and
directory contents. A local pass covers only the tested Linux filesystem. It
does not qualify network filesystems or power loss.

Revision 3 addresses file safety review. Reject unsafe final directories and
non-regular existing destinations. Pin the directory by descriptor. A rename
may replace the directory entry selected by the user, including a link
introduced after validation, but must never write through that link. Exercise
final path replacement under the pinned parent. An adversary with the same
account can modify private files independently of this operation.

Revision 4. CodeGraph located the profile adapter through its composition root.
Extract its existing directory traversal and atomic publication logic into
khufu/adapters/private_files.py, preserving profile semantics and the same
typed refusal categories. Parameterize the target name and staging prefix.
Repeat all profile tests alongside report exports. Use the existing diagnostic
serializer in future log and feedback work.
