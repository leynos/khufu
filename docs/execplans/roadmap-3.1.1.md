# 3.1.1 Package and fingerprint the platform lock

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current as work proceeds.

Status: APPROVED. EP-M1 passed the nine local gates and hosted checks at
`b86c6b8`. EP-M2 and EP-M3 remain open pending prerequisite verification,
population and qualification.

Branch: `roadmap-3.1.1`

Roadmap item: `3.1.1` in `docs/roadmap.md`

## Purpose / big picture

Khufu needs one immutable platform lock in every installed release. The lock
names the exact tool, operator, image, CRD-schema, and shared-fixture inputs
that a validation environment uses. A maintainer can inspect its source
revisions and digests, calculate the environment fingerprint without network
discovery, and see which evidence qualifies the combination.

The observable result is an installed Khufu candidate whose package contains
one schema-valid `platform.lock.toml`, whose lock and platform fingerprints are
reproducible, and whose preflight refuses an empty compatibility intersection
or missing required CRD schema before deployment. For example, the locked
Kubernetes version must satisfy the declared ranges of every selected
application chart and platform operator. A lock with an absent CNPG `Cluster`
schema, or with a Valkey chart constraint incompatible with the locked node
version, must fail before any cluster command runs.

The work is split at the actual dependency boundary. The parser, canonical
fingerprint rules, package-resource access, and negative controls can be
implemented independently. A real lock cannot be populated or called qualified
until Corbusier's operator baseline (1.2.2), authenticated host qualification
(2.1.2), and Nile Valley's ADR 0004 fixture artefact are available and
verified. Do not replace these missing inputs with the older design inventory,
synthetic operator pins, or the candidate readings recorded by 2.1.2. Do not
claim cold-install or existing-environment reconciliation; downstream task
3.1.2 owns those live operator-install gates. Do not make 3.1.2 a prerequisite
for completing 3.1.1: that would reverse the roadmap dependency. Instead, 3.1.1
records static qualification evidence and makes uncompleted live evidence
classes explicit; the bundle is not described as supported until 3.1.2 supplies
the live receipts.

## Constraints

- Preserve the fixed Linux, rootless Podman, kind, kubectl, and Helm substrate
  in ADR 0002. The lock is data for the one engine; it does not select a
  provider, container engine, operator implementation, or fallback.
- Keep domain parsing, canonicalization, and compatibility decisions pure.
  Use the existing application-service and adapter direction. Do not add a
  second lock reader or execution path.
- Package the lock and its referenced schemas and fixture specification with
  Khufu. Ordinary use reads only packaged, pinned resources and never fetches a
  moving source or resolves a version from the network.
- The lock is not an application override layer. A consumer contract cannot
  replace versions, digests, schemas, operator charts, or node configuration.
- Use only exact immutable upstream source revisions, artefact digests, and
  chart metadata in a populated lock. Labels such as `latest` or version text
  without the corresponding verified digest do not qualify an input.
- Preserve CPython 3.14 and locked wheel installation. Do not introduce a
  build-time Rust toolchain or an unapproved dependency. If the existing
  implementation cannot evaluate Helm's `kubeVersion` constraints correctly,
  stop and record the smallest dependency or parser decision before changing
  the approved dependency set.
- Do not edit the accepted ADRs. If Nile Valley must adopt or publish a
  source artefact, do that in a separate Nile Valley PR linked to this task; do
  not hide that change in Khufu.
- Do not mark roadmap 3.1.1 complete while either required predecessor or the
  source-owned fixture artefact is absent. Do not claim live operator
  qualification before the cold-install and existing-environment evidence in
  3.1.2 exists.
- Keep every changed Python file below the repository's 400-line limit.
  Historical design and source snapshots are evidence, not current authority
  for the lock values.

## Tolerances (exception triggers)

Compare implementation changes with base
`1b30b62f206bdbbc0df8643a8fbca3b204c92c31`. Exclude this ExecPlan from every
file and line budget. Count code, configuration, and documentation
independently. Use
`git diff --numstat 1b30b62f206bdbbc0df8643a8fbca3b204c92c31` and classify by
purpose: Python production and tests are code; lock, schema, package data and
CI/Make wiring are configuration; guides are documentation. Count net lines per
category; no category can borrow another's unused budget.

The surveyed lock-specific source and schema sizes are not yet available: the
ADR leaves the upstream artefact layout open, and the Nile Valley owner has not
published the source artefact. The following are planning ceilings, not a claim
that the source inventory has been measured. Re-estimate before the first
implementation milestone that vendors upstream schemas. If any proposed ceiling
is too small for the exact upstream sources, revise this plan before
implementation rather than trimming or weakening schemas.

- Files: stop above 24 non-ExecPlan files.
- Code: stop above 1,600 net lines across `khufu/platform/`, its callers, and
  `tests/test_platform_lock*.py` and `tests/test_platform_compatibility.py`.
- Configuration: stop above 8,000 net lines across the packaged lock, vendored
  fixture JSON, required CRD schemas, package-data rules, and test/build
  configuration. This budget includes imported schemas; there is no generated
  schema exclusion.
- Documentation: stop above 400 net lines across the design, developer and
  user guides, and non-ExecPlan references.
- Interface: stop if a consumer-facing flag, contract field, or new public
  extension point is required.
- Dependencies: stop if an additional runtime package or non-wheel build
  requirement is required; record the exact constraint and options first.
- Architecture: stop if the design needs a new adapter, a production
  provider/engine abstraction, network discovery, or an alternate lock source.
- Iterations: stop after three unsuccessful focused attempts at one
  compatibility or digest fault; preserve the failing control and evidence.
- Ambiguity: stop if upstream ownership, canonicalization, artefact identity,
  or supported chart-set semantics remain ambiguous after the named owners'
  evidence is available.

The comparable plan `docs/execplans/roadmap-2.1.2.md` uses 2,100 net Python and
test lines and 200 guide/fixture lines for a much broader authenticated
environment-creation slice. `docs/execplans/roadmap-1.4.3.md` records 811 net
code and test lines for bounded protocol work. Neither is a platform-lock
estimate. No prior platform-lock budget revision is recorded in this tree. The
lower code ceiling here reflects a focused lock contract; the larger
configuration ceiling accounts for source-owned fixture and CRD schema data. No
previous increase is treated as permission to exceed these ceilings.

## Risks

- Risk: Nile Valley has not adopted or published the ADR 0004 artefact.
  Severity: high. Likelihood: high. Mitigation: implement only schema,
  canonicalization, and packaging groundwork until a separate Nile Valley
  change supplies an exact revision, bytes, digest, schema contract, and
  immutable reference. Leave populated-lock acceptance blocked.
