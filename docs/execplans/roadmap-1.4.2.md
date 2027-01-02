# 1.4.2. Deliver a single machine response per request

Status: IMPLEMENTED. Local integration passed. See PR #64 for hosted review.

## Purpose and conformance basis

An automation client must distinguish a rejected command from an accepted job
without scraping terminal text. Pipe an invalid request into the installed
parser boundary and expect exit 2, empty stdout and one safe JSON error on
stderr. A successful result uses only stdout. Roadmap 1.4.2 depends on 1.4.1.
Follow Khufu design sections 5.1–5.3 and 10.1–10.4, especially table 4, ADR
0001 and the fixed substrate in ADR 0002. Preserve all accepted decisions.

## Context and orientation

Base roadmap-1.4.2 on roadmap-1.4.1 at
`eb9badedfc7e02fc79561023271a3f44400add8d`. Recheck the parent before
publication. Read AGENTS.md, docs/contents.md, docs/repository-layout.md,
docs/developers-guide.md, docs/users-guide.md and the 1.4.1 ExecPlan. In
khufu/cli/registry.py, build_app constructs Cyclopts commands from
khufu/cli/descriptors.py. parse_request suppresses automatic printing and
exits. It returns a bound Request or raises. The registry includes json and
no_input and has examples for both proving grounds. No service yet executes
their plans. Reuse this parser and leave command execution with later tasks.

## Constraints and non-goals

Keep library callers independent of global streams. No cluster access, workflow
simulation in production, new engine, user prompt, logging callback, terminal
dependency or runtime dependency. Preserve existing help behaviour separately
from invalid input. Do not claim a working deployment command or install a
placeholder that reports successful operations. Leave pagination, byte budgets
and summary truncation to 1.4.3, introspection to 1.4.4 and application
discovery to 1.5.1. Preserve cursor and truncation fields now.

## Proof sketch and verification plan

Model an invocation as argv, output terminal state and one application outcome.
Assume writable streams and a caller that returns data without writing
directly. Represent an outcome as either success (including submission) or a
classified error. The renderer must choose one channel, one document and one
exit. Build complete JSON before any write. Therefore serialization failure can
still select a safe internal error without leaving a partial success. An
operating system write failure cannot promise delivery. Never retry by
appending a second document.

Establish three properties. First, a closed mapping assigns every category one
table 4 exit, independently checked against literal expected values. Second,
parsing failure cannot call an operation. Disable Cyclopts printing and exit
handling before parsing, and discard raw exception strings and unknown inputs.
Third, decoding the selected stream produces exactly one versioned object of
the appropriate shape. Validate emitted bytes against independent schema
expectations, with negative controls for extra properties, wrong status,
omitted fields and wrongly typed values. Finite enumeration and Hypothesis
suffice. No solver or Rust packaging change is justified.

## EP-M1. Implement and verify the protocol boundary

First add failing tests under tests/ for a missing boundary and record the
failure. Add version 1.0 envelope definitions in khufu/schemas and a pure
classification and serialization path. Success records command, request and
applicable job and environment identities, result, artefacts, warnings,
truncated and next_cursor. Distinguish accepted from succeeded. Errors carry
code, field, safe received value, allowed set, retryable and message, with
applicable job, step and safe suggested argv. Reject non-finite numbers. Cover
exit 0 and errors 2 through 10, 70 and 130 with their exact meanings from table
4. In particular distinguish interrupted work from client SIGINT.

In khufu/cli implement the stream boundary around the generated parser. Use
explicit JSON or non-terminal stdout to select machine mode even when parsing
fails. Use static summaries on human stdout and human progress on stderr. Keep
machine output free of prompts, colour, incidental diagnostics and child text.
Preserve the parser's no-print and no-exit arguments. Handle known input errors
separately from internal defects. Share a typed
`khufu.cli.protocol.invoke(argv, operation, *, stdout, stderr) -> int` boundary
with 1.4.4. The operation takes a registry Request and returns a typed success
or failure. Only the CLI renders the outcome. Keep payload schema versions
independent of envelope version 1.0. Omit inapplicable job and environment
identifiers. Exercise accepted as a schema variant only. Do not simulate jobs.
Pass parsed requests to a recording operation in tests. Document the reusable
entry point and limits in the developer and user guides.

Exercise pytest, pytest-bdd and focused syrupy snapshots for success,
submission and failure, coupled with semantic assertions. Generate malformed
argv by inserting a guaranteed unknown flag into valid root and nested
requests, including Unicode, control characters, empty values and generated
credential canaries. Cover missing commands, missing option values, invalid
enums, explicit JSON on a terminal and implicit JSON through pipes. Require
exit 2 for invalid input and zero operation calls. Reject raw and decoded
canaries without echoing them in a failure. Require the exact other stream to
be empty. Check the pure taxonomy separately, including worker interruption
(10) and client SIGINT (130). Include arbitrary token sequences alongside the
guaranteed-invalid flag strategy. For unrestricted inputs distinguish
legitimate commands and help from parser errors. Cover help, version flags,
mixed terminal states and explicit JSON after an invalid token. Never print
Cyclopts help into a machine error. Inspect the pre-serialization record for
canaries. Non-finite or unsupported internal values must select exit 70 and a
single safe stderr error with no partial stdout. Use a real child interpreter
with closed stdin, captured pipes and a deadline to expose unexpected prompts,
exits and ANSI bytes.

