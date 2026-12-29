# 2.4.1. Project checked plan inputs into a stable selection

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: Pure projection implemented. Parent integration is in progress.

Branch: `roadmap-2.4.1-projection`

Roadmap item: `2.4.1` in `docs/roadmap.md`, a linked projection increment after
the candidates from #68 and #85 are integrated locally. Both PRs must still
land and be qualified before the public commands can be completed.

## Purpose / big picture

The plan service must turn resolved checks into a reproducible typed selection
that can be hashed and reviewed. For each plan, the application will project
successful `plan_checks` into ordered `Selection` values, preserving
`PlannedChecks.ordered` exactly. `Check` has eleven fields: identifier,
category, dependencies, executor, deadline_seconds, required, result_schema,
artefacts, entrypoint, image and secret_refs. `Selection` carries the check
identifier, executor, declaration digest and optional authorization digest. Use
domain-separated, versioned hashes for declarations and consumed authorizations
bound to application, revision and complete declaration. Host approvals arrive
as independent inputs. Consume an approval only when the corresponding
`plan_checks` entry matches it. Refusals remain refusals and propagate to the
caller without being converted to an empty selection or success.

The same resolution snapshot must supply the separate source snapshot revision,
ordered overlays, verified public chart binding metadata and image evidence to
`Inputs`. A rendered digest from #85 identifies rendered content. It does not
establish the source revision or prove that the filesystem stayed unchanged.
This keeps Secret names, environment keys and binding paths paired with the
exact consumer contract and chart that were checked. The plan identity will
include the binding metadata and commit to the entire declared check image
reference, including its tag. Exclude secret values, raw command text,
generated build-attempt tags and rendered output from the frozen body.

Synthetic compatibility values support only pure projection tests. They do not
stand in for the two actual pinned chart witnesses in #88. Fresh chart renders
and separately reused image receipts are distinct evidence and must remain
separate in the record. Actual pinned chart witnesses remain required for
acceptance. They must pair the exact consumer source revision, chart and
binding evidence, and image receipt. The newer Ghillie warm image is
`sha256:581121f50197d30a46f41c81c08c8f81edafa8c260b9e292ea7b3c55e9660098` with
manifest
`sha256:361792914de79ce2a15dde6428525b3468c6bf4228cec4e27271407ab4f2a655`,
paired with source `fcd348bb52c7dd934aeca7973ce43e4a443657ae`. Preserve the
older #88 witness as its own revision and image pair. Never label `bbdfa61` as
`fcd348b`.

## Constraints

- Preserve the accepted ADRs, fixed substrate, shared plan engine and existing
  application-to-port-to-adapter dependency direction.
- Project already resolved and verified inputs. `plan_checks` contributes only
  successful checks. Any typed refusal propagates unchanged.
- Construct each `Check` from its eleven typed fields and derive a
  domain-separated declaration digest. Construct `Selection` from identifier,
  executor, declaration digest and optional authorization digest. Preserve
  `PlannedChecks.ordered`; never sort the checks. Consume only independently
  supplied approvals matched to an entry in `plan_checks`.
- Populate public binding metadata in `Inputs` from the same immutable
  resolution snapshot as the contract, chart, source fingerprint and checks.
  Keep the snapshot revision, overlay order, binding and image evidence
  distinct. Do not claim filesystem drift detection from a rendered digest
  alone.
- Keep raw command arguments, secret values, generated build-attempt tags and
  rendered chart output out of the frozen body. Commit to the full declared
  image reference even when its digest stays fixed.
- Do not add a port, command, persistence format, dependency or second
  resolution path. Reuse the current application services and typed domain
  projection.
- Keep synthetic compatibility tests explicitly labelled as synthetic. They
  do not replace either actual pinned chart witness or establish deployment,
  application parity or release adoption.

## Tolerances

The comparison base is `roadmap-2.4.1` at
`96101406d2ecb92ab6176b805b3581a1696daaa9`. It integrates the candidates from
PR #68 at `b2cf6d6bc2603a97792bea2cc60b8b807a4986d2` and PR #85 at
`72935ce70cf3d2d79889ba7d7f6a859f7b6c7412` via `6424043`. Both dependencies
require landed qualification before command acceptance. Exclude ExecPlans from
size counts. Count net lines by purpose with
`git diff --numstat 96101406d2ecb92ab6176b805b3581a1696daaa9...HEAD`,
classifying Python and tests as code, configuration files as configuration, and
guide/design prose as documentation.

Initial limits are 12 non-plan files, 700 net code and test lines, zero net
configuration lines and 50 net documentation lines. Keep each limit
independent. If implementation requires a new persistence field, port, public
command, altered digest version or another resolver, stop and revise the plan
before coding. Stop after three unsuccessful focused repair rounds and record
the failing evidence before continuing.

