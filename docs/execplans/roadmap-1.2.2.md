# 1.2.2. Capture Corbusier operator hosting

Status: IMPLEMENTED. Review 6541746704 produced five threads. All five are
resolved on `074e7a0`. Review 6541922223 requested only numbered footnotes for
hosted runs. The candidate now includes main at `453b00c9` and awaits approval.

## Purpose and conformance basis

Before replacing Corbusier's local infrastructure, preserve its database, cache
and chart contracts. A reviewer can trace both application environment
variables to operator-managed Secret keys and distinguish the Valkey resource
that Corbusier emits from the upstream example.

At Khufu `568e19d79cd89776ad07c6241718c335a3df4f5e`, the terms of reference,
design sections 3.1, 3.2 and 7.1, accepted ADR 0002 (1.1.2) and roadmap 1.2.2
govern EP-M1. ADR 0004 reserves shared specifications for Nile Valley. This
baseline is historical evidence only.

## Context and orientation

Compare Corbusier `613f23b309366302c1a04e9201fc5189c05dad4e` with
`063a499f1702e4cdcfc9f6a2bc4286df3e76d30c`. Read the orchestration, config,
cnpg, valkey, deployment and k8s modules under `scripts/local_k8s/` and the
local values and Deployment template in `charts/corbusier/`. The eight files
match byte for byte. The earlier Khufu foundation tests use pytest over
repository records. No comparable baseline budget was found.

## Constraints

Keep the source discrepancy visible. No credential values, live installation,
alternative provider, new renderer, consumer edits or platform qualification.
Do not infer ownership of existing resources from names.

## Tolerances (exception triggers)

Measure net additions with `git diff --numstat 568e19d` after staging. Exclude
ExecPlans. Allow 510 lines of test and Make code for decoding and exercising
the record, 160 lines of configuration for one TOML fixture covering both
services and the chart, and 65 lines of documentation for roadmap and
provenance. Reassess before exceeding any category or altering contracts.

## Risks

Resource names may conceal wrong key mappings. Render with a distinct
non-secret name. Upstream examples may move, so compare exact blob IDs. The
source helper installs unpinned charts. Do not invent operator versions or list
controller-generated objects as direct creations.

## Verification plan

Model the data as operator releases, namespaced instances, credential
references and a map from environment names to application Secret keys. A
binding is complete if its key comes from the right instance in the same
namespace and the rendered Deployment selects it. Verify the two independent
paths and the unequal API groups explicitly. Trust the pinned Git objects and
Helm rendering. These finite observations warrant named pytest cases and a real
render, with no algorithmic proof or new end-user behaviour.

## Plan of work and acceptance

EP-M1 starts with `uv sync --locked --python 3.14` at the Khufu root. Add
`tests/test_corbusier_baseline.py`. Run
`uv run --locked pytest -q tests/test_corbusier_baseline.py` and require a
missing record failure. Populate
`tests/fixtures/baseline/corbusier/hosting.toml` from the identified sources.
Record namespace responsibilities, resources, selectors, waits, bootstrap,
requests, operator Secret lookups, URI handling and chart bindings. Compare the
emitted Valkey identity with the two objects cited by design footnotes 15 and
16. Repeat the focused command, then temporarily swap the two key mappings.
Require a binding failure and restore the original fixture.

In the Corbusier checkout at the second revision run the following command.

```bash
helm template corbusier charts/corbusier --namespace corbusier \
  --values charts/corbusier/values.local.yaml --set existingSecretName=probe-name \
  --set image.repository=corbusier --set image.tag=local
```

Compare every rendered kind and name with the fixture. Verify both
`secretKeyRef` names equal `probe-name` and their keys match the intended
variables. Replace `existingSecretName` with `secrets.existingSecretName` and
require schema rejection. This distinguishes Ghillie's nested binding. The
ordinary tests must work without the consumer checkout.

