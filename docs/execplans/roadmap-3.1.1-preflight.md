# Verify packaged resources and chart compatibility (3.1.1)

Status: APPROVED under the roadmap mandate. Branch `roadmap-3.1.1-preflight`.

## Purpose

Before a worker may install a platform, operators and applications must agree
on the locked Kubernetes version. A malformed or unavailable input must never
silently remove a chart from the intersection. Inspect the refusal for Wildside
without widening the application chart.

## Context and orientation

The 3.1.1 parent plan distinguishes EP-M1 inventory parsing from EP-M2
population and EP-M3 qualification. `khufu/platform/lock.py` already validates
six chart rows, both schema identities, fixture and sidecar digests and the
Helm pin. `khufu/platform/resources.py` refuses even a well-formed candidate.
CodeGraph found no compatibility evaluator. PyYAML is a development dependency.
Keep YAML extraction and independent Helm validation outside the runtime. No
earlier budget increase applies to this bounded part of the 1,600-line parent
scope.

## Conformance basis

Use the terms of reference, ADRs 0002 and 0004, design sections 7.1 and 7.4 and
roadmap 3.1.1 at `73991edc16684a9627305df3896cb07896e402ab`. M1 exercises the
parent plan's INV-CHART-COMPAT, INV-GVK-COVERAGE and INV-STATIC-NO-EFFECT on
candidate bytes. M2 retains the parent EP-M2 and EP-M3 obligations, including
full receipt verification.

## Constraints

Keep one lock model and no production override. Use fixed package paths,
perform no network discovery and never invoke Helm from the static check.
Preserve the refusal from `load_lock`. No dependency or chart change. A
candidate digest establishes byte agreement only. Never graduate it to a
supported release or infer provenance from a version string.

## Tolerances (exception triggers)

Use `git diff --cached --numstat 73991ed` before committing. Measure net lines
by whole file excluding ExecPlans. Allow 720 code lines for static admission,
resource reads, wheel controls, property and behavioural tests, 40
configuration lines for synthetic resources and 130 documentation lines for the
guide and receipts. Check each separately. Escalate a change in lock format or
dependencies or the need for wider range semantics.

## Risks

General Helm constraints include alternatives, wildcards and prereleases. Only
admit the observed subset for stable node versions. Reject every unsupported
form. Keep resource paths independent of lock-supplied text. A missing schema,
stale chart digest or repeated chart must halt preflight. Source receipts and
actual Helm comparison remain distinct.

## Verification plan

For a fixed stable node K, the intersection is non-empty precisely when all six
chart constraints accept K. An empty constraint permits every K. Compare stable
numeric tuples and distinguish release from the same version's prerelease.
Check boundary equality explicitly and generate stable minor versions on both
sides. Reject invalid suffixes, trailing tokens, incomplete inventory,
duplicate identities, tampered chart and Helm bytes and missing schema files.
Verify raw resources before JSON decoding. Keep the positive installed probe
isolated from the pristine wheel check. Use a malformed input with an
intentionally stale digest to distinguish byte verification from parsing. A
pure function without an execution port makes command dispatch impossible in
this slice.

## Milestones and steps

1. M1 adds `tests/test_platform_preflight.py` first. Execute
   `uv run --locked pytest -q tests/test_platform_preflight.py` before and
   after the change. Require a missing module failure, then passing cases. Cover
   `tests/features/platform_preflight.feature` with this example.

   ```gherkin
   Feature: Static platform checks
     Scenario: Wildside excludes the node
       Given six chart observations including Wildside
       When the locked node is outside the Wildside range
       Then the rejection identifies Wildside and its range
   ```

   Exercise the installed boundary with
   `uv run --locked pytest -q tests/test_platform_lock_wheel.py`. Inspect each
   consumer's exact Chart.yaml bytes. Compare the observed constraint using the
   installed Helm executable in a private directory. Run `helm version --short`,
   `sha256sum /usr/bin/helm` and
   `helm template probe . --kube-version 1.31.0`, then repeat at 1.36.1.
   Require explicit Wildside refusal on the latter and record revisions.

