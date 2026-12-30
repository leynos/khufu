# Guard the release candidate before qualification (5.4.1)

Status: In progress. Local workflow examples pass.

Branch: `roadmap-5.4.1-release-guard`.

## Purpose and conformance basis

A mistyped tag must not produce public assets. At `bf4d5c3`,
[ADR 0001](../adrs/adr-0001-implementation-home.md) requires exact version
agreement and a draft before publication. This preparatory increment of
[task 5.4.1](../roadmap.md) implements those two controls alone. Final
[release acceptance](../khufu-design.md#153-release-acceptance) requires steps
5.1 to 5.3 and real evidence for all four consumers.

## Context and orientation

The tag workflow in `.github/workflows/release.yml` creates a public release
before downloading the wheel. The local pure Python composite action uploads
all wheels as one artefact. The project's distribution is `khufu-cli`. The same
workflow exists on the runtime branch. CodeGraph located workflow tests but no
reusable release guard. The nearest action tests run commands on isolated
fixtures. No comparable release budget history was found.

## Constraints

Keep this work independent of the runtime stack. Do not tag, publish, relax
protection, or grant write access to the build. Do not change runtime code,
introduce dependencies or infer approval from a successful draft. Episodic and
Ghillie require verified wheel and lock hashes before adoption.

## Tolerances (exception triggers)

Measure additions minus deletions with `git diff --numstat bf4d5c3` after
staging. Count the entire workflow as executable code along with one test
module, allowing 220 net lines for both including failure cases. Allow zero
configuration changes and 45 net lines across the two guides for recovery and
installation guidance. Exclude ExecPlans. Stop on additional publication
authority, any exceeded limit or a changed release contract.

## Risks

The default runner Python may lack TOML support. Select Python 3.14 before
checking the tag. A partial upload can leave an incomplete draft. Inspect its
exact tag, commit and assets before operator recovery. Never overwrite an
asset, publish a failed draft or use a retry to replace a published version.

## Milestones

M1 implements the two ADR controls. First run the new workflow tests against
the unmodified workflow. Confirm they fail for the absent guard and draft
boundary. Then validate the environment tag with a full ASCII match and the
project version from TOML before building. Make the release job depend on that
build. Download only its named artefact. Require exactly one regular wheel with
the expected name and version. Pass its path to a single draft creation command
with tag verification and generated notes. Scope write access to this job.
Document recovery. Verify with the following commands.

```sh
uv run --locked pytest -q tests/test_release_guard.py
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" PYTEST_XDIST_WORKERS=1 || exit 1
done
git diff --check bf4d5c3
```

All commands must succeed. Inspect the resulting diff for added permissions and
check that the original build still runs only after validation. If the guard is
faulty, withhold tags and correct it before retrying. Revert the increment only
while release triggers are administratively suspended.

## Verification plan

Assume Actions honours job dependencies and step failures and that the GitHub
CLI implements draft creation and tag verification. Exercise the actual shell
steps locally using pytest with isolated project metadata and a recording
replacement for the release command. A stable version and a release candidate
must pass. A missing prefix, malformed suffix, trailing newline, version
mismatch or missing metadata must stop before release. Missing, duplicate and
mismatched wheels must prevent the command. Assert the exact invocation and
propagate a forced upload failure. Remove draft mode in a private copy to
establish that publication would be detected. No solver is warranted for this
external interface. The local command recorder cannot verify GitHub protection
settings, immutable publication or live upload behaviour.

[Behaviour scenarios](../../tests/) use pytest examples as in the existing
action tests. The default branch lacks a behaviour-driven development runner.
The proposed feature for `tests/features/release_guard.feature` is:

```gherkin
Feature: Prepare a reviewed wheel
  Scenario: Matching release candidate
    Given a matching project version and one wheel
    When the tag workflow runs
    Then it requests one draft with that wheel
  Scenario: Ambiguous build
    Given two wheels
    When the release step runs
    Then it refuses before invoking GitHub
```

## Progress

- [x] 2026-12-30 12:25 UTC. Review the existing workflow and ADR.
- [x] 2026-12-30 12:30 UTC. M1. Validate the guard and draft asset transfer.
- [ ] Full release qualification remains dependent on estate adoption.

## Surprises and discoveries

The GitHub API reported no tag rulesets or releases and disabled immutable
releases. The Linux CPython 3.14 FemtoLogging 0.2.0b1 wheel on PyPI matches the
runtime candidate lock. Pending trusted publisher registration cannot be
established from an absent public Khufu distribution.

## Decision log

Independent review required explicit Python setup, a single expected wheel,
failure propagation and operator handling of partial drafts. Include all four
in M1. Do not enable a publishing environment or add a new public command.

## Outcomes and retrospective

Repository gates are pending. No consolidation or consumer migration is claimed.

Revision note. Fourteen tests failed on the missing guard and excessive build
permissions. All fourteen then passed with the real Python and Bash step
bodies. Removing `--draft` in a private copy failed both valid-wheel cases. The
recording client returned 7 on the forced upload failure. No tag or release was
created. Keep the final acceptance milestone open.
