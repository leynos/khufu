# 1.4.1. Generate Cyclopts registration from command descriptors

Status: IMPLEMENTED and qualified locally and by hosted checks on the landed
parent, PR #60. The pull request records the formal review.

## Purpose

A contributor adding a command should define its name, vocabulary and effects
once. A caller should be able to parse the documented Ghillie and Episodic
examples into typed requests without starting a cluster. A malformed command
definition must fail during registry construction, before dispatch.

## Conformance basis

Base this branch on [PR #60](https://github.com/leynos/khufu/pull/60),
`529931eb137668f33d00e1c690b7aa3b6991e7dc`, which supplies the package layout
and import checks from 1.3.2. Merge only after that predecessor lands. Follow
[roadmap 1.4.1](../roadmap.md#L159), [design](../khufu-design.md) sections 2,
5.3, 9 and 10.1, the [context](../context.md) vocabulary and
[ADR 0002](../adrs/adr-0002-fixed-kind-rootless-substrate.md). Use section 9 as
the independent command inventory and source of public examples.

## Context and orientation

The `khufu/cli/__init__.py` marker has no command registration. The manifest
pins Cyclopts 4.25.2. The 1.3.2 fitness tests permit CLI dependencies on
application code and prohibit loading the TUI. Keep descriptors independent of
Cyclopts so 1.4.4 can consume the same information for agent context and skill
generation. The console entry point, machine error envelopes and execution
services belong to later tasks. Avoid a second command list in production.

The adjacent 1.3.1 plan increased its 100-line executable allowance to 250 when
review exposed missing workflow controls. The 1.3.2 plan allowed 440 lines for
a checker, markers and tests. Neither implemented a registry. No directly
comparable repeated increase was found. Include mutation controls and the
entire command inventory in the initial estimate.

## Constraints

Keep every Python file within 400 lines. Keep runtime dependencies unchanged
and a single registration path. Do not initialize espresso, access ambient
cluster state, run commands, read consumer credentials, implement unapproved
features or report success for unimplemented operations. No second CLI,
provider flag, compatibility alias or change to accepted decisions.

## Tolerances (exception triggers)

Measure additions minus deletions by purpose with
`git diff --cached --numstat d2ac7a2` after staging all intended files. Exclude
ExecPlans. Allow 950 code lines including up to 310 for the vocabulary and
command definitions, 220 for validation and Cyclopts integration, 320 for tests
and 100 contingency. Allow 180 configuration lines for the development-only
syrupy pin and lock (80), feature fixtures and focused snapshots (70) and 30
contingency. Allow 90 documentation lines for guides and roadmap including 15
contingency. Reassess before exceeding any category.

## Risks

Cyclopts can infer negative boolean spellings, help switches and defaults.
Verify accepted spellings with the actual parser and disable unintended
aliases. An example can accidentally bind to the wrong command. Assert the
selected command and bound values independently. Treat help as introspection,
never execution. Document any argument semantics not settled by the design
before committing to public vocabulary. Parsing `--force` grants no permission
and never authorizes or executes deletion.

## Plan of work

EP-M1 delivers one coherent registry and its generated parser.

Start with a failing independent command inventory test under
`tests/test_command_registry.py`. Cover doctor, agent-context, skill-path and
tui, and every section 9 verb under app, plan, environment, run, jobs, logs,
report, endpoint, profile and feedback. Define immutable records under
`khufu/cli/` for the canonical path, effect class, typed positional and named
parameters, requiredness, enum choices, input and result schema references,
asynchronous behaviour and tokenized examples. Schema references describe the
contract and do not claim that later schema artefacts exist. Require
`--no-input` and `--json` on every command. Disable automatically generated
boolean negatives with `Parameter(negative=False)`. Reject `--no-json` and
`--no-wait` without banning the explicit `--no-input`.

Use shared parameter definitions to enforce one canonical spelling and type for
each meaning. Require submitting mutations to expose the common controls in
section 9. Preserve the difference between execution timeout and observer wait
timeout. Check duplicate paths, ambiguous flags, unknown vocabulary, invalid
aliases including the local prefix, --provider and --engine, and inconsistent
descriptors before constructing an app. Reject a bad entry even when no caller
requests that command. Keep registry validation independent of a second
hard-coded path table.

Generate nested Cyclopts applications and named leaf registration using
`App.command`. Derive the parameter binding from the records. Use
`App.parse_args` with printing and process exit disabled. Return a typed
request to the caller without executing an operation. Use
`App.parse_args(tokens, print_error=False, exit_on_error=False)`. Assert that
malformed argv raises a Cyclopts exception with no stdout, stderr or process
exit. Exercise root and nested help with output capture and a dispatch
sentinel. Verify help never calls the operation. Keep dispatch and terminal
rendering out of this PR. Document extension rules in the developer guide and
the actual available surface in the user guide. Check off the roadmap only
after verification.

## Verification plan

Model registration as a mapping from unique token paths to descriptors. A valid
example must map to its owning descriptor and preserve its typed values.
Enumerate the finite command set against section 9. Use an independent test
table mapping every path to its effect, submission status and required
controls. Assert exact inventory equality, both common flags everywhere, and
all five submitting controls on every submitting mutation. Generate
representative read, submission and observer cases. Reject any example whose
selected path or typed arguments differ from its own declaration. Use
Hypothesis to perturb flag spellings and token lists. Exercise conflicting enum
choices, duplicate flags, inconsistent parameter types, missing required
arguments, unknown options and positional boundaries. Trust the locked parser
only after observing its binding and error behaviour. No new proof engine is
justified for this finite inventory and parser integration.

Bind `tests/features/command_registry.feature` in
`tests/test_command_registry.py` with pytest-bdd. Include the scenarios “Parse
an application smoke plan”, “Separate wait and execution timeouts”, “Refuse an
undeclared alias silently” and “Show help without dispatch”. Exercise real
registration in pytest-bdd. Parse both
`plan create --app ghillie --suite smoke --json` and the Episodic variant.
Require the exact app, suite, boolean and selected descriptor. Parse every
published example in section 9 including the two deletion forms, jobs get with
--wait-timeout, and report delivery. Check output capture on errors and that
espresso remains unloaded in an isolated process. Syrupy is absent. Use
`uv add --dev syrupy` and commit the locked development dependency. Pair
focused syrupy snapshots of stable descriptor variants with semantic
assertions. These checks cover source and installed parsing only. They do not
demonstrate consumer deployment.

## Concrete steps and acceptance

Run in the dedicated worktree. The first focused invocation must fail because
the registry is missing. Repeat after implementation. Seed a banned alias and
then an inconsistent shared flag in separate temporary edits to the real
definitions. Each time require the focused test to fail on the intended
diagnostic. Restore each seed independently and require the same test to pass.
Mutate an effect, remove a submission control and redirect an example to
another valid command in separate temporary copies. Require each specific
assertion to fail before restoring and running the full sequence.

```sh
export UV_PYTHON=3.14
uv sync --locked
uv run --locked pytest -q tests/test_command_registry.py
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
uv build --wheel --out-dir build/registry-wheel
uv venv --python 3.14 build/registry-wheel/.venv
UV_PROJECT_ENVIRONMENT=build/registry-wheel/.venv uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python build/registry-wheel/.venv/bin/python build/registry-wheel/*.whl
```

Record wheel digest and run the same example bindings with the installed
interpreter and `-I`. Require zero exits for positive checks and full gates.
Expose `build_app` in `khufu.cli.registry` and verify the installed binding
with the following isolated invocation. Both cases must print the expected
application name followed by `smoke True`.

```sh
build/registry-wheel/.venv/bin/python -I - <<'PYTHON'
from khufu.cli.registry import build_app
app = build_app()
for name in ("ghillie", "episodic"):
    tokens = ["plan", "create", "--app", name, "--suite", "smoke", "--json"]
    _, bound, _ = app.parse_args(tokens, print_error=False, exit_on_error=False)
    values = bound.arguments
    assert (values["app"], values["suite"]) == (name, "smoke")
    assert values["json"] is True
    print(values["app"], values["suite"], values["json"])
PYTHON
```

Verify hosted CI and the exact stack base and head before merging.

## Recovery and rollback

Recreate the isolated environment from the lock on interpreter mismatch.
Inspect outstanding edits after interruption and remove only owned probes.
Revert this increment as a unit if the generated parser diverges from the
registry. Recheck dependent work before restacking.

## Progress

- [x] 27 December 2026 12:35 UTC. Confirmed the predecessor and parser API.
- [x] 27 December 2026 12:43 UTC. EP-M1 implementation, mutation checks
      and isolated wheel verification passed.
- [x] 27 December 2026. All local gates passed with 283 tests on
      `762528385e475d83a153e350cf35bc13eefd766f`. PR #62 targets the
      unmerged PR #60 at `da41a19`. Actions 52112550310 and 52112550226
      passed on that published head.
- [x] 27 December 2026 13:12 UTC. Repaired preflight, example expectations
      and help dispatch coverage after review.
- [x] 27 December 2026. Local gates passed with 305 tests at
      `6a3627537cd52e9b62976ddd008860ecda950494` on predecessor `529931e`.
      Actions 52114562413 and 52114562419 passed on that head.
- [x] 27 December 2026. Verified signature ordering before parser allocation
      with a failing regression, focused rerun and installed wheel.
- [x] 27 December 2026. Full local gates and both hosted checks passed on
      `053f0a8` after the signature ordering repair. See the run links below.
- [x] Verify generated registry invariants and document the snapshot tooling.
- [x] 27 December 2026. All local gates passed with 311 tests on
      `1803e94ea5d6a91a48cadad21db3b39250fbcc61`. Both
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52123835540)
      and [CI](https://github.com/leynos/khufu/actions/runs/52123835552)
      passed on that exact head.
- [x] Verify repeated scalar options and switches through the generated parser.

## Surprises & discoveries

A public API probe with Cyclopts 4.25.2 registered a nested plan application.
Both app names bound to the create callable with suite smoke and JSON true
without calling it. This probe does not establish generated registration.

## Decision log

Keep registry parsing separate from effect execution so the descriptor contract
can be validated before the job engine is available.

Treat job cancellation as a local request, resumption as a submission and
endpoint lifecycle changes as supervised submissions. Classify deletion as
destructive independently of submission. The effect describes a command before
argument-specific delivery or dry-run policy. Later application services must
perform their own authorization.

## Outcomes & retrospective

The first focused run failed to import the missing descriptors module. The
restored candidate passed 40 registry tests, including five behavioural cases
and one snapshot. Running the registry with the import and substrate checks
passed 125 cases. In temporary edits to the real definitions a command alias,
inconsistent flag, removed submission control and redirected example each
failed collection with the intended validation error. Changing the doctor
effect failed the independent inventory assertion.

The local wheel SHA-256 was
`98299525a582d8b0a372d89f1801406338b926f2b66942d9f7fbb46200656bd2`. The
isolated example printed `ghillie smoke True` and `episodic smoke True`.
Espresso remained absent from loaded modules. This verifies parser bindings and
packaging only. Live consumer qualification remains separate.

## Revision note

After the first gate run, the BDD fixture uses the recognized given decorator,
the example check compares type mappings and malformed names and both
command-group collision orders have regression tests. All 44 focused tests
passed. CodeScene scored the registry test file 10.00.

Peer review added independent effect and control checks, named scenarios,
isolated CLI binding evidence and a development-only snapshot dependency. The
accepted examples include both deletion forms and report delivery.

The duplication gate identified repeated test setup. Shared cases now pass the
pinned detector. All local gates passed with 254 tests at cbfae6e. Merge the
updated #60 parent at 5152a4b, preserving both the dependency rules and the
appended registry guide. Measure this task against that parent.

CodeScene flagged the combined validator. Path validation, parameter validation
and required controls now live beside the descriptors. The parser entry points
are unchanged. All 44 focused tests passed and CodeScene scored both production
modules 10.00. Renew wheel evidence for the revised source.

The revised wheel in `build/registry-revised` has SHA-256
`d35d6152992d7eba2fbb92c95c2e5bb59096db3ae66a73dcb374007a5a5b5a3c`. After a
locked runtime-only sync and reinstall, both isolated bindings printed the
expected smoke values without loading espresso.

Integrate the explicit process checks from #60 at da41a19 and verify the
complete candidate against that parent before publication.

Review 8121063631 exposed three gaps. Extend the initial code allowance by 180
net lines for typed expectations, full definition preflight and focused
regressions. Keep the existing configuration and documentation limits. All ten
new cases failed before repair. With the new checks all 54 parser tests passed.
The pinned duplication check passed and CodeScene scored each changed Python
file 10.00. The help scenario now fails on request creation. Expected binding
pairs are independent of token parsing. Changing a suite, dropping a switch,
adding a switch or treating a boolean as an integer all triggered rejection. An
invalid option retained its Cyclopts cause.

The corrected wheel under `build/registry-review` had SHA-256
`0638b3159588f19e389bdd43163b925ccef9a9acd0e7d40a9adfe9c6eb002b9f`. The
isolated interpreter bound Ghillie and Episodic smoke plans with JSON true and
left espresso unloaded. This evidence is limited to parsing.

Review 8121346348 identified late signature construction. An identifier after
keyword-only options triggered the premature allocation sentinel. Preparing all
leaf signatures before creating the root now rejects that order with the
command path and preserves the original error. The 55 focused tests, Ruff and
ty passed. CodeScene scored both changed files 10.00. The change adds 17 net
Python lines for 1024 total, within the revised allowance of 1130.

The wheel in `build/registry-order` has SHA-256
`1fbfa8cff46b1ce9e5bebc9da684765ca635e5413cdb0c0b3f2d5f09c5d7a296`. The
isolated runtime-only installation bound both smoke plans with JSON true
without loading espresso.

The repaired candidate at `053f0a8a034adf8e33f7d67a2e0c5dedfb59167f` passed the
local gates with 306 tests, workflow contracts, dependency audit (excluding the
unpublished project), Markdown and Mermaid validation. Hosted runs
[lint-test](https://github.com/leynos/khufu/actions/runs/52115698414) and
[act-validation](https://github.com/leynos/khufu/actions/runs/52115698443)
passed on that revision. Pull request #60 remains a merge prerequisite.

## Property review on PR #62

At `eb9bade` the review requested generated ordering, grammar, collision and
typed binding checks. CPython accepts required keyword-only parameters after
optional keyword-only parameters. Reversing the plan parameters still built the
parser, while reversing the app get parameters put a positional identifier
after flags and failed as expected. Preserve both behaviours. Generate
permutations for both descriptors, including a reversed keyword example, and
verify successful bindings through the actual parser.

The grammar oracle splits words at hyphens and requires nonempty lower-case
ASCII pieces. It checks path lengths and the reserved first word separately.
Generated path pairs reject duplicates and group collisions in either order
while accepting siblings. Binding checks compare both integer and boolean
directions, including numerically equal zero and false.

Five isolated in-memory changes each made its corresponding property fail with
exit 1. They reordered positional arguments silently, rejected reversed keyword
options, accepted doubled hyphens, removed group detection and allowed numeric
equality to bypass exact types. The unchanged production sources passed the
following command with 60 tests and one snapshot.

```sh
uv run --locked pytest tests/test_command_registry.py tests/test_registry_validation.py -q --tb=short
```

Ruff, ty, DF12 Pylint, Skylos and Nose passed. CodeScene scored the changed
test module 10.00. Against `529931e`, 1104 net Python lines fit the revised
1130-line allowance. Configuration remains 56 lines including fixtures and
snapshots. The guides and roadmap use 41 net lines. The test tooling section
now names the locked syrupy requirement and the behavioural binding.

### Repeated command-line flags

The design defines precedence between configuration sources but gives no
first-value or last-value rule for repeating an option in one invocation. The
locked parser rejects repeated scalar options and switches with
`RepeatArgumentError`. Preserve that behaviour, including two individually
valid but conflicting suite choices. Assert the exact exception and silence on
both streams. No production behaviour changed.

A temporary in-memory parser replacement discarded tokens after the first
complete plan request. All four new cases failed with the missing exception.
The unmodified parser passed 64 focused tests and one snapshot using the
command above. Record subsequent integrated results against their own head.

## Integrated parser evidence

At `ad787c39ebb2a7177c1e2e96fe0c36998b838d37`, all nine local gates exited 0.
The suite passed 315 tests and one snapshot. The logs are
`/tmp/*-khufu-pr60-14-1-parse-request2.out`. Hosted runs 52126652366 and
52126652184 passed. The parser propagates Cyclopts errors. The docstring
describes them in prose because Ruff rejects indirect exceptions in the Raises
section. The remaining change only records this evidence. PR #60 must land
before final integration verification and merge.

### Integration with the lockfile correction

The combination of `174ec35` and `d2ac7a2` passed all nine local gates,
including 457 tests. The audit excluded the unpublished package.

### Hosted verification at `9ffba48`

The assessed head was `9ffba4872c81f6a962b3e1796c8e3b015415e2c8` against
`d2ac7a214064dac583ff5890de0b99d4f6a4581c`. The local suite passed 457 tests.
Hosted
[Act Validation](https://github.com/leynos/khufu/actions/runs/52143014598) and
[CI](https://github.com/leynos/khufu/actions/runs/52143014585) passed on that
head. PR #60 has since advanced. Require its merge first, then verify the
landed base, integrated head, local gates, required hosted checks and formal
review before merging this increment.

### Requalification against the import boundary revision

Head `75def282cca99d94736b165f40b31847f9e381f5` integrates parent
`0675b299f879a721eaedbc3262102650b0702e4c`. Both guide sections survived
conflict resolution. All nine local gates passed on tree
`0b0c13b8bfc1c2e7836961dcc4d28a0096af3642`, including 524 tests, one snapshot
and 145 boundary checks. Audit excluded the unpublished local package.
[Hosted tests](https://github.com/leynos/khufu/actions/runs/52506002577) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/52506002823)
passed. CodeScene found no issues against this parent. Approval 6543698583
covered the earlier head `17599a7`. Repeat qualification and obtain current
review after #60 lands.

### Registry review amendment

The lead accepts the architecture review of the remaining checks in
8120951072. Preserve the existing token tuples and the single parameter
vocabulary. Allow up to 140 further net Python lines and 50 design lines
relative to `932477b`, confined to the five registry and test modules and
design section 5.3. No new dependency or interface.

- Publish a read-only view over a fresh vocabulary dictionary. Attempt to
  replace an entry and prove the prior meaning remains unchanged.
- Verify empty, equal and unequal lengths directly. Test both mismatch
  directions before parser allocation. Remove the alignment guard and require a
  focused case to fail before the registry reaches the parser.
- Document classification of effects independently of submission, the module
  responsibilities and tokenization failures during catalogue construction.
  Keep validation next to the single catalogue. Run
  `uv run --locked pytest -q tests/test_registry_validation.py tests/test_command_registry.py`
  and all nine gates. If registration semantics change, revert this increment
  and retain the failing example.

The reviewed amendment used 58 net Python lines and 19 design lines. All 68
focused tests and one snapshot passed. Replacing the immutable vocabulary with
a mutable mapping, dropping length equality and bypassing preflight validation
each failed the intended test in an isolated copy.

At `f311f8409f20fb4479e226e7222f4a365e23c333` all nine gates passed on tree
`00c76c573976661109db38446adf826bf77aae92`. The suite passed 528 tests and one
snapshot. Both
[hosted tests](https://github.com/leynos/khufu/actions/runs/52510565414) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/52510565423)
passed. CodeScene found no issues against `0675b29`. Parent integration after
landing and current formal review remain outstanding.

### Qualification on the landed parent

PR #60 landed as `34b4eaa` on 1 January 2027, and this branch merged it at
`c9307487` (tree `cf981ca1b6c0e7e38b69fc2558e6a2625b7ff031`). The
implementation and its tests did not change. After `make fmt`, these local
gates passed on that tree: `check-fmt`, `lint`, `typecheck`, `test`,
`test-workflow-contracts`, `audit`, `markdownlint` and `nixie`. The suite
passed 553 tests and one snapshot, and lint passed 171 package boundary cases.
CodeScene found no issues against the landed parent. The audit excludes the
unpublished local package.

At `49098ca` the hosted
[tests](https://github.com/leynos/khufu/actions/runs/53208025539) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/53208025566)
also passed.

### Exact command names after review 6586718161

Cyclopts 4.25.2 folds case, hyphens and underscores when no command matches
exactly. `skill_path`, `skillpath` and `DOCTOR` therefore reached declared
commands, contrary to the constraint against compatibility aliases.
`parse_request` now compares each command token with the registered names
before parsing and raises `UnknownCommandError` for any other spelling.
Operands after a leaf command keep their text, and options were already matched
exactly.

Seven named spellings and a generated property over every command failed before
the change. All 77 focused tests and one snapshot passed afterwards, including
an operand that resembles a command. This adds 58 net Python lines to the 58 in
the registry review amendment, within its allowance of 140.

The
[assessment of `367484c`](https://github.com/leynos/khufu/pull/62#issuecomment-8293758825)
then noted that Cyclopts raises a plain `ValueError` when a token folds to two
declared names, before `parse_request` can refuse it. The catalogue has no such
pair. Preflight now compares commands and groups without their hyphens, so none
can be added. Two named cases and the generated collision test failed before
this change; 79 focused tests and one snapshot pass afterwards. It adds 22 net
Python lines, leaving two of the 140-line allowance.

At `a8ea672ce9df8212653639d0b15c9617b5381c52` all eight local gates passed:
`check-fmt`, `lint`, `typecheck`, `test`, `test-workflow-contracts`, `audit`,
`markdownlint` and `nixie`. The suite passed 564 tests and one snapshot. The
preceding head `367484c` passed 562 tests locally, and its hosted
[tests](https://github.com/leynos/khufu/actions/runs/53217085404) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/53217085407)
passed.

PR #61 then landed as `f4196bb`. Merging it changed no file under `khufu/` or
`tests/` that belongs to this task; only the developers' guide conflicted, and
both new sections are kept. All eight local gates passed on the merged tree
before publication, with the combined suite.