Mark 1.2.2 after these observations agree. Run `make fmt`, `make check-fmt`,
`make typecheck`, `make lint`, `make test`, `make test-workflow-contracts`,
`make audit`, `make markdownlint`, `make nixie` and `git diff --check`
sequentially with `UV_PYTHON=3.14`. Require zero exits and confirm that the
result retains the design hazard without adopting the legacy substrate.

## Recovery

Render locally again from clean sources if the chart changes. Preserve any
different result against its own revision. Revert the implementation commit as
one unit if a transcription error invalidates the record. No cluster resources
are created or destroyed.

## Progress

- [x] 27 December 2026. EP-M2 verified on clean `5c516c2`. The sequential
      `make fmt`, `make check-fmt`, `make typecheck`, `make lint`, `make test`
      (143 passed), `make test-workflow-contracts`, `make audit`,
      `make markdownlint`, `make nixie`, pinned `make test-corbusier-render`
      (one passed) and `git diff --check` all exited zero. Audit excluded the
      unpublished local package. Hosted runs 52106734141 and 52106734149
      passed. Renew hosted checks for this status update before merge.

- [x] 2026-12-27 11:37 UTC. Compared sources and rendered the real chart.
- [x] 2026-12-27 11:40 UTC. EP-M1 verified the record and negative controls.

## Surprises & discoveries

The local Deployment marks both Secret references optional. Rendering the right
names alone cannot prove application connectivity.

## Decision log

Keep the record in tests. It must never become a second source of runtime
fixture specifications.

## Outcomes & retrospective

On CPython 3.14.7 all four tests first failed with a missing record. All four
passed with the fixture. Swapping the two application keys failed both binding
cases while leaving the other two tests green. Restoring the fixture returned
four passes.

Helm v4.1.1 rendered all five recorded kind and name pairs in order. Both
Deployment references used `probe-name`, preserved their respective keys and set
`optional: true`. The nested override exited 1 with
`additional properties 'secrets' not allowed`. Both source revisions use chart
tree `7694372837d2513dce395113ba8314e2239450ab`. The pinned upstream example
and Go type confirm the API mismatch and replica limitation in section 3.2. No
live operator, credentials or cluster were involved.

## Revision note

Initial scope separates the historical API mismatch from later qualification.

Peer review requires exact Valkey identities (`valkey.io/v1alpha1` and
`hyperspike.io/v1`, both kind `Valkey`) and both upstream blob IDs. Separate
example identity from the Go type's topology semantics. Confirm both rendered
references are optional and the negative control explicitly names the rejected
`secrets` property. Bind the render to the second revision and record the chart
tree identity to cover schema and helper changes.

EP-M1 now records the two failing controls and the successful render. The
source hazard remains open for later operator qualification.

The first lint run reported C9102 for missing assertion diagnostics. Added
specific failure messages and reran the focused tests. All four passed.

After adding assertion diagnostics, the sequential repository gates passed on
27 December 2026 with 142 tests. The audit excluded unpublished Khufu. The
observed chart bindings and the upstream mismatch remain source and rendering
evidence only.

Review correction on 27 December 2026. The original source record omitted the
empty username and the position of the encoded Valkey password. The new test
failed on the missing URI template, then all five focused tests passed with a
synthetic encoded component. The template preserves the helper's password-only
authentication and contains no credentials.

## EP-M2. Repeat the real render and exercise binding failures

- [x] 2026-12-27 11:54 UTC. After the URI repair, 143 tests and both
  hosted jobs passed on `4a53f32`.
- [x] 2026-12-27 12:00 UTC. Automated the render comparison, binding
  mutations and URI round trip.

Review highlighted the difference between recorded fixture checks and the
manual render. Under the owner's authorization to revise plans, allow 230 net
code lines instead of 150. The original 94 test lines leave 56 for negative
cases and the property. The additional 80 cover a dedicated Make target and an
explicit pytest render check. Keep other budgets unchanged. The new target
requires a local Corbusier Git repository and Helm. Ordinary pytest collection
must remain independent of both. No network fetch, untrusted shell
interpolation or automatic skips are needed.

