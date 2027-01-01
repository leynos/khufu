# 1.4.4. Expose command metadata and the installed workflow skill

PR #67 integrated #65 at `516a057`. The nine local gates and both hosted checks
passed at `90e6b98`. Review and reconciliation after #65 lands remain open.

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
The review of the discovery and observability boundaries below supersedes the
original limits. Against `6ad1a2f`, allow 630 production lines and 1,120 test
lines. The skill and guide allowance started at 150 lines and gained eight
guide lines. Exclude this plan. Keep files under 400 lines. Reuse locked
dependencies and existing CI. Reassess a breach, missing public dispatch
interface or conflicting contract before proceeding. Record any revision here
and obtain expert review for changed design assumptions.

Review 8122161786 required concrete schema projection, independently checked
effects and the missing Unicode and hostile selector combinations. The lead
approved revising 350 production lines to 420 and 450 test lines to 610 to
cover these requirements while keeping one descriptor and one wire renderer.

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
uv run --locked pytest -q tests/test_{agent_context,console_context,installed_context,context_pages}.py
mkdir build/context-final
uv build --wheel --out-dir build/context-final
uv venv --python 3.14 build/context-final/.venv
UV_PROJECT_ENVIRONMENT=build/context-final/.venv uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python build/context-final/.venv/bin/python build/context-final/*.whl
sha256sum build/context-final/*.whl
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

Run installed qualification in a fresh shell from the repository root. Require
exactly one wheel in the new output directory above. Run both probes after
integrating 1.4.3. Never count the second probe as passing beforehand.

```sh
set -eu
bin="$PWD/build/context-final/.venv/bin"
source_skill="$PWD/khufu/skills/SKILL.md"
unset PYTHONPATH
cd /
skill=$("$bin/khufu" skill-path --json)
index=$("$bin/khufu" agent-context)
detail=$("$bin/khufu" agent-context --detail)
"$bin/python" -I - "$source_skill" "$skill" "$index" "$detail" <<'PYTHON'
import json
from pathlib import Path
import shlex
import sys
from khufu.cli.registry import build_app, parse_request

source, skill, index, detail = sys.argv[1:]
path = Path(json.loads(skill)["result"]["path"])
assert path.is_relative_to(sys.prefix)
assert path.read_bytes() == Path(source).read_bytes()
app = build_app()
plans = []
for line in path.read_text(encoding="utf-8").splitlines():
    if line.startswith("khufu "):
        request = parse_request(app, shlex.split(line)[1:])
        if request.command.path == ("plan", "create"):
            plans.append(request.values)
assert plans == [{"app": name, "suite": "smoke", "json": True} for name in ("episodic", "ghillie")]
for document, expanded in ((index, False), (detail, True)):
    size = len(document.encode()) + 1
    assert size <= 65536
    commands = json.loads(document)["result"]["commands"]
    assert commands and all(("examples" in item) == expanded for item in commands)
    print(size, len(commands))
assert "espresso" not in sys.modules
PYTHON
"$bin/python" -I - <<'PYTHON'
import functools
import io
import json
from khufu import console
from khufu.cli.agent_context import Inventory
from khufu.cli.descriptors import COMMANDS

def render(detail, count):
    inventory = Inventory(profiles=("界🚀" + "x" * count,))
    operation = functools.partial(console._context, inventory=inventory)
    args = ["agent-context", *detail, "--limit", str(len(COMMANDS))]
    first, diagnostic = io.StringIO(), io.StringIO()
    assert console.invoke(args, operation, stdout=first, stderr=diagnostic) == 0
    assert not diagnostic.getvalue()
    page = json.loads(first.getvalue())
    assert page["truncated"] and not page["result"]["profiles"]
    stdout, stderr = io.StringIO(), io.StringIO()
    code = console.invoke([*args, "--cursor", page["next_cursor"]], operation, stdout=stdout, stderr=stderr)
    return code, stdout.getvalue(), stderr.getvalue()

for detail in ([], ["--detail"]):
    code, sample, err = render(detail, 1)
    assert code == 0 and not err
    overhead = len(sample.encode()) - 1
    for target in (65535, 65536, 65537):
        code, out, err = render(detail, target - overhead)
        if target <= 65536:
            assert code == 0 and not err and len(out.encode()) == target
            assert json.loads(out)["result"]["profiles"] == ["界🚀" + "x" * (target - overhead)]
        else:
            assert code == 70 and not out and len(err.encode()) <= 65536
            assert json.loads(err)["error"]["code"] == "RESPONSE_TOO_LARGE"
        print(bool(detail), target, code, len(out.encode()), len(err.encode()))
PYTHON
```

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
- [x] Complete EP-M1 and verify the installed console and wire limits.
- [x] Integrated with `e8ad3f0`. All local gates passed, including 457 tests
      with one pytest worker on `fae73dfe6941dd7946386d9d2a3771fe09649b0d`.
      Hosted runs 52119413628 and 52119413494 passed on that head.
- [x] 27 December 2026. Head `9d35e6f` integrated pagination stream repairs.
      Local gates passed with 529 tests and both hosted runs passed.
- [x] 27 December 2026. Parent `a03bd1b` made summary cursors addressable.
      Integrated into the command index at `44bfc8b`.
- [x] 27 December 2026. Head `44bfc8b` paged commands and inventory IDs and
      declared local writes independently. Local gates passed with 574 tests
      and both hosted runs passed.
- [x] 27 December 2026. Parent `4269b5d` fixed request ID width across replay.
      Integrated into the page accounting repair at `d5ce180`.
- [x] 27 December 2026. Head `d5ce180` measured emitted records. All local
      gates and both hosted runs passed. See the candidate evidence below.
- [x] 27 December 2026. Head `9c6d539` recorded the paged index results.
      Local gates passed with 602 tests. Hosted CI 52129474242 and Act
      Validation 52129474280 passed. Assessment 8123865329 confirmed the
      documentation repair and found no remaining in-scope omission.
- [x] 27 December 2026. Integrated parent `3721f17` and repeated the focused
      suite, installed executable checks and in-memory boundary probes.
- [x] 27 December 2026. Parent `58d8854` added fault injection for the
      installed probe. Hosted CI 52134904802 passed 497 tests and five
      snapshots with 97.93% coverage. Act Validation 52134904800 passed.
- [x] 27 December 2026. Head `94dc4c9` integrated those controls alongside
      installed console discovery. Local and hosted checks passed with 629
      tests, six snapshots and 97.09% project coverage.
- [x] 27 December 2026. Head `f3d287a` passed hosted checks. The review
      repair verified the installed bytes and bindings as recorded below.
- [x] Verify the integrated repair on `6b0625a` with 629 tests and hosted
      project coverage of 97.82%.
- [ ] Obtain formal review and verify the integrated candidate after PR #65
      lands.

## Surprises & discoveries

Schema references on descriptors are logical names. Do not present them as
published schema versions. Source version information from the shared contract.

## Decision log

Keep the index independent of the future stores by accepting public identifiers
only. Reuse the sibling response path for terminal behaviour.

## Outcomes & retrospective

The independent projection passed the focused controls recorded below.
Executable integration passed the installed probes recorded below.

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

The implementation separates pure projection from resource lookup. At this
checkpoint the shared response path, full wire limits and terminal examples
still required integration.

Use the excluded virtual environment name under build/context so Markdown
checks avoid third-party licence text. Recreate it for fresh qualification
because existing script launchers may retain the prior absolute location. Read
the packaged Markdown explicitly as UTF-8.

## Dispatcher integration

The shared response predecessor 57c3717 was integrated in 6dba05c. The new
console tests initially failed at the missing composition root. The installed
console now routes only inspection requests through the shared protocol.
Unknown selectors are rejected without reflecting input. Existing commands
without an implementation fail explicitly. All 183 focused console, registry,
context and package checks passed, including two snapshots.

The candidate wheel digest before 1.4.3 integration was
`774cc50c2b50b58a6dbed0038fa0a44335e60b8571056f61002869a7af7e2fbb`. The first
installed probe passed from the filesystem root. It observed 33 commands and
1,692 and 10,180 bytes on the wire. The second probe failed as expected at the
oversized response because 1.4.2 does not enforce the cap. Wait for the shared
1.4.3 writer before qualifying the integrated candidate. The installed probes
replace the provisional pytest invocation to keep wheel qualification separate
from repository tests.

## Integrated bounded writer

Merged the 1.4.3 writer from `e8ad3f0a0565c299b8fe3fdffba77c3b1ca90921` into
the candidate based on `759ae7ab124b28cb6696eafe1bfc5d0bceb208e5`. CodeScene
flagged increased module complexity after combining the new capability flags
and registry validation. Moving signature order and vocabulary resolution into
`_Inputs.parameters` kept the descriptor factory focused on assembling
metadata. All 33 paths retained their pre-merge execution, network, effect,
submission and argument contracts. The six changed Python files scored 10.00.
Ruff, ty and 208 focused tests passed, including six snapshots.

Both installed probes above exited zero using `build/context-final-controls`.
The wheel SHA-256 was
`66e2c91fb9b59b89084afcde6efeb17e0bbae7fd218bfb7899d569f1fa631521`. From the
filesystem root the installed console returned all 33 commands in 1,692 bytes
by default and 10,180 bytes with detail. The guide selector for `plan create`
returned just that command. The installed skill matched the source bytes and
both Episodic and Ghillie examples bound their smoke suites with JSON enabled.
The installed protocol probe verified paging and malformed input rejection with
closed stdin.

Both expansions emitted exactly 65,535 and 65,536 bytes with exit zero and
empty stderr. At 65,537 bytes each yielded exit 70, empty stdout and a 205-byte
`RESPONSE_TOO_LARGE` error. These are installed library and console checks.
Application execution remains outside this task.

## Review corrections after fae73df

Assessment 8122161786 identified incomplete effects, logical schema names
without field definitions, and missing hostile selector and Unicode cases.
Three regressions failed before repair. Report file delivery is a potential
local write (§13.4). Cancellation can terminate owned Jobs (§11.5), while
endpoint forwarding changes local state (§9). Submission alone cannot determine
cluster writes. The independent classification test now covers the complete set
of potential cluster writers.

Project a closed request schema from each descriptor. The shared response
schema lives beside the envelope encoder and appears once per expansion. Leave
the operation-specific result object open. This build cannot certify the
payload shapes of future operation handlers.

On the repaired working tree the following focused command passed 210 tests and
five snapshots. Ruff, ty and DF12 lint passed. All six changed Python files
scored 10.00 in CodeScene.

```sh
uv run --locked pytest -q tests/test_{agent_context,console_context,command_registry,protocol,protocol_channels}.py
```

Repeated both installed probes above using `build/context-review67`. Wheel
SHA-256 was `318656857a297e55ee3e50811e1ed8d2b4fbec6b7d0c137ac0eff7cfab547b66`.
The index and detail emitted 1,699 and 22,533 bytes for 33 commands. Both
passed the three wire sizes with a Unicode prefix including an astral
character. The installed skill still bound both consumer plans.

An independent host JSON Schema draft 2020-12 validator accepted all 33
installed request schemas and their parsed examples. Unknown fields and omitted
required arguments were rejected. The response schema accepted successful,
accepted and failed envelopes and rejected a changed version on each. This
external cross-check adds no project dependency.

Relative to `e8ad3f0` the integrated changes total 348 production Python lines,
591 test lines including snapshots and features, 89 guide and skill lines and
three configuration lines. Full and hosted gates for the repair remain to be
verified.

## Parent integration and lint repair

With parent `3c41e4b0b064c44b50a4ace05b35749331c14d22`, 527 tests passed before
repair. Nose found duplicated selector diagnostics and spelling flagged the
versioned wire key in the response schema. Consolidating the assertions applies
the same fixed-message and terminal checks to every selector failure. An exact
line exception preserves the envelope spelling.

`make duplication`, `make spelling`, Ruff, ty and 264 focused tests passed,
including six snapshots. CodeScene scored the console test module 10.00. Both
installed probes passed using `build/context-integrated67`. The wheel SHA-256
was `2b62ea4da04cd0a733997df22c567ee051a137e85c30ed8346e69ac564813bb5`. The 33
commands occupied 1,699 bytes by default and 22,533 with detail. Both consumer
skill examples and all six Unicode wire cases passed. Compared with the new
parent, test lines total 593 and configuration lines total five.

## Review of command continuation and local writes

On `9d35e6f085892ac3035a29282f0d5013742fc8ae`, 529 local tests passed.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52124075780) and
[CI](https://github.com/leynos/khufu/actions/runs/52124075819) passed on that
head. Assessment 8122965300 required continuation on the actual index and
independent local-write declarations. The lead approved 465 production and 730
test lines for these corrections. Integrate the shared writer at
`a03bd1b8ab83c28e9f542864fa329c8c8ffdd6be`. Restore the generated spelling file
from the parent and regenerate from the combined local rules.

Three new continuation tests failed before repair. They now follow the real
parser and shared page selector across both command views and inventories whose
application and profile IDs overlap. The selector budgets whole records and
binds the continuation to the complete revision. A separate test checks two
identical highest effects can differ in local writes. Preserve report delivery
as a local write with its delivery and paging controls.

The focused context, console, registry, bounds and protocol suites passed 305
cases and six snapshots. The wheel built under `build/context-page67` had
SHA-256 `34a9666a2767747e8ec60e86ef9e7b11b6cdc9cbf7aae771431b10d43ab55794`.
Outside the checkout with PYTHONPATH unset and closed stdin, the installed
console returned 20 then 13 commands in exact registry order. The index pages
occupied 1,287 and 830 bytes. Detail occupied 15,368 and 9,051 bytes. Both
second calls used the first returned cursor with the same selectors and
terminated without another cursor. Recheck integrated and hosted gates on the
new head.

## Exact context paging after review 8123223619

At `44bfc8bfe6a0295849e9de6e8d0cb28e5b5bf9ac` the local run passed 574 tests.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52125921027) and
[CI](https://github.com/leynos/khufu/actions/runs/52125920875) passed. The
older 1,692-byte measurement predates pagination. Integrate the shared protocol
at `4269b5d2174a6c2e10936d5a2f31e6be7f0a4639`. The lead approved 875 test lines
to cover the installed console and generated inventories required by the saved
testing review. The scoped comparison now contains 406 production Python lines
and 848 test lines.

Four final-profile cases originally failed at 65,535 and 65,536 bytes. Two
mixed-array cases also failed because moving to a new array added a phantom
comma. Count only the emitted value and separators. Exercise the actual context
handler and continuation in both the tests and installed probe. In each view, a
profile yielding 65,537 bytes on its own final page returns exit 70 and a
205-byte error with empty stdout. Both lower sizes succeed exactly. The
installed skill now explains how to follow the cursor.

The installed probe used `build/context-final67fix`, with SHA-256
`c2ad874a22e30677dcb5d28513c14bc10bd47354eadc2e210dc4e9e75b266953`. The first
index and detail pages held 20 commands each at 1,287 and 15,368 bytes. The
ordinary test suite now runs `test_installed_context`, which installs the wheel
and launches the isolated protocol probe. It checks the actual executable,
valid and invalid selections, consumer bindings and the file returned by the
skill command. A temporary always-missing skill outcome defeated
`test_skill_location`. Generated pagination tests recover all three arrays and
reject continuations across changed public inventories.

The following run passed 285 tests and five snapshots. The pinned duplicate
detector passed. The integrated gate and review results follow.

```sh
uv run --locked pytest tests/test_{agent_context,console_context,context_pages,installed_context}.py \
  tests/test_{bounds,page_identity,protocol,protocol_channels}.py -q --tb=short
```

## Candidate evidence for d5ce180

On 27 December 2026 the full candidate
`d5ce1804d02dbb8aaf267851a91b78f54346197d` targeted
`4269b5d2174a6c2e10936d5a2f31e6be7f0a4639`. Formatting, format checks,
typechecking, lint, workflow contracts, Markdown lint, spelling and Mermaid
validation passed. The test suite passed 602 tests and six snapshots. The audit
found no known vulnerabilities in audited dependencies and excluded the
unpublished local package. Both hosted checks passed on that head,
[CI](https://github.com/leynos/khufu/actions/runs/52127734014) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52127733981).

The installed executable returned 20 commands on each first page. The index
occupied 1,287 bytes and detail occupied 15,368 bytes. A separate probe used
the installed context handler and shared writer with in-memory streams. For
both views, the final profile pages of 65,535 and 65,536 bytes exited zero with
empty stderr. The 65,537-byte case exited 70 with empty stdout and a 205-byte
error. These sizes include the terminating newline.

The
[assessment](https://github.com/leynos/khufu/pull/67#issuecomment-8123614344)
confirmed the accounting, boundary tests and skill instructions. The
[saved checks](https://github.com/leynos/khufu/pull/67#issuecomment-8122078726)
reported nine passes, including all testing checks. The sole warning concerned
stale developer documentation. This revision records the missing progress and
gate evidence. Recheck that warning on the next head.

## Integration with 3721f17

Against `3721f17207433de1e0d7ef531eb7fc9ff9cf81a7`, keep the shared child
process capture and ten-second deadline for both the installed console and
isolated protocol fixtures. The focused run below passed 291 tests and five
snapshots. Ruff, ty, DF12 Pylint, Nose and Skylos passed. CodeScene scored the
three wheel test modules 10.00.

```sh
uv run --locked pytest tests/test_{agent_context,console_context,context_pages,installed_context}.py \
  tests/test_{bounds,page_identity,protocol,protocol_channels,protocol_wheel}.py -q --tb=short
```

The wheel in `build/context-3721f17.e28lAL` had SHA-256
`cddec6118c3760834708e137a0b6773383e8624d0436289e1723858dfe017bb4`. Both
installed probes above passed. Outside the checkout, follow the returned cursor
once for each console view, check a null terminal cursor and compare all 33
names with the installed descriptors. Both views returned 20 and 13 commands.
The first index and detail pages measured 1,287 and 15,368 bytes respectively.
The earlier 1,692-byte figure described the unpaged index. Both installed
handler probes with in-memory streams accepted 65,535 and 65,536 bytes. At
65,537 each returned exit 70, empty stdout and 205 bytes on stderr. The skill
matched the source and retained both consumer smoke plans.

The change against this parent uses 406 net Python implementation lines, 851
test and fixture lines and 115 skill and guide lines.

Integrating `0269781` into `9c6d539` produced `28ef66f`. The test gate passed
619 tests and six snapshots. The earlier claim that all nine gates passed was
incorrect. Local lint recorded C0302 in
`/tmp/lint-roadmap-1.4.4-roadmap-1.4.4-pr67-repair.out`.
[Hosted CI](https://github.com/leynos/khufu/actions/runs/52133300296) reported
the same failure. The protocol channel module contained 403 lines against the
400-line limit.

Naming the single-item page fixture and reusing the empty result reduced
`tests/test_protocol_channels.py` to 396 lines. Pylint 4.0.9 checked the entire
file with its ordinary rules enabled and scored 10.00. All 53 channel tests
passed. Ruff, ty, Nose and CodeScene passed on the repair. All nine local gates
passed after the repair with 619 tests and six snapshots. Logs are at
`/tmp/<target>-roadmap144-c0302.out`. Hosted checks are separate.

## Installed probe integration at 94dc4c9

The predecessor `58d885470cb1a1112582325ebe9d3d7a70253355` checks the probe's
ability to detect malformed streams, incorrect consumer bindings, incomplete
pages and classification errors. These controlled failures run alongside the
separate wheel installation and child processes.

At `94dc4c9dfad1b6d9f348f16171b2b1bd02f8cc98`, formatting, format checks,
typechecking, lint, tests, workflow contracts, audit, Markdown with spelling
and Mermaid validation passed. Local logs use
`/tmp/<target>-khufu-pr60-14-4-merge58d8854.out`. Both the ordinary test run
and the separate SlipCover run passed 629 tests and six snapshots. The local
`build/coverage.xml` recorded 4,363 of 4,494 lines covered across tracked
Python files, or 97.09%. The audit excluded the unpublished local package.

[CI](https://github.com/leynos/khufu/actions/runs/52135650554) confirmed the
test count, snapshots and coverage. The result was 0.90 percentage points below
the 97.99% baseline, within the one-point tolerance.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52135650472) also
passed. The spelling gate confirmed `typos.toml` was current. The narrow
wire-key rule is defined in `typos.local.toml` and is present in the generated
configuration.

## Module documentation review

Expand the three production and four test module descriptions to explain
descriptor projection, console composition, installed skill lifetime and the
verification boundaries. These edits change no command behaviour.

The focused command below passed 143 tests and one snapshot. Ruff, ty, DF12
Pylint, Nose, Skylos and Interrogate passed. CodeScene scored all seven changed
Python modules 10.00. Against `58d8854` the change uses 423 net Python
implementation lines, 868 test and fixture lines and 115 skill and guide lines.

```sh
uv run --locked pytest -q tests/test_{agent_context,console_context,context_pages,installed_context,protocol_wheel}.py
```

## Descriptor documentation and installed skill qualification

[Hosted CI](https://github.com/leynos/khufu/actions/runs/52137702225) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52137702182)
passed at `f3d287a4d06e30c8430eeb3de55fcd93444117fe`. Assessment 8125115496
identified that the installed check still accepted a changed file and a lost
JSON binding. Both defects were reproduced independently. The probe now
compares bytes after command exit and verifies all four parsed command paths
and complete argument maps. The descriptor module documents its consumers,
examples, controls and independent effect flags. Moving the two unchanged smoke
examples into `khufu.cli.examples` keeps the descriptor file at 397 lines.
Against `b6677b9`, production adds 443 lines and tests and fixtures add 875
lines.

Adding `tests/test_command_registry.py` to the focused command above passed 191
tests and two snapshots. Ruff, ty, Pylint, DF12 and Nose passed. The isolated
installation used staged tree `848dc7c759999e925aecee8d42e440f508f93f98` with
package subtree `84760298ba1f95aa06280772f3092fc46e6bd6e2` before this evidence
update. The wheel SHA-256 was
`cb8499153f46d06e3dfea9b816e4f527cef411795b84580e9a0a193feb02335e`. The source
and installed skill shared SHA-256
`ba2f6d6d78df08752cf810f70d6b6e121d9ebec87c1e9cf33e29d11a47716623`.

From outside the checkout with PYTHONPATH unset, the installed probe rejected
an extra newline in the installed copy. Removing `--json` from both smoke
examples in both temporary copies preserved byte equality and still failed the
binding check. Restoring both originals returned the check to green. These
parser witnesses execute neither consumer.

The integration of `04995fa` with `f3d287a` passed all nine local gates,
including 629 tests and six snapshots. The installed skill probe now compares
the bytes with the packaged source and verifies all four command bindings. The
altered content and missing binding controls failed as expected.

## Installed probe coverage repair

[CI 52140588713](https://github.com/leynos/khufu/actions/runs/52140588713)
passed 629 tests at `b8cb7cd7d355f5b3ac247897bbe548168fb6ac0d` but measured
96.96% coverage against a 97.99% baseline. The isolated script checked the
installed examples without exercising its verification logic in the test
process. Preserve that independent run and repeat the installed console checks
from the test process. Reject an identical copy outside the environment,
altered installed bytes and an invalid selection passed to the success reader.
Restore the temporary skill in a finally block and require its bindings again.

The lead approved 915 test and fixture lines for these controls. The measured
total is 907 against `b6677b9`. Ruff, ty, Pylint, DF12, Nose and CodeScene
passed. The focused run below passed 12 tests with the existing SlipCover
assertion rewriting warning. It covered 156 of 183 lines in the wheel probe.
The full project coverage result follows below.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml --out build/context-coverage.xml \
  -m pytest -n 2 -q tests/test_{installed_context,protocol_wheel}.py --tb=short
```

### Integrated verification at `6b0625a`

The tested revision was `6b0625a2a44ebb1d2a0ced82f7087c4973328326` with parent
`2314a3651bba4e7adbeba7359c6af06baf3df202`. Each command below exited zero. The
test target passed 629 tests and 6 snapshots. The audit excluded the
unpublished local package. Local gate logs are at
`/tmp/<target>-khufu144-2314a36.out`.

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

[Act Validation](https://github.com/leynos/khufu/actions/runs/52144255644) and
[CI](https://github.com/leynos/khufu/actions/runs/52144255652) passed on that
head. The hosted coverage run reported 629 passes, one warning and 97.82%
project coverage against a 97.99% baseline.

The separate local coverage run in `/tmp/coverage-khufu144-2314a36.out` passed
629 tests and six snapshots with a pytest assertion rewriting warning. The
installed executable checks and the installed handler's in-memory byte boundary
checks remain separate. The 97.09% result belongs to `94dc4c9`.

PR #65 has advanced since this integration. Recheck the landed base, head,
required checks and observability warning before merge. The implementation
assessment does not complete formal review.

### Observability review on PR #67

At `40fb478` with `6ad1a2f` staged, the warning correctly identifies a
limitation. The installed inspector has no private handler, so it retains no
diagnostic after an unexpected failure. Contest the proposed standard logger.
The design (§5.3, lines 301–305) requires the femtologging adapter. The separate
[adapter PR](https://github.com/leynos/khufu/pull/63) at `d58b9dd` uses
`FemtoStreamHandler.stderr()`. That worker would write onto the same channel as
the machine error envelope. An isolated CPython 3.14 probe with
`logging.getLogger("khufu.console").error(...)` likewise wrote a second line to
stderr. Neither destination provides private retention. Keep the optional
observer unset until the adapter supports a configured private destination with
pre-handler redaction and bounded shutdown. Do not invent a storage path.

Only a missing skill warrants `SKILL_UNAVAILABLE`. Other filesystem exceptions
such as permission errors cannot establish absence. Preserve exit 70 and the
fixed public message. The new console control forces a permission failure and
compares that envelope byte for byte with an explicitly observed dispatch. The
observer receives exactly `INTERNAL_ERROR`, `skill-path` and `operation`.
Injecting the proposed standard logger into the console invocation in memory
failed the control at the unexpected logging record assertion.

The lead approved up to 945 test and fixture lines and eight additional guide
lines. Against `6ad1a2f`, the totals are 936 test and fixture lines and 123
skill and guide lines. The focused run below passed 189 tests and one snapshot.
Ruff, ty, Pylint, DF12 and duplication checks passed. See the integrated
results below for the full gate evidence.

```sh
uv run --locked pytest -q tests/test_console_context.py tests/test_protocol_channels.py tests/test_bounds.py
```

### Skill access classification after `545e660`

The integrated revision `545e660a717f3fd2f34298c4b685f0fde31d1fd7` includes
parent `6ad1a2f7cd13da51b5b234561f46c5f3cda2f39f`. Local formatting, type
checking, lint, tests, workflow contracts, audit, Markdown and Mermaid checks
passed. The local suite passed 630 tests. The audit excluded the unpublished
project. Logs are at `/tmp/<target>-khufu-roadmap-1.4.4-merge.out`.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52150677049) and
[CI](https://github.com/leynos/khufu/actions/runs/52150677078) passed. CI
reported 630 passes, one warning, six snapshots and 97.83% coverage.

Review 8127235678 identified a blind spot in the permission control. Mocking
the resolver bypassed Python 3.14's suppression of filesystem errors in
`Path.is_file()`. A real self-referencing skill symlink produced `ELOOP` at
`stat()` but exit 4 at the console before the fix. Read the file mode with
`Path.stat()` and require a regular file. Missing files and directories still
return exit 4. A loop now returns exit 70 and the existing observer receives
only the fixed classification. A separate unprivileged probe temporarily
removed search permission on its own scratch directory, verified a real
`PermissionError`, checked the same safe exit 70 envelope and restored access.

The lead approved 950 test and fixture lines for these filesystem controls.
Against `6ad1a2f`, the revision adds 949 net test and fixture lines and 446
production Python lines. Ruff, ty, Pylint, DF12 and duplication checks passed.
The focused run below passed 135 tests including the installed checks.

```sh
uv run --locked pytest -q tests/test_{console_context,protocol_channels,installed_context}.py --tb=short
```

### Skill access repair verification

PR #67 head `9e7658deb464d2410e1293958cb42f59b11b749c` has local gate tree
`1ae849bc55fea29b2b47ba7b9192ff0921cab505` with predecessor
`6ad1a2f7cd13da51b5b234561f46c5f3cda2f39f`. All nine Make targets exited zero
in sequence. Logs are `/tmp/<target>-khufu144-skills.out` for `fmt`,
`check-fmt`, `typecheck`, `lint`, `test`, `test-workflow-contracts`, `audit`,
`markdownlint` and `nixie`. Pytest passed 631 tests and six snapshots in 83.60
seconds with one worker. The audit excluded the unpublished local package
`khufu-cli` 0.1.0.

GitHub merged that head into `67ba1171e385c014e21b6f6d1606c47e2b88c99a` for
both hosted runs. This newer predecessor includes additional Episodic tests. On
that merge, `5a74e4bd145fac95d4f0d693a3a7409ccf1fd63f`,
[CI](https://github.com/leynos/khufu/actions/runs/52152303487) reported 786
passes, six snapshots, one warning and 97.80% coverage. Its separate workflow
suite passed 84 cases.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52152303548) also
passed 786 tests and six snapshots. Refresh the observability warning and
repeat integration checks against the landed PR #65 revision.

### Review of the discovery and observability boundaries

Against parent `6ad1a2f`, the lead approved 630 production and 1,120 test
lines, including one private context paging module. Keep the public page shape
and the existing cursor revision. Use explicit collection names for record
costs and rendering. Inject the locator, retain the real symlink failure, and
prove that the two inspections do not write, contact a network or read a clock.
Repeat the installed, paging and console suites.

Production fault reporting depends on roadmap 1.3.3 and a configured private
handler. Until then the installed process has no approved diagnostic sink. Keep
that part of the observability review open. A test observer can prove the
bounded classification and channel isolation but cannot establish production
delivery.

The revision reuses the labelled entry and context page from PR #79 `f66980a`
without its later application details. The console still exposes the existing
context callable. Explicit locators let tests exercise a real symbolic link
loop and an injected permission failure. Both calls reach the locator. The test
observer receives exactly `INTERNAL_ERROR`, `skill-path` and `operation`.
Byte-identical stderr and empty stdout demonstrate channel isolation. Neither
fault class nor private paths go to a new destination. Recording separate
private categories remains dependent on 1.3.3.

Six new or revised controls failed before injection and passed afterwards. In a
separate process, injecting each of `os.write`, `socket.getaddrinfo` and
`time.monotonic` at dispatch triggered the guard for both commands. The guards
cover Python filesystem, socket and clock calls during the two queries. They do
not restrict the protocol's own stream writes.

```sh
.venv/bin/python -m pytest -q -s tests/test_{agent_context,context_pages,console_context,protocol_channels}.py \
    tests/test_{installed_context,import_boundaries}.py --tb=short
cs delta --staged 6ad1a2f
```

The focused suite passed 270 tests and one snapshot. A repeat isolated
installation from staged tree `e53f2c91abbca811c0d49a8360779a6a69f6bfa3` passed
the standalone protocol probe with wheel SHA-256
`bf28277e11b3aa2b78b511ef0804ca11c5d18e28fd965502332731870d2bf425`. The
corresponding logs are `/tmp/r67-focused.out`, `/tmp/r67-installed.out` and
`/tmp/r67-mutations.out`. Ruff, ty, Interrogate, Pylint, DF12, Nose, Ambrleaks,
Skylos and Vulture passed. CodeScene found no issues and scored the four
changed Python files 10.00. The delta totals 506 production Python lines, 27
packaged Markdown lines and 999 test and fixture lines.

### Shared-page review and current candidate evidence

CodeRabbit assessment `khufu-67-fe3212a-m1` reviewed PR #67 at head
`fe3212a8ad983fe705a30fd0c7796dd34e392054` against base
`6ad1a2f7cd13da51b5b234561f46c5f3cda2f39f` (plan blob
`36bd14710b27c63b0f0e0fd75bb4449d66df9abb`). It found no implementation defect
in the inspected EP-M1 scope and requested this evidence update. The assessment
confirmed that record charging delegates to shared page selection and cursors,
and the tests cover overlap, continuation, and the three wire boundaries in
both views. Hostile selector combinations are covered in console tests. The
installed executable probe checks an unknown selector; the malformed-option
probe is a protocol fixture, not an installed executable test.

The nine local gates passed against commit
`fe3212a8ad983fe705a30fd0c7796dd34e392054`, whose complete tree is
`b32f6bf118a4e7a4c4f499bac7263363b202c991`. PR head
`502f750f1c26c1db5ef2f3422e460f42b2845038` is a later documentation-only commit
that changes this ExecPlan; the review reports a distinct complete tree with
prefix `54ebfb4`. Its runtime, tests, and package trees match `fe3212a`, but
the complete trees do not. The pytest gate command was

```sh
PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1 python3 scripts/uv_gate.py run -- pytest -v -n 1
```

It passed 634 tests and six snapshots in 63.93 seconds. The nine logs are
`/tmp/<gate>-khufu-pr76-roadmap-1.4.4-b32f6bf.out` for `fmt`, `check-fmt`,
`typecheck`, `lint`, `test`, `test-workflow-contracts`, `audit`,
`markdownlint`, and `nixie`. All nine completed successfully; the audit found
no known vulnerabilities. Hosted checks on the later PR head
`502f750f1c26c1db5ef2f3422e460f42b2845038` were also successful:
[CI](https://github.com/leynos/khufu/actions/runs/52449624280) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52449624199).
Both tested synthetic merge `a49e0ea` of that head into `c29894f`; CI reported
789 tests, six snapshots, and 97.73% coverage. The checks do not qualify the
standalone head against the requested base, and the previous local Markdown
checks do not cover the new design-document edits in this revision.

The assessment did not run repository code, rebuild a wheel, reproduce local
gates, or verify its digest. The installed exact-byte probe used the installed
handler with in-memory streams, not the executable for those cases. A test
observer confirms bounded classification and channel isolation but not
production diagnostic delivery; that still depends on 1.3.3 and a configured
private handler. A separate real permission-denial probe is recorded above but
was not reproduced during this assessment.

At the latest live check, PR #65 remained open at head
`c29894f0fcdbf875060a5a463dcc57ac45ec67eb`, with its Act Validation and CI
checks successful. After #65 lands, restack and rerun integrated qualification
on the exact landed predecessor. Recheck pre-merge findings: developer
documentation, domain architecture, and observability warnings remain stale in
this record, and their details were not available to the assessment.

Revision note: this addendum records assessment `khufu-67-fe3212a-m1`,
exact-tree local gates, hosted synthetic-merge checks, and assessment limits.
The remaining work is integrated qualification after #65 lands and a refreshed
review of the outstanding warnings.

### Developer-documentation warning on PR head 502f750

The Developer Documentation pre-merge warning on head
`502f750f1c26c1db5ef2f3422e460f42b2845038` identified missing module roles in
§5.2, missing public-ID and cursor contracts in §10.5, the skill filesystem
error distinction, and the private diagnostic observer deferral. It also
reported that the record had incorrectly equated the prior gated tree with the
complete PR head. This update adds those design details and distinguishes the
exact gated commit `fe3212a` and tree
`b32f6bf118a4e7a4c4f499bac7263363b202c991` from the ExecPlan-only follow-up
`502f750`, whose complete tree is reported with prefix `54ebfb4`. The runtime,
test, and package trees are unchanged between those commits; the complete trees
differ. No ADR was changed. The documentation gates recorded above cover those
design changes.

This revision reconciles the opening status and tolerances with the review
record. The capability inventory describes command effects. Enforcement belongs
to the executing services. Delivery to a private diagnostic handler still
depends on the integration of task 1.3.3.

### Integrate the shared process helper

Integrate PR #65 at `516a057` into `f4478fe`. Retain both registry
documentation changes. Reuse the predecessor's bounded process capture for both
the isolated protocol child and the installed console. Exercise both paths with
the installed and source tests before repeating the nine gates. Recount the
unchanged tolerances against this parent.

The merge retained both console and isolated script invocation through the
shared capture helper. Against `516a057`, the net change comprises 497
production Python lines, 1,003 test and fixture lines and 131 guide and skill
lines. The 31 design and three roadmap lines are unchanged from `f4478fe`. The
merged descriptor module has 399 lines.

```sh
uv run --locked pytest -q tests/test_{console_context,protocol_channels,installed_context,protocol_wheel}.py
uv run --locked pytest -q tests/test_{command_registry,registry_validation}.py
uv run --locked pytest -q tests/test_installed_context.py tests/test_protocol_wheel.py::test_installed_protocol
```

Running the first two selections together passed 219 cases. The installed
context double lacked the module search path required for the helper import.
The separate wheel probe exceeded its 20-second timeout. After supplying the
interpreter path list to the double, both installed tests passed in 43.26
seconds. The latter took 14.80 seconds with its original timeout. Scoped Ruff
and ty checks passed. Repeat all nine gates on this integration.

The nine sequential gates passed with 865 tests, six snapshots and 145 boundary
cases. Logs use `/tmp/<gate>-khufu-roadmap-1.4.4-staged-543b60ac.out`.
Formatting the plan changed the staged tree `543b60ac` to the published tree
`9f8ccfa219b26f86e32c941ea39463c518ecc088`.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52518823359) and
[CI](https://github.com/leynos/khufu/actions/runs/52518823301) passed on
`90e6b98`. The earlier installed evidence remains scoped to its wheel.

### Integrate the repaired request observer

Merge #65 at `cfc12d1` into `00b9b9b`. Tree `8fac11ca` before this note
contains the reviewed parser and the invocation-level overflow observer. Repeat
the installed protocol and schema tests and all nine gates. Preserve the
original process deadlines, refusal outputs and schema snapshots. Do not
publish on unexpected schema drift. Repeat on the landed parent.

Both skill lookup fault cases still expected three observer arguments. The
merged suite failed those two assertions while the installed protocol and
schema cases passed. Use a counted ID factory and require its exact value in
the fourth argument. Preserve the byte-for-byte comparison of public output
with the unobserved call.

### Integrated candidate verification

The following sequential commands each exited 0 on the candidate with index tree
`9ba464147524c09567a504564ec332fb4d908570`. The test suite passed 898 cases
and six snapshots with one worker.

```sh
make fmt
make check-fmt
make typecheck
make lint
PYTEST_XDIST_WORKERS=1 make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

Formatting affected only documentation. The published tree was
`9ba464147524c09567a504564ec332fb4d908570` at
`9f32ede64628566c3edf56e4d13e42816f9caa2c`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52565103492) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52565103362)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.

### Review 6581315009 and the updated parent

The review asked for an imperative heading and a tested-example marker on the
new command fence in the users' guide. Both are added. No loader reads the
markers yet, as the guide's introduction states.
`tests/test_installed_context.py` and the console tests exercise the same
commands.

Its observability warning repeats the deferral recorded above and in design
§5.3. The installed command keeps its private observer unset until roadmap
1.3.3 supplies a configured private handler.

The parent now refuses folded command names for requests and help, and marks
task 1.4.3 complete. Neither needed a change to this branch's code.