The earlier 2.4.1 plan reserves separate ceilings for the existing ledger
storage amendment and an earlier Secret-name correction. This projection
increment does not consume those allocations. Its smaller allowance covers only
the existing pure application/domain projection and associated tests. Recount
against the exact integrated head before implementation.

## Risks

- **Partial selections.** A refusal or failed host approval could be omitted
  and leave a plausible success. Preserve typed outcomes and require one
  negative control for every refusal path.
- **Order drift.** Sorting could silently change the declared order. Preserve
  `PlannedChecks.ordered` byte-for-byte in the projection and test a
  deliberately non-alphabetical order.
- **Identity leakage.** Raw argv, secret values, generated attempt tags or
  rendered output could enter the encoding. Inject canaries in each category
  and scan canonical bytes and serialized projections.
- **Mixed snapshot.** Contract and chart binding may come from different source
  revisions. Keep all projected evidence tied to the same snapshot. Refuse
  mismatched source-revision evidence without claiming filesystem-drift
  detection.
- **Consumer receipt mismatch.** A chart witness can be paired with the wrong
  image receipt. Store and report exact revision-to-receipt pairs, with the
  older #88 Ghillie pair kept distinct from the newer Ghillie warm receipt
  `581121f50197d30a46f41c81c08c8f81edafa8c260b9e292ea7b3c55e9660098` and its
  paired manifest
  `361792914de79ce2a15dde6428525b3468c6bf4228cec4e27271407ab4f2a655`.

## Context and orientation

The existing 2.4.1 plan defines the semantic digest and immutable `FrozenPlan`
encoding, with application resolution feeding the pure domain projection. The
current projection already covers contract, settings, revision, source
fingerprint, suite, chart, overlay, binding, image ID, manifest, lock, node,
range, declarations, authorization and effects. This task narrows its work to
checked-plan selection and public binding metadata that are missing or
incomplete in the application projection.

`Check` contains identifier, category, dependencies, executor,
`deadline_seconds`, required, `result_schema`, artefacts, entrypoint, image and
`secret_refs`. `Selection` is smaller. It contains identifier, executor, the
declaration digest and an optional authorization digest. The versioned
declaration digest is domain-separated from the authorization digest.

`PlannedChecks.ordered` is the authoritative order. The projection preserves
that order and never sorts. An independently supplied host approval is consumed
only when it matches the corresponding `plan_checks` entry. Every typed refusal
propagates, including a refusal from `plan_checks` when malformed approval
input would otherwise be unused. A successful check alone cannot grant host
authorization.

`Inputs` is assembled by the application before persistence. Its binding
metadata must be derived from the verified public contract and chart data held
in that same frozen resolution snapshot. Carry source snapshot revision,
overlays in declared order, public bindings and image evidence as separate
facts. A rendered chart digest does not prove which source revision produced
the filesystem or that no drift occurred. Persistence remains the existing
Ledger transaction. No new port or schema change is part of this task.

The actual chart witnesses are the two pinned charts identified in
`docs/execplans/roadmap-2.4.1.md` and the accepted #88 evidence. Use fresh
renders from those exact chart revisions. Keep each render pair separate from a
reused image receipt and refresh the witness references at the integrated base.
Pair every row with its exact consumer revision, chart revision, binding and
image receipt. The corrected Ghillie source is
`fcd348bb52c7dd934aeca7973ce43e4a443657ae`. A `bbdfa61` source receipt must
retain that identity and must not be relabelled as `fcd348b`. The validated
newer warm image receipt beginning `581121f5` must be paired with the exact
source revision from its own receipt. Keep the older #88 Ghillie witness paired
with its image receipt. Both successful Ghillie builds used `fcd348b`.

## Invariants and proof sketch

The abstract input is the frozen resolution snapshot plus typed check results
and independently consumed approvals. Its representation relation requires that
all public bindings and check digests refer to that snapshot. Projection is
deterministic and total over valid successful check results. Refusal is
preserved as refusal. Each `Check` has the eleven fields named above.
`Selection` contains only identifier, executor, declaration digest and optional
authorization digest. Changing a semantic check field changes its declaration
digest. Equivalent input ordering is invariant only when the planner returns
the same dependency order. Unmatched host approvals do not affect the
selection, and malformed approval input cannot swallow a refusal.

The versioned, domain-separated digests contain no raw command text, secret
value, generated attempt tag or rendered output. The binding is verified
against the public contract and chart from the same resolution snapshot. Carry
the snapshot revision, ordered overlays and image receipt as separate evidence.
A rendered digest alone does not establish a source revision or filesystem
drift. Use Hypothesis properties, focused examples and mutation controls. This
increment exposes no new public projection output. For the internal selection,
`tests/test_plan_projection.py` independently computes each digest from the
versioned domain, application, revision and ordered declaration fields. It
asserts order, consumed approvals and exact refusals. The binding tests compare
the complete encoding for equivalent attempts. These assertions expose the
specific invariant that broke without freezing an incidental representation in
a new snapshot. Retain existing snapshots of stable public output. No formal
proof tool is warranted for this deterministic projection.