Temporarily enable Cyclopts error printing in the actual parser and require the
bad-argv test to fail for extra output. Separately omit a required envelope
field and require schema rejection. Restore only these edits and repeat green.
Check positive parser calls for both registry examples
`plan create --app episodic --suite smoke --json` and the Ghillie equivalent.
Record the application, suite and JSON binding before returning a test result.
This qualifies installed parser bindings only. No live consumer acceptance
follows.

## Concrete steps and acceptance

Use the managed environment, clean Git environment and CPython 3.14. The
designated gate runner logs each command separately with pipefail and tee. Run
the focused command before and after each change. Run the remaining commands
sequentially from the worktree root at milestone completion.

```sh
export UV_PYTHON=3.14
uv run --locked pytest -q tests/test_protocol*.py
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
uv build --wheel --out-dir build/protocol-wheel
sha256sum build/protocol-wheel/*.whl
uv venv --python 3.14 build/protocol-wheel/.venv
UV_PROJECT_ENVIRONMENT=build/protocol-wheel/.venv uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python build/protocol-wheel/.venv/bin/python build/protocol-wheel/*.whl
build/protocol-wheel/.venv/bin/python -I tests/protocol_wheel.py
```

Create tests/protocol_wheel.py as a standard-library verification harness
following docs/scripting-standards.md. Verify installed package origin, absence
of espresso, both bindings and malformed input through the same boundary. Fail
unless all three observations occur. Record the exact parent, candidate,
digest, commands, results and negative controls. Require all gates to pass and
the hostile cases to reach their assertions before ticking the roadmap. Include
the plan and evidence in a PR targeting roadmap-1.4.1.

## Tolerances, risks and recovery

Measure with `git diff --numstat origin/roadmap-1.4.1` after staging. The
registry precedent uses two implementation modules and a test module. Allow
1520 net code and test lines including the wheel harness and fixtures, 90 guide
and roadmap lines excluding this plan, no configuration changes and at most 400
lines per code file. Reassess before expanding. A schema validator dependency
requires checking the lock and recording a separate rationale. If a parser
exception escapes, minimize the input without preserving sensitive values and
add a regression before repair. If a parent changes, integrate it without
rewriting published history and repeat the gates. Use fresh owned wheel output
on retries. Revert this increment in dependency order if needed. No persistent
or cluster state needs reversal.

## Progress

- [x] 27 December 2026. Reconciled the registry and Wyvern findings.
- [x] Review and revise the plan under the marathon mandate.
- [x] Commit the approved checkpoint at ee0314a.
- [x] Implement EP-M1 and verify the installed parser boundary.
- [x] Complete repository gates with 310 tests on the initial registry.
- [x] Verified the integrated registry with 332 tests and full local gates at
      `30e89bac5b69ddc8d7eb67e4c278c537b13bccea` against `6a36275`.
      Hosted Actions 52114893789 and 52114893782 passed.
- [x] Repaired four review findings and verified the isolated wheel.
- [x] Local gates passed with 349 tests on the repaired protocol at
      `80ac8ccfd089f8d2665e3c3df1ebea14feb86964`.
- [x] Verified the installed wheel after integrating the registry signature
      repair from `eb9bade`.
- [x] Local gates with 350 tests and hosted runs 52117874987 and 52117874964
      passed at `fd8dc487d5ff0884977f04ea08e9eb28a5c0643b` against `eb9bade`.
- [x] Reproduced review 8121944982 and verified the corrected installed wheel.
- [x] Local gates with 358 tests and hosted runs 52120427536 and 52120427542
      passed at `53ff379448f69494047a4cf6f2db5cba75598e47`.

- [x] Integrated candidate `8e02c9378c5056256c3977bcc4efb94be4abce2d` with
      parent `1803e94ea5d6a91a48cadad21db3b39250fbcc61` passed the local
      gate sequence above with 394 tests. Hosted runs 52124316693 and
      52124316799 passed for this revision.
- [x] Help-path JSON switches at `68cfecc731beb00a10df0f8c0b91c11ac6ac066b`
      passed the local gates with 413 tests and hosted runs 52125818774 and
      52125818764. The installed probe and switch controls are recorded below.
- [x] On parent `ad787c39ebb2a7177c1e2e96fe0c36998b838d37`, candidate
      `4f0f1c61f16b3247a51009c5a0765bf5c2116097` passed the local sequence
      after repairing Pylint C0209. Each of `make fmt`, `make check-fmt`,
      `make typecheck`, `make lint`, `make test` (417 tests, four snapshots),
      `make test-workflow-contracts`, `make audit`, `make markdownlint` and
      `make nixie` exited zero. Audit excluded the unpublished local project.
      Hosted runs 52130785482 and 52130785497 passed. Assessment 8123976248
      requested this evidence in the plan.