- Risk: Corbusier's recorded source does not establish a current operator and
  CRD tuple. Severity: high. Likelihood: medium. Mitigation: require the 1.2.2
  baseline record and verify each immutable chart, image, and schema digest
  against its source before writing a candidate lock.
- Risk: a usable rootless host or the positive 2.1.2 result is unavailable.
  Severity: high. Likelihood: medium. Mitigation: retain pure and installed
  wheel checks; do not substitute mocks for real host evidence or mark live
  qualification complete.
- Risk: a nominal Kubernetes version is not accepted by one selected Helm
  chart or operator requirement. Severity: high. Likelihood: medium.
  Mitigation: evaluate exact locked input versions against each exact source
  constraint, report each conflicting source, and include an empty-set negative
  control.
- Risk: schema coverage may silently omit a required resource or validate a
  different CRD version. Severity: high. Likelihood: medium. Mitigation: map
  every required GVK to one schema source and digest, fail on missing or
  ambiguous mappings, and mutate a required mapping in a negative control.
- Risk: evidence and lock references can become recursive if each hashes the
  other. Severity: medium. Likelihood: medium. Mitigation: reference an
  immutable evidence ID and packaged or release-pinned receipt; the receipt
  records the canonical lock digest. Do not place a receipt digest inside the
  lock if that digest includes a lock hash that includes the receipt digest.

## Progress

- [x] (2026-12-27 18:00Z) Read task 3.1.1, governing docs, ADR 0004, and the
  2.1.2 plan; requested and received Nile Valley baseline status.
- [x] (2026-12-27 18:00Z) Drafted dependency-aware plan. The fixture source
  candidate remains unmerged; 1.2.2 and positive 2.1.2 host evidence remain
  unverified.
- [x] (2026-12-27 18:07Z) Applied the lead's expert-review constraints and
  reconciled the 3.1.1/3.1.2 dependency.
- [x] (2026-12-27 18:07Z) Updated the plan with OpenTofu source-baseline
  receipts and the unmerged fixture-bundle candidate identity.
- [x] (2026-12-27 18:07Z) Independent plan review findings were incorporated;
  the plan is approved for implementation when its stated prerequisites land.
- [x] (2026-12-27 18:34Z) Implemented the independent static model, shared
  fingerprint preimage and fail-closed loader. The focused run passed 351 tests.
- [x] (2026-12-27 18:41Z) `EP-M1` Local and hosted gates passed at `7615e7f`
  for the static model, digest, resource loading and refusal controls.
- [x] Verify the EP-M1 integration with `227d77d`. All nine local gates
  passed and both hosted workflows passed with 1,313 tests.
- [ ] `EP-M2` Integrate exact Nile Valley fixture bytes and the 1.2.2 source
  baseline; package the populated lock, schema set, and immutable evidence
  references.
- [ ] `EP-M3` Verify chart/operator compatibility and CRD coverage, qualify
  the installed artefact, and record the pending live 3.1.2 evidence classes.
- [ ] Reconcile the 2.1.2 predecessor and required evidence; only then decide
  whether 3.1.1 acceptance is complete.

## Surprises & discoveries

- Observation: an OpenTofu source render and candidate fixture bundle exist,
  but they are not yet merged or promoted. Evidence: source revision
  `305032db6c0380304f8503aef02ea41eb66f5a08`, two receipts listed in Context,
  and the uncommitted `shared-fixtures.json` candidate digest. Impact: these
  are exact source witnesses but not an approved Khufu lock or live
  qualification; M2 must verify the merged source and schema.
- Observation: 2.1.2 records candidate tool observations but explicitly says
  no platform lock exists and leaves actual host qualification open. Evidence:
  `docs/execplans/roadmap-2.1.2.md`, current base. Impact: candidate values may
  guide schema tests but cannot be represented as qualified pins.
- Observation: CodeGraph finds the installed-package wheel policy tests and
  the `khufu.platform` package boundary, but no existing platform lock or
  fingerprint implementation. Impact: implement the lock contract in the
  existing platform package; do not create a parallel subsystem.

## Decision log

- D1. Decision: separate lock identity from environment fingerprint.
  Rationale: the canonical lock digest identifies the validated lock model; the
  platform fingerprint additionally includes the effective configuration
  required to compare environments. This preserves the design's distinction
  between a packaged lock and an environment's effective platform. Date/Author:
  2026-12-27, planning agent.
- D2. Decision: align the planned vendor contract on one canonical,
  language-neutral JSON bundle, `fixtures/platform/shared-fixtures.json`, with
  schema sidecar `fixtures/platform/shared-fixtures.schema.json` and `$id`
  `urn:nile-valley:fixture-specifications:1.0.0`. Canonical bytes are UTF-8
  without BOM, object keys sorted by Unicode code point, compact `,` and `:`
  separators, `ensure_ascii=false`, no non-finite numbers or JSON floats, and
  no trailing LF; fractional quantities are schema-defined strings. Rationale:
  ADR 0004 permits one canonical JSON bundle or a sorted per-file digest
  manifest; one bundle gives both repositories one exact SHA-256 input. The
  selected implementation is one digest-addressed JSON bundle, not both
  alternatives. Its source publication and later estate promotion are separate:
  a source commit and verified digest identify bytes, while the estate manifest
  moves only after a candidate release passes its regression matrix. This
  format is coordinated with the separate Nile Valley plan. A source branch now
  has candidate bytes, but no merged upstream revision or published baseline.
  Khufu must not vendor unmerged data; reconcile against the exact source PR
  before M2. Date/Author: 2026-12-27, planning agent.
- D3. Decision: a lock's evidence reference names an immutable evidence ID
  that maps to one packaged JSON receipt; the receipt records the canonical
  lock digest. The release's wheel digest covers both resources. Do not put the
  receipt digest inside the lock. Rationale: this binds the receipt to the
  exact release without a self-referential hash. Date/Author: 2026-12-27,
  planning agent.
- D4. Decision: keep the actual populated lock and its qualification blocked
  until the source artefact, 1.2.2, and 2.1.2 are verified. Rationale: a
  plausible pin is not evidence that the estate owns or qualifies that tuple.
  Independent model and packaging work remains eligible. Date/Author:
  2026-12-27, planning agent.

