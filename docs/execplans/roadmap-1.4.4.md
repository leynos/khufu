# 1.4.4. Expose command metadata and the installed workflow skill

Status: IN PROGRESS after expert review under the marathon mandate.

## Purpose

An agent can discover supported operations and their consequences before
choosing one. From an installed wheel, run `khufu agent-context --json` to see
a compact index, inspect a command with `--command "plan create" --detail`, and
use `khufu skill-path --json` to locate the matching workflow instructions. A
broken option in those instructions must fail ordinary CI.

## Conformance basis

Follow [roadmap 1.4.4](../roadmap.md), [design](../khufu-design.md) sections
5.3, 9, 10.1 to 10.5 and 13, and the fixed substrate in ADR 0002. The declared
prerequisite is 1.4.1. This worktree starts at registry revision
`762528385e475d83a153e350cf35bc13eefd766f`. Reconcile later registry repairs.
Develop the projection independently. Integrating executable commands requires
the shared dispatcher and response writer being added in 1.4.2. Stack on that
branch before wiring dispatch and record its actual revision. Reuse 1.4.3
bounds when available. Do not mark the task done on parser evidence alone.

## Context and orientation

The 33 leaves in `khufu/cli/descriptors.py` already declare the two commands,
text selectors and boolean detail switch. Each Command carries a path,
potential effect, parameters, required names, submission behaviour, schema
references and examples. In `khufu/cli/registry.py`, build_app constructs a
Cyclopts parser and parse_request returns the chosen descriptor and bound
arguments. Neither function executes a job. Hatchling packages the khufu
directory. Verify the actual contents after installation.

## Constraints and risks

Use one registry. Never derive network access or local writes solely from the
highest effect class. A read may still require a network request. Keep metadata
separate from permission to perform an operation. Do not create a profile
store, discover applications by searching arbitrary directories, read chart
values, expose credential paths, run a subprocess for introspection or add an
execution engine. Report only known available IDs. The absence of profile and
discovery providers in 1.4.5 and 1.5.1 means the initial installed inventory
can be empty. Never hard-code example applications as available.

## Tolerances

Measure with `git diff --cached --numstat` against the integrated predecessor.
Allow 350 implementation lines for descriptor facts, projection, resource
lookup and dispatch, 450 lines for tests and snapshots, and 150 lines for skill
and guides. Exclude this plan. Keep individual files under 400 lines. Reuse
locked dependencies and existing CI. Reassess a breach, missing public dispatch
interface or conflicting contract before proceeding. Record any revision here
and obtain expert review for changed design assumptions.

## Verification plan

Model an index as a projection of validated descriptors and public inventory
identifiers. The same inputs yield the same ordered payload. A selector
restricts membership before expansion. Every listed command maps to exactly one
descriptor. Expanded examples round-trip through the generated parser to that
same command. No unrelated application data appears. The outer envelope can
contain a fresh request ID. Test semantic payload equality independently of
that ID.

The parser and wheel installer are external dependencies. Check their behaviour
directly. Finite enumeration, pytest, Hypothesis and installed process tests
cover these obligations without adding a solver or Rust toolchain.

Use independent assertions for read, local write, cluster write and destructive
commands against design section 9. Include valid enums, asynchronous execution,
network requirements and idempotency conditions. Require explicit applicability
rather than inventing defaults. Use syrupy for small stable projections.
Exercise duplicate and reordered IDs, unknown and empty selectors, combined
filters, oversized inventories and Unicode byte boundaries. For both index and
detail, measure the complete UTF-8 envelope on the wire, including framing and
newline. Cover 65,535, 65,536 and 65,537 bytes. The maximum is 65,536 bytes.
Never cut a JSON string or drop records silently. Use shared continuation when
available and a structured failure for unrepresentable payloads pending that
integration. Delegate this to the shared 1.4.2 writer. Do not duplicate
truncation or pagination logic. If its bounded error path is missing,
coordinate that change before wiring.

## Plan of work

### EP-M1. Make installed introspection and instructions agree

Start with failing tests in `tests/test_agent_context.py` and pytest-bdd
scenarios under `tests/features/`. Require a bounded index with schema
versions, names, effects, profiles and application IDs. Exercise each flag in
isolation and combination through Cyclopts, including every combination of
selectors and detail with hostile, oversized and unknown selector values.
Require a stable bounded structured error on stderr, no raw input, no ANSI and
empty stdout on failure. A selected command expands its contract. Application
selection returns only matching public metadata. Detail exposes expanded
contracts within the bound. Invalid selections must use the shared taxonomy and
must not echo unsafe inputs. Confirm machine errors on stderr, no prompts or
decoration, and exactly one success document on stdout.

Add missing effect facts to the existing declarations. Keep the pure projection
beside the CLI descriptors. Pass only public IDs from the composition boundary.
Resolve `khufu/skills/SKILL.md` from the installed package with a stable
filesystem path, independent of the current directory. Wire both reads through
the shared CLI. Test missing resources and avoid returning a temporary path
after it has expired. Avoid transient as_file extraction. Clear PYTHONPATH,
wait for the installed subprocess to exit outside the checkout, then open and
parse the returned path in a separate process.