- [x] On parent `9975a289c31a59c9c6390eb671b05cab603285fc`, candidate
      `5296c574219fa1eda7dbb733cdd233e7a2ba6361` passed `make check-fmt`,
      `make markdownlint`, `make nixie`, `make lint`, `make typecheck`,
      `make test` (762 tests, four snapshots), `make test-workflow-contracts`
      and `make audit`. No hosted check has run on this candidate, because
      hosted checks start once PR #62 lands and this PR targets `main`. The
      installed wheel probe has not been repeated on the landed stack, so no
      current wheel digest is recorded.
- [x] Repaired review 6588660558, which reviewed that candidate.
- [ ] Repeat the wheel probe and hosted checks on the landed stack.
- [ ] Obtain formal review and verify the landing candidate.

## Surprises & discoveries

The existing parser already suppresses Cyclopts printing and exits. Preserve
that boundary and prove suppression with a failure-inducing control.

## Decision log

Keep the output boundary callable before service handlers exist. Exercise the
generated parser with test operations and never manufacture a production plan.

## Outcomes & retrospective

The initial focused run failed to import khufu.cli.protocol. Enabling Cyclopts
printing defeated four cases with unsolicited terminal output. Removing
schema_version defeated all seven input cases. After restoring both edits, 27
focused tests and three snapshots passed. Focused Ruff and ty checks passed.
The CPython 3.14.7 candidate from the working tree above ee0314a produced wheel
SHA-256 `e0bd6dda6778b701fab122e44471ad0a9619cc84e98b2b949032abd54b16db1d`. The
isolated harness printed both consumer smoke bindings and confirmed invalid
input rejection. This checks parser bindings only.

A second child process exercised real streams with closed stdin. It exited 2,
wrote zero stdout bytes and returned one INVALID_ARGUMENTS error on stderr.

```sh
timeout 10 build/protocol-wheel/.venv/bin/python -I -c '
import sys
from khufu.cli.protocol import invoke
sys.exit(invoke(["plan", "create", "--unknown"], lambda r: None, stdout=sys.stdout, stderr=sys.stderr))
' </dev/null
```

## Revision note

Initial draft incorporates Wyvern recommendations on the channel matrix,
malformed argv, negative controls and installed consumer examples.

Expert review clarified ADR 0002, the shared operation signature, optional
identities, schema version separation and the distinction between accepted data
and job execution. It also broadened the parser, terminal, redaction and
serialization failure controls.

The initial 310 tests and local gates passed. The integrated spelling check
then flagged the wire key in the tracked serializer and two snapshots. Preserve
the exact section 10.2 spelling with three line-specific exceptions. Allow
these configuration changes and the generated spelling configuration without
changing the vocabulary or the dependency set.

Integrate the revised example and package validation from #62 at 6a36275.
Measure the scoped changes against that parent. Recheck the parser bindings and
closed-input child against a fresh installation before publication.

The integrated wheel in `build/protocol-integrated` has SHA-256
`77347d8aca49911fd2eef1a34e5092f87343c5d19416a298ffc26b56e96d9cf4`. After a
locked runtime sync and reinstall, the isolated harness with closed stdin
reported both smoke bindings and invalid input rejection (exit 0).

Review 8121426579 requires ordinary exception containment, generated leaf help,
strict outer record validation and independent schema controls for successful
and accepted responses. The revised total of 882 code and test lines fits the
original 900. Extend the spelling exceptions with five exact lines for the wire
fields and the console keyword. Keep the guide budget unchanged. Validate
before serialization, including the human path. Preserve the operation API and
the separate interrupt classification.

Before repair 15 new cases failed. All 44 focused cases and three snapshots
then passed. The two success witnesses compare each field including JSON types.
Deleting any field, changing the status, adding an extra field or substituting
zero for false was detected. Ruff, ty and pinned duplication passed. CodeScene
scored all four changed Python files 10.00.

The isolated wheel under `build/protocol-match` has SHA-256
`e7ab091758aec78b1a078042755609361a59b6c1301714ce4009367f4d84561b`. With closed
stdin the installed harness confirmed both consumer bindings and invalid input
rejection. A second isolated child requested `plan create --help` and returned
one JSON document with the suite option and smoke choice, no escape sequence
and empty stderr.

The integrated wheel in `build/protocol-parent-80ac8cc` has SHA-256
`329f3df49548ce0299e5d1654277c283a57deea33c60863adc4abffc651c78f8`. With the
signature repair from `eb9bade`, the locked runtime installation passed the
closed-input probe for Episodic and Ghillie smoke bindings and invalid input
rejection. The separate help child returned JSON with the suite option and
smoke choice, no terminal decoration and empty stderr.

Review 8121944982 requires repeatable real pipe checks, malformed vectors
starting with complete commands, and direct inspection of the record reaching
JSON serialization. Increase the code and test allowance from 900 to 1050 lines
to include the isolated child, input controls and parser regressions. The delta
against `eb9bade` is 965 net Python lines and 61 fixture lines. The registry
now signals missing operations with a specific subtype so that unexpected
binding faults remain internal errors. Only the prefix before the first `--`
selects flags. The parser receives the complete vector.