- D5. Reuse the version-one preimage from `khufu.domain.environment` for both
  candidate and locked inputs. The earlier survey missed `Creation.encoding`.
  Preserve its compact sorted ASCII JSON, ordered arrays, node reference and
  digest fields. Keep admission in the existing domain code. A parsed lock
  never replaces authenticated inputs. The first closed schema admits exactly
  the two required GVKs, singleton tool versions and the four consumer and two
  operator charts. Confirm the full inventory and review any widening at M2.
  Date/Author: 2026-12-27, implementation agent.

## Outcomes & retrospective

The static reader and wheel boundary pass the focused EP-M1 controls. The
existing creation workflow retains its own candidate checks. EP-M1 passed at
`7615e7f`. No consumer, production lock, source pins, supported platform or
live qualification is claimed. Population still requires the source publication
and predecessor evidence below.

## Context and orientation

This plan is based on Khufu commit `1b30b62f206bdbbc0df8643a8fbca3b204c92c31`,
branch `roadmap-3.1.1`. The roadmap names 1.2.2 and 2.1.2 as prerequisites.
Both are still open in the ledger; neither is treated as satisfied by this
draft.

The design places `platform.lock.toml`, operator manifests, and CRD schemas in
the existing `khufu/platform/` package (§5.1). `khufu-design.md` §7.1 says the
lock must cover kind, the Kubernetes node image and digest, supported rootless
Podman versions, exact Helm version and executable SHA-256, kubectl
compatibility, storage provisioner, operator chart artefacts and digests,
controller images, CRD schemas, PostgreSQL and Valkey images, and optional
components. It must record the shared fixture specification revision and
digest. Application contracts may not overlay it. The lock's qualification
reference must point to evidence; a version label is not qualification.

ADR 0004 names Nile Valley's `infra/modules/cnpg/manifests.tf` and
`infra/modules/valkey/manifests.tf` as specification producers. It assigns
fixture ownership and production operator pins to Nile Valley, and requires
Khufu to vendor one pinned revision without network reads during ordinary
validation. It deliberately leaves the artefact file layout to 3.1.1. Its
example CNPG chart version and production defaults are historical examples, not
approved local-validation pins.

The initial baseline report found no current Nile Valley artefact, published
revision, digest, publication route, active PR, or implementation receipt.
Subsequent review produced an unmerged source candidate. At source revision
`305032db6c0380304f8503aef02ea41eb66f5a08`, an OpenTofu 1.13.2 console render
produced CNPG and Valkey receipts at the leased path
`/home/leynos/.lody/repos/github---leynos---khufu/bare.git.scratch/active/marathon-bb12e9bc/nv311cg/`:
`cnpg.json` SHA-256
`88298e4c6d5a502aaafb4d8ae4c4333ca838a28538c5ce07b84d7e914d9f93d5` and
`valkey.json` SHA-256
`55b0039e66ed4808d3e975eec5bc1819ad9461beeaa431342f8eb7192f34fc82`. These are
source-render receipts, not local operator or Khufu qualification. The observed
chart defaults are CNPG `0.26.1` from `https://cloudnative-pg.github.io/charts`
and Hyperspike Valkey operator `0.0.60` from `oci://ghcr.io/hyperspike/helm`.
The observed resource identities are `postgresql.cnpg.io/v1` `Cluster` in
`databases` named `nile-valley-pg-main` and `hyperspike.io/v1` `Valkey` in
`valkey` named `valkey`. Their source is
`infra/modules/{cnpg,valkey}/variables-core.tf` lines 63–104 and `manifests.tf`
line 77 at that revision. Recheck the refs rather than treating these line
numbers as durable.

The separate Nile Valley plan proposes `fixtures/platform/shared-fixtures.json`
and `fixtures/platform/shared-fixtures.schema.json` with schema ID
`urn:nile-valley:fixture-specifications:1.0.0`. It proposes canonical UTF-8
JSON without BOM or trailing LF, Unicode-code-point key ordering, compact
separators, non-ASCII UTF-8, and rejection of floats and non-finite numbers. The
`khufu-3.1.1-fixture-spec` branch has an uncommitted candidate at
`fixtures/platform/shared-fixtures.json` with reported SHA-256
`9f9838fcb5d4e722a463179e6e587ce7b3919065985eb509574163176341d25b`. This is not
a merged upstream revision or published baseline, and its schema sidecar still
needs review. The Nile Valley source PR must publish the exact commit,
canonical bytes, schema, and SHA-256. Its publication identifies the source
revision; the separate estate-manifest promotion remains pending until the
candidate Khufu release passes the estate matrix. Reconcile the merged source
commit and independently recompute the bytes and digest before vendoring.

Before `EP-M2`, the Nile Valley owner must land the source-owned canonical
bundle and sidecar schema in its own PR, publish the exact commit and computed
SHA-256, and make its own CI validate the schema and render from those bytes.
That source publication does not promote the artefact as the estate baseline.
Promotion stays a separate `validation-estate.toml` change after a candidate
Khufu release passes the estate matrix. The Corbusier baseline owner must land
task 1.2.2, and the 2.1.2 owner must provide its positive installed-host
receipt. Khufu's task can then consume those exact receipts; it cannot mark
these owner-owned source changes done itself.

