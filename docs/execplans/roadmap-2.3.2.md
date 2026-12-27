# 2.3.2. Export and import the qualified image into kind

Status: DRAFT. This task transports the exact image built by 2.3.1 into every
kind node that can schedule the application. Success is observable when the
imported OCI image identity is verified on every node, the deployed Pod reports
the corresponding image ID, and the private archive is independently removed
after success, failure, and cancellation.

## Conformance basis and dependency state

Roadmap 2.3.2 depends on 2.3.1 and 2.1.3. The roadmap requires archive export,
kind import and cleanup on success, failure, and cancellation. Use pull policy
`Never` where the chart permits it; never fall back to pulling after failed
import. Acceptance requires the deployed Pod's image ID to match the imported
image ID.

Follow Khufu design §§4.1, 5, 7.4, 8.3–8.4, 9, 10.1–10.4, 11, 13, 14 and 15.1,
the terms of reference and context, accepted ADR 0002, and the exact qualified
build identity in the 2.3.1 ExecPlan. Preserve the fixed Linux, rootless
Podman, kind, kubectl and Helm substrate.

Both prerequisites remain open at this planning point. 2.3.1's current ExecPlan
records an integrated image-build candidate and host evidence, but its final
full gates and hosted assessment remain pending. 2.1.3 has an open positive
rootless target qualification. Before integration, reconcile exact heads and
bases and the actual typed APIs. Independent safe work may specify archive
naming, import result types, OCI identity mapping, and red/controlled tests
against immutable fixtures. Live kind import/deploy acceptance remains blocked
until 2.1.3 proves authenticated target verification and 2.3.1 has a qualified
frozen image output.

## Image identity and transport contract

The source is the fully qualified image name and immutable local image ID or
OCI digest recorded by 2.3.1 for the frozen platform. Export to a unique
private archive path bound to the job/attempt and image identity. Verify the
archive digest before import. Never infer identity from a tag alone.

For each target node, use the runtime's image inventory to map the imported OCI
platform-specific manifest and config identity to the CRI image identity the
kubelet will report. Record the platform tuple and mapping. Verify import
success independently on every schedulable node. A success on one node is not
success for the cluster. If manifest/index and config IDs differ, explicitly
map the selected platform manifest to its config ID and to each node's CRI
image reference. Do not compare ambiguous short IDs or a mutable tag.

The Pod's `status.containerStatuses[].imageID` must resolve to the expected
platform-specific config identity for the scheduled node. Record node name,
node container ID, runtime-reported image reference, expected qualified name,
platform manifest digest, config digest, and observed Pod image ID. Any missing
or contradictory mapping blocks readiness.

Import results are recorded per node. A partial import is an explicit failed or
blocked result listing successful and failed nodes; it cannot be promoted to
complete and cannot authorize deployment or registry fallback. Pull policy is
`Never` where chart values allow it. If the chart does not allow `Never`, use
only an explicitly verified non-stale policy and still require node-local
identity proof. No policy permits pulling another image after import failure.

Archive cleanup is a separate outcome from build/import outcome. Cleanup
authorization uses the private unique job/attempt path, expected file type, and
a private ownership receipt created before export. It does not depend on the
archive digest remaining unchanged. This allows removal of a partial or mutated
archive without authorizing deletion of another job's path. Always attempt
cleanup after successful import, any import failure, worker failure, and
cancellation. Record archive path identity, ownership receipt, cleanup
attempt/result, and whether the file remained. Never delete a path unless its
job/attempt ownership, unique private path, expected file type, and receipt
match the current operation. Cancellation cleanup must be supervised and
bounded. A cleanup failure is retained as a separate failure and does not erase
the primary result.

## Invariants and proof sketch

- Exported bytes match the source image identity recorded by 2.3.1.
- Every schedulable kind node has a verified platform-specific imported image
  mapping before deployment proceeds.
- A deployment's Pod image ID maps to that exact imported config identity on
  the node where it runs.
- Partial import, missing mapping, wrong platform, changed tag, and stale
  target never lead to a pull fallback or successful readiness.
- Archive cleanup is scoped to the current job/attempt-owned private path,
  expected file type, and ownership receipt. It is attempted in every terminal
  path, including cancellation, and covers partial or mutated files.
- Required target verification from 2.1.3 precedes import, Pod mutation, and
  cleanup against the cluster.

