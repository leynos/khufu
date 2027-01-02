# 1.3.4. Build approved command vectors with cuprum

Status: IMPLEMENTED and qualified locally and by hosted checks on the landed
parent, PR #60. The pull request records the formal review.

## Purpose

Give the fixed infrastructure adapters one way to construct commands. A caller
inspecting a release must supply a namespace, a private kubeconfig path and an
explicit context. A malformed name cannot choose another operation.
Construction never invokes the tool.

## Conformance basis

Stack this task on Khufu PR #60, task 1.3.2 at
`da41a19d5d7619cd03774ed24555c91de430c4fa`. Follow
[roadmap 1.3.4](../roadmap.md), [design](../khufu-design.md) sections 5.1
through 5.3 and 8.3, and
[ADR 0002](../adrs/adr-0002-fixed-kind-rootless-substrate.md). Require the
predecessor to land before merging this increment.

## Context and orientation

The predecessor added the adapter package marker and a static dependency check.
CodeGraph found consumer catalogues but no equivalent Khufu runtime catalogue.
The new builders have no production callers yet. Reuse them as operations
arrive in phase 2. Keep policy outside the domain and keep cuprum out of
application services. No user-facing command changes here.

The adjacent boundary check allowed 440 code lines for syntax rules and tests.
The runtime plan expanded from 100 to 250 lines for workflow fault coverage. No
comparable repeated command-builder budget increase was found. Include negative
controls and behavioural coverage from the outset.

## Constraints

Expose named constructors only. No raw program, verb, flag list, arbitrary
execution API, provider selection, shell command string or resource mutation.
Use the locked cuprum 0.1.0 wheel. Never consult ambient kubeconfig or
interpolate credentials. Task 2.1.3 owns private file creation, permissions and
authenticated target verification. Lexical validation here confers no
ownership. SafeCmd stays internal to the adapter layer. Future mutating
operations must authenticate the target separately before issuing a command. No
deployment, logging, cancellation or release claims.

## Tolerances (exception triggers)

Measure staged additions minus deletions against `0675b29` with
`git diff --cached --numstat 0675b29`. Exclude ExecPlans. Allow 544 code lines,
raised from 504 for the interface docstrings. The original 420 left one line
after integration. The review identified two missing verification obligations.
Retain the 419 lines and allow 20 for the Episodic release vector, 30 for
generated invalid names and 11 contingency. Allow zero configuration lines and
50 documentation lines for the developer guide and roadmap, including ten
contingency. Reassess before exceeding any category or adding a dependency.

## Risks

A program allowlist alone permits every subcommand. A positional argument
beginning with a dash can become a flag even without a shell. Use fixed
argument positions and validate values at runtime. An absolute path may contain
spaces or shell punctuation. Preserve it as one argument without quoting or
expansion. Avoid conflating a path with a validated cluster.

## Verification plan

Model each constructor as a partial function from typed values to a program and
immutable argument tuple. Its image has exactly one fixed command prefix. Every
Kubernetes or Helm vector has exactly one config path and one explicit context.
Neither ambient variables nor input data can add argv positions. Trust cuprum's
vector representation and the operating system's argument boundary. Inspect
actual SafeCmd objects with independent expected tuples. Generate valid labels
and paths, arbitrary malformed Unicode and option-like names with Hypothesis.
Require positive examples for every tool and both consumers. Check every
position, including context and namespace flags. Use pytest's monkeypatch to
set a conflicting KUBECONFIG for both cluster vectors. Require the supplied
path and context in each, with no ambient value. Include spaces, single and
double quotes, `$()`, backticks and newlines in absolute paths and require one
unchanged literal argument. Finite examples and generated cases exercise this
small mapping directly. No solver or executed-command double is needed for pure
construction. Use CmdMox when a subsequent task introduces process effects.

## EP-M1. Catalogue, constructors and regression cases

Start with `tests/test_command_builders.py` and
`tests/features/command_builders.feature` with pytest-bdd bindings. Check the
missing API first. Then test a deliberately wrong context flag in a temporary
copy and require the precise vector mismatch. Test rejection of an unlisted
program by the private catalogue independently of input guards. Separately
require each constructor to reject unexpected verb or flag arguments, including
extra positional and keyword arguments. Test option injection in named fields
separately from those signature checks.

Bind concrete scenarios to the same constructors as the property tests.

```gherkin
Feature: Explicit read-only targets
  Scenario: Inspect the Episodic namespace
    Given a conflicting ambient kubeconfig
    When I build a namespace query for episodic with the private target
    Then kubectl gets only the requested namespace and explicit target

  Scenario: Inspect the Ghillie release
    Given a conflicting ambient kubeconfig
    When I build a status query for ghillie with the private target
    Then Helm receives the release, namespace and explicit target

  Scenario: Reject a flag in the release name
    Given a conflicting ambient kubeconfig
    When I request status with release name --help
    Then the builder rejects the release before producing a command
```