The full selected chart inventory is all four current estate consumers. Every
selected chart must be present at an immutable consumer revision with its
`Chart.yaml` bytes and constraint recorded; a missing checkout or chart is a
failure, never a skipped row or an implicit subset. The following consumer SHAs
are source witnesses from prior CodeGraph reconnaissance only, not qualified
chart or runtime receipts: Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c`,
Corbusier `063a499f1702e4cdcfc9f6a2bc4286df3e76d30c`, Ghillie
`bbdfa6177783d620ec905c1f3171669bdb07c6a1`, and Wildside
`7365676d65d9f83baf639b3cce6b666b6abc3544`. Refresh those exact refs and
inspect each chart's current `kubeVersion` when implementation starts. The
2.1.2 plan's observed kind, node, Podman, kubectl, and Helm values are
candidate evidence only; it explicitly says no platform lock exists and
positive host qualification remains open.

The existing runtime-wheel policy tests in `tests/test_runtime_wheels.py`
already require locked wheel installations and reject unhashable source or
archive drift. Reuse those packaging conventions. Use the existing
`khufu.platform` package, no new port, and only the repository's configured
Python and Markdown gates. Applicable frameworks are pytest, pytest-bdd,
Hypothesis and the installed-wheel checks included by repository tests. Syrupy
snapshots are not required because lock and fingerprint behaviour has direct
semantic assertions. The reference commands are `make check-fmt`,
`make typecheck`, `make lint`, `make test`, `make audit`, `make markdownlint`,
and `make nixie`.

Budget survey: CodeGraph found no lock implementation to extend; source-owned
fixture and CRD byte counts are unavailable until upstream publishes them. The
nearby 2.1.2 plan budgeted 2,100 net Python/test lines and 200 guide or fixture
lines; 1.4.3 records an 811-line code/test change. Neither is a comparable
platform-lock implementation. Accordingly, budgets above include explicit
configuration headroom but require a new measured source survey before
vendoring any upstream schema.

## Conformance basis

The exact governing blobs at the planning base are:

- Terms of reference, `docs/terms-of-reference.md`, blob
  `d9714ae64f41c8a238356182aa697840261462b0`, especially §§5–8 and the
  responsibilities in §8.
- Design, `docs/khufu-design.md`, blob
  `28c68eef6d695dca4b812497020f60db559aa550`, especially §§1.1, 4.2, 5.1, 7.1,
  7.4, 8.2, 12.1, and 15.3.
- Context, `docs/context.md`, blob
  `6b841752c3ffac193960312cc40359d1d4fcc01f`, definitions of platform lock,
  platform fingerprint, platform bundle, and workspace.
- Roadmap, `docs/roadmap.md`, blob
  `63885e9208415c722ca8ff66b3c9dd11a0346e35`, items 1.2.2, 2.1.2, 3.1.1, and
  3.1.2.
- ADR 0004, `docs/adrs/adr-0004-shared-fixture-specifications.md`, blob
  `35fd3656ccf908bc664f1b904728176a4c279fa7`.
- Developer guide, `docs/developers-guide.md`, blob
  `d2ac6e18efa06b7892913659bfee6fdab081a63b`, especially installed wheel and
  frozen platform fingerprint guidance.
- 2.1.2 ExecPlan, `docs/execplans/roadmap-2.1.2.md`, at the base tree; use it
  as pending predecessor evidence, not as proof that its host milestone passed.

Requirements and gaps:

- `REQ-LOCK-IMMUTABLE`: every environment uses the single release-packaged
  lock and consumer contracts cannot override it (§§4.2, 7.1).
- `REQ-LOCK-SOURCES`: every selected source is pinned by immutable revision
  and digest, including ADR 0004's fixture specification.
- `REQ-LOCK-SCHEMAS`: every resource required by the selected bundle has an
  unambiguous exact CRD schema mapping; missing coverage fails closed.
- `REQ-LOCK-COMPAT`: the locked Kubernetes node version satisfies all selected
  consumer chart and operator constraints before deployment.
- `REQ-LOCK-EVIDENCE`: the lock exposes stable qualification-evidence
  references; a version string alone cannot claim support.
- `REQ-LOCK-PACKAGE`: the built and installed wheel contains the exact lock,
  fixture specification, schemas, and receipt references used by the runtime.
- `GAP-ESTATE-SOURCE`: Nile Valley has no verified adopted fixture artefact,
  source revision, digest, or publication route in current evidence.
- `GAP-CORBUSIER-BASELINE`: task 1.2.2 remains unchecked, so operator resource
  identities and fields lack their required current baseline record.
- `GAP-HOST-QUALIFICATION`: 2.1.2 has not supplied positive installed host
  qualification; candidate readings are not a qualified lock.
- `GAP-CHART-SET`: four consumer source SHAs are witness pins only; their
  current chart constraints and exact selected set must be refreshed before
  compatibility evidence is recorded.

Traceability: ToR §§7.1–7.2 and Design §§4.2, 5.1, and 7.1 map to
`REQ-LOCK-IMMUTABLE` and `REQ-LOCK-PACKAGE`, discharged by `EP-M1`/`EP-M2` and
the lock-schema, immutability, and installed-wheel tests. Design §§7.1 and 7.4
map to `REQ-LOCK-SCHEMAS`, `REQ-LOCK-COMPAT`, and `REQ-LOCK-EVIDENCE`,
discharged by `EP-M2`/`EP-M3` and the provenance, schema-coverage, and
empty-intersection tests. ADR 0004 maps to `REQ-LOCK-SOURCES` and `EP-M2`'s
exact vendor revision/digest assertion. Design §7.1's cold-install and
existing-environment requirement is not discharged here; it maps to roadmap
3.1.2's live installation and reconciliation evidence. That downstream work
does not gate completion of 3.1.1, but it does gate describing the bundle as
supported.

## Verification plan

### Abstract model

Let `L` be a strictly parsed lock model, `A` the four selected estate charts
for Episodic, Corbusier, Ghillie, and Wildside, `O` the operator charts, `K`
the Kubernetes version represented by the locked node image, and `R` the
required resource GVKs. Each source record contains an immutable revision and
SHA-256 digest. `C(L)` is a deterministic canonical encoding of the validated
model. `lock_digest = SHA256(C(L))`. The environment fingerprint is a versioned
canonical encoding of the lock digest plus the effective platform configuration
required by design §8.2; it is not the raw TOML file hash.

For every selected chart or operator constraint `q`, compatibility is true only
when the exact locked Kubernetes version `K` satisfies `q` under the constraint
semantics of the exact Helm version in `L`. The compatibility intersection is
therefore `{K}` if every selected constraint accepts `K`, and empty otherwise.
The diagnostic must identify each rejecting artefact and constraint. Before any
deployment adapter can run, the selected GVK set `R` must map one-to-one to
schemas whose source revisions and digests match `L`.

Preconditions are: all required upstream bytes are pinned; the strict lock
schema accepts the exact artefact; each of the four chart inventory rows points
to the pinned consumer revision and exact `Chart.yaml`; and the installed Helm
executable matches the locked version and binary digest. A missing chart or
ambiguous input is a refusal, never an omitted inventory row. An absent
`kubeVersion` field is recorded explicitly as unconstrained under the exact
locked Helm semantics; it does not make the chart optional. A malformed or
unqualified input is a stable refusal with no command-catalogue dispatch.
Candidate fixtures in unit tests satisfy parser preconditions but cannot
satisfy real qualification.

### Invariants and lemmas

- `INV-LOCK-CLOSED`: unknown or missing lock fields, duplicate keys, invalid
  revisions, malformed digests, and unpinned sources are refused. This
  establishes `REQ-LOCK-SOURCES` and `REQ-LOCK-IMMUTABLE`.
- `INV-LOCK-CANONICAL`: semantically identical valid lock data produces the
  same canonical bytes and digest; changing any effective pin, digest, schema
  mapping, or fixture revision changes the digest.
- `INV-FINGERPRINT-COMPLETE`: changing the lock digest or an effective
  environment configuration field changes the platform fingerprint; changing
  irrelevant TOML formatting does not.
- `INV-CHART-COMPAT`: preflight accepts exactly when every selected source
  constraint accepts the locked Kubernetes version and refuses with an empty
  intersection otherwise.
- `INV-STATIC-NO-EFFECT`: missing lock data, a missing selected chart, an
  unexpected Helm version or executable digest, an empty chart intersection, or
  missing CRD coverage produces a refusal before any external command is
  dispatched. The command sentinel remains untouched for every refusal path.
- `INV-GVK-COVERAGE`: every required GVK resolves to exactly one schema with
  matching provenance; removing or changing one required mapping refuses before
  a cluster effect.
- `INV-WHEEL-RESOURCE`: a wheel installed outside the checkout reads the
  packaged bytes, whose canonical digest equals the lock's recorded digest; its
  evidence ID maps to the exact receipt in that same wheel.
- `L-EVIDENCE-NONRECURSIVE`: the lock can identify a qualification receipt
  while the receipt records the canonical lock digest without a recursive
  digest dependency. Verify the evidence-ID-to-resource mapping and wheel
  digest from the built installed artefact.

### Axioms (trusted, not verified here)

- `AXIOM-HELM-CONSTRAINT`: the exact locked Helm version implements its
  documented `kubeVersion` constraint semantics. Exercise this assumption by
  running the real installed Helm binary against positive and negative chart
  controls.
- `AXIOM-ARTEFACT-HASH`: SHA-256 has the collision resistance and byte-input
  behaviour expected by Python's standard `hashlib`; tests verify the
  repository's canonical byte construction, not cryptographic internals.
- `AXIOM-TOML-PARSER`: the Python 3.14 `tomllib` parser rejects malformed
  TOML and duplicate keys as documented. Repository-owned validation after
  parsing remains tested.
- `AXIOM-UPSTREAM-IDENTITY`: an immutable repository revision and artefact
  digest identify the stated upstream source. Verify the source bytes and
  digest against the checkout or published artefact; do not infer identity from
  a mutable tag.

### Methods per obligation

- Obligation: `INV-LOCK-CLOSED`.
  Method: pytest parameterized cases and Hypothesis-generated lock mutations.
  Domain: missing and extra fields, duplicate keys, malformed revision and
  SHA-256 forms, relative or moving source references, duplicate GVKs, and
  wrong field types. Artefact: `tests/test_platform_lock.py` and
  `tests/test_platform_lock_properties.py`. Evidence: run
  `uv run --locked pytest -q tests/test_platform_lock.py tests/test_platform_lock_properties.py`;
  each injected fault must refuse with the expected stable code. Non-vacuity:
  a complete valid lock is a positive control; a required-field deletion and
  digest mutation must each fail for the intended reason.
- Obligation: `INV-LOCK-CANONICAL` and `INV-FINGERPRINT-COMPLETE`.
  Method: Hypothesis property tests plus named field-mutation cases. Domain:
  all admitted nested records and supported effective configuration fields.
  Artefact: `tests/test_platform_fingerprint.py`. Evidence: run
  `uv run --locked pytest -q tests/test_platform_fingerprint.py`; key-order and
  TOML-whitespace variations retain the digest while each semantically relevant
  mutation changes it. Non-vacuity: prove at least one valid lock and one
  environment configuration exist; mutate one pin and one effective environment
  field independently.
- Obligation: `INV-CHART-COMPAT`.
  Method: property and BDD tests over the supported constraint evaluator,
  cross-checked against the exact locked Helm executable on positive chart
  inputs. Domain: all four pinned charts plus synthetic accepted and rejected
  range controls. Artefact: `tests/test_platform_compatibility.py` and
  `tests/features/platform_lock.feature`. Evidence: run
  `uv run --locked pytest -q tests/test_platform_compatibility.py`; then
  `uv run --locked pytest -q tests/test_platform_compatibility_bdd.py`. The
  real locked node version must pass every pinned chart and a mutation that
  makes one range disjoint must produce the empty-set diagnostic before any
  external command. A positive control cross-checks the evaluator against the
  exact offline Helm binary. Non-vacuity: require all four chart rows; removing
  one row fails, and an independent range excluding the locked version fails
  without reaching the command sentinel.
- Obligation: `INV-STATIC-NO-EFFECT`.
  Method: CmdMox assertions over each static refusal boundary. Domain: absent
  production lock, missing one of the four selected charts, mismatched exact
  Helm version or executable digest, empty compatibility intersection, and
  absent required schema. Artefact: `tests/test_platform_preflight.py`.
  Evidence: run `uv run --locked pytest -q tests/test_platform_preflight.py`;
  every refusal returns its stable error and records zero calls to any external
  command catalogue. Non-vacuity: include one valid all-four-chart case that
  reaches the expected read-only Helm validation, and an untouched sentinel
  command that would fail the test if dispatch occurred on a refusal.
- Obligation: `INV-GVK-COVERAGE`.
  Method: finite parameterized GVK matrix and schema-backed rendering tests.
  Domain: every custom resource required by the lock and each missing,
  mismatched-version, duplicate, or changed-digest mapping. Artefact:
  `tests/test_platform_schemas.py`. Evidence: run
  `uv run --locked pytest -q tests/test_platform_schemas.py`; the complete
  source-derived matrix passes and removal of each required mapping fails.
  Non-vacuity: include the CNPG `postgresql.cnpg.io/v1, Cluster` and Hyperspike
  `hyperspike.io/v1, Valkey` identities from ADR 0004, then refresh exact
  required resource identities from the 1.2.2 baseline.
- Obligation: `INV-WHEEL-RESOURCE` and `L-EVIDENCE-NONRECURSIVE`.
  Method: build, install, and execute a wheel probe outside the repository.
  Artefact: `tests/test_platform_lock_wheel.py`. Evidence: run
  `uv run --locked pytest -q tests/test_platform_lock_wheel.py`; the installed
  process reports the lock digest, fingerprint, and evidence IDs from package
  resources while the checkout is inaccessible. Alter a packaged resource in a
  copied wheel or remove its package-data rule and require failure.
  Non-vacuity: assert the probe loaded a real installed distribution and exact
  nonempty resource bytes; an import from the checkout is a failed control.

The real cold installation and existing-environment reconciliation are roadmap
3.1.2 evidence. Keep those live host runs separate from the static
compatibility proof here. Run them using the integrated Khufu services and
exact lock through the authorized rootless-kind host; do not use synthetic
results or direct Helm as a replacement for Khufu. Preserve exact consumer,
Khufu candidate, lock digest, image identities, command, assertions, failed
attempts, and teardown receipt. If the host or predecessor is unavailable, mark
the corresponding evidence blocked rather than skipped or passed.

### Exact command sequence

For each implementation milestone, run commands one at a time:

For each behavioural obligation, add the smallest focused failing test first.
Run its named command and verify that it fails at the intended assertion, not
at collection or setup. Implement only after that red result, rerun the focused
command to green, then rerun the relevant matrix after refactoring. Keep the
negative control in the passing suite. A command that cannot run is blocked
evidence, never a skip.

```sh
uv run --locked pytest -q tests/test_platform_lock.py tests/test_platform_lock_properties.py
uv run --locked pytest -q tests/test_platform_fingerprint.py
uv run --locked pytest -q tests/test_platform_compatibility.py tests/test_platform_schemas.py
uv run --locked pytest -q tests/test_platform_lock_wheel.py
make fmt
make check-fmt
make typecheck
make lint
make test
make audit
make markdownlint
make nixie
uv build --wheel --sdist
```

Run only the focused tests that exist at the current milestone; a missing
required command is blocked, not a skip counted as acceptance. The full gate
sequence is mandatory before an implementation milestone is published. The
wheel test must use the built artefact and an isolated environment, not an
import from the source checkout. Cold and existing live qualification is
recorded under 3.1.2 after its worker and operator-install prerequisites are
integrated.

### Failure, recovery, and rollback

If the upstream artefact revision changes while a candidate lock is being
assembled, discard only the uncommitted candidate values, record both source
revisions, and regenerate the lock from the new immutable bytes. Never edit a
digest to conceal changed contents. If a vendored schema or lock fails
validation, preserve the fixture and failing assertion; do not soften schema
coverage or skip the resource.

If package installation or qualification fails after a wheel has been built,
retain its exact artefact digest and logs in the leased evidence area, remove
only the isolated virtual environment owned by this test, then rebuild from the
same source revision after correction. Do not mutate a host cluster or delete
resources to recover a packaging failure. A failed real host run must follow
the 2.1.2 ownership and teardown rules; retain ambiguous resources for explicit
reconciliation.

Rollback a completed source change with a reviewed revert of the owning PR.
Keep the previous released lock immutable and do not rewrite a published
artefact or consumer pin. If evidence invalidates an already supported lock,
mark the candidate unsupported through the normal release/lock process and
prepare a new exact candidate; never retag or replace the old artefact.

## Milestones

### EP-M1 — Strict lock model and installed resource boundary

Requirements: `REQ-LOCK-IMMUTABLE`, `REQ-LOCK-SOURCES`, and the independent
portion of `REQ-LOCK-PACKAGE`.

End state: `khufu/platform/` has a strict lock schema, pure canonical digest
and fingerprint functions, and one resource loader with stable refusal for a
missing or invalid packaged lock. The production wheel intentionally contains
no default lock until exact source inputs and evidence are available. An
unqualified lock fixture may appear only as an explicitly named test resource;
it must not occupy the production resource path or qualify the normal loader.
No cluster or network operation is added.

Acceptance evidence: focused positive and malformed-lock tests pass, property
controls distinguish formatting from semantic changes, and the installed
test-only resource probe runs outside the checkout. The production wheel probe
separately asserts that the default resource is absent and that the loader
returns the stable unavailable result. Run the exact focused commands and full
milestone gate sequence above. A missing default asset remains an explicit
failure, never an implicit fallback.

Conformance check: verify no caller bypasses the common loader, no domain
dependency direction changes, and no claim of qualification is emitted from
test data. Recovery: revert only the candidate model/packaging change if its
API cannot preserve the design boundary.

### EP-M2 — Populate from exact upstream sources and chart constraints

Requirements: `REQ-LOCK-SOURCES`, `REQ-LOCK-SCHEMAS`, `REQ-LOCK-COMPAT`, and
`REQ-LOCK-EVIDENCE`; closes `GAP-ESTATE-SOURCE`, `GAP-CORBUSIER-BASELINE`, and
`GAP-CHART-SET` only when their evidence is real.

Prerequisites: merged and verified Corbusier baseline task 1.2.2; a separate
Nile Valley source change that exposes the ADR 0004 artefact at an immutable
revision with exact canonical bytes and digest; refreshed exact consumer chart
commits and chart metadata. A candidate from this worktree is not a substitute
for any prerequisite.

End state: one populated resource lock and its required schemas and fixture
bundle are installed-wheel resources. Every input has a source revision and
SHA-256 digest, every required GVK has exactly one schema, the lock contains an
immutable qualification evidence ID, and every selected application and
operator constraint accepts the exact lock's node Kubernetes version. Static
qualification uses only the offline installed Helm executable whose version and
binary digest match the lock; no chart or tool is downloaded during this check.
An empty intersection or missing schema fails before cluster dispatch.

Acceptance evidence: source-to-vendored byte and digest assertions, complete
four-consumer chart and GVK matrices, positive compatibility, and negative
source or range mutations. The installed-wheel probe executes outside the
checkout. Preserve source revision, consumer revisions, artefact and image
digests, lock digest, commands, assertions, and teardown state. Conformance
check: compare every locked value with its authoritative source and prohibit
historical examples from appearing as active pins without verification.

### EP-M3 — Qualify static evidence references and hand off live operator gates

Requirements: `REQ-LOCK-EVIDENCE` and the qualified subset of
`REQ-LOCK-PACKAGE`; closes `GAP-HOST-QUALIFICATION` only after 2.1.2's actual
positive host qualification. Live operator evidence remains downstream in 3.1.2.

End state: the installed candidate identifies exact lock and evidence
resources, reports their digest and evidence state, and refuses stale, missing,
or inconsistent references. Static chart and schema evidence is complete. The
lock lists cold-install and existing-environment evidence as required but
pending; it cannot represent or report the bundle as supported until 3.1.2
replaces those pending references with exact live receipts.

Acceptance evidence: candidate wheel installed outside checkout; all reference
and digest mutations fail; static chart/GVK qualification reports are immutable
and tied to the exact candidate. Do not mark 3.1.1 complete if either 1.2.2 or
2.1.2 is unverified. A missing 3.1.2 receipt prevents a supported-bundle claim,
not completion of this prerequisite task. Conformance check: only evidence
attached to the exact lock/candidate counts.

## Revision history

Revision 1, 2026-12-27 — Initial dependency-aware draft. Added the current Nile
Valley no-artefact status, separated independent lock-model work from blocked
population and host qualification, and defined the expected source, digest,
compatibility, packaging, and evidence checks.

Revision 2, 2026-12-27 — Applied lead review: make the four-consumer chart
inventory explicit, fail on a missing chart, require exact offline Helm
identity, and prove zero external command dispatch for static refusals.
Separated test-only unqualified resources from the absent production default.
Selected one canonical JSON bundle under the ADR 0004 choice, aligned its
proposed canonical bytes and schema ID with the separate Nile Valley plan, and
distinguished source publication from estate-manifest promotion. Kept 3.1.2
downstream so it cannot form a completion cycle.

Revision 3, 2026-12-27 — Incorporated the lead's approval decision and the
OpenTofu source-render receipts for CNPG and Valkey, including exact source
revision, chart defaults, resource identities, and receipt digests. Recorded
the unmerged fixture-bundle candidate digest as pending evidence rather than a
qualified pin. No implementation or gate result is claimed.

### EP-M1 static evidence at `225c6f0`

The implementation builds on `225c6f05f4e446a9145ebbaeeb82faecfa5b523d`. Against
`1b30b62`, the ten non-plan files add 536 net Python lines, 130 configuration
lines in the synthetic TOML and 39 guide lines. No dependency, package-data
rule or consumer changed. The closed lock layout, repository grammar, explicit
absence marker for chart constraints and qualification boundary are documented
in the developer guide.

The Nile Valley workstream confirmed the candidate bundle hash recorded above
and sidecar SHA-256
`b4961b6de12eae9bfab1c052c3e542be3e544d5c81f16999e51e5f06650cb79d`. Its sidecar
ID is `urn:nile-valley:fixture-specifications:schema:1.0.0`. These are unmerged
source observations only. The test vector uses synthetic repositories and
independently generated hashes. Its raw SHA-256 is
`26024aa3fd6dc9beca2de86524f8f090efea8aff7a230125993049f48814c0d8`.

Before implementation, 32 model and loader checks failed against an inert
boundary. A further 137 property and fingerprint controls failed and the
formatting-only check passed, showing why that check alone was insufficient.
After the initial implementation, 40 new controls detected null source pins and
a repository containing a mutable branch path. Reject null revisions and
digests and restrict source repositories to owner and project. The installed
probe also corrupts the test resource and requires the fixed invalid-lock
refusal. The first Skylos check missed the decoder's call from the generated
dataclass initializer. A direct constructor now owns validation and freezing.
No lint exceptions were added.

Run the following focused checks in the 3.1.1 worktree.

```sh
uv run --locked pytest -q -s tests/test_platform_lock*.py tests/test_platform_fingerprint.py \
  tests/test_environment_create*.py tests/test_import_boundaries.py tests/test_substrate_fitness.py --tb=short
