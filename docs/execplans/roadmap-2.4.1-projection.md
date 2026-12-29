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
include the binding metadata while excluding secret values, command text,
nonce-bearing tags and rendered output.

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
- Keep raw command arguments, secret values, nonce-bearing tags and rendered
  chart output out of identity. Hash only verified public binding metadata and
  the established typed commitments.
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
- **Identity leakage.** Raw argv, secret values, nonce-bearing tags or rendered
  output could enter `Inputs`. Inject canaries in each category and scan
  canonical bytes and serialized projections.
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
with its older source and image receipt.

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
value, nonce-bearing tag or rendered output. The binding is verified against
the public contract and chart from the same resolution snapshot. Carry the
snapshot revision, ordered overlays and image receipt as separate evidence. A
rendered digest alone does not establish a source revision or filesystem drift.
These obligations are checked with Hypothesis properties, focused examples,
snapshots of stable public structures and mutation controls. No formal proof
tool is warranted for this deterministic projection.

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
value or a nonce-bearing tag must fail the canary or nonce-exclusion control.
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

The pure projection passed 2,393 tests and eleven snapshots at `9335677`. All
124 installed cases passed. Live adoption, independent revision evidence and
qualification on the landed stack remain open.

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

Repeat the leased scripts in order with `qualify.sh`, `records.py` and
`qualified.sh`. The receipt `evidence/khufu-94-8e420894/RECEIPT` has SHA-256
`9b6e18500428ef0df25c57093326893e2033598f4ef79a18d75ba5e0606453a0`. Temporary
resources were removed. The production caller, new consumer builds and live
qualification remain open.