Use these parser witnesses only. At Episodic revision
`93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c`,
`tests/test_series_profile_service.py` requires revision one history after
series profile creation. At Ghillie revision
`bbdfa6177783d620ec905c1f3171669bdb07c6a1`,
`tests/unit/test_api_report_resource.py` checks a generated report ID on
success and a validation failure with HTTP 422. Describe the respective
operation and deterministic report expectations alongside the smoke plans.
Parsing either example does not run these operations or prove readiness.

Write one simple command per line in shell fences in the skill. Include the
Episodic and Ghillie smoke plan examples from the registry. Parse every example
with the generated surface after shell tokenization, without invoking a shell.
Reject malformed fences, unexpected command prefixes, empty example sets and
unparsed text. Assert both application IDs and the smoke suite actually bind.
Add a negative test that changes one known flag to an unknown flag. Temporarily
make the same change in the real resource, require the normal test gate to fail
at that example, then restore only that edit and verify green. Confirm the
installed skill bytes match the tested source and repeat the example check
against installed modules.

Update the user and developer guides with examples, field semantics, failure
behaviour, current inventory limitations and how to extend the registry. Keep
the roadmap checkbox open until the installed witnesses and controls pass.

## Concrete steps

Run from the branch root under the managed clean Git environment. The lead
coordinates sequential gates through the repository gate runner. Capture exit
codes with pipefail and bounded logs. A missing test or tool blocks its check.

```sh
export UV_PYTHON=3.14
git branch --show-current
git status --short
uv run --locked pytest -q tests/test_agent_context.py
uv build --wheel --out-dir build/context-wheel
uv venv --python 3.14 build/context/.venv
UV_PROJECT_ENVIRONMENT=build/context/.venv uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python build/context/.venv/bin/python build/context-wheel/*.whl
sha256sum build/context-wheel/*.whl
KHUFU_BIN="$PWD/build/context/.venv/bin/khufu" uv run --locked pytest -q tests/test_installed_context.py
make fmt
make check-fmt
make typecheck
make lint
make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
git diff --check
```

The installed test must build its own wheel when no explicit executable is
provided, or live in a separately invoked qualification suite outside ordinary
collection. Never pass by skipping. Use a fresh output directory and require
exactly one wheel. Launch from a temporary unrelated working directory without
checkout imports. Verify the reported skill path is inside the installation.

## Validation and acceptance

Record the predecessor, candidate, wheel digest, commands, exit codes, exact
mutation failure, payload size and guide examples. Distinguish application
argument binding from live application qualification. The latter remains with
the consumer milestones. No cluster or service is created here.

## Idempotence and recovery

Repeat read operations without changing profile or cluster state. Restore the
saved resource after the mutation even on interruption. Rebuild stale wheels in
a fresh owned directory. Revert the isolated task commit if dispatch or
packaging regresses. Preserve predecessor work and unrelated changes.

## Progress

- [x] Inspect the generated registry and reconcile the sibling dependency.
- [x] Review the plan with the expert team.
- [x] Commit the plan before implementation.
- [x] Verify the independent projection and packaged workflow.
- [ ] Complete EP-M1, verify the installed wheel and publish the evidence.

## Surprises & discoveries

Schema references on descriptors are logical names. Do not present them as
published schema versions. Source version information from the shared contract.

## Decision log

Keep the index independent of the future stores by accepting public identifiers
only. Reuse the sibling response path for terminal behaviour.

## Outcomes & retrospective

The independent projection passed the focused controls recorded below.
Executable integration remains pending.

## Revision note

Initial draft incorporates the Wyvern findings on metadata, installed resource
validation and a deliberately broken example.

Expert review clarified byte limits, hostile selector combinations, installed
path lifetime and pinned consumer semantics. Keep final CLI integration on the
shared dispatcher and writer supplied by 1.4.2.

## Independent projection evidence

The plan checkpoint is be9adbf on registry parent 7625283. The first focused
run failed at the absent agent context module. Adding an unknown option to the
actual skill caused the behavioural scenario to fail with Cyclopts
UnknownOptionError. Restoring the resource yielded 29 passing tests including
one snapshot. This exercises the parser only.

Wheel SHA-256
`28944b4c1aadc772fd0f9bed0541c0fd0b21695950b875028309dcce885f1307` was built
from the uncommitted projection against that parent. After locked installation,
one isolated interpreter printed the resource path. A second opened it after
the first exited, from the filesystem root with PYTHONPATH unset. Both smoke
plans bound the requested application and JSON mode. The default and expanded
payloads encoded to 1,647 and 10,916 bytes respectively using the standard JSON
encoder. These exclude the outer envelope. Repeat qualification after
dispatcher integration. No release or live deployment was attempted.

The implementation separates pure projection from resource lookup. Remaining
work includes the shared response path, full wire limits, terminal examples and
all publication gates. Leave the roadmap item open.

Use the excluded virtual environment name under build/context so Markdown
checks avoid third-party licence text. Recreate it for fresh qualification
because existing script launchers may retain the prior absolute location. Read
the packaged Markdown explicitly as UTF-8.