In `khufu/adapters/commands/__init__.py` create a private `ProjectSettings` and
`ProgramCatalogue` for exactly podman, kind, kubectl and helm. Bind each
program privately with `cuprum.sh.make`. Return `SafeCmd` from four named
operations. Start with read-only probes `podman info --format json`,
`kind version`, `kubectl get namespace NAME` and
`helm status RELEASE --namespace NAME`. Require an immutable target for both
cluster-facing probes. Supply `--kubeconfig` on both and `--context` for
kubectl or `--kube-context` for Helm. Validate a non-empty conservative context
name, an absolute file path without traversal or NUL, a DNS label namespace and
a Helm release label of at most 53 characters. Reject bad types, empty names,
option prefixes and invalid separators. Keep context, namespace and release
distinct in test vectors.

Exercise the observed Episodic preview at
`93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` with namespace and release
`episodic`, and the Ghillie chart at `bbdfa6177783d620ec905c1f3171669bdb07c6a1`
with release `ghillie`. These are source-level command witnesses. They cannot
establish live parity. Document extension rules in `docs/developers-guide.md`.
Update 1.3.4 only after the vector checks and negative controls pass.

## Concrete steps

Run from the dedicated worktree. Require the initial pytest failure to identify
the missing constructors, then repeat after implementation.