Run `make test-corbusier-render CORBUSIER_REPO="$repo"` with the absolute path
of a local repository containing the pinned revision. Export only the pinned
chart to a private build directory using `git archive`. Render with the EP-M1
arguments. Compare kinds, names and the two optional references against the
fixture in an explicitly invoked pytest file under `tests/`. Fail on a missing
prerequisite. First run the comparison against a render with a wrong Secret
name and require the specific binding failure. Retain only safe comparison
results. Never apply the chart.

For each binding perturb the recorded key and require a diagnostic from the
same check as the positive test. Generate arbitrary Unicode components with
Hypothesis, percent-encode them with no safe delimiters, and verify that
parsing the URI preserves the empty username, decoded component, host and port.
Include reserved delimiters and non-ASCII text explicitly. Run the focused
tests and the full EP-M1 gates. Revert this increment together if it fails to
reproduce the pinned chart.

Revision note: automate the previously manual comparison and preserve the
source-only boundary of ordinary fixture tests. No scheduled reporting workflow
is part of the diff against the verified base.

Peer review requires the pinned chart tree with Git replacements disabled, a
quoted environment variable for the repository path, and no raw YAML in logs.
Compare resource identities with multiplicity. Require one Deployment, one
intended container and one reference per binding against an independent probe
name. Check the recorded template with a double-encoding mutation.

EP-M2 evidence on 27 December 2026. A render using `wrong-name` failed with
`Wrong rendered Secret binding for DATABASE_URL` (Make exit 2). The pinned
chart passed with `probe-name` using Helm 4.1.1. An empty repository setting
failed before rendering (Make exit 2). No rendered YAML was retained.

Both historical binding cases now reject a perturbed key. Double encoding the
generated component failed the explicit reserved-delimiter and Unicode example.
After restoration all five focused tests passed on CPython 3.14. The standalone
render check remains separate from ordinary collection.

Revision note: recorded the negative controls and documented the explicit
render target. The first lint run flagged the empty username check. The revised
assertion rejects both an absent and a non-empty username.

- [x] 2026-12-27 12:07 UTC. The EP-M2 repository gates passed on
  `d735c21` with 143 ordinary tests and one explicit render test.
- [x] 2026-12-27 12:08 UTC. Separated the binding check from the inventory
  comparison after CodeScene reported complexity 12. The wrong-name control
  still failed specifically on the database binding, the pinned render passed
  and `cs check tests/corbusier_render.py` scored 10.00.

Revision note: the helper keeps Secret selection independent of resource
discovery. The gate results appear under Progress.

- [x] 2026-12-27 12:11 UTC. Verified the required manual prerequisite
  gate on `896362a`. An empty setting, relative path, absent absolute directory
  and mismatched chart tree each failed with the expected diagnostic before
  Helm. A valid repository reached the Helm sentinel, confirming that the guard
  detects a render attempt.

Revision note: the developer guide records the required Bash gate. It alters
the expected tree only in a temporary Makefile. The tracked target and chart
remain unchanged.

### Integration with the landed Episodic baseline

The combined tree `f5a66a7d` from `158423f` and `bf4d5c3` passed all nine local
Make gates, including 285 tests. The audit excluded the unpublished package.
Logs are at `/tmp/<target>-khufu-roadmap-1.2.2-merged-bf4d5c3.out`. Both
baseline procedures remain separate in the developer guide.

### Integration with the landed runtime wheel controls