Six regressions failed before the repair. All 52 focused tests and three
snapshots then passed. Ruff and ty passed and CodeScene scored all five changed
Python files 10.00. The wheel built using the commands above under
`build/protocol-delimiter` has SHA-256
`155c3f2f5c1ea2f79f168ceb79335b67c66e79f0c66e2c1a9aa9806c349987dc`. The
isolated harness verified both smoke bindings and launched two children with
closed stdin and ten-second deadlines. The invalid option returned 2 with one
safe diagnostic on stderr. Leaf help returned 0 with generated suite choices on
stdout. Neither child invoked an operation.

The integrated repair passed the full local gates with 358 tests and four
snapshots. The first run exceeded a Hypothesis deadline while creating a
temporary import tree. A private runtime temporary directory and
`make test PYTEST_XDIST_WORKERS=1` passed with unchanged assertions and
deadlines.

Review 8122322398 identified a gap in the independent error witness. A mutation
from JSON `false` to `0` escaped the Python equality comparison. The new
negative control failed before repair. Compare canonical JSON to retain type
distinctions and check a second emitted error with every optional field
populated against an independent literal. The additional test increases the
allowance from 1050 to 1080 lines. The delta against `eb9bade` is 1011 net
Python lines and 61 fixture lines. All 54 focused tests and three snapshots
passed. Ruff and ty passed and CodeScene scored the test file 10.00. The
runtime and installed wheel code are unchanged.

## Pre-merge review at `d109357`

The original terminal tests did not distinguish a plain failure from JSON. Add
exact invalid-input and operation-failure messages, explicit JSON assignment
and every exit category. Generate outer wire types in a separate test module to
keep each file under 400 lines. This exposed an unhashable status reaching the
set membership test. Require string status before that lookup. Budget 1300 net
code and fixture lines for the observer, generated properties and negative
controls. The measured total is 1219 net Python lines plus 61 fixture lines
against `eb9bade`.

Keep the invocation signature and allow callers to bind the operation,
request-ID factory and an optional diagnostic observer together. The generated
app is constructed once per binding, with no constructor argument for an
alternative parser. Help and parsing receive the same app. The observer gets a
fixed error code, canonical command and failure stage. Forwarding raw
exceptions or using exception logging could expose messages or traceback data
before redaction. Observer failures leave the public response intact. The
independent canary control still observes the JSON serialization boundary.

Both request-ID cases failed before introducing the binding. All 83 focused
tests and three snapshots passed after repair. In isolated memory, substituting
JSON for the terminal message, ignoring flag assignments, disabling fault
reporting and bypassing individual failure-field checks each failed its
corresponding witness. All 14 mutations were detected. Ruff, ty, the pinned
DF12 rules and Vulture passed. CodeScene scored the five changed files 10.00.
The wheel probe above using `build/protocol-premerge` confirmed both consumer
bindings, invalid input and generated help on closed stdin. The SHA-256 was
`c478d9575aa961b14b3443638313df137a3686cd22b56736fcea1c8d29e55798`.

## Assigned help switches after review 8122954622

Integrate parent `4ecb884b101a13bb13236b3e0ddcaeab3a11e239` and use the
Cyclopts boolean converter for help controls and terminal JSON selection.
Reject repeated and malformed controls before dispatch. Preserve the literal
option boundary. A valid false assignment keeps human terminal output while
pipes always receive JSON. Invalid JSON switches select machine diagnostics.
Increase the code and fixture allowance to 1400 lines for these controls and
regressions. The delta is 1319 net Python lines and 61 fixture lines.

Ten cases failed before repair. The focused command above passed all 98 tests
with three snapshots. Ruff, ty, DF12 lint, Vulture and CodeScene passed. Both
changed modules scored 10.00. The installed probe under
`build/protocol-help-flags` passed with wheel SHA-256
`2a93ddd3a56fb0ccd12fd00bdc435294f27b1f28b5a6427e60ba1c9535c2efca`. Run the
following command separately for each switch vector on a pipe with closed stdin.

```sh
build/protocol-help-flags/.venv/bin/python -I tests/protocol_wheel.py --child doctor --help --json=true </dev/null
```

With a ten-second child deadline both `--json=true` and `--json=false` gave
exit 0, generated help on stdout and empty stderr. Both `--json=maybe` and
`--json --json` returned exit 2 with only an input error on stderr.

## Pre-merge controls on parent ad787c3

Exercise two ordinary `doctor` calls without an injected identifier factory. In
separate Python processes, substitute an empty string and a constant
`req_0123456789abcdef` in the loaded protocol module before running
`tests/test_protocol.py::test_default_request_id`. The first mutant failed the
format assertion and the second failed the freshness assertion. These controls
check individual calls without promising global uniqueness.

The schema controls now check the real missing-command response before
corrupting copies. An explicit accepted example prevents the arbitrary-token
property from passing on universal rejection. The focused protocol run passed
99 tests and three snapshots. Ruff, ty, DF12 Pylint, Nose and Skylos passed.
CodeScene scored the test module 10.00.

The manual probe in the developers' guide passed in
`build/protocol-wheel.o9Fqep` with wheel SHA-256
`d3318fb0544629f635e6851f5e1fdaf807cf61d48d2a3d422dc11b5ea369802e`. It checked
both consumer bindings, help and invalid input through isolated imports. Against
`ad787c39ebb2a7177c1e2e96fe0c36998b838d37`, the task uses 1398 net code and
fixture lines and 67 guide and roadmap lines.

