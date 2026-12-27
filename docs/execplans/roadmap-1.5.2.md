# 1.5.2. Validate local workspaces against the selected Khufu toolchain

Status: APPROVED after expert review under the owner mandate.

## Purpose / big picture

A developer should be able to inspect sibling applications from an unrelated
working directory. If the workspace names a floating toolchain or its identity
differs from the independently selected toolchain, discovery must refuse the
workspace before opening a consumer. A correct pin permits read-only discovery
of the declared applications in deterministic order.

## Conformance basis

Follow [roadmap 1.5.2](../roadmap.md), [design](../khufu-design.md) sections
4.3, 5 and 6.1, and [ADR 0001](../adrs/adr-0001-implementation-home.md),
especially the release identity and candidate rules. ADR 0002 continues to fix
the substrate. This worktree starts at 1.5.1 revision
`93f57e61b6d9b0b63d56243d345d4999a004a6a2`. Parent integration is pending.
Reconcile the actual parent and its gates before publishing. Read AGENTS.md,
docs/contents.md, the 1.5.1 ExecPlan and the developer and user guides.

ADR 0001 lines 95–105 define the requirements file as the release lock and
require consumers to verify both its SHA-256 and the wheel SHA-256. Lines
127–132 distinguish the estate manifest's commit SHA from the workspace
requirement for an exact distribution version with hashes. Accordingly the
workspace carries both verified hash fields. Keep tag and commit provenance in
the release or candidate evidence, outside the workspace schema.

## Context and orientation

The 1.5.1 decoder reads a single application. Its closed-table helpers in
`khufu/schemas/contract_fields.py` already implement JSON Pointer escaping and
safe locations. A JSON Pointer identifies a field by slash-separated components
with tilde and slash escaped. Its application service
`khufu.application.contract.discover` reads a bounded checkout through
`ContractSource`, implemented by `khufu.adapters.contract.Checkout`. Reuse
those boundaries, including the shared failure envelope and exit taxonomy. Do
not apply the application's prohibition on parent paths to a workspace mapping.
Containment begins again inside each selected checkout.

## Constraints

Read only the explicitly selected local workspace and mappings. No implicit
search, network, registry queries, dependency resolution, installation, imports
from applications, hooks, prompts or credential interpolation. Never infer a
wheel hash from installed package metadata or use the workspace as its own
authority. Inputs must come from an independent local selection with known
identity. Fail closed if selection evidence is absent. Do not fetch a release
to make a unit test pass.

Keep estate governance, release receipts, runtime reporting, CLI list/get,
profile precedence, platform compatibility and check trust with their own
roadmap tasks. No new runtime or development dependencies. No release,
candidate adoption or deployment claims.

## Interfaces and dependencies

Define version 1 in the design and guides, using closed TOML tables.

- Require integer `schema_version = 1`, a non-empty `[applications]` mapping
  of application IDs to checkout directory strings and a `[toolchain]` table.
  Reuse the application identifier grammar. Resolve relative paths against the
  workspace file's directory. Permit explicit local absolute paths and sibling
  paths. Never expand shell variables or a home-directory shorthand.
- The toolchain requires `distribution` equal to `khufu-cli`, `version` in
  canonical ASCII `X.Y.Z` or explicitly selected `X.Y.ZrcN` form, and
  independent `wheel_sha256` and `release_lock_sha256` as 64 hexadecimal digits
  each. Normalize digest casing, preserve exact version spelling and reject
  tags, ranges, wildcards, URLs, local version suffixes and the unrelated
  `khufu` distribution. No implicit candidate selection or path override of a
  release pin.
- Keep immutable validated identity and workspace values in the domain.
  Share identity validation between the workspace and independent selection.
  The selection contains the actual distribution, version and both digests.
  Require the caller to supply it explicitly. An explicit local candidate may
  be used for testing via a caller-selected wheel path and independently
  measured local inputs. This does not constitute a release receipt.