## Milestones

1. **Resolve the accepted interfaces.** At the integrated base, inspect the
   exact `Check`, `Selection`, `PlannedChecks.ordered`, `plan_checks` and
   `Inputs` declarations. Confirm all eleven `Check` fields, Selection
   identifier/executor/declaration digest/optional authorization digest, typed
   refusal cases and the host approval matching rule. If these contracts cannot
   be used without a new port or persistence change, stop and revise this plan.
2. **Project and prove.** Add new tests in `tests/test_plan_projection.py` and
   update `tests/test_plan_digest.py`, `tests/test_plan_domain.py` and
   `tests/test_chart_bindings.py`. Prove declared order, Check field coverage,
   Selection identity, domain separation, matched approvals and exact refusal
   propagation, including malformed unused approvals. Mutate each Check field
   independently and require a non-zero assertion count for every mutation. Use
   synthetic compatibility ranges only. Do not add CLI or application-service
   placeholder tests. Implement the smallest pure projection change and confirm
   each red assertion passes.
3. **Witness the real contracts.** Render both actual pinned charts afresh
   using the exact #88 chart witnesses, then compare those render results with
   separately reused image receipts. For Episodic verify the direct
   `episodic-local` `DATABASE_URL` Secret reference. For Ghillie verify the
   nested `secrets.existingSecretName` binding, `envFrom` and
   `GHILLIE_DATABASE_URL`. Keep the older #88 Ghillie pair separate from the
   newer Ghillie warm receipt
   `581121f50197d30a46f41c81c08c8f81edafa8c260b9e292ea7b3c55e9660098` and its
   paired manifest
   `361792914de79ce2a15dde6428525b3468c6bf4228cec4e27271407ab4f2a655`. Reject
   mismatched and cross-revision pairings. Do not claim filesystem drift
   detection from the rendered digest. Do not claim chart rendering or a warm
   image proves Ghillie application parity.
4. **Install and qualify.** Build the locked CPython 3.14 wheel outside the
   checkout. Confirm import origin and payload hashes. Run the projection and
   both consumer witness tests from the installed candidate, preserving the
   exact receipt pairs. Confirm no Podman, kind, Helm or kubectl command is
   invoked by the pure planning path.

## Verification plan

Run focused tests first, then all repository gates sequentially. The exact
module names must be verified at implementation time because the integrated
base may rename the application projection files.