```sh
export UV_PYTHON=3.14
uv sync --locked
uv run --locked pytest -q tests/test_command_builders.py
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

Every restored gate must exit zero. Record the mutation and recovery results,
hosted checks and any limitations here before merge.

## Recovery

Discard only owned temporary copies. Revert the implementation commit to
withdraw the API. No external resources need teardown.

## Progress

- [x] 27 December 2026. Confirmed predecessor and inspected installed cuprum.
- [x] 27 December 2026. EP-M1. Implemented the four read probes and
      verified argument positions and rejections.
- [x] Complete repository gates before parent integration.
- [x] 27 December 2026. Integrated PR #60 at `da41a19`. All repository
      gates passed with 272 tests at `5f7b566`. Hosted runs 52112529815 and
      52112529768 passed at that head. The audit excludes unpublished Khufu.
- [x] At 90ece17 on 529931e, 286 tests and all local gates passed. Hosted
      checks 52114430102 and 52114430133 passed. The latter retried after a
      cargo-binstall download returned HTTP 503. The 479 net lines exclude
      all changes belonging to the parent.
- [x] Confirm PR #60 has landed before merging PR #61. It landed as `34b4eaa`
      on 1 January 2027.

## Surprises & discoveries

The installed builder accepts arbitrary positional and keyword arguments. A
probe with `kubectl` produced a SafeCmd with separate program and argv fields.
The tuple contained only the supplied arguments.

## Decision log

Keep the builder objects private. Each new use case adds a typed operation and
independent vector cases, preserving the approved-program boundary.

## Outcomes & retrospective

Before implementation the focused suite stopped at the missing commands package
(exit 2). The installed cuprum catalogue rejected an unlisted shell. The
focused unit, property and behavioural suites passed all 30 cases using
`uv run --locked pytest -q tests/test_command_builders*.py`. In a temporary
copy, replacing Helm's `--kube-context` with `--context` failed the generated
vector check with `Incorrect Helm vector`. The unmodified source passed. No
external process was launched by a builder. This verifies argument construction
only, including the two consumer examples.

## Revision note

Initial draft following Wyvern reconnaissance and the installed API probe.

Peer review added literal-path and ambient-config controls, independent
signature and catalogue rejection tests, and explicit behavioural scenarios.

The first lint run reported the path helper as unused despite its call from the
dataclass initializer. Inline the single-use check in that initializer. The
coverage report also exposed an untested rejection of implicit targets. Both
queries now reject a missing target and a bare context name. Named expected
vectors keep the assertion diagnostics on the same line. All 32 focused cases
passed under SlipCover, with no missed lines in the adapter or either command
test module. Focused Ruff and ty checks passed. Repeat the full gates after
this correction.

All repository gates passed with 252 tests at 3e381bb. The audit excluded the
unpublished local project. All three Python files scored 10.00. CodeScene
flagged the combined path and context checks for complexity. Keep the guards
together after the dead-code finding above. Integrate #60 at 5152a4b and
measure the scoped delta against that parent (414 code and test lines).

The integrated candidate at `c682380` exceeded the complexity threshold in
`ClusterTarget.__post_init__`. Share the string type, optional length and
full-match checks across config paths, context names and DNS labels. Keep the
path component guard in the initializer. A non-string context now exercises
type rejection explicitly. All 33 focused tests and Skylos passed. CodeScene
reported the complexity issue fixed and scored the two changed Python files
10.00. The 419 code and test lines fit the existing 420-line limit. Renew
repository gates and check the published delta before merge.

Integrate the explicit process checks from #60 at da41a19 and verify the
complete candidate against that parent before publication.

Review 8121039636 identified incomplete consumer and generated-name coverage.
The Episodic status case now checks the full release vector with a conflicting
ambient config. Generated option-like names and short names containing a
non-ASCII character exercise the context, both namespace positions and the
release. A temporary copy with a wrong Helm context flag and disabled context
guard failed all three targeted tests. The unmodified suite passed all 35
focused cases. Sharing the conflicting ambient config setup resolved the pinned
duplication check. The revised code and test delta is 479 of 480 lines. The
integrated parent remains a merge prerequisite.

### Integration with the lockfile correction

The combination of `23f94bd` and `d2ac7a2` passed all nine local gates,
including 428 tests. The audit excluded the unpublished package.

Against the integrated parent `d2ac7a2`, the net change excluding this plan is
479 lines of implementation and tests, 27 lines of documentation and zero
configuration lines. Use the reviewed parent for measurements until the stack
is integrated again.

### Hosted verification at `7f8671f`

The assessed head was `7f8671f165b45ee93e39c3e40ed33a27cc13fd2f` against
`d2ac7a214064dac583ff5890de0b99d4f6a4581c`. The local suite passed 428 tests.
Hosted
[Act Validation](https://github.com/leynos/khufu/actions/runs/52142999056) and
[CI](https://github.com/leynos/khufu/actions/runs/52142999046) passed on that
head. PR #60 has since advanced. Require its merge first, then verify the
landed base, integrated head, local gates, required hosted checks and formal
review before merging this increment.

### Lexical path review on 29 December 2026

Integration with PR #60 at `0675b29` passed all nine gates and 495 tests.
Review 6543428053 requested pathlib validation with the same rejection rules.
Use `PurePosixPath` without resolving filesystem paths. Compare its text to the
input before accepting it. Require a single root, a filename and no parent
component. Keep the original argument byte for byte.

All 13 rejection examples passed on the original implementation. The seven new
cases exercise repeated separators, the POSIX double root, explicit dots and a
trailing parent. The following focused command passed 42 cases.

```sh
.venv/bin/python -m pytest -q tests/test_command_builders*.py --tb=short
```

In separate exports, removing the single-root requirement failed one case.
Omitting the spelling comparison failed six. Ignoring parent components failed
two. No live filesystem access or new command was introduced.

### Reconciliation after review 6543428053

The lead missed the earlier 480-line threshold when expanding the path checks.
Against the integrated parent `0675b29`, the total at `875b294` is 504 net code
and test lines, 27 guide lines and zero configuration lines. The lead accepts
the 24-line overrun for the independent path checks and the formatted
regression cases. Keep this as the new ceiling. Removing those cases would lose
the observed failures above.

All nine gates passed, including 502 tests. Both
[hosted lint and tests](https://github.com/leynos/khufu/actions/runs/52504207003)
and
[workflow validation](https://github.com/leynos/khufu/actions/runs/52504207089)
passed. CodeScene found no issues against the parent. The reviewer confirmed
the fix in discussion 5084843692. Repeat qualification after #60 lands.

### Qualification on the landed parent

PR #60 landed as `34b4eaa` on 1 January 2027, and this branch merged it at
`2a8d7ba3` (tree `430d4c7a193872be654e427c3973fb33c58ec95a`). The
implementation and its tests did not change. After `make fmt`, these local
gates passed on that tree: `check-fmt`, `lint`, `typecheck`, `test`,
`test-workflow-contracts`, `audit`, `markdownlint` and `nixie`. The suite
passed 527 tests, and lint passed 171 package boundary cases. CodeScene found
no issues against the landed parent. The audit excludes the unpublished local
package.

At `c818849` the hosted
[tests](https://github.com/leynos/khufu/actions/runs/53208026087) and
[workflow validation](https://github.com/leynos/khufu/actions/runs/53208026040)
also passed. Review 6586407486 then asked for parameter and error sections on
the public command interfaces. Only docstrings changed in response. Private
helpers keep their structured sections because Ruff's pydoclint rules require
them, and errors raised by a helper are described under `Notes` because those
rules reject them under `Raises`.

The docstrings add 40 net lines, so the scoped code and test total is now 544
against the 504-line ceiling. The lead accepts the overrun and sets 544 as the
new ceiling. The excess is interface documentation required by review, with no
new behaviour, and removing tests to offset it would lose coverage.