```

The staged implementation tree before guide and plan receipts was
`6dc6d95b582e3db3f12ab1bcd9f9deabb87d80ec`. The focused command returned zero
with 351 passes. The locked runtime-only wheel had SHA-256
`28653dd2e5bc351c1ab45b8eb6bc28ad0559cdcb5dd1eaad8de84700722300ee`. An isolated
interpreter ran outside the checkout with the Python path unset. It checked
installed origin and missing default data, added the explicitly named test
resource only inside the disposable installation, checked its bytes and
fingerprint, and verified continued production refusal. The installation was
removed on exit. No host, network discovery or consumer operation ran.

Ruff, ty, Pylint, DF12, interrogate, Skylos, Vulture and duplication checks
passed. Nose 0.20.0 was absent in this worktree. The rerun used the existing
pinned binary from the 1.4.4 tool directory. Focused logs are
`/tmp/pr311-static-{lint,focus}.out` and `/tmp/pr311-extra.out`. See the gate
receipts below. A real package receipt, source byte checks, compatibility
decisions, command sentinels and the four-chart qualification matrix remain
open under M2 and M3.

### EP-M1 gate receipts and decoder review

At `7615e7fd38d7463fd0751a5981a9e14e802271e9` the local formatting, format
check, type check, lint, test, workflow contract, audit, Markdown and Mermaid
gates passed. The local suite passed 1156 tests. The audit excluded the
unpublished local project. Logs are at
`/tmp/<target>-khufu-roadmap-3.1.1-m1.out`.

[CI](https://github.com/leynos/khufu/actions/runs/52153771538) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52153771556)
passed for that head against pull request base
`f7dc5f458757f61eaa11e6c832dd5115b962008d`. The hosted suite passed 1230 tests
and eight snapshots, with one warning and 97.16% coverage. Keep these counts
separate from the local candidate based on `1b30b62`.

CodeScene identified two nested conditional blocks in `_decode_lock`. Reject
empty or non-byte inputs first, parse once, then apply one closed-schema check
outside the exception handler. This preserves the fixed refusal without
retaining parser details. The staged CodeScene comparison marked the finding
fixed and raised the file score from 9.84 to 10.00. The change adds one net
Python line, bringing the implementation to 537 lines including tests.

The focused command above passed 351 tests on staged tree
`1602fe217f9c7f94742b0c5a40add6335352fe4e` before this receipt update. The
isolated wheel SHA-256 was
`88fd2ff92cd96bf4d0059072372163b83c31c79f3dacd00578167eab679d9bee`. Ruff, ty,
Pylint, DF12 and duplication checks passed. The decoder gate and review results
follow below.

### EP-M1 decoder gates and assessment 8127942466

The decoder repair passed all nine local gates against the integrated `1b30b62`
parent. The local suite passed 1,156 tests and eight snapshots. The audit
excluded the unpublished local project. Logs are at
`/tmp/<target>-khufu-roadmap-3.1.1-staged-decoder.out`. Only this plan differs
between the preceding focused tree and the published decoder revision
`10d4656eb7a33b51a0d4f60ecd0e8eae1b4718b1`.
[CI](https://github.com/leynos/khufu/actions/runs/52154668204) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52154668196)
passed on that revision against hosted base
`f7dc5f458757f61eaa11e6c832dd5115b962008d`.

The review identified a gap in named mutations. Keep the existing revision and
digest controls. Independently change 19 source repositories, 16 release
versions, six image names, six chart constraints and the evidence identifier.
Require every candidate to parse and change both the lock digest and the
platform fingerprint. Only changing the node repository among these cases
changes the derived node reference. Vary address, subnets, IP family, default
networking and proxy mode alongside the existing port property. Distinguish
five configurations varying node count, order and labels. These are encoding
checks. The caller still validates topology.

In a disposable copy, replace Wildside's decoded constraint with the empty
string and replace the effective configuration with a constant before encoding.
The named Wildside case, all six network cases and the node sequence test
failed. The other 47 valid lock changes passed. The unmodified implementation
passed the preceding focused command with 407 tests on tree
`75588525500563866a5493810a8c3b8bea31c684`. The installed probe reproduced
wheel SHA-256
`88fd2ff92cd96bf4d0059072372163b83c31c79f3dacd00578167eab679d9bee`. Ruff, ty,
Pylint, DF12, Nose and the CodeScene delta passed. The task now uses 639 net
Python lines, 130 configuration lines and 39 guide lines in ten non-plan files.
The gate receipts for these tests follow below.

[Nile Valley PR 212](https://github.com/leynos/nile-valley/pull/212) previously
proposed an aggregate-render harness at
`0cc2ee22f038c6823ed50f7a406d2305b8293c20` above
`30cff27b5299b9b8bb9da0ce91684f9e46e7785b`. Its local platform render suite
passed. Shared fixture parity, an immutable release source and live
qualification remain open. No production lock ships in this milestone.

### Review 8174248579 and integration with PR #80

Local formatting, format checking, type checking, lint, test, workflow
contracts, audit, Markdown and Mermaid gates passed for
`b2865af490e544a3b6eb591db2e4243e8fdc939a`. The suite passed 1212 tests. Audit
excluded the unpublished local project. Logs are at
`/tmp/<target>-khufu-pr76-roadmap-3.1.1-afbf95c1.out`.
[CI](https://github.com/leynos/khufu/actions/runs/52448212735) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52448212746)
passed for that head against the recorded base
`f7dc5f458757f61eaa11e6c832dd5115b962008d`.

The worktree merge uses PR #80 at `227d77dda5cfeb76075a691d3590a42ee436ab63`.
The merge driver flagged concurrent edits to separate methods of `Creation`.
Verified that construction compares the stored configuration directly with the
immutable canonical `_BASELINE` string. Encoding decodes that string once
before passing the effective mapping to `platform_encoding`. The helper retains
the version-one preimage and rejects non-finite numbers.

The focused command below passed 450 tests on staged tree
`6a61cdc14157bb6bf594d7d5ba97f55ed0c408ca` before this receipt update. The
installed wheel SHA-256 was
`df8bbd7bab0fb5b1336d7746780103628f1edf3d55398bd2d78603dcd9d7b01c`.

```sh
uv run --locked pytest -s -q tests/test_platform_lock*.py tests/test_platform_fingerprint.py \
  tests/test_environment_create*.py tests/test_import_boundaries.py tests/test_substrate_fitness.py --tb=line