```sh
uv run --locked pytest -q tests/test_plan_projection.py tests/test_plan_bindings.py
uv run --locked pytest -q tests/test_chart_bindings.py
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

Use a red-green-refactor sequence. A removed refusal propagation guard must
make its refusal test fail. Mutate each of the eleven `Check` fields
independently. Every mutation must produce at least one valid generated example
and fail at the paired declaration-digest assertion. Mutating `Selection`
identifier, executor, declaration digest or matched authorization digest must
fail its own projection assertion. Preserve `PlannedChecks.ordered` in a
non-alphabetical fixture. A mutant that includes raw command text, a secret
value or a generated attempt tag must fail the matching exclusion control.
Every refusal from `plan_checks` must remain the same typed refusal, including
when malformed approval input would otherwise be unused. Binding metadata,
snapshot revision and ordered overlays are tested as supplied evidence. Do not
assert filesystem drift from a rendered digest. Each mutant must fail at the
intended assertion rather than at setup.

Synthetic compatibility ranges are test inputs only. They are not platform-lock
or consumer evidence. The real consumer checks must use fresh renders of both
actual pinned chart witnesses and separately reused exact image receipts.
Record each source revision, chart revision, binding path, image receipt,
command, digest, assertion and teardown status. A source revision and receipt
that do not match are a refusal case, not a fixture correction.

Build an isolated wheel from a clean archive of the exact candidate tree,
install the locked dependencies outside the checkout, and run copied test files
against the installed candidate with `python -I`. Verify import origin and
compare every installed Khufu payload hash with the wheel. The commands below
assume `$r/run` contains only the copied tests and harness data from that exact
archive, not the source package. Fail if the import resolves inside the
checkout or if any installed package payload hash differs from the wheel. Have
the qualification harness compare each installed package file with its
corresponding wheel member and assert an exact hash match. For example:

```sh
uv build --offline --wheel --python 3.14 --no-sources --out-dir "$r/wheel"
UV_PROJECT_ENVIRONMENT="$r/env" uv sync --offline --locked --no-install-project --python 3.14
uv pip install --offline --python "$r/env/bin/python" --no-deps "$r"/wheel/*.whl
(cd "$r/run" && "$r/env/bin/python" -I -m pytest --import-mode=importlib -q \
  tests/test_plan_projection.py tests/test_plan_bindings.py \
  tests/test_chart_bindings.py)
KHUFU_ENV="$r/env" "$r/env/bin/python" -I - <<'PYTHON'
import os
from pathlib import Path
import khufu

package = Path(khufu.__file__).resolve()
assert Path(os.environ["KHUFU_ENV"]).resolve() in package.parents
print(package)
PYTHON
```

The pure planning path must not invoke Podman, kind, Helm, kubectl or an
application entrypoint. This installed projection witness is separate from the
fresh chart renders and the reused image receipts. Record the wheel digest and
the precise consumer evidence used. Do not report a published release, pinned
adoption or completed migration without receipts for those operations.

## Recovery and rollback

On refusal, do not persist a partial selection. On an inconsistent source or
receipt, reject the projection and requalify the exact candidate. Revert the
projection independently. Remove only owned exports and environments. Do not
overwrite or relabel consumer evidence.

## Progress

- [x] Review the existing semantic digest and application resolution contract.
- [x] Confirm the eleven `Check` fields, four `Selection` values and typed
  refusal mapping against the exact integrated base.
- [x] Add same-snapshot public binding projection and property tests.
- [ ] Verify both pinned chart witnesses against their exact receipts.
- [ ] Qualify the installed wheel and record gate evidence.

## Surprises & discoveries

The #85 rendered digest cannot establish the source revision or filesystem
drift. Keep source snapshot revision, ordered overlays, public binding and
image evidence distinct. The `581121f5` warm image and `36179291` manifest
belong to `fcd348b`. Keep the older #88 Ghillie receipt paired with its own
source. A `bbdfa61` source label is never rewritten to `fcd348b`.

## Decision log

The task is limited to application projection. It adds no port, command,
persistence field, storage table or dependency. Only successful `plan_checks`
entries project to `Selection`, preserving `PlannedChecks.ordered`. Typed
refusals always propagate, including with malformed approvals that would
otherwise be unused. Host approvals are supplied independently and consumed
only when matched to a selected entry.

## Outcomes and retrospective

At `9335677`, 2,393 tests and eleven snapshots passed, alongside 124 installed
cases. The later tag controls brought the installed count to 127. Historical
archive and build records support four matched pairs and six negative controls
in a test caller. The caller must enforce source provenance in EP-M2. After PRs
68, 85 and 88 land, repeat both pinned witnesses and the installed and hosted
qualification on the actual integrated stack before checking off either
remaining milestone. Public commands, a qualified platform lock and live
adoption remain open.

## Conformance basis

- Terms of Reference v0.1 goals for two-call agent planning, fixed substrate,
  consumer contracts and evidence.
- Design sections 4.1–4.2, 5.1–5.3, 6.1–6.3, 7.1, 7.4, 8.3–8.4, 9,
  10.1–10.4, 11, 12.1–12.2 and 15.1.
- Accepted ADRs 0001 through 0004, preserving repository ownership, fixed
  substrate, systemd supervision and Nile Valley's typed fixture ownership.
- Roadmap 2.4.1 and the existing plan's EP-M1 projection and consumer witness
  requirements.
- Updated #68 and #85 integration receipts at the final branch base. Record
  their landing SHAs before integrated command acceptance.

## References

- `docs/roadmap.md`, task 2.4.1.
- `docs/execplans/roadmap-2.4.1.md`, especially EP-M1 and consumer witnesses.
- `docs/khufu-design.md`, sections 4–15 cited above.
- `docs/terms-of-reference.md`, version 0.1.

### Projection evidence on the integrated candidate

The initially missing projection failed import. The first chart comparison
failed thirteen mismatch controls. Mutable contract input also failed before
the immutable byte check. The implementation now decodes and hashes the same
bytes. One projection only consumes authorizations that the check planner
matched. The other compares verified public metadata before freezing.

The ordered projection passed 19 cases including valid examples for all eleven
fields. Removing each field separately, changing each selection component,
dropping refusal, changing order, consuming unused approvals and including raw
inputs produced 21 failing controls. Changing executor also requires changing
the entrypoint for a valid declaration. The independent encoding oracle detects
omission of executor alone. The binding suite passed 21 cases and detected 15
isolated guard removals. A boundary property hit a deadline during focused
verification and passed unchanged on replay.

The installed parent `9610140` matched both independent Helm renders and
refused four wrong paths. Ghillie's overlay default is `ghillie`. The
`ghillie-local` name in the selected receipt is an override. The parent receipt
in `evidence/khufu-88-9610140-charts` covers the chart boundary with controlled
image inputs. It does not qualify the new projection.

### Projection checkpoint before the revision update

At `0f2331c` over `9610140`, all nine gates passed with 2,362 tests and 11
snapshots. The package tree `1e9f7eccca0b92414a53b04e196c2b7afc98a5ba` was
installed on CPython 3.14.7 from the wheel with SHA-256
`5598b78708207a6b29e4d2b08c6c53016ffbc07280adfdbdb9ca1a07627e3bba`. All 110
members matched. The first installed run passed 72 tests without skips but
omitted the binding test module. Include it and the new revision cases when
repeating qualification after integrating #88.

The receipt at `evidence/khufu-projection-4971264a/RECEIPT` covers four
projections and 30 inconsistent evidence refusals. The two Episodic builds
produced the same selection. The two Ghillie builds produced different
selections. Independent Helm renders agreed with the recorded chart metadata.
Tracing and auditing found no external process or network effects during
projection. The contract bytes came from the Khufu fixtures. The historical
image receipts and controlled approvals do not establish live deployment,
platform compatibility or consumer adoption.

### Revision handover on the updated parent

Integrating `977d051` with `0f2331c` produced tree `76d53c9c`. The installed
wheel had SHA-256
`69a0b993955db11901df81d93309bb1fa1b538fe79895f9c4fc91919ec01abb0`. All 110
package members matched. The seven test modules passed 124 cases without skips,
including 21 binding and 31 revision cases. See
`evidence/khufu-projection-76d53c9c/RECEIPT`. Fresh Helm renders and the
historical receipt metadata matched the previous verification. Each of four
projections retained a synthetic 64-digit revision. Changing its final digit
changed the digest. The projection rejected conflicting chart evidence and
stale Episodic approval. No new builds or live application operations ran.
Repeat on the final parent after its complexity repair.

### Final projection handover

The candidate now integrates `c973d6f` directly into `0f2331c`. The previous
trial merge was discarded after preserving its patch and receipt. On tree
`df04759d`, the installed wheel with SHA-256
`becd10512f8444779bcb6edbcb36f734cc32ed24c650e67da594e3736c4e5d5c` matched all
110 members. All 124 installed tests passed without skips. The Helm evidence
and four projection results matched the trial merge, including the longer
revision controls. The receipt is `evidence/khufu-projection-df04759d/RECEIPT`.
Temporary resources were removed.

### Review 8190800382. Distinguish declaration and attempt identity

Both hosted workflows passed at `9335677`. The updated parent `340ad18` changes
only the parent plan. The complete declared check image reference is a contract
input. Changing its tag with the digest fixed changes both the declared check
and the exact contract bytes. A generated build-attempt tag is different.
Reallocating only that tag and its coherent receipt metadata must leave the
entire frozen body unchanged. Keep both controls.

The pure projection checks consistency among supplied inputs. It cannot
establish Git provenance from a content fingerprint. Two commits can have
identical build inputs. Require independent source and build records at the
caller before constructing the projection. Exercise this boundary in the
installed witness. Pair the four historical build records with independently
selected revisions. Reject the swapped pairs in both directions even when both
supplied revision fields agree. Remove the caller check to demonstrate the gap.
A fixture that copies the revision from the expected inputs is insufficient.
Leave the production caller and its qualification open until EP-M2. Do not
invent a revision field on the image receipt.

Allow 180 additional test lines and 20 guide lines against `9335677`. Run
`uv run --locked pytest -q tests/test_plan_projection.py` and the binding
tests. Change only a generated tag, then only a declared tag. Restore each
defect in an export. Repeat installed verification, all nine gates and hosted
checks. On failure retain the original receipt pairs and do not claim
provenance or command readiness.

### Review 8190800382. Tag controls

On staged tree `452f3bb9`, run
`uv run --locked pytest -q tests/test_plan_projection.py tests/test_plan_bindings.py`.
All 43 tests passed. Changing the declared tag from `v1` to `v2` at a fixed
manifest digest changed the independent declaration vector, the contract
commitment, the encoded check and the plan digest. Changing only the attempt
nonce and its derived name in both build and receipt preserved the entire
encoding and digest. No production code changed.

Run the three new tests together in two independent `git checkout-index`
exports. In the first, strip the tag before hashing the declared image in
`_digest`. Both declaration controls failed even though the exact contract
bytes still changed. In the second, include `inputs.build.name` in the encoded
image record. Only the attempt control failed, at the byte comparison. Both
runs exited 1. Scoped Ruff, ty and CodeScene passed. Nose reported no family in
either changed test module. The controls add 50 test lines and 11 guide lines.
Installed verification, full gates and hosted checks are separate.

### Independent historical source controls

The package tree `d0ad58201a85a403ec6ea1fa82600a55e7f74e26` remained unchanged.
The export of `8e420894` installed the same wheel as `df04759d`. All 110
members matched and 127 installed cases passed without skips, including the
three tag controls. Parent `777be1b` changed only its plan.

The scratch caller checked independent Git archive revisions against the
supervised build log names and launch script, successful status, nonce,
fingerprint, image ID and manifest records. Four historical pairs passed. Six
mismatches failed before projection. Both Episodic builds rejected
`341e56ad06451a4de0db609b59e72045fc82ee04` in place of `93d0a3b` despite
identical chart trees. The other four cases swapped consumer revisions in both
batches. Without the caller check all six reached a frozen plan when both
supplied revision fields agreed. This establishes the need for an independent
provenance check in EP-M2. These logs are not signed attestations.

The original bounded receipt has SHA-256
`9b6e18500428ef0df25c57093326893e2033598f4ef79a18d75ba5e0606453a0`. Temporary
resources were removed. The production caller, new consumer builds and live
qualification remain open.

### Review 8191528883. Historical evidence and independent replay

The following sanitized extract records the inputs and results of the
historical run. It also supplies a standalone replay of the caller check. The
staged tree was `8e420894dcb3bcff018b48dd5f11a77e38cdce07`. The assessed commit
`d92702c34bf80ea1593992ea72b89f8f4b719ce9` differs only in documentation. A
fresh export of that commit reproduced the wheel and all ten pairing outcomes.
The run used CPython 3.14.7 and Helm `v4.1.1+g5caf004`. All digests below
except Git object IDs use SHA-256.

```plaintext
uv.lock   4e4b4b35d93df7a258d2f3bf944a99801583e5185d4bb58a31bb062e32b09e1c
wheel     becd10512f8444779bcb6edbcb36f734cc32ed24c650e67da594e3736c4e5d5c
JUnit XML 5b1951f1fdc9cc56f62f64b64843409a767e11439869b006af519223c59215c0
```

#### Source and render evidence

For each consumer, the harness read the commit from the archive with
`git get-tar-commit-id` before extracting it. It resolved the source tree and
chart subtree separately. The alternate Episodic revision came from the offline
replay recorded in [the image plan](roadmap-2.3.1.md). Its chart subtree
matches the original despite a different source tree.

```plaintext
episodic 93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c
tree       14f0ef6b00bff1fcc698c1a67db43ab24c943ed5
charts/episodic ae2b349d7f34771e677d1f6d1ff7d280c2cf3c50
charts/episodic/values.local.yaml
overlay    be2d1adb4aa57ace7dd000766abdb994dcaeadc1a5feabb7a63b83fb0f8225db
contract   9e9aa80160e32b6cf3fe16afef371ec0417fa1d1fccde4e6c40dbc1de1651b64
default    acabf5133d58cc0fdc26db31d4ee4b485d9374d53fb450d012b575ed4458ccdf
selected   863630316e102a7a69efca331a99cfef9313bdeb748852206891d0a3d66f9df6
alternate  d1c106c9482f171bf3ee3dcd2bbc47aa298fa1a5740809ffc21d5437787ff940

ghillie fcd348bb52c7dd934aeca7973ce43e4a443657ae
tree       8b49d4de0b7b394f17e8e8b7185be0c3643a34a2
charts/ghillie b0a9b77a7dbbb2efdd2d031448a57cc7c2cb202c
tests/helm/fixtures/values_local.yaml
overlay    2b6c4a2d3af2dfe8ece729c6051997395bb3aa9a0d6b627ba3dc8c14a56d8c8b
contract   83ea7debdab8d6f9269cec2b9b6c41a1ddf5a73e41354bb829f1cf7d14269e9d
default    e5d5f793af6263bdb1fe0adf0fd58e4dd0b5f1aa235a5d5e940d652bfecd6e58
selected   1e6ec642c6a070b755f891a0a3c3eadd38a16e87fb9ca1bfe7282fe251171705
alternate  2fc71e0715fda6ce06fec225081fe9d3b1e656f1e1b02796f863d37f108d9a30

episodic 341e56ad06451a4de0db609b59e72045fc82ee04
tree       040f7716e79eef83bec6ca6ec054be137eff219c
charts/episodic ae2b349d7f34771e677d1f6d1ff7d280c2cf3c50
```

For each chart, `helm template` ran with `--dry-run=client`, the local overlay
and an absent kubeconfig. The default above records the raw overlay. Selected
and alternate renders used a controlled import fixture, pull policy `Never` and
either the selected Secret reference or `nondefault-probe`. Episodic used
`existingSecretName=episodic-local` for `DATABASE_URL` via key `database-url`.
Ghillie used `secrets.existingSecretName=ghillie-local` instead of the default
`ghillie`. The chart used `envFrom` and the contract declared
`GHILLIE_DATABASE_URL`. Each adapter digest matched the independent Helm
render. Both applications refused an ignored image tag override and an ignored
Secret binding override. No Secret values or manifests are retained here. The
contract bytes came from Khufu's test fixtures.

The direct render used this command shape in Bash. Set `app` to the release
name, `src` to its extracted archive and `overlay` to the relative path above.
For the default render omit the four overrides. For the other two renders use
the controlled image repository and tag from the test import fixture and the
application-specific binding path and reference above. The harness parsed each
render in memory and hashed stdout.

```sh
helm template "$app" "$src/charts/$app" --dry-run=client --namespace sandbox \
  --kubeconfig "$r/absent/kubeconfig" --kube-context kind-preview --values "$src/$overlay" \
  --set-string "image.repository=$repository" --set-string "image.tag=$tag" \
  --set-string image.pullPolicy=Never --set-string "$binding=$reference"
```

#### Historical build records

For each batch the supervised launcher used the same application and full
revision in the input directory and log basename. Each listed attempt has
status zero, a successful image outcome and confirmed stage removal. The first
batch matched the manifest by attempt and image ID in the
[image plan](roadmap-2.3.1.md). The second matched by image ID in the recorded
warm qualification. These are historical observations. A log filename cannot
prove what the builder consumed. Raw logs are omitted. Their hashes identify
the original inputs for comparison where retained.

Save this block as `pairs.json` in the isolated test directory. The `plan`
field is the matching frozen digest. Each `bypass` entry names a substituted
source. The caller refused that pair before projection. Removing only its
revision comparison yielded the recorded digest with both supplied revision
fields agreeing on the substituted commit.

```json
[
  {
    "batch": "wheel77-7c15dfb",
    "app": "episodic",
    "revision": "93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c",
    "attempt": "109da94173114b018689fd15c28e0abd",
    "log_sha256": "b89e4f757887f2c1ab89b50f0d33cbc18b8ab0bd342f0760b18fc87fae40bb9a",
    "fingerprint": "75d4e75cde3990778bc78f8d0c17027b49d8671a57e171e54a978f085f4809b0",
    "image": "5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83",
    "manifest": "da05fb7c6ffc5bb89c903b3a5ba81a8c935b0d11cdc2a71d101f8c227a3fea37",
    "plan": "f4c46801252375784219783c420ddbd05efdf382bdd55a3e9cdf91989f65c80b",
    "bypass": {
      "ghillie": "bbef79849eb4b119b447c9d43c2304ddde7a9f3d5e89f827dca95e0830b722e8",
      "alternate": "49525f2b09e6bd4e97aa3e675b37fcfcdc92c11f5a69a6a344a2058c655c60a7"
    }
  },
  {
    "batch": "wheel77-7c15dfb",
    "app": "ghillie",
    "revision": "fcd348bb52c7dd934aeca7973ce43e4a443657ae",
    "attempt": "2189ad74319a46d595c599cc9f26312c",
    "log_sha256": "801794bb05cd6fb71a6ccfae0b91efbba7ee5d7cbaa8d44c0d540f4b559552da",
    "fingerprint": "9be555176cf7f2fc62869c6389b3c4b2d98514d0074d7afdb8b0820f9c791750",
    "image": "3cb7ab8797809433f1925ba638d91639c19984152d5065e92b33ce1ddcdd77ee",
    "manifest": "99bdafefd2582dbc72234dff8ef859961b6ff2266c605acb7fe529435a4078f2",
    "plan": "dee8678a1437ca7e0ed382646452d1cff946361cc9596d9b1a3b5b6e799b3ba0",
    "bypass": {
      "episodic": "959430aee3ddd8a78ed9e495bd04eca7610546e8d1e5f43620db779054b6513f"
    }
  },
  {
    "batch": "wheel77-458d2f5e",
    "app": "episodic",
    "revision": "93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c",
    "attempt": "a863bbf13b3540f8befed522147b8e57",
    "log_sha256": "d34aec4c6553e98f008446667309518b71060de740f06039363c7143c61378b4",
    "fingerprint": "75d4e75cde3990778bc78f8d0c17027b49d8671a57e171e54a978f085f4809b0",
    "image": "5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83",
    "manifest": "da05fb7c6ffc5bb89c903b3a5ba81a8c935b0d11cdc2a71d101f8c227a3fea37",
    "plan": "f4c46801252375784219783c420ddbd05efdf382bdd55a3e9cdf91989f65c80b",
    "bypass": {
      "ghillie": "bbef79849eb4b119b447c9d43c2304ddde7a9f3d5e89f827dca95e0830b722e8",
      "alternate": "49525f2b09e6bd4e97aa3e675b37fcfcdc92c11f5a69a6a344a2058c655c60a7"
    }
  },
  {
    "batch": "wheel77-458d2f5e",
    "app": "ghillie",
    "revision": "fcd348bb52c7dd934aeca7973ce43e4a443657ae",
    "attempt": "e7075f4dca274fecbcc0a36819a3918f",
    "log_sha256": "b9beaf5b42e6796e67c12d4d7273b802c11e6c1c5942529a107e74be611ff8d9",
    "fingerprint": "9be555176cf7f2fc62869c6389b3c4b2d98514d0074d7afdb8b0820f9c791750",
    "image": "581121f50197d30a46f41c81c08c8f81edafa8c260b9e292ea7b3c55e9660098",
    "manifest": "361792914de79ce2a15dde6428525b3468c6bf4228cec4e27271407ab4f2a655",
    "plan": "f9952fa277ef39d51792d6ceb6e190554288b02246b2cd584f4f28fce464ea0b",
    "bypass": {
      "episodic": "714521e16c6e094fd093ece43b12d2c96bd49adc7479799070234e6f45d4e564"
    }
  }
]
```

#### Replay from the installed candidate

Use the isolated wheel environment above with `$r` absolute, the copied `tests`
directory under `$r/run` and no Khufu source package there. Set `EPISODIC` and
`GHILLIE` to local Git repositories containing those commits. The original
installed run verified 110 members against both source and wheel. Its seven
modules passed 127 cases with zero skips. The additional replay below needs no
original logs, cluster or build cache.

```sh
cd "$r/run"
git -C "$EPISODIC" rev-parse '93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c^{commit}' > episodic.source
git -C "$GHILLIE" rev-parse 'fcd348bb52c7dd934aeca7973ce43e4a443657ae^{commit}' > ghillie.source
git -C "$EPISODIC" rev-parse '341e56ad06451a4de0db609b59e72045fc82ee04^{commit}' > alternate.source
"$r/env/bin/python" -I - <<'PY'
import sys
from pathlib import Path
import khufu, pytest

assert Path(khufu.__file__).resolve().is_relative_to(sys.prefix)
sys.path.append(str(Path.cwd()))
modules = "plan_bindings plan_revision plan_digest plan_domain plan_projection plan_storage chart_bindings"
raise SystemExit(pytest.main(["-q", "--tb=short", *(f"tests/test_{m}.py" for m in modules.split())]))
PY
```

Save the following as `replay.py` alongside `pairs.json` and run
`"$r/env/bin/python" -I replay.py` there. Require four distinct matching
records and six printed refusal and bypass confirmations. The historical
witness independently checked chart metadata before projection. This replay
reuses that verified fixture metadata to isolate the revision comparison.

```python
import dataclasses as dc
import json
import sys
from pathlib import Path

sys.path.append(str(Path.cwd()))
from khufu.adapters.image_declaration import local_tag
from khufu.application.checks import HostApproval
from khufu.application.plan_projection import ChartEvidence, project
from khufu.domain.image_export import Manifest
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.ledger import Digest
from khufu.domain.plans import FrozenPlan
from khufu.schemas.contract import decode
from tests.test_plan_digest import witness

sources = {name: Path(name + ".source").read_text().strip() for name in ("episodic", "ghillie", "alternate")}
rows = json.loads(Path("pairs.json").read_text())


def check(row, name, enforce):
    app = row["app"]
    revision = sources[name]
    if enforce and row["revision"] != revision:
        return None
    raw = Path(f"tests/fixtures/contracts/{app}.toml").read_bytes()
    model = decode(raw)
    contract = Digest.of(raw)
    base = witness(app)
    assert base.build.fingerprint == row["fingerprint"]
    nonce = row["attempt"]
    build = dc.replace(base.build, nonce=nonce, name=local_tag(nonce))
    image = "sha256:" + row["image"]
    manifest = "sha256:" + row["manifest"]
    receipt = dc.replace(ImageReceipt.reserve(build), phase=Phase.SUCCEEDED, identity=image)
    inputs = dc.replace(base, revision=revision, contract=contract, build=build, receipt=receipt,
                        manifest=Manifest(receipt.platform, manifest, image))
    overlay, = model.chart.values
    evidence = ChartEvidence(application=app, revision=revision, contract=contract, chart_path=model.chart.path,
                             chart=base.chart, overlays=((overlay, base.overlays[0]),), bindings=base.bindings,
                             fingerprint=build.fingerprint, identity=image, manifest=manifest)
    grants = tuple(HostApproval(app, revision, c) for c in model.checks.ordered if c.executor == "host")
    plan = project(inputs, raw, evidence, grants)
    assert isinstance(plan, FrozenPlan) and plan.matches(plan.digest)
    assert json.loads(plan.encoding)["revision"] == revision
    return plan.digest.value.hex()


assert len(rows) == len({(r["batch"], r["app"]) for r in rows}) == 4
for row in rows:
    assert check(row, row["app"], True) == row["plan"]
    for name in ("ghillie", "alternate") if row["app"] == "episodic" else ("episodic",):
        assert check(row, name, True) is None
        assert check(row, name, False) == row["bypass"][name] != row["plan"]
        print(row["batch"], row["app"], name, "refused and bypass confirmed")
```

Extracting the two replay blocks and the JSON from this plan on the assessed
package reproduced 127 passing tests and six refusal and bypass confirmations.
The original pure phase traced only the interpreter and blocked external
processes and network connections through an audit hook. The replay tests a
caller obligation using historical records and fixture approvals. It cannot
authenticate those records, qualify synthetic compatibility ranges, prove
application behaviour or establish that a production command enforces the same
check. No image was built or deployed during this qualification.