Main at `453b00c9` (#58) was merged on 31 December 2026. The developer guide
keeps both procedures. The duplication gate then matched the import blocks of
`tests/test_corbusier_baseline.py` and `tests/test_runtime_wheels.py`. An
exception named both files, so it would also have hidden later duplicated test
logic there. It was removed.

`load_record` in `tests/corbusier_render.py` now parses the fixture for all
three modules. The baseline test follows bindings through parsed records, so it
no longer imports the TOML libraries and the match is gone. Nine local gates
apply: `check-fmt`, `lint`, `typecheck`, `test`, `test-workflow-contracts`,
`audit`, `markdownlint`, `nixie` and `test-corbusier-render`.

`make fmt` and all nine gates passed for `f6a280d`, including 353 tests and the
pinned render. `git diff --check` against `453b00c9` also passed. The shared
loader adds a documented helper, so tests and Make logic total 553 net lines,
three above the 550 allowed under
[inventory controls](#inventory-controls-after-review-6541922223). Raise that
allowance to 560. The loader replaces repeated parsing in three modules and
avoids the broad exception, so no further reduction is worth its cost.

### Integration with repository-wide YAML linting

Main at `7b45b5e` (#133) was merged on 1 January 2027. Both branches had
appended a target to the Makefile, so the merge keeps both. CodeRabbit had
approved `f338621`, and this merge changes no Corbusier record, test or render
step. All nine gates were repeated on the merged tree before it was published.

Main at `4c34ffd` (#134) was merged later that day. It changes the last line of
the `yamllint` target, next to this branch's render target. The merge takes
main's line and leaves the render target as it was. All nine gates were
repeated before publication.

### Explicit render inputs after the pre-merge architecture check

CodeRabbit's Unit Architecture check failed on `f338621`. The comparison read
standard input and the fixture itself, its tests patched `sys.stdin`, and the
preflight module read the fixture at import time. An empty or malformed
document raised `TypeError` or `KeyError`.

`check_rendered_contract` now receives the parsed resources and the application
record. `parse_render` receives the stream and names a malformed document by
position. `test_rendered_hosting_contract` only connects them to standard input
and the fixture. The tests serialize each case to YAML, then parse and compare
it without patching standard input. The preflight reads the fixture while
preparing each repository. Six new cases cover invalid YAML and malformed
documents. The pinned chart render passes unchanged.

Main at `c90234a` (#132) was merged first. Tests and Make logic now total 602
net lines. Raise the allowance from 560 to 610, because explicit inputs and the
new refusals need documented functions and cases. All nine gates passed before
publication.

### Automated preflight after PR review

Hosted Act validation 52139452379 and lint-test 52139452356 passed on
`105fe2856ee6d4716b9a0eda4fc7c9c9628c0f8a`. Review identified that manual
preflight controls alone cannot detect a regression during ordinary pytest.
Measure this change against the integrated base `bf4d5c3`, excluding the landed
Episodic work. The previous 182 lines of tests and Make logic leave 48 of 230.
Allow 320 lines in total to exercise the real Make recipe, Git tree lookup and
archive extraction against a temporary repository. Allow 50 guide lines to
distinguish automated and manual evidence. Retain the real render as a separate
consumer gate.

The positive case writes a temporary Git tree, edits the working copy and
requires the recorder to forward the archived value. The negative cases check
the Make exit, diagnostic, absence of the invocation marker and absence of
archive setup. A first mutation removing the repository argument only from the
revision lookup still reached the later Git archive command. Its diagnostic
matched the intended refusal. The archive setup check now catches that defect
before the Helm sentinel. Separately removing the empty setting, absolute path
or tree checks also failed their respective controls.

All ten focused tests passed with the original recipe. The separate
`make test-corbusier-render` gate passed against the local Corbusier repository
at tree `7694372837d2513dce395113ba8314e2239450ab`. Ruff, ty, interrogate,
Pylint, DF12 lint and Nose passed. CodeScene scored the new test 10.00.

All nine Make gates passed on the preflight repair (tree `ff9808b2` before
formatting), including 290 tests. Logs are at
`/tmp/<target>-khufu-roadmap-1.2.2-preflight-guard.out`.

### Helm arguments and caller tool lookup

Review 8125827154 identified that the test discarded the caller's tool path.
The pre-merge checks also found gaps in the Helm argument assertions. The
existing 308 test and Make lines leave 12 of 320. Allow 350 in total to check
all ordered arguments and prove a prerequisite on the caller's path runs while
the local Helm recorder retains precedence.

The caller-provided tar recorder failed to run before preserving `PATH`. All
ten focused tests passed after the repair. In isolated copies of the Makefile,
dropping `--set existingSecretName=probe-name`, `--namespace corbusier` or
`--values` independently failed the ordered argument assertion. The binding
test now checks the loaded record without testing its assertion helper in
isolation. Ruff and ty passed. Test and Make code totals 338 lines against the
integrated base.

### Binding key controls

The nine local gate logs for `7a45373` are at
`/tmp/<target>-khufu-roadmap-1.2.2-helm-arguments.out`. The test log records
290 passes. Review 8126122740 identified that removing the isolated assertion
test left the planned negative binding cases without automated coverage.

Each case now traces the original TOML, redirects just its variable to the
other recorded key in a fresh copy, and passes the serialized record through
the same full trace. Both redirected records must fail with the key mapping
diagnostic. Removing the key comparison in a disposable checkout caused both
cases to fail because the later source Secret error did not match. All ten
focused tests passed on the intact candidate. Ruff, ty and Pylint passed. The
test and Make code totals 350 lines, matching the allowance.

The repair's tested tree `b0fc29ad92422e0422b2cb8901a58499e39445d5` matches the
published commit. The nine gate logs at
`/tmp/<target>-roadmap122-r0913-repair.out` record the validation after the
Pylint argument-count repair. The comparison with `origin/main` also passed
`git diff --check`. The two negative cases use the same validator as the
original record.

### Render comparison and preflight controls

The comparison belongs to PR #59. PR #73 inherits the module from this branch.
The 350 lines of test and Make code consume the existing allowance. Allow 510
lines against `bf4d5c3` for one default-collected render test module, specific
diagnostic controls, Git replacement and pipeline failure cases. Allow 65
documentation lines for the distinction between those controls and the required
real Helm gate. Keep the fixture local to the test and limited to the fields
the comparison reads. Require independent failures for both variable bindings,
wrong Secret identity, key or optional flag, inventory drift and missing or
duplicate Deployments and application containers.

Both Deployment controls initially failed because inventory comparison masked
the workload count diagnostic. Checking the count first made both pass. All 26
focused Corbusier tests passed, including a replacement commit that
demonstrably redirects the pinned revision outside Make. A failed Helm process
producing partial output also failed Make despite a successful pipe reader. The
real `make test-corbusier-render` passed separately against chart tree
`7694372837d2513dce395113ba8314e2239450ab`.

In a disposable copy, disabling the Deployment, container, inventory or binding
count comparison individually failed two cases each. Disabling reference
comparison failed six cases. Removing pipeline failure propagation or Git
replacement protection independently failed its corresponding test. Logs are
`/tmp/59-render-red.out`, `/tmp/59-render-check.out`, `/tmp/59-render-real.out`
and `/tmp/59-render-mut.out`. Ruff, ty, Pylint and Nose passed. The test and
Make code totals 502 lines.

### Render control gate results

The binding repair at `dc9275b` passed all nine gates, including 290 tests.
Hosted Act validation 52145114322 and lint-test 52145114377 passed. Act
validation 52148213710 and lint-test 52148213723 also passed on
`510c2ac9a614b676b1f554e8489b016a52bf47da`.

The render controls at `27e12cf1682c69632e6c7e8b6ac88b702a09bffa` have tree
`1d3d665b05d1c820d34f8fcd55bcc62b2116ccf6`. All nine Make targets exited zero
in sequence. Logs are `/tmp/<target>-khufu122-render.out` for `fmt`,
`check-fmt`, `typecheck`, `lint`, `test`, `test-workflow-contracts`, `audit`,
`markdownlint` and `nixie`. Pytest passed 306 tests in 4.84 seconds with one
worker. Local actionlint disabled its ShellCheck integration. The audit
excluded the unpublished local package `khufu-cli` 0.1.0.

CI[^1] and Act Validation[^2] passed on merge
`3a4f2804e7eb476409445f2befe5a75cd3ef4f53` into
`bf4d5c35825d6f0ea357abf00ff3b38db3ac83be`. The hosted suite also passed 306
tests. Assessment 8127421773 found no remaining implementation defect in EP-M1
or EP-M2. GitHub listed no submitted reviews for PR #59 at this check. Refresh
the pre-merge checks and confirm formal review before merging.

### Formal review on 29 December 2026

Review 6541746704 on `ef0259f` requested five changes. Use structural matching
for the optional Secret reference, construct the values path with `Path` and
scope the standard input substitution with `unittest.mock.patch`. Three
additional controls reject a null source, an empty mapping and a ConfigMap
reference. All 29 focused cases passed with the following command.

```sh
.venv/bin/python -m pytest -q tests/test_corbusier*.py --tb=short
```

Applying both docstring requests caused the pinned Ruff 0.17.8 check to report
five missing return sections, one for each helper. Retain the five sections and
the existing lint policy. Focused Ruff, ty and Pylint passed after restoring
them.

### Reassessment after formal review

The lead revises the test and Make allowance from 510 to 515 net lines against
`bf4d5c3`. The five-line excess preserves the explicit fallback and exercises
missing Secret references separately from missing variables. No additional
product behaviour or dependency is authorized. The four Python files contribute
53, 123, 121 and 199 lines and the Makefile contributes 19. The separate
fixture has 103 lines. The guide uses 52 of 65 lines.

All nine gates passed on the repair, including 309 ordinary tests. The pinned
Corbusier render passed separately against chart tree
`7694372837d2513dce395113ba8314e2239450ab`. Hosted CI[^3] and Act[^4] passed on
`074e7a0`. The reviewer confirmed the three repairs and withdrew both docstring
requests. Assessment 8178801270 requested this accounting and status update.
Refresh the assessment and formal review on the new head.

[^1]: [CI run 52151916032](https://github.com/leynos/khufu/actions/runs/52151916032)

[^2]: [Act Validation run 52151916037](https://github.com/leynos/khufu/actions/runs/52151916037)

[^3]: [CI run 52476982208](https://github.com/leynos/khufu/actions/runs/52476982208)

[^4]: [Act run 52476982254](https://github.com/leynos/khufu/actions/runs/52476982254)

### Inventory controls after review 6541922223

All six inline threads were resolved. The subsequent pre-merge testing check
identified missing identity controls. The lead approves up to 35 further net
test lines (550 total) to exercise every resource name and the three remaining
resource multiplicities. Keep the 65-line guide limit. Exercise malformed
references through the full YAML comparison. Reject a kind-only comparison and
a comparison ignoring each auxiliary kind in separate disposable copies.

The repair adds 25 net test lines for 540 total. The guide remains at 52. All
40 focused cases passed. In a disposable copy a comparison of kinds alone
failed all five name cases. Independently omitting ServiceAccount, ConfigMap
and Ingress from both sides of the comparison failed exactly the three
corresponding cases each time. All failures reached the assertion requiring
rejection. The lease records the four logs in `identity59.YOEmqPb1`.

At `2c85fa4028d303ba757d3b4bcbe16afd89bcafde`, the full local suite passed 320
tests. The pinned Corbusier render passed with `make test-corbusier-render`
using the local bare Corbusier repository as `CORBUSIER_REPO`. Hosted lint-test
and Act validation passed. This proves render parity and inventory rejection.
Live operator deployment and downstream adoption remain separate work.