## Module documentation and generated routing checks

At `d0d87c9`, 414 tests and hosted runs 52127379902 and 52127379922 passed. The
pre-merge review identified terse module descriptions and three remaining input
families covered only by fixed examples. Before implementation, allow 1520 net
code and fixture lines against `ad787c3`, up from 1400. The current 1398 lines
leave two spare. Reserve 122 for seven expanded module descriptions and
generated delimiter, repeated control and Boolean conversion checks. Move the
default request identifier check beside the other wire properties to keep each
module below 400 lines. Preserve the existing fixed examples.

Each module now states its role at the parser, wire or verification boundary.
The literal property checks exact identifiers and terminal routing after the
delimiter. The control sequence oracle compares unique names with argument
count and uses Cyclopts Boolean conversion for assignments. On terminals, the
assignment property checks the resulting help format. Retain the fixed tables,
including flags on both sides of help.

Three separate in-memory mutations ignored the delimiter, accepted duplicates
and forced JSON respectively. Each new property failed its corresponding
control with exit 1. After restoration, all 102 focused tests and three
snapshots passed. Ruff, ty, DF12 Pylint and Nose passed. CodeScene scored all
seven changed modules 10.00. The measured total against `ad787c3` is 1458 net
Python lines and 61 fixture lines, or 1519 of 1520.

### Integrated wheel verification

For `737981561cf3a5ed87431f1c8e56bf1b8fb556dd` on `ad787c3`, the fresh wheel
SHA-256 was `8c206de6abdcb04c08274d526308b5bf15d94be8b529184307b0b80fe1868aa1`.
The isolated interpreter imported the installed protocol from site-packages.
The probe passed both consumer smoke bindings, invalid input and generated
help. Assigned true and false help switches each exited zero with empty stderr.
An invalid assignment and a repeated switch each exited two with empty stdout.
The worktree remained clean. With `root` set to the checkout and `out` to an
empty private directory, the following sequence succeeded.

```sh
uv build --wheel --out-dir "$out"
sha256sum "$out"/*.whl
uv venv --python 3.14 "$out/.venv"
UV_PROJECT_ENVIRONMENT="$out/.venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$out/.venv/bin/python" "$out"/*.whl
unset PYTHONPATH
cd /
timeout 15 "$out/.venv/bin/python" -I "$root/tests/protocol_wheel.py" </dev/null
```

### Registry integration at d29b286

PR #64 candidate `d29b286ab8bc8fd2f079c8e94c57e5715a608e86` integrated parent
`9ffba4872c81f6a962b3e1796c8e3b015415e2c8`. The reported local gate sequence
passed with 559 tests, workflow contracts, audit, Markdown and Mermaid checks.
The audit excluded the unpublished local project. Hosted act-validation run
52144098581 and lint-test run 52144098591 both passed.

To resolve review 8126153188, repeat the isolated sequence above with a fresh
`build/protocol-wheel-d29b286` output directory. The clean candidate produced
`khufu_cli-0.1.0-py3-none-any.whl` with SHA-256
`8c206de6abdcb04c08274d526308b5bf15d94be8b529184307b0b80fe1868aa1`. This
independently rebuilt wheel matches the previous digest. The new CPython 3.14.7
environment used the integrated lock. From outside the checkout, the isolated
interpreter loaded the protocol from site-packages. The probe exited zero with
closed stdin, verified both Episodic and Ghillie smoke parser bindings,
rejected invalid input and verified generated help. These checks do not qualify
live applications. The worktree remained clean until this evidence update.

### Help after arguments on PR #64

Review 5066767670 exposed a path lookup that included operands. At `88bcf41`
the new controls produced five failures, including partial plan input in both
output modes and duplicate help switches. Resolve the registered prefix first.
For arguments preceding help, reuse the registry's generated Cyclopts leaf with
required names cleared. Missing operation inputs are allowed, while a supplied
flag still needs its value. Catching a missing argument alone could hide
unknown flags and invalid choices. Only global controls can follow help. The
original app still renders help and binds ordinary requests. After the
delimiter, a help spelling remains a literal identifier.

Raise the approved code and fixture allowance to 1610 lines to cover the
generated partial binding, channel controls and installed probes. The measured
delta against `9ffba48` is 1573 net lines. The focused protocol and registry
suite passed 179 tests including four snapshots. Ruff, ty, Pylint, DF12 and
duplication checks passed. See the integrated results below.

The isolated sequence above on staged tree
`b0260dc2f3f86e381cb7fdffb196d4740ad7c279` produced wheel SHA-256
`8d4ebe52fb78a04a73a815c9c458675009a58d8cb88277df9c6f2d81574f92c7`. The probe
exited zero and verified both consumer smoke bindings, rejection of invalid
input, and help for `app get episodic -h` and
`plan create --app ghillie --help` without dispatch. An additional isolated
`app get episodic --help` check confirmed the identifier stayed out of usage
and the operation received no calls. This evidence covers parser behaviour.

### CodeScene repair on PR #64