```

### Integration receipt for review 8174561581

PR #84 head `b86c6b85c8bce847d5aee7520475a34a1e0349a9` has tree
`aac3a92a2fbc1d35b06940ed471dcbed855b9e87`. The focused wheel tree above and
local gate tree `29525388529f3895f738bca50f3fbc4b32489840` each differ from
that head only in this plan. The nine Make targets exited zero in order. Logs
are `/tmp/<target>-khufu-roadmap-3.1.1-29525388.out` for `fmt`, `check-fmt`,
`typecheck`, `lint`, `test`, `test-workflow-contracts`, `audit`, `markdownlint`
and `nixie`. Pytest passed 1,313 tests and eight snapshots in 206.29 seconds
with one worker. The audit excluded the unpublished local package `khufu-cli`
0.1.0.

GitHub tested merge `9321316bfe222ad09568100fd0bf6ae891e06793` into
`227d77dda5cfeb76075a691d3590a42ee436ab63`.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52450343306) and
[CI](https://github.com/leynos/khufu/actions/runs/52450343210) passed 1,313
tests and eight snapshots each. CI reported one warning, 97.11% coverage and 84
passing workflow cases.

On clean `b86c6b8`, uv 0.13.2 exited zero with the following command. Here `d`
is the leased scratch directory.

```sh
UV_PYTHON=3.14 uv build --wheel --sdist --out-dir "$d/build84-b86c6b8"
```

The wheel SHA-256 was
`df8bbd7bab0fb5b1336d7746780103628f1edf3d55398bd2d78603dcd9d7b01c`. The source
distribution SHA-256 was
`b4bec0ed74c6dbd08af0843e120b14cfce91edd9f85f42b33ae2197662101932`. This
command verified the build only.

[Nile Valley PR 212](https://github.com/leynos/nile-valley/pull/212) remains
open at `a054ae6f98bc714b5d6e0e94691c89840c371e46`.
[Nile Valley PR 213](https://github.com/leynos/nile-valley/pull/213) remains
open at `f680f88be3ac049dab8512108ce34df84a846fe2`. Its recorded base is the
earlier `0cc2ee22f038c6823ed50f7a406d2305b8293c20`. Neither candidate has
landed. The loader still refuses an unqualified lock. EP-M2 requires the
populated lock and exact fixture and schema resources. EP-M3 requires installed
qualification, chart compatibility and CRD coverage. Live cold installation and
reconciliation belong to 3.1.2.

### Candidate fixture verification on 29 December 2026

Nile Valley PR 213 at `4123db54c0a6ee473e5c3f0a0e86fee39248a3c1` now targets PR
212 at `8d10643cbbabb467d0e474b3dda2892188e87e5f`. Repeat from an archive of
that PR 213 revision using the Nile Valley toolchain.

```sh
uv run --offline --python 3.13 scripts/validate_shared_fixtures.py
sha256sum fixtures/platform/shared-fixtures*.json
```

The validator passed. Independent UTF-8 serialization with sorted keys, compact
separators, literal Unicode and no trailing newline reproduced both files byte
for byte. The version 1.0.0 fixture comprised 1,564 bytes with SHA-256
`9f9838fcb5d4e722a463179e6e587ce7b3919065985eb509574163176341d25b`. The
5,444-byte schema had SHA-256
`b4961b6de12eae9bfab1c052c3e542be3e544d5c81f16999e51e5f06650cb79d`.

The candidate selects `cloudnative-pg` 0.26.1 and `valkey-operator` 0.0.60. In
isolated copies, replacing either chart version with 9.9.9 independently
returned exit 1 at the changed operator version. Khufu revision `8998388` still
returned `PLATFORM_LOCK_UNAVAILABLE`. The two PRs remain open. Neither the
chart defaults nor these controls establish deployed versions. Recompute the
digests after landing and require approved deployment inputs or operator
release receipts before qualifying either chart. No fixture was vendored or
promoted.
