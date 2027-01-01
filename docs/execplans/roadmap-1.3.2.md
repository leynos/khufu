# 1.3.2. Enforce Khufu package boundaries

Status: IMPLEMENTED. PR #58 landed as `453b00c` and is integrated. The final
checks are recorded under
[Landed runtime and review 6574069519](#landed-runtime-and-review-6574069519).

## Purpose and conformance basis

Keep the same business rules usable from a headless client and a terminal. A
contributor who imports a terminal library from machine code must see
`make lint` fail with the importing file and offending dependency.

At predecessor `0f5de0c92a485cefd48f62b9be5872e7958e6b2c` (1.3.1, PR #58), the
terms of reference, design sections 5.1 and 5.2, ADR 0002 and roadmap 1.3.2
govern EP-M1. The predecessor supplies a locally qualified runtime. Stack on it
and require its landing before merging. No claim of release, consumer adoption
or application runtime behaviour is made here.

## Context and orientation

The top-level `khufu` package contains a template greeting and optional native
loader. Preserve both. The 153-line `tests/substrate_fitness.py` walks Python
syntax trees for provider rules. It does not resolve package imports. Follow
its testing convention with a separate import rule and use the existing pytest
runner in the Makefile. The adjacent 232-line tests suggest a similar
allowance. No comparable earlier budget increase was found.

## Constraints

Keep enforcement in the test tree. Add no production extension point,
dependency, command, application policy or second engine. Keep terminal
rendering inside the TUI. Real consumer validation remains a separate gate.

## Tolerances (exception triggers)

Use `git diff --numstat 0f5de0c` plus untracked files before staging, counting
net lines independently. Exclude ExecPlans. Allow 440 code lines for nine
package markers, a small syntax checker, tests and executable Make wiring, zero
configuration and 70 documentation lines for the guide and roadmap. Reassess
before exceeding any ceiling or changing the design.

## Verification plan

Model a source as its enclosing package and each static import as a dotted
module path. Resolve relative levels against the importing package before
matching complete path components. An alias cannot change the dependency. An
import in a nested function or conditional still counts. Inspect every target
of a multi-import. Include package initializers. The domain excludes adapters,
application services, ports, clients, subprocesses, logging, Kubernetes clients
and terminal code. Only TUI sources can import espresso. Exercise allowed near
names and inward imports alongside forbidden forms.

Trust CPython's parser and relative name resolution. Use Hypothesis to vary
package depth, valid and excessive relative levels, aliases, dotted component
prefixes, all layer pairs and nested package trees. Compare resolved targets,
complete components and sorted diagnostics with independent expectations.
Dynamic imports and third-party transitive dependencies are outside this static
check. No formal prover is justified for this syntax rule. Verify both
production package discovery and the effect of a seeded violation on Make. No
mocked consumer can demonstrate these properties.

## Behaviour and concrete steps

EP-M1 uses `tests/features/import_boundaries.feature` with pytest-bdd.

```gherkin
Feature: Khufu import boundaries
  Scenario: Reject an outward domain dependency
    Given a domain module importing an adapter
    When its imports are checked
    Then the adapter dependency is reported

  Scenario: Keep terminal rendering isolated
    Given a terminal module importing espresso
    When its imports are checked
    Then no boundary is crossed
```

Set `UV_PYTHON=3.14` for all local gates. From the checkout run
`uv sync --locked`. Add the package discovery test in
`tests/test_import_boundaries.py`. Run
`uv run --locked pytest -q tests/test_import_boundaries.py` and confirm the
missing packages cause failure. Add package markers under `khufu/` for domain,
application, ports, adapters, cli, tui, schemas, platform and skills. Exercise
forbidden imports against a failing rule first, then implement it in
`tests/import_boundaries.py`. Repeat the focused command until all cases pass.
Include it in `make lint`. Add a temporary new `khufu/domain/boundary_probe.py`
containing `import logging as log` and `log.getLogger()`. Verify the boundary
diagnostic and failing exit with `make lint`. Remove only this probe. Record
the results, update the developer guide and mark 1.3.2 when confirmed.

Run `make fmt`, `make check-fmt`, `make typecheck`, `make lint`, `make test`,
`make test-workflow-contracts`, `make audit`, `make markdownlint`, `make nixie`
and `git diff --check` sequentially. Require zero exits. Compare the resulting
package graph with design section 5.1.

## Risks and recovery

A relative import may hide a prohibited edge. Exercise both module and symbol
forms with aliases. An empty scan could pass, so require all nine package
markers. On interruption inspect the probe before removing it. Repeat tests
without modifying external resources. Revert the implementation commit as a
unit if the check obstructs permitted imports.

## Progress

- [x] 2026-12-27 11:28 UTC. Located existing syntax checks and package root.
- [x] 2026-12-27 12:32 UTC. EP-M1. Enforce package boundaries in lint and
      verify negative controls.
- [x] 2026-12-31 12:22 UTC. Integrate the landed runtime controls from `453b00c`
      at `57ef7d7` and repeat the local and hosted gates.
- [x] 2026-12-31 12:36 UTC. Close the schema, platform and Kubernetes client
      gaps found in review 6574069519.

## Surprises & discoveries

The template loader dynamically imports an optional native greeting. It does
not participate in the new application layers.

## Decision log

Use the standard syntax tree and pytest to reuse existing tooling and keep the
fitness rule independent of runtime imports.

## Outcomes & retrospective

On 27 December 2026 all sequential gates listed above passed, including 210
tests. The audit excluded the unpublished project. CodeScene scored each of the
three Python test files 10.00. Verify hosted checks before merging.

The initial test reported all nine packages missing. The first seeded run
stopped at duplicate behavioural fixtures. After consolidating those fixtures,
`make lint` failed in the production dependency test and reported
`khufu/domain/boundary_probe.py:3: domain imports logging`. With the seed
removed, all 45 focused tests passed on CPython 3.14.7.

Run `uv build --wheel --out-dir build/boundary-wheel`. The local wheel had
SHA-256 `64274f549a5ca7ced9303409dc2afe3ba99267aa5b258ede7e1a6bb11dccbf3b`. All
nine initializers were present. In a separate CPython 3.14 environment,
`uv pip install --no-deps` of this wheel followed by isolated imports with
`python -I` found all nine packages in site-packages without loading espresso.
This checks package inclusion only. Dependency qualification belongs to PR #58.
No release or adoption is implied.

## Revision note

Initial scope fixes the nine package locations and static import contract.

## Pre-merge initializer documentation correction

On 29 December 2026 the pre-merge review for PR #60 identified that the nine
package initializers named below described their contents without explaining
their utility or allowed dependency direction. Expanded only those module
docstrings. The domain remains pure. Application services consume domain and
port contracts, adapters implement ports, the TUI alone may use espressoTUI,
and machine layers do not depend on terminal presentation. Each initializer now
points to `tests/import_boundaries.py` for the enforced package edges.

The two focused package tests passed. CodeGraph inspection of the staged export
confirmed the checker rejects outward imports and isolates espresso. For
platform, schemas and skills, isolation from the inspector is enforced. Their
additional design guidance describes intended use. The AST comparison confirmed
that only docstrings changed in the nine initializers.

Peer review added explicit tests for `from khufu import adapters`,
`from .. import adapters`, machine imports of espresso and the indirect route
through `khufu.tui`. Reject static imports of that package from outside the
TUI. A future explicit TUI launch can load it lazily. Include cuprum and
femtologging in the domain exclusions. Give the temporary probe a module
docstring and require its path and logging dependency in the failure so an
unrelated lint diagnostic cannot satisfy the control.

## EP-M1 review correction

On 27 December 2026 assessment 8120492941 identified missing asynchronous
process imports and outward edges. Five process examples and five layer cases
failed before the correction. Resolve explicit asyncio imports and check the
direction between application services, ports, clients and adapters. Keep
composition outside the clients. The check examines static imports, not
attribute calls. Repeat the focused and full gates on this revision. The
earlier hosted runs passed on e6cdd6f only.

Hosted run 52110028371 passed the tests but measured 96.76% against 97.99%. The
first scan never exercised its violation path without a manual seed. Exercise
the production scanner on an empty root and a temporary package with two
violations and a safe module. Check the distinct behaviour of static imports
and provider-name shadowing. Name the expected diagnostic values so
failure-only messages do not span separate unexecuted lines. All 58 focused
cases passed. Keep the hosted coverage threshold unchanged.

Review of 5152a4b found that explicit process pool and multiprocessing imports
escaped the rule. Fourteen new process cases failed before correction. All 74
focused checks now pass, including allowed thread pools and path types. Cover
explicit process imports and ambiguous wildcard imports from the selected
modules. Attribute calls through an imported namespace remain outside this
static import rule.

The plan assessment at da41a19 cleared the process corrections. The separate
pre-merge check requested repeatable packaging, behavioural and property
evidence. Increase the code allowance to 700 lines for this verification,
including 110 lines for the isolated process and wheel checks. Keep
configuration and production scope fixed. The two new behavioural scenarios
failed before the filesystem steps were added. All four passed afterwards. The
eight new property cases passed.

Run `uv run --locked pytest tests/test_package_boundaries.py -q`. Both tests
passed. The first runs the same two pytest suites as Make on a temporary
package. It requires exit 1 and the exact seeded line, then exit 0 after
removal. The second builds a wheel, checks its nine entries and installs it
without dependencies into a temporary environment under build. A fresh isolated
interpreter must import every layer with espresso unavailable. Use a test-local
Cuprum catalogue for the installer and Python interpreters. No production
command builder is exposed.

### Verification after the baseline landed

Integrating `ea08372` into `529931e` passed the nine local Make gates with 393
tests, including the 84 import-boundary checks in lint. Logs are at
`/tmp/<target>-roadmap132-ea08372.out`.

The integration of `27f286a` into `4d8a38d` produced `d2ac7a2` and retained the
lockfile in the mutation test workspace. Local gates passed. Hosted CI
52141992540 passed with 84 boundary checks and 393 tests. Act Validation
52141992641 passed on the same head.

### Review 6543205090 on 29 December 2026

Integrating `283da6a` with the package descriptions passed all nine gates,
including 399 tests. The review found two gaps in the static rules. An
unqualified import of `pty` could reach the domain. Outside the domain the
checker isolated only espresso and the inspector. Use a single explicit set of
terminal modules across all machine layers. Keep domain-only exclusions
separate so the CLI can use Cyclopts and adapters can use Cuprum.

Allow 25 additional net checker and test lines for these two findings. On
`0cfe519` the new cases failed 51 times, including the alias and every
previously permitted terminal root. After repair all 144 cases passed with the
focused developer guide command. Positive controls retain the inspector imports
and the two permitted machine libraries. This checks static imports only. No
dynamic attribute tracking or runtime dependencies are introduced.

### Source order and integrated evidence

At `db9a0cf` on parent `283da6a`, nine local gates and hosted runs 52498757520
and 52498757547 passed. The run covered 144 boundary cases and 459 tests. Both
inline threads from review 6543205090 were resolved. The developer guide now
lists the process factories and wildcard imports.

The pre-merge review identified a remaining ordering gap. Add one nine-line
test with a nested import before a top-level import. The first loose-file
control imported the original checker and was discarded. In a full export,
replace the sorted traversal in `violations` with the raw import list. The new
case then reported line 3 before line 2. With the sort restored, the focused
suite passed all 145 cases. The correction only adds evidence for the existing
diagnostic order.

### Landed runtime and review 6574069519

PR #58 landed as `453b00c`. Integrating it at `57ef7d7` kept both developer
guide sections. The seven local gates passed on that head, as did the hosted
lint-test and act-validation jobs.

The review found that `schemas` and `platform` had no outward rule, although
their package descriptions promise independence, and that application services
and ports could import a Kubernetes client. Every open branch above this one
was searched first. Their schemas and platform modules import only the domain
and their own package, and no service or port imports a Kubernetes client. The
rules therefore match the code that follows. Allow 40 additional net checker
and test lines. Eight new cases failed before the repair and all 158 boundary
cases passed afterwards. Positive controls keep Kubernetes clients available to
adapters, and schemas and platform definitions available to application
services.

Assessment 8254300208 then found that `schemas`, `platform`, `cli`, `tui`,
`skills` and root modules could still import a Kubernetes client. Each library
now has one owning layer, so every other location is refused. Eleven new cases
failed before that change and all 171 boundary cases passed afterwards. No open
branch imports a Kubernetes client. This repair adds 13 net checker and test
lines.

Main at `7b45b5e` (#133) was merged on 1 January 2027. `make lint` now runs the
new `yamllint` prerequisite as well as both boundary suites. The checker and
its tests are unchanged, and the gates were repeated on the merged tree before
it was published.

Main at `4c34ffd` (#134) was merged later that day. It removes the `UV_ENV`
variable, so the boundary recipe in `make lint` now calls `$(UV_GATE)` alone.
The developers' guide keeps both new sections. The checker and its tests are
again unchanged, and the gates were repeated before publication.

A repeated suite on a busy host exceeded the default Hypothesis deadline in the
generated package tree property. It writes files, so its duration depends on
the disk. Disable the wall-clock deadline for that property only.