2. M2 remains blocked pending the merged Corbusier baseline, the positive
   installed-host receipt and the published Nile Valley bundle, approved
   operator pins, full CRD schemas and qualification references. Follow the
   parent plan to refresh bytes and verify sources and the installed candidate.
   Do not mark the roadmap complete in M1.

Run these gates sequentially. Require zero exits and no unapproved asset.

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
git diff --cached --check
```

M1 has no cluster effects. Revert the isolated checks together. On M2 failure
retain evidence, keep normal loading closed and reacquire exact source
artefacts before retrying.

## Progress

- [x] 2026-12-30 13:06 UTC. Verified #84 and four consumer chart sources.
- [x] 2026-12-30 13:12 UTC. M1 focused checks and Helm comparison passed.
- [ ] M2. Populate and qualify the lock through the parent plan.

## Surprises & discoveries

Three application charts omit the constraint. Wildside requires
`>=1.26.0-0 <1.32.0-0`. The observed node candidate is outside that range.

## Decision log

Lead review required exact bound and prerelease tests, malformed suffix
controls, duplicate and absent chart refusal and independent Helm evidence.
Task 4.1.3 stays conditional. A candidate incompatibility does not authorize a
wider chart range. Verify the qualified node and real deployment first.

## Outcomes & retrospective

M2 remains open. Operator versions from the candidate are not release pins.

### Static evidence

The missing evaluator and missing resource reader each failed focused
collection or execution before implementation. The combined command passed 28
cases, including the isolated installed-wheel refusal.

```sh
uv run --locked pytest -q tests/test_platform_assets.py tests/test_platform_preflight.py tests/test_platform_lock_wheel.py
```

The consumer metadata witnesses below list repository, revision and Chart.yaml
SHA-256 in order. Extract the file at `charts/<name>/Chart.yaml`, adding the
`deploy/` prefix for Wildside. Place each unmodified file in a separate
directory with a single static ConfigMap template named `preflight`. This
isolates the chart compatibility decision from unrelated values and does not
render the complete workload.

```plaintext
episodic 1b2330295e24200e57a8aa6876efdd4eca49654b
e255459fb576176b9cd958df26f29faaf1a82671a70e3044dd7019d3c9581df4
wildside 6d6bd23aaf9d4124b0326776bc2a533eae54e6c0
61761eaefa9cd3980c0dc706bf5fdc51e52b08ecee886927bbe281a87956dedd
corbusier 74427e0c739319aa88eabe4222ecbad3ecc6dc9d
6ff9f5a5305a499e0dbca47f0dd8dac5aa51ffef18bb7306b00507947e1fb564
ghillie e3fb6d2d7e06468f3455609cba1b9b77b202835e
8c580622ba9b06eb983d807bbc1e7d99927585ec7b5b03f884377c944e1d8681
```

The host reported Helm `v4.1.1+g5caf004` and executable SHA-256
`18c7ebacdc96555acd877fb14ffa2e06f32267af616819f3843a3b1db886065d`. The static
evaluator agreed with all 20 real Helm observations. At 1.25.9, 1.26.0, 1.31.0,
1.32.0 and 1.36.1 the three unconstrained charts returned the marker. Wildside
returned it at 1.26.0 and 1.31.0 and Helm reported an incompatible Kubernetes
version for the other three. This host binary is an observation, not an
approved pin. No cluster was created.

Revision 2, 2026-12-30. Added the resource and range checks, isolated wheel
refusal and host metadata comparison. The operator charts and full installation
receipts remain in M2. No chart was widened.

Revision 3, 2026-12-30. Two additional controls showed that a repeated fixture
identifier and a non-standard JSON constant survived decoding. Reject both
before returning any bytes. Separated Helm identity verification from the chart
decision after CodeScene review. Qualification remains open.