The abstract model is a source image identity, a set of target node/platform
tuples, per-node import results, a Pod-to-config mapping, and an archive
ownership record. The representation relation maps these to OCI manifest and
config digests, node runtime inventory, Pod status, and a private archive
record. Correctness follows by checking exact identities and requiring every
node result to be successful before deployment. Partial results remain failure
states. Property tests enumerate missing, mismatched and mixed-node results;
real kind acceptance verifies runtime mappings. No formal solver is warranted
for this finite transport/inventory boundary.

## Acceptance criteria

- Unit and property tests verify export digest, unique job/attempt archive
  path, platform manifest/config selection, per-node import inventory, partial
  results, and Pod status mapping. Tag-only equality is rejected.
- A multiple-node fixture proves all schedulable nodes must contain the exact
  expected platform image identity before deployment. One missing node makes
  the result fail and does not trigger a pull.
- Snapshot the schedulable node/platform set immediately before Pod creation
  and recheck it at the creation boundary. If the set changes, create no Pod
  until the newly schedulable node has a verified import. A negative control
  proves the new-node case does not deploy.
- Negative controls cover mutated archive bytes, wrong OCI manifest, wrong
  config ID, wrong platform, stale tag, node replacement, incomplete import,
  absent Pod `imageID`, and Pod image ID from another image. Each fails before
  a successful deployment result.
- Pull policy `Never` is asserted when supported. A controlled import failure
  proves there is no remote pull attempt or alternate-image fallback.
- Archive cleanup tests cover successful import, partial import, export error,
  deploy error, cancellation before export, cancellation during export,
  cancellation during import, and cancellation after import. A distinct cleanup
  receipt proves the exact owned archive is absent or records a cleanup failure
  without hiding the primary failure. A partial-write witness proves the
  ownership receipt authorizes cleanup of a partial or mutated regular file. If
  export never created a file, record absence without treating it as an error.
- Concurrent exports use disjoint private paths and receipts. A matching tag
  with a different immutable image ID fails before import or Pod creation. A
  wrong target is rejected before archive export or any other effect.
- Real acceptance uses a rootless kind cluster from the verified 2.1.3 target
  identity. It exports a real Podman image, imports it into every node, deploys
  the application, and matches each scheduled Pod's image ID to the expected
  platform config ID. This is separate from simulator/controlled tests.
- Installed-candidate evidence records wheel digest, consumer revision,
  frozen build fingerprint, source image ID, archive digest, OCI platform
  manifest/config IDs, node identities, CRI image IDs, Pod image IDs, commands,
  failures, cleanup receipt, and teardown. Do not claim registry publication or
  pinned consumer adoption without those receipts.

## Non-goals

This task does not build the image (2.3.1), implement direct Helm deployment
and release ownership (2.3.3), pull from a registry, add Docker/k3d/provider
support, alter platform locks, or change application behaviour. It does not
claim successful real-kind evidence when the required host is unavailable.

## Milestones

### M1. Reconcile image and target predecessor contracts

Record exact 2.3.1 and 2.1.3 heads, bases, PRs, gates, and review state.
Inspect actual 2.3.1 frozen image result and 2.1.3 authenticated target result
through CodeGraph. Confirm image naming, tag and digest types, platform
selection, node scheduling set, and target verification ports. Establish the
runtime's authoritative mapping from OCI platform manifest/config to CRI
imageID and Kubernetes Pod `imageID`. If the runtime cannot provide an
unambiguous mapping, record the gap and stop live acceptance; do not weaken the
success criterion.

Acceptance: a mapping table records source image, archive, platform manifest,
config ID, each node's runtime identity, and each scheduled Pod identity. Open
predecessor requirements are explicit blockers for dependent live work.

### M2. Add red archive, import, and cleanup tests

Test unique archive creation, digest verification, import results for each
node, partial failure, cancellation boundaries, and cleanup ownership. Use
controlled command effects for Podman export, kind import, runtime image
inspection, and kubectl status. Include failure-inducing negatives for every
identity mismatch and prove no pull fallback occurs.

Acceptance: tests fail for a shared archive path, tag-only match, one-node
success accepted as cluster-wide, alternate pull after failed import, and
deletion of an archive owned by another job.

### M3. Implement transport and per-node verification

Create a private unique path and ownership receipt, then export the qualified
frozen image. Verify completed archive bytes, import to every schedulable kind
node, and record typed per-node results. Resolve the exact platform
manifest/config and CRI mapping. Refuse deployment if any node or target
verification is incomplete. Apply `Never` where the chart allows it and never
use a pull fallback.