- Keep TOML decoding pure in schemas. Reuse the safe field reader and separate
  workspace diagnostics from contract diagnostics. A narrow port provides
  workspace bytes and a consumer source per mapping. The filesystem adapter
  anchors mapping paths to the selected file. The application service checks
  the complete independent identity before even resolving a mapping. Until
  equality succeeds, never construct a Checkout, stat or canonicalize a
  consumer path, enumerate directories, read a contract or inspect consumer
  metadata. Then call the existing discovery service and compare each declared
  ID to its mapping key. Return immutable entries sorted by ID. Include no
  machine renderer in this service.

## Verification plan

Model a pin as a tuple of distribution, version and two digests. Both inputs
must be well formed. Acceptance requires equality of every component. Changing
even one component must prevent any consumer read. Equality is reflexive for
valid canonical values. Digest case normalization is idempotent. Trust Python's
TOML parser, standard digest implementation and the caller's independent
authority. The schema check cannot prove the identity of the bytes that were
installed. Exercise these finite rules with independent examples and generated
properties. No new solver or proof extension is warranted.

Distinguish `INVALID_TOOLCHAIN_PIN` for invalid syntax and
`TOOLCHAIN_PIN_MISMATCH` for a valid but different selection. Use stable field
pointers and the existing input and conflict exits respectively. Reject missing
evidence, unsupported schema versions, unknown fields, malformed UTF-8,
duplicate TOML keys, boolean versions, empty tables and wrong types. Return
safe deterministic alternatives without raw values, parser text or local paths.
Include invalid keys containing slash and tilde, missing checkouts and ID
mismatches. Reuse the consumer's contained-path refusal.

Generate canonical versions and one-field mutations with Hypothesis. Include
malformed digests, whitespace, Unicode digits, leading zeroes, wildcard and
range syntax, final versus candidate, and matching versions with different
hashes. A trap at the first consumer source construction records each call.
Require zero calls on invalid, missing or mismatched pins, including an
unresolvable mapping that would fail if statted. On a correct identity, require
the trap to fire so an inert fake cannot satisfy the control. Use pytest-bdd
with sibling directories, reversed declaration order, foreign working
directories and an application contract pointing outside its root. Pair a
focused syrupy snapshot with semantic assertions over code, exit, pointer and
alternatives. Verify canaries never reach errors or streams.

## Plan of work and milestones

EP-M1 delivers a usable installed workspace reader. Start with failing tests
for a valid workspace, malformed and mismatched pins and a trapped consumer.
Implement the identity model and strict parser first, then resolve checkouts
through 1.5.1 and document the public library call. In separate isolated tests,
disable the version guard and one digest comparison in turn. Require the
relevant negative case to fail on its substantive assertion. Restore only the
mutations and repeat green. Validate the documentation examples against the
actual API and check off 1.5.2 only after acceptance.

### Installed consumer witnesses

Prepare fresh sibling copies of the following revisions in the leased scratch
area. Overlay only the versioned fixtures from `tests/fixtures/contracts/` as
`.khufu.toml`. Preserve the real chart, Dockerfile and values references.

- Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` declares writable
  `/tmp`, Alembic bootstrap, the series-profile operation and the top-level
  `existingSecretName` binding.
- Ghillie `bbdfa6177783d620ec905c1f3171669bdb07c6a1` uses the nested
  `secrets.existingSecretName` binding, `GHILLIE_DATABASE_URL`, the async URI
  codec and the deterministic report operation.

Build a local wheel and a local hash-pinned requirements fixture from locked
runtime dependencies. Append a hash-pinned requirement for the actual candidate
wheel to the exported dependency list before measuring the file. Independently
read the distribution name and version from the selected wheel's single
dist-info METADATA file. Hash the entire selected wheel file and the completed
local lock with SHA-256. Compare the installed distribution version with the
selected wheel version. Never derive any of these expected values from the
workspace. Alter the wheel bytes and the lock bytes independently in separate
temporary copies and require refusal with the original workspace. Record the
candidate source revision separately. These measurements establish only a
selected local candidate. A release still requires the immutable tag commit and
both hashes verified against independent estate evidence. Exercise the
installed service from a third directory. Assert both identities and the
consumer differences above. Change one digest without changing the version,
require a mismatch, then restore and repeat. Record the exact local candidate
and commands. The local requirements fixture is test input only. It cannot
prove a published release, estate pin, driver availability, migrations or live
application behaviour.

## Concrete steps and acceptance

Run in the dedicated worktree on CPython 3.14. Capture statuses and bounded
logs with pipefail. Run gates one at a time through the designated runner.

```sh
git branch --show-current
git status --short
uv run --locked pytest -q tests/test_workspace.py tests/test_workspace_discovery.py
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
uv build --wheel --out-dir build/workspace-wheel
uv export --locked --no-dev --no-emit-project --format requirements-txt --output-file build/workspace-wheel/runtime.txt
wheel=$(find build/workspace-wheel -maxdepth 1 -name '*.whl' -print -quit)
version=$(uv version --short)
digest=$(sha256sum "$wheel" | cut -d' ' -f1)
printf 'khufu-cli==%s --hash=sha256:%s\n' "$version" "$digest" >> build/workspace-wheel/runtime.txt
sha256sum "$wheel" build/workspace-wheel/runtime.txt
uv venv --python 3.14 build/workspace-wheel/.venv
UV_PROJECT_ENVIRONMENT=build/workspace-wheel/.venv uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python build/workspace-wheel/.venv/bin/python build/workspace-wheel/*.whl
```

Record the exact isolated Python invocation in this plan when the API is
implemented. Use the installed interpreter with `-I`, require both consumer
assertions and compare the mismatch to its exact pointer and code. Check
CodeScene on changed files and the published parent delta. Require zero exits
except deliberate red controls. Missing inputs block their checks.

## Tolerances (exception triggers)

Measure additions minus deletions by purpose with
`git diff --cached --numstat 93f57e6`, excluding ExecPlans and adjusting for
parent integration. Allow 950 Python lines comprising model and schema (270),
ports and discovery (200), tests and installed witness (380) and contingency
(100). Allow 140 fixture and snapshot lines, 120 guide and design lines and no
configuration changes. Keep code files under 400 lines. Reassess before
expanding any category or altering a design decision.

## Risks

A self-comparison would pass every well-formed pin. Require independent input
and prove each comparison matters. A workspace may legitimately name siblings.
Test that an application cannot use that freedom for its own chart paths. An
exact version alone cannot verify a wheel. Keep the two digest fields distinct
and document the caller's responsibility for provenance.

## Idempotence and recovery

Discovery performs no writes. Repeat against unchanged inputs from a foreign
working directory. Keep fixture copies and generated wheels scoped to this
task. Restore negative-control edits before staging. Repair failed gates and
repeat on the exact candidate. Revert only this task's commits on rollback. No
checkout, cluster or external release needs modification.

## Progress

- [x] 27 December 2026 13:41 UTC. Reconciled ADR 0001 and parent boundaries.
- [x] 27 December 2026. Incorporated expert review of pin provenance and access
      order.
- [ ] EP-M1. Implement and verify the installed reader.

## Surprises & discoveries

The release identity includes both wheel and lock hashes. Consumer contracts
remain independently rooted even when the workspace names siblings.

## Decision log

Keep a caller-selected identity separate from workspace data so the same
comparison can later use the estate manifest without network discovery.

## Outcomes & retrospective

Awaiting the red controls and installed-candidate evidence.

## Revision note

Initial draft covers strict identity validation and actual consumer paths.

Expert review clarified that commit provenance belongs to release evidence.
Both hash checks now precede every consumer metadata access. The local
candidate witness measures selected files independently of workspace input.