The comparison of `9ffba48` with `3cb656f` flagged complexity 12 for
`_help_path` and 10 for `_pipes`. Separate control recognition and switch
position validation from the existing registered-prefix lookup. Keep the
delimiter, assigned controls, rejected suffixes and partial binding rules
unchanged. Check Episodic help in its own child assertion and retain the
Ghillie check and invalid-input stream assertions.

The protocol and registry selection passed 179 tests and four snapshots. Ruff
and ty passed. Repeat with the current staged candidate using the following
commands. The staged comparison takes one base because the index provides the
other endpoint.

```sh
uv run --locked pytest -q tests/test_protocol*.py tests/test_command_registry.py tests/test_registry_validation.py
cs check khufu/cli/protocol.py tests/protocol_wheel.py
cs delta --staged --error-on-warnings 9ffba48
```

Both files scored 10.00. The staged delta reported no new issues. The code and
fixture delta is 1,609 net lines against `9ffba48`, within the existing
1,610-line allowance. The isolated wheel sequence above on source tree
`063b3e84d68d253a6b55eb881fe308df886e04cf` produced wheel SHA-256
`e48f7a8d4ae97485f5a8470a536c80e0aa4eb2c6edc2c1e14f0f18b51bf36c91`. The
closed-input probe exited zero outside the checkout for both consumer bindings,
invalid input and generated help. See the integrated results below.

### Integrated gate results on 27 December 2026

PR #64 head `f4fe5fa0460a599618f0d446cf7076a70ce7b8e1` has tree
`4b449f8726607a327dd73d0b66684e1645d7f7c8`. The local run began on
`8501427d23e877efa2c3caebae3edb57db4fa9af`. Only paragraph wrapping in this
plan changed between that tree and the commit. The logs are in
`/tmp/<target>-khufu-roadmap-1.4.2-8501427.out`.

All nine commands exited zero in sequence.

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

Pytest passed 572 tests in 33.57 seconds and four snapshots. The audit excluded
the unpublished local package `khufu-cli` 0.1.0.