Acceptance: all controlled import and identity tests pass; the Pod acceptance
predicate compares platform config ID, runtime identity and Pod `imageID`.

### M4. Prove independent cleanup paths

Wire archive removal into success, exception, partial import, worker
interruption, and cancellation paths. Record cleanup evidence separately.
Verify the unique private path, expected file type, and ownership receipt
before deletion. Do not require the file to retain its expected digest to
authorize cleanup. Ensure each cleanup attempt has a finite bound.

Acceptance: every path proves the owned archive absent or records a distinct
cleanup failure while preserving the original failure.

### M5. Qualify installed candidate on real rootless kind

After both predecessor qualifications are integrated, build and install the
exact wheel in CPython 3.14. Export and import a real image into each node of a
fresh test-owned rootless kind cluster. Snapshot the schedulable node/platform
set before creating test Pods and recheck it at the creation boundary. If the
set changed, do not create Pods until every new node has a verified import.
Create one minimal test-owned Pod per node/platform using the qualified
Episodic or Ghillie consumer image and pull policy `Never`. Pin each Pod to its
intended node and compare runtime `imageID` to the expected platform config ID.
Chart deployment belongs to 2.3.3. Teardown only after exact target
verification.

The first current host attempt could not complete its installable build/import
witness, so live host evidence must remain blocked until the runtime and host
qualification conditions are actually met. Use any future installed-real export
opportunity as evidence only for the exact candidate and target that ran; it
does not replace the required Pod identity and teardown assertions.

Acceptance: exact installed candidate passes the per-node minimal Pod identity
assertions, records independent archive cleanup, and proves cluster teardown.
This task does not install an application chart.

### M6. Run repository gates and document exact evidence

Update guides for image transport and failure behaviour only as implemented.
Run all repository gates sequentially, then update this plan with exact image,
node, Pod and cleanup evidence. Keep real-host and simulated evidence distinct.

Acceptance: all available mandatory gates pass, and blocked live evidence is
reported as blocked rather than inferred from controlled tests.

## Exact validation commands

Run from the Khufu repository root using its locked CPython 3.14 environment.
Capture output under `/tmp` and retain each exit status.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

Focused tests follow the landed module layout. These paths describe required
test responsibilities and may be adapted without reducing coverage.

```sh
uv run --locked pytest -q tests/test_image_archive.py
uv run --locked pytest -q tests/test_kind_image_import.py
uv run --locked pytest -q tests/test_image_identity.py
uv run --locked pytest -q tests/e2e/test_image_transport.py
```

Run the real rootless-kind test as a distinct host command, not as a mocked
pytest pass. If 2.1.3 qualification, rootless Podman, kind, network access,
required user-systemd delegation, or an exact runtime identity mapping is
unavailable, record the host suite blocked. Never skip a required assertion.

## Failure handling and rollback

On build identity mismatch, archive digest mismatch, partial import, unknown
platform, or Pod mismatch, stop before declaring deployment ready. Do not retry
by pulling an image or changing the tag. Re-import only the exact frozen image
after verifying the target and current node list. If node membership changes
after the snapshot, do not create a Pod. Reverify the environment identity and
import the expected image on each newly schedulable node before a later
Pod-creation attempt. A matching tag with a different immutable image ID is an
identity mismatch and cannot pass.

Cleanup verifies the private unique path, expected file type, and ownership
receipt, then removes only that path. The digest is evidence of completed
export, not cleanup authorization. If no file exists because export never
started, record absence without failure. If cancellation interrupts cleanup,
preserve the cleanup-pending receipt and retry only through the supervised
recovery boundary. Do not erase the primary import/deployment error. If the
required live host remains blocked, continue pure, controlled, and installed
tests but do not claim rootless-kind acceptance.

Rollback of code preserves image/build identities and prior ledger evidence. Do
not delete an environment or image as a rollback side effect. Any stored result
schema change must be a reviewed forward migration.

## Completion record

Record exact predecessor receipts and revisions, wheel digest, platform lock
digest, consumer revisions, frozen image fingerprint and ID, archive digest,
platform manifest/config IDs, per-node import results, Pod image IDs, all
commands and assertions, cleanup receipts for every path, host blockers, and
test-owned teardown. Keep secrets and unbounded logs out of the plan.