[CI](https://github.com/leynos/khufu/actions/runs/52150169801) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52150169781)
passed on merge `c9c845034f1b4a4c8bb46f8c8483d098b4291242` with 572 tests and
84 workflow cases across the two runs. GitHub used base
`17599a7d9d2860f1c892385efd755b874f132266`. The current base
`9ffba4872c81f6a962b3e1796c8e3b015415e2c8` differs only in the 1.4.1 plan.
Refresh the developer documentation and domain architecture warnings and verify
the actual landing candidate after formal review.

## Collected child-process checks on 29 December 2026

The review of `91abde7` found a gap. The installed-wheel probe checked real
pipes manually, but ordinary pytest did not run that probe. The approved
amendment allows 75 net test lines and 30 plan lines. It also refreshes the
developer guide's account of implemented and planned boundaries.

Share the existing isolated Python runner, closed standard input, ten-second
deadline and bounded test vectors between the wheel probe and the collected
tests. The wheel probe retains its installation check. The new tests select the
checkout explicitly and invoke the real protocol with the same test binding.
They exercise generated help, rejected input and both consumer requests. They
introduce no application entry point.

```sh
.venv/bin/python -m pytest -q tests/test_protocol*.py --tb=short
```

All 119 cases and three snapshots passed, including four child-process cases.
In a disposable copy, redirecting diagnostics to stdout failed only the
invalid-input channel assertion. Returning an empty result from the binding
failed both consumer assertions. Restoring the harness passed all four cases.
Scoped Ruff and ty passed. The two test files use 75 net additional lines. The
installed-wheel check remains separate from this source evidence.

The separate isolated probe on tree `9e9430fd` passed both consumer bindings,
invalid input and help with closed stdin. The wheel SHA-256 was
`e48f7a8d4ae97485f5a8470a536c80e0aa4eb2c6edc2c1e14f0f18b51bf36c91`. All nine
gates passed with 576 tests before integrating parent `17599a7`.

### Coverage and timeout control on 29 December 2026

Hosted run 52497854233 on `d67b20e` passed the tests and measured 96.94%
coverage against a 96.99% floor. The approved repair allows 65 additional test
lines and 25 plan lines. Importing the manual wheel probe from the collected
test also instrumented its unused installation checks. Separate the
standard-library runner into `tests/protocol_child.py`. The installed probe
retains its origin check and imports the helper from its own directory.

In a private checkout with SlipCover 1.1.0, run the focused check as follows.

```sh
python -m slipcover --branch --xml --out ../final.xml -m pytest -q -n 1 tests/test_protocol_process.py
```

The previous wheel module measured 36.47% line coverage. All five cases now
pass. The runner and collected test module each measured 100% line and branch
coverage with one pytest import rewrite warning. The new case checks that a
sleeping child is reaped on a short deadline. Omitting the wait after kill left
the status unset and failed the assertion before event loop shutdown. The
isolated wheel above passed both bindings, input and help again. This focused
measurement leaves the hosted project coverage decision open.

### Integrated protocol qualification on 29 December 2026

At `2bdb6bbc9a0d246c99e8bfbf2b9a3544a2766a84` on
`17599a7d9d2860f1c892385efd755b874f132266`, all nine local gates passed with
577 tests and four snapshots. Hosted runs 52499098953 and 52499098922 passed. A
fresh CPython 3.14 installation following the developer guide reproduced wheel
SHA-256 `e48f7a8d4ae97485f5a8470a536c80e0aa4eb2c6edc2c1e14f0f18b51bf36c91`. The
isolated probe passed both consumer bindings, rejected invalid input and
verified generated help with closed stdin.

The operation callable belongs to the CLI adapter. It translates application
outcomes into envelope records. Application services must not import it.
Expected parse errors are classified in `_dispatch`. Unexpected ordinary errors
from parser construction, operations and rendering need the same bounded
internal response. The private observer receives the stage and canonical
command only alongside the fixed code. It may fail independently. Never expose
exception text or write an additional response.

### Registry integration qualification

The merge at `01ab14878acce1f3a634dc9d0f5b6f2e1721baf2` integrated `f311f84`
and preserved the single response boundary. On tree
`d056c02d70fb6df7463195389a4af3645fc335d0` all nine gates passed, including 648
tests, four snapshots and 145 boundary checks. The audit excludes the
unpublished local project. CodeScene found no issues against this parent. Both
[hosted tests](https://github.com/leynos/khufu/actions/runs/52511470410) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/52511470438)
passed. Repeat qualification against the landed registry.

### Review 6547036306. Match parser help and correlate faults

The parser accepts command case variants that the literal help lookup rejects.
Resolve command tokens with the generated Cyclopts application before
validating supplied help arguments. Preserve option values, delimiter
semantics, canonical help names and closed input diagnostics. Do not execute an
operation for help. Keep one registry and the same public wire schema. Use
scoped mock replacement and document the public parameters and private helpers
identified in the six review threads.

The operation callback belongs to the CLI. Keep wire fields outside application
services and document this dependency direction. Allocate and validate an
opaque identifier before the operation. Reuse it for successful rendering and
correlate internal faults through the injected observer. Keep the public
failure envelope stable. Never forward raw arguments, exception names or
messages. An invalid identifier must not reach the observer or operation.
Observer failure must preserve the primary failure. Explain where the observer
is bound and the absence of persistence without that binding.

Allow 330 additional net code and fixture lines and 50 guide lines against
`1afad43`. Preserve file limits. Run
`uv run --locked pytest -q tests/test_protocol*.py` before and after repair.
Compare mixed-case group and leaf help to canonical output with supplied
arguments, root help, malformed and unknown inputs, both streams and a trapped
operation. Exercise success, factory failure, operation and rendering failure,
and a throwing observer with generated canaries. Restore literal comparison and
late allocation independently in isolated exports and require failures. Repeat
the installed protocol probe, all nine gates and hosted checks. If machine
output changes or a canary reaches a sink, withhold publication and revert the
repair. Reconcile callers when restacking dependent branches.

#### Fault correlation checkpoint

The outer schema specifies a string without a length bound. Limit only the
injected invocation ID to 1 through 128 unreserved ASCII characters. This
bounds the private observer field while preserving existing identifiers such as
`r`, `req_sample` and `req_fixed`. The factory is trusted and independent of
raw arguments. Bind the observer only after successful validation. Preserve the
same public failure document and reuse the ID on success.

All 11 new identity cases failed against the earlier binding. After repair
`uv run --locked pytest -q tests/test_protocol*.py` passed 151 tests and three
snapshots. In an isolated index export, moving allocation and observer binding
immediately before rendering failed ten identity cases. The rendering fault
alone still had an ID. Scoped Ruff formatting, lint and ty passed. CodeScene
still reports 8.95 on the protocol module, including the complexity of
`_help_path`. At this checkpoint the amendment uses 270 net Python lines and
nine net guide lines against `1afad43`, leaving 60 and 41 respectively.

On restack, pass the same ID through page selection, rendering and the private
observer for storage and response bounds. Reconcile
`tests/test_bounds.py::test_observe_render_fault`,
`tests/test_profiles_bdd.py::test_private_inventory_diagnostic` and
`tests/test_profiles_cli_failures.py::test_private_storage_diagnostics` with
the fourth observer argument. Repeat `tests/test_page_identity.py` to verify
the final encoded width and cursor replay. Installed, full and hosted checks
remain pending for this amendment.

#### Help and installed protocol checkpoint

Mixed-case help described in this checkpoint is superseded. See
[Exact command names in help](#exact-command-names-in-help-on-2-january-2027).

Before repair ten mixed-case help cases failed with exit 2 while 128 cases
passed. The generated parser now selects the command chain. The registry
recovers canonical names and validates partial arguments. Root and group help
retain global controls. The terminal and JSON cases trap operation dispatch,
check errors on the correct stream and preserve option value case. The canary
test uses a scoped `mock.patch.object` replacement.

The public records, invocation, encoder and argument validator now document
their parameters. Retain the single-line private summaries and required
sections. Removing those sections from existing helpers produced 15 Ruff DOC201
findings and one DOC501 in the protocol, envelope and channel tests. Removing
the new helper's return documentation also triggered DOC201.

At `7ed089b4`, CodeScene reported complexity 11 for `_help_path`, two nested
blocks and mean module complexity 4.36. After separating registry matching from
control routing, `cs delta f311f84 --error-on-warnings` reported no issues
across 11 eligible files. Scoped Ruff, ty and DF12 passed. The protocol suite
passed 151 tests and three snapshots. Restoring the literal path lookup in an
isolated export failed 12 of 20 help tests.

The developer guide's isolated wheel probe passed on CPython 3.14.7 from tree
`ead88912daa9abe4604976b86b8901a0fd1e9b50` with package tree
`454738dd4c9e55337a46fe5c5a14884bb8b48a53`. Wheel SHA-256 was
`696292af73b4f3957094be94b5bb05038a49b7b01cfd393aa79e3b39b41b5274`. It checked
both consumer smoke bindings, invalid input and generated help with closed
stdin. The installed parser also resolved mixed-case application, plan and
doctor help without dispatch. These are binding checks only. The amendment uses
292 net Python lines and 16 net guide lines against `1afad43`. See the
integrated gate record below.

#### Repair gate findings at `c8787318`

Vulture flagged three assignments to mock side effects. Supply them through the
constructors while retaining the ordered call assertion. The isolated late
allocation control still failed ten identity tests. The duplication check then
found three matches in invalid help tests. Reuse `assert_input_refused` to
check the full error schema, the single output line, the absence of private
text and the operation trap.

Spelling rejected the exact `Success` parameter in its documentation. The local
exception matches only that complete line. Regenerate `typos.toml` with the
pinned builder. Scoped spelling passed and changing the documented tuple
element to an integer in scratch caused the expected spelling failure.

The 151 protocol tests and three snapshots passed, as did scoped Ruff, ty,
DF12, Vulture, duplication and the CodeScene comparison. Against `1afad43`, the
amendment uses 288 net Python lines, three spelling configuration lines and 14
net guide lines.

### Integrated protocol qualification

At `1798fa5f516e69644802226634e9faae9f2ebf8e` against `f311f84`, staged tree
`1150f80b` passed the nine local gates with 679 tests and four snapshots. Only
the plan was reformatted. The published package tree
`454738dd4c9e55337a46fe5c5a14884bb8b48a53` matches the installed probe. Hosted
runs `52555287998` and `52555288307` passed. All six inline threads from review
6547036306 were resolved. Requalify the installed wheel and observer fixtures
on the landed stack. Formal review remains open.

### Exact command names in help on 2 January 2027

PR #62 now refuses command spellings that Cyclopts would fold onto a declared
name, following review 6586718161. This branch had deliberately accepted them
in help, so `DOCTOR` would have failed while `DOCTOR --help` succeeded. Help
now follows the parent's rule.

`khufu.cli.registry.select_command` replaces the parent's private check and
returns the declared path with its remaining arguments. `parse_request` and the
protocol's `_help_path` both use it. `help_command` therefore takes a path and
no longer recovers names by identity. Option values and positional identifiers
keep their spelling.

`tests/test_protocol_help.py` turns the former mixed-case successes into
refusals and adds the underscore spelling. All seven new refusals failed before
the repair. Afterwards the protocol, command registry and registry validation
suites passed 233 tests and four snapshots. Each malformed help case now uses a
declared name, so it still reaches the value, delimiter or suffix check it was
written for.

The package has changed since the recorded installed probe. Repeat the wheel
probe and the observer fixtures once PR #62 lands.

At `bd66873e` all eight local gates passed with 718 tests, and CodeScene found
no issues against `roadmap-1.4.1`. The parent then added a preflight check for
names that differ only by hyphens. It merged without conflict.

### Help after a leading global control, review 6588660558

`--no-input app get Series-A --help` exited 2, although the same request
without the leading control printed help. Cyclopts stops selecting commands at
a leading control. The second selection, which ignores controls, found the
command but then refused any remaining argument.

`_after_path` now removes only the command names and passes every other token to
`help_command`, controls included. A control in the place of an option value,
such as `--no-input plan create --app --json --help`, is therefore still
refused. Root and group help still refuse arguments.

Three valid forms in `tests/test_protocol_help.py` failed in both output modes
before the repair. Four malformed forms with a leading control were refused
before it and still are. The design status now says that implementation has
started.

### Unit Architecture check after review 6588660558

The saved Unit Architecture check failed on four points. Each is addressed.

- An invalid command registry produced exit 70 with no report when `invoke` had
  to build the `Invocation`. Construction now happens before error containment,
  so the `ValueError` reaches the caller. `test_invalid_registry` covers both
  ways of building it.
- Help no longer shares a module with output routing. `khufu/cli/controls.py`
  reads global controls and resolves help paths, and `khufu/cli/help.py`
  presents them. The check suggested `khufu/cli/registry.py` for the
  resolution. A separate module keeps raw token rules out of parser generation
  and leaves room under the 400-line limit, which a dependent branch had
  already passed.
- `Invocation.items` supplies the same descriptors to the parser and to help.
  `test_custom_vocabulary` fails if help reads `COMMANDS` directly.
- The parser fault now enters through the public Cyclopts `config` hook, and
  the leak test inspects both complete streams. Neither patches a private name.

Allow 100 further net code and test lines for this amendment.
