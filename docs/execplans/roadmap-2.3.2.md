# 2.3.2. Export and import the qualified image into kind

Status: In progress. PR #83 at `815a8ea` records durable cleanup intent and
acknowledges release only in the original publishing frame. The adapter uses an
anonymous file. A lost publisher cannot prove all descendants have exited. The
unresolved intent blocks further effects. Earlier named-file observations below
describe intermediate revisions only. The live target, node runtime mapping,
Pod identity, Ghillie operation and teardown remain open.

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
  expected file type, and durable ownership receipt. The cleanup intent is
  committed before export. It is recovered after worker loss at reservation,
  during or after export, and during cleanup. It is attempted in every terminal
  path, including cancellation, and covers partial or mutated files.
- A stale cleanup finalizer cannot remove a replacement or a later file whose
  inode number was reused. The operation must match the unique job/attempt
  receipt, private parent identity, archive path, expected type, and recorded
  creation identity; device/inode equality alone is insufficient. If identity
  cannot be proved, retain and report the cleanup conflict without unlinking.
- Required target verification from 2.1.3 precedes import, Pod mutation, and
  cleanup against the cluster.

The abstract model is a source image identity, a set of target node/platform
tuples, per-node import results, a Pod-to-config mapping, and an archive
ownership record with durable intent and outcome states. The cleanup state
machine permits reservation before export, partial or complete archive
creation, cleanup pending, and either cleanup complete or cleanup conflict.
Recovery may repeat observation and cleanup, but may not repeat export or
replace a terminal primary result. The representation relation maps the
intent/outcome to existing durable job/step receipts, attempt-private path,
private directory identity and filesystem creation identity. Correctness
requires that only the matching attempt can resolve its intent, that absence
after a matching intent is idempotent completion, and that mismatched or
ambiguous filesystem identity cannot authorize unlink. The other image
relations map to OCI manifest/config digests, node runtime inventory, and Pod
status. Partial import remains failure. Property and process tests enumerate
the cleanup transitions and identity mismatches; real kind acceptance verifies
runtime mappings. No formal solver is warranted for this finite
transport/inventory boundary.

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
- Worker-loss tests terminate the worker after durable reservation but before
  export, during export after a partial file exists, after export before its
  outcome receipt, and during cleanup after unlink but before completion is
  recorded. A separately reopened ledger and supervised recovery must resolve
  each intent idempotently; an absent file completes cleanup without error.
  Replacement and inode-reuse controls must refuse deletion when the recorded
  attempt/path or creation identity does not match, including when a stale
  finalizer races a later attempt.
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

### M1. Reconcile image, target, cleanup, and schema contracts

Record exact 2.3.1 and 2.1.3 heads, bases, PRs, gates, and review state, and
reconcile #77 integration receipt `958489e` against the actual candidate base.
Inspect actual 2.3.1 frozen image result, 2.1.3 authenticated target result,
Ledger receipt API, and archive reservation/recovery path through CodeGraph on
the exact integrated candidate. Confirm image naming, tag and digest types,
platform selection, node scheduling set, target verification ports, and the
durable intent/outcome representation available for archive cleanup. Establish
the runtime's authoritative mapping from OCI platform manifest/config to CRI
imageID and Kubernetes Pod `imageID`. If the runtime cannot provide an
unambiguous mapping, record the gap and stop live acceptance; do not weaken the
success criterion.

Check whether existing versioned job/step receipts can durably represent the
archive cleanup intent, attempt-owned path, ownership identity, primary
operation result, cleanup result, and recovery completion. Reuse those records
if their fields and transaction boundaries meet the acceptance criteria. Add no
archive-specific schema or persistence hierarchy when existing receipts are
adequate. If a schema change is necessary, record the actual base commit and
schema marker before designing it. Coordinate independently versioned #88 and
PR #86 migrations. The first landing owns the next schema version and the other
composes from the actual merged version. Do not impose a parent edge between
those PRs. Under `BEGIN IMMEDIATE`, re-read the schema marker before applying a
migration. A deterministic two-opener race must show one migration owns the
version and the other observes that result rather than rerunning it.

Acceptance: a mapping table records source image, archive, platform manifest,
config ID, each node's runtime identity, and each scheduled Pod identity. Open
predecessor requirements are explicit blockers for dependent live work. A
receipt-to-cleanup mapping identifies whether existing records suffice; if a
migration is required, the exact base/version gate and concurrent opener test
are part of the scope before implementation is approved.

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

### M4. Prove durable cleanup across worker loss

Use the existing private directory and open it without following links. Reserve
an unnamed Linux `O_TMPFILE` with mode 0600. Set a fresh per-attempt creation
marker in a user extended attribute. Before publication, commit the job and
attempt, source identity, private parent identity, unique path, regular file
identity and marker through the ledger. Only then link the pinned descriptor
into the directory without replacing an existing entry. A disposable host probe
verified linking via `/proc/self/fd` with a directory descriptor and retaining
the attribute. Fail closed if unsupported. Exercise worker death immediately
before committing the receipt and between commit and link. The unnamed file
disappears on last close and no unowned name is published. After linking, prove
that a partial export retains the marker. Refuse replacement, symlink and
reused inode controls. Preserve the digest as completion evidence only.

Resume through the existing supervised worker claim for the matching attempt.
Recheck the pending receipt under the mutation lock and confirm the previous
worker is gone before cleanup. Do not run a second scanner or export during
recovery. If the worker was lost after reservation but before file creation,
record absence and resolve the cleanup intent. If it was lost while or after
export, verify the exact attempt-private receipt and filesystem identity,
remove only that file, and record completion. If it was lost during unlink
before recording the result, a later recovery observes absence and completes
idempotently. Keep the archive path attempt-unique and never reuse it. A
replacement, mismatched creation identity, or possible inode reuse fails
closed: leave the file, record a distinct cleanup conflict, and do not let an
old finalizer act on a newer attempt.

Preserve the primary export/import/deployment outcome independently from
cleanup outcome. A cleanup error cannot turn a primary failure into success or
replace its diagnostic. Missing files complete cleanup successfully only after
a matching durable intent proves which path was reserved. Every retry has a
finite bound and returns to a durable pending state if it remains unresolved;
arbitrary shell deletion and name-only cleanup are forbidden.

Acceptance: process-level negative controls kill the worker at each listed
boundary and a separately opened process recovers the intent. Every correctly
owned archive is absent after recovery, every replacement/inode-reuse case is
left untouched with a conflict receipt, and the primary result remains
unchanged. Concurrent migration openers pass if the integrated receipt model
requires a schema migration; otherwise the plan records why the existing schema
is sufficient and no migration is introduced.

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

### Independent identity checkpoint, 27 December 2026

- [x] Reconcile the available predecessor contracts and replay build receipts.
- [x] Exercise pure archive identity, per-node import and Pod checks from
  source and the isolated wheel.
- [ ] Qualify the exact mapping on a live runtime to complete M1.
- [ ] Complete command effects and archive ownership controls in M2–M4.
- [ ] Run the installed host witness, final documentation and gates in M5–M6.

Planning checkpoint `fb2ffc6d1d08a44c0ed683ada9a8f57404fa8326` builds on
[PR 77](https://github.com/leynos/khufu/pull/77) head
`cc488e4aecd13de9df1a1d428e3a65b5f731022f`, base
`2605339f97a7b9d7dce0a26b45fb79b3622d8cfc`. At review it was draft with
`lint-test` failed and `act-validation` passed. The build returns a verified
config ID on success. Its typed receipt retains phase, attempt, platform,
fingerprint, name and ID. The reserved path is `image.tar` under the private
stage parent. It has no export ownership receipt yet.

[PR 81](https://github.com/leynos/khufu/pull/81) head
`d067aa83bae9c518a940497f5960ff5231c59aef`, base
`633c013da2ff4101a05ea5d42b866263e9e4c299`, was draft with both hosted checks
passed. Neither draft had a formal approval decision. Its
`khufu.application.target.guard` compares a recorded identity with two fresh
observations immediately before one effect. It does not supply a schedulable
node list. Integrate that boundary before actual dispatch. Never turn a
successful comparison into a reusable permission.

The representation relation for this checkpoint is deliberately narrow.

| Evidence    | Required comparison                                                                                     |
| ----------- | ------------------------------------------------------------------------------------------------------- |
| Local build | Terminal success, full unique tag and matching config ID                                                |
| Archive     | Fresh digest equals recorded digest and exactly one matching platform descriptor names the built config |
| Node        | Unique full container ID, name and matching platform in both snapshots                                  |
| Runtime     | Successful import, matching tag, CRI config ID and selected repository digest on the same row           |
| Pod         | Scheduled node, exact tag, `Never` and matching repository-qualified manifest in status                 |

A zero-node report cannot satisfy coverage. Missing nodes remain failed,
including a missing second observation when the first node succeeded. A
successful inventory cannot authorize any Pod after membership changes. The
[developers' guide](../developers-guide.md#check-imported-image-identity)
documents the call sequence. A real archive decoder still needs to verify the
descriptor references against their bytes. The controlled dispatcher and
interruption tests remain pending. A pure predicate cannot prove that a future
adapter never attempts a pull.

### Verification and installed receipts

The new test failed collection before implementation. The following focused run
passed 126 cases. SlipCover 1.1.0 passed the 41 identity cases with one pytest
rewrite warning. Only type-checking imports were missed in the three production
modules. In separate scratch copies, accepting any successful node failed the
all-node property, ignoring membership drift failed six cases, omitting status
identity failed three cases and removing the archive digest check failed the
changed-export control. All 41 passed after restoration.

```sh
.venv/bin/python -m pytest -q tests/test_image_identity.py tests/test_image_receipts.py \
  tests/test_import_boundaries.py::test_production_dependencies tests/test_frozen_images.py tests/test_image_boundaries.py
uv build --offline --wheel --out-dir "$s/wheel"
uv venv --python 3.14 "$s/.venv"
UV_PROJECT_ENVIRONMENT="$s/.venv" uv sync --offline --locked --no-dev --no-build --no-install-project
uv pip install --offline --no-deps --python "$s/.venv/bin/python" "$s"/wheel/*.whl
```

Staged package tree `80b0b6fd6ddfd82c31f8410c599e5d35862a6e68` produced wheel
SHA-256 `d7f169736a3ec3aab121e080436ede79bacafc9bb1c983b6cc3b0d3a64539649` with
`uv.lock` SHA-256
`65a4c6911c4999157429f1c8998a3e38ceb38e03061ea5f48eafcc98bea9f059`. Outside the
checkout, `"$s/.venv/bin/python" -I check.py` in leased `verify232.lXrZZEqy`
reopened private copies of the three ledgers from
[2.3.1](roadmap-2.3.1.md#duplication-repair-and-repeated-installed-checks). The
first copy inherited mode 2700. The ledger correctly refused it. Setting mode
0700 on the copies allowed replay. The originals were unchanged.

For each successful receipt, render the actual chart with Helm 4.1.1 and the
local values path below. Select the named application container from the
Deployment. Both renders produced the exact qualified tag and `Never`.

```sh
helm template "$app" "$source/charts/$app" --values "$source/$values" \
  --set-string image.repository=localhost/khufu/build --set-string "image.tag=$nonce" --set-string image.pullPolicy=Never
```

- Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` used
  `charts/episodic/values.local.yaml`, nonce
  `fcdba81208004aa48628ca73c85e22ee`, fingerprint
  `75d4e75cde3990778bc78f8d0c17027b49d8671a57e171e54a978f085f4809b0` and config
  `sha256:5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83`.
  The historical `bf4d5c3` preview receipt recorded the same config through
  archive and load. Its loaded and running manifest was
  `sha256:5f3dbfecb49a95c842878aee155f14fb38e3b9f76582fa749dbc79e7da0f3f49`.
  This differs from the local source manifest documented by 2.3.1.
- Corrected Ghillie `2a11d890b2d257edf3108777a4333a5e214ae3ea` used
  `tests/helm/fixtures/values_local.yaml`, nonce
  `f2a23c601a614e498ffa442150a5084d`, fingerprint
  `e46c53002fbbf0fccaf928082c548d6f2582ad377f82504c128306c520df9f47` and config
  `sha256:1c33e4ba98a8637f2389e1924bab8df0e73bd12d44665b868228bbb78299af28`.
  Its local manifest
  `sha256:54b738d62bc3c0d9f48dd352bcbdc1b4df4c8d436c669414e47fd96723578a22`
  supplied a controlled descriptor only.
- Pristine Ghillie `bbdfa6177783d620ec905c1f3171669bdb07c6a1` recorded exit 1
  with no image. The installed policy rejected that export.

The replay combined actual ledger and chart inputs with a controlled archive
digest, two invented node identities and constructed CRI and Pod observations.
It verified the association and rejected a missing node. No platform lock, live
archive, cluster, Pod or registry was involved. There is no live cleanup or
teardown receipt. Requalify the raw runtime representation, including any
scheme or index indirection, before claiming real acceptance.

### Independent archive and command checkpoint

- [x] Add the private archive lifetime, real Podman export, verified OCI
  descriptor chain and one controlled node command on `6ae3cf1`.
- [x] Exercise local cleanup after success, failure and cancellation.
- [ ] Integrate durable recovery, authenticated dispatch and actual node and
  Pod observations once the prerequisites are available.

See
[archive handling](../developers-guide.md#export-a-worker-owned-image-archive)
for the ownership and reuse contract. Cuprum deadlines are 30 seconds for the
local lookup, 300 for save and 120 for a single node load. Cleanup is one
synchronous local attempt, with no retry loop or waiting on a subprocess. These
bounds do not guarantee recovery from a stalled filesystem or worker death.
Keep the durable cleanup obligation open.

### Durable cleanup amendment

Assessment `8175052728` leaves the cleanup obligation open across worker loss.
`Archive.reserve` currently reserves only in memory. Persist the cleanup intent
through the existing durable job/attempt receipt path before export; do not
make the archive port an independent source of truth. The integrated PR #77
receipt `958489e` and the actual staged integration tree
`d6cbfb7731159a03c4d16de1e1efcd072d666128` are the comparison inputs. Recheck
the exact base and current Ledger schema before deciding whether the existing
receipts can represent the intent, path ownership, filesystem identity, primary
outcome, cleanup outcome, and retry completion. Reuse them if they can.

When a worker is lost after reservation but before export, recovery records
that the attempt-owned path is absent and resolves cleanup without retrying
export. When lost during export or after export before its outcome is durable,
recovery inspects only the attempt-private path covered by the committed
intent, rejects symlinks or unexpected file types, and removes only a matching
file. After unlink but before completion is recorded, observing the matching
path absent makes recovery idempotent. Persist the primary result separately
from cleanup; cleanup failure or identity conflict must never replace a
previous export/import/deployment diagnostic.

Record an exact ownership check that includes the job/attempt receipt, unique
private parent/path, expected type and recorded file-creation identity. Do not
authorize deletion by device/inode pair alone: inode reuse is a negative case.
Attempt paths are never reused. If replacement or inode reuse cannot be
distinguished from the receipt, fail closed, leave the file, and retain a
cleanup conflict for bounded supervised recovery or operator diagnosis. Tests
must prove the refusal with a replacement file and a stale finalizer racing a
later attempt. Preserve the existing cleanup behaviour for partial or mutated
files when ownership still matches; archive digest is not cleanup authority.

Schema coordination is conditional. If existing durable job/step records
already carry all required intent and outcome information, introduce no archive
cleanup migration. If they do not, start from the exact integration base and
coordinate independently versioned PR #88 and PR #86 migrations. The migration
that first lands on the actual current version owns the next schema version;
the other composes from that resulting version. Do not impose PR parentage.
Before DDL, acquire `BEGIN IMMEDIATE` and re-read the schema marker. A
deterministic two-opener race must prove the second opener observes the first
migration's version and does not apply its migration against a stale version.
Record the exact base SHA, schema marker and migration signature in the
completion evidence.

The initial archive test failed collection. A later failed stream handoff
exposed a leak after exclusive creation. Pinning the descriptor and registering
cleanup before the handoff closed the descriptor and removed the file. The
first ownership mutation survived because the replacement's permissions also
differed. Giving the replacement the same private mode isolated the inode
check. Removing receipt equality then failed the replacement test, omitting
remeasurement failed both command tests and accepting every load failed the
exit 125 control. CmdMox checked exact arguments, empty stdin, Podman provider
and no fallback. Cancellation tests interrupted inspection, save, load and the
interval after load. The decoder also rejects altered layer and config bytes.

For the installed replay, rebuild as above into `$s/export-wheel`, then run the
following in leased scratch with the same copied ledger. Temporarily tag the
retained Episodic image only after confirming the old attempt name absent and
the retained tag's config ID identical. On exit verify that ID again, remove
only the added tag and confirm the retained reference is unchanged.

```sh
uv pip install --offline --reinstall --no-deps --python "$s/.venv/bin/python" "$s"/export-wheel/*.whl
cd "$s"
"$s/.venv/bin/python" -I export.py "$pre/episodic-93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c"
```

Package tree `3d2022c009e165af0b88b98cf5bdb06195cc7838` produced wheel SHA-256
`57ed31bc9caf4b1af6f249ae656292f55448b610cfe6eaeb7472dad715545490`. The lock
digest is unchanged from the identity checkpoint. Re-freezing the retained
Episodic source in a private replay directory reproduced the fingerprint above.
Restore its recorded nonce only in that copy. The retained local reference was
`localhost/episodic:khufu-bb12e9bc-93d0a3b`. Both installed saves used the
original qualified name, preserved the recorded config and verified platform
`linux/amd64`. The 116,431,360-byte first export had SHA-256
`109f18188202a2340f99954fea75a14b826e8144c2ff14db3209d81ce7b1a949`. Its
manifest was
`sha256:df019ff5bbde1896d7ab5df0cb10e89bf34cc6a7377251c83f8d5a8319c04fa8`,
different from the historical loaded manifest. A second export produced
`b6df66e16c6d7befc4c8076358d74514419e70bcbb848a41d7d1837e8713d45f`. The worker
observed cancellation immediately after that save. Both receipts reported
absence and independent path checks confirmed removal. The filesystem reused
device 2306 and inode 12230488 between closed lifetimes. Never reuse such
metadata alone as permission to delete a later file. The temporary stage and
replay tag were removed and the retained image was unchanged.

At this earlier probe, the corrected Ghillie config was unavailable in the
local image store. The later warm export witness below supersedes that local
availability statement. Neither probe establishes a live kind mapping. No
cluster, Pod or registry was touched, and no published release, platform lock,
consumer adoption or real import is claimed.

The earlier focused command plus `tests/test_image_archive.py` and
`tests/test_oci_archive.py` passed 154 cases. Running just those two files
under SlipCover 1.1.0 passed 28 cases with one pytest rewrite warning. Scoped
Ruff, ty, Pylint, DF12, CodeScene and duplication checks passed. Repeat the
full gates and measure aggregate coverage after predecessor integration.

### Requalification on the version 6 ledger

Before merging `46b9e81d077f087caf311815fa101361b8286e8a` into `6ae3cf1`,
verified that applying the saved patch in an isolated index reproduced tree
`29ee4c2000ebfd17601a2fe9c88c955d68f8c649`. The patch and backup archive remain
in leased `verify232.lXrZZEqy/merge-46b9e81`. The clean replay produced tree
`60512f3faa76b214e82d47a4a9fcc1dc8617cdc8`. Only the shared guide differed
among the twelve task paths at that point.

Four focused tests and an installed export failed because the predecessor
removed `Digest._restore`. The failed export still removed the archive and
temporary tag. The adapter now passes the trusted SHA-256 measurement through
the shared width-checked `restore_digest` conversion to avoid hashing twice.
The same focused command passed 158 cases, and scoped Ruff and ty passed.
Repeat the full gates on the merged candidate.

Package tree `a8bdd85e54a5f4967243ff5c8fbd8d79f8b24f6c` produced wheel SHA-256
`21dbdb7bc4047e56ff76fdb8ee3492604118bcc85de49b6a0db12e0aac862e18`. All 78
package files matched the isolated installation and checkout. With the same
dependency lock, rerun the previous commands using the copied version 6 ledgers
from the 2.3.1 package tree `7c15dfb`. All three passed integrity and foreign
key checks. The host retained the set-group-ID bit with `chmod 700`. The ledger
refused mode 2700. Explicit `chmod 00700` cleared that bit on the private
copies. No source ledger was modified.

- The same Episodic revision and fingerprint with nonce
  `109da94173114b018689fd15c28e0abd` reproduced the previous verified config
  and OCI manifest. The normal export measured
  `1e1897ed16657af58ffb14f83406ffc57a7e6872e88b658802adf2f16d3b494a` and the
  export cancelled after save measured
  `1135afbf7363de70c6e96079af6cecf29e0d78a3e82c9eb7aa917893d5ed937b`. Both
  receipts recorded device 2306 and inode 12893387 in separate lifetimes. Both
  reported absence and passed independent path checks. The stage and temporary
  tag were removed and the retained image was unchanged.
- Pristine Ghillie at the previous revision with nonce
  `b6631b2073954ca1b154169d1d25d2db` still failed closed. Corrected Ghillie
  `fcd348bb52c7dd934aeca7973ce43e4a443657ae` used nonce
  `2189ad74319a46d595c599cc9f26312c`, fingerprint
  `9be555176cf7f2fc62869c6389b3c4b2d98514d0074d7afdb8b0820f9c791750` and config
  `sha256:3cb7ab8797809433f1925ba638d91639c19984152d5065e92b33ce1ddcdd77ee`.
  The parent manifest `99bdafef` supplied controlled evidence only. No local
  image remained for export.

Both successful builds rendered the exact tag and `Never` in the consumer
chart. Both passed the installed controlled node checks and refused missing
inventory. The prior live acceptance limitations remain.

### Review 8128034792 and updated predecessor

Nine negative controls initially accepted a missing filesystem declaration or
layers whose descriptors were internally consistent but contradicted the built
config. The repaired decoder compares the ordered uncompressed layer digests
with `rootfs.diff_ids` using strict cardinality. Plain tar reuses its verified
blob digest. Gzip is read in chunks. Reordered, shortened, extended,
substituted, truncated and unsupported inputs now fail. Two simultaneous
reservations for the same source also proved distinct paths and receipts.
Cleaning up the second left the first file intact.

At recheck both predecessors were open drafts without a review decision. PR 77
at `a587dc6383efc86403be3039caa5758750542a59` on
`1722f328ac1cb7ed7df007c45c89be30fa0c9dd0` had an empty check rollup. PR 81 at
`1837a0d3a49609226b1892030b849b48d0ab99d7` on
`86a7de09f8c7ccfafe310378736beba74f182516` passed `act-validation` and
`lint-test`. Merging the PR 77 revision above exposed a stale test declaration
and a missing local process check. The fixture uses the shared declaration
helpers. The adapter now requires local rootless execution immediately before
each of the three effects. A remote selector reached the mocked invocation
before repair and now prevents every call.

Repeat the preceding focused command with `tests/test_image_recovery.py`
included. All 178 tests passed. Repeating the installed commands with private
copies of the `d911d80` parent ledgers used the new read-only ledger interface
and replayed the nonce via the reservation allocator. All 79 package files
matched the checkout, isolated installation and wheel. Package tree
`f0541bc8f01c52c9e722c81273648c8b8d5a79b0` produced wheel SHA-256
`ad0954393525bd2bea5fed1eed34542049e8fe8b9dd0676ad8323279e5d56664`.

The lock, consumer revisions, fingerprints and Episodic config and archive
manifest above were unchanged. Episodic nonce
`ba455a468053442d81090bb68e71d191` yielded normal and cancelled export digests
`c430f9bb55082c318649916aa4f638b8bf7779e9fad1ad2291e9d5b5f241db77` and
`d224808efc2fbc550e4476bd83fc81a369997bb903bd0348663fe18d2a782bbf`. Both
verified the actual compressed layers and removed the private archive (device
2306, inode 10621111 in separate lifetimes). The replay stage and temporary tag
were absent afterwards, with the retained reference unchanged.

Pristine Ghillie nonce `b3dbb6983e604b9da7e9591ae2f3c006` failed closed.
Corrected Ghillie nonce `2328ebe23e7249819f69ceba6d22171b` used config
`sha256:b96e720bb8642b489fbaf3798a4c0413a9ddfb45fd925ef057085daec8446357` and
the parent manifest `87e3c9c6` for controlled observations only. Both charts
rendered the exact successful tags with `Never`. Runtime inventory and Pod
status command adapters, authenticated dispatch through scheduling drift,
durable cleanup recovery and live acceptance remain outstanding.

### Whole-plan review and current gate evidence

CodeRabbit whole-plan assessment `khufu-83-b98fd12-whole` reviewed base
`a587dc6383efc86403be3039caa5758750542a59` and head
`b98fd1263fb8d3d7037049408491a8f0dcc986c6`, with plan blob
`9ea89196c194fa84a863da1e7580a1c5d8acf2ba`. The review confirms that the OCI
decoder checks ordered uncompressed layer identities against `rootfs.diff_ids`
and descriptor count, and that concurrent reservations receive separate paths
and receipts. It says the whole task remains incomplete: live runtime mapping,
authenticated dispatch through export and scheduling drift, durable bounded
cleanup recovery, and live kind qualification are still outstanding.

The full local gate set passed on `b98fd12`. The test command was

```sh
PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1 python3 scripts/uv_gate.py run -- pytest -v -n 1
```

Pytest passed 1,348 tests and eight snapshots in 294.04 seconds. The nine logs
are `/tmp/<gate>-khufu-pr76-roadmap-2.3.2-42de3011.out` for `fmt`, `check-fmt`,
`typecheck`, `lint`, `test`, `test-workflow-contracts`, `audit`,
`markdownlint`, and `nixie`; all completed successfully. The audit completed
with the known limitation that unpublished `khufu-cli` 0.1.0 is unavailable on
PyPI. Current hosted
[Act Validation](https://github.com/leynos/khufu/actions/runs/52449120680) and
[CI](https://github.com/leynos/khufu/actions/runs/52449120682) receipts both
report success on this exact head. They establish hosted checks for this PR
revision, not the live transport acceptance below.

### Corrected Ghillie warm export and teardown

The real corrected Ghillie source from PR #271 at revision
`fcd348bb52c7dd934aeca7973ce43e4a443657ae` was staged in the leased witness
`$HOME/.lody/repos/github---leynos---khufu/bare.git.scratch/active/marathon-bb12e9bc/witness83-b98fd12-fcd348b`.
Its recorded image name was
`localhost/khufu/build:14d638228e914de69af08119a57f0b18`; the immutable image
config ID was
`sha256:44e89aa0b11ae6c51b1b1c6f93bcd4e459c7dd83faf0bfdd0258535dbe9ae6be`, with
frozen fingerprint
`9be555176cf7f2fc62869c6389b3c4b2d98514d0074d7afdb8b0820f9c791750`. The
installed archive probe selected platform `linux/amd64`, manifest
`sha256:bacb83450433c5c376c4ed9a7f2b39edf4477bb82d72154443b0792bda12b1b4`, and
seven layers. Its 66,342,912-byte warm export had archive SHA-256
`e3965011b9425ddc3ce952c23134bce4063ddea3e8747e7e83f6a5a75f1784d0`. Cleanup
reported `ABSENT`, an independent path check confirmed removal, and the frozen
stage was removed. A second export was cancelled after save; its archive
SHA-256 was `a1298444892a0c3a6e5ed2c3223fd8c14e17ab0f6d332ab468ce9b1616560f7c`,
and the archive was absent after cancellation as well. The systemd user unit
ran with `--pipe --wait --collect` and finished successfully.

The witness commands were the installed warm-build runner:

```sh
systemd-run --user --pipe --wait --collect --unit="$unit" \
  --working-directory="$w" --setenv=RUSTC_WRAPPER --setenv=RUSTDOC \
  --setenv="PROBE_UNIT=$unit" --setenv="PATH=$PATH" \
  -p RuntimeMaxSec=180s -p 'RestrictAddressFamilies=AF_UNIX AF_NETLINK' -- \
  "$w/.venv/bin/python" -I "$w/repaired/restored.py" \
  "$w/ghillie-fcd348bb52c7dd934aeca7973ce43e4a443657ae"
```

The archive replay used the installed interpreter and witness probe:

```sh
cd "$w/repaired"
"$w/.venv/bin/python" -I probe.py \
  "$w/ghillie-fcd348bb52c7dd934aeca7973ce43e4a443657ae"
```

The package qualification already recorded above produced wheel SHA-256
`ad0954393525bd2bea5fed1eed34542049e8fe8b9dd0676ad8323279e5d56664`. After
teardown, the isolated interpreter resolved the retained wheel alongside its
virtual environment. Recomputing SHA-256 matched that digest. The installed
package inventory, excluding bytecode caches, matched all 79 package files in
the wheel byte for byte. This Ghillie witness has no `asyncpg`-backed database
smoke and did not connect to a live kind target. It proves local warm image
export and bounded archive cleanup only; it does not prove node import, Pod
identity, chart deployment, or live cluster teardown.

Revision note: this addendum records assessment `khufu-83-b98fd12-whole`, the
exact nine-gate and hosted receipts, and the corrected Ghillie installed warm
export/cancellation cleanup. It supersedes the earlier local-image availability
statement while preserving the live-target and driver limitations. M1 and M5
remain blocked, and M2–M4 still require authenticated dispatch and durable
recovery integration.

### M4 implementation on 29 December 2026

At `ea7666e` with image parent `958489e`, CodeGraph confirmed that schema v6
already supports a job-owned step, typed cleanup intent, observation and
event-linked artefacts. No schema migration is necessary. For each job and
image attempt use a distinct cleanup step and a non-replayable intent. Its
inputs commit to the verified worker invocation, parent device and inode, path
and image ID. Its observer commits to the file device, inode and fresh creation
marker. An artefact binds measured export bytes to this event. Separate
conflict evidence retains the pending intent without replacing the primary
failure. A successful cleanup observation confirms absence. The existing
unresolved-effect guard prevents premature pruning.

A spawned worker dies before publication, before the intent, during a write,
after a measured export or after unlink. Each child must reach its deliberate
exit code. The parent reopens SQLite twice to check ownership, final absence
and no replay. Controls replace the inode, change its marker without changing
the inode, substitute a symlink, withhold manager evidence, cancel during a
failed unlink and present a stale invocation. The ordinary resume control
failed first because the job became indeterminate. It now remains reconciling
for targeted recovery under the environment mutation lock.

The following focused run passed 167 cases in 10.42 seconds with private
temporary and Hypothesis directories after an earlier generated-tree deadline
failure. The deadline was unchanged. Scoped Ruff, ty, Pylint, DF12, duplication
and the staged CodeScene check passed.

```sh
.venv/bin/python -m pytest -q tests/test_archive_recovery.py tests/test_job_recovery.py \
  tests/test_import_boundaries.py tests/test_image_archive.py tests/test_image_receipts.py \
  tests/test_job_controls.py --tb=short
```

This verifies the internal supervised boundary using actual process exits,
controlled service observations and a supplied frozen reservation. It does not
prove automatic reconstruction of that reservation, installed worker dispatch,
service loss on a live cluster or authenticated node import. The mutation lock
serializes cooperating workers. The filesystem checks do not guarantee atomic
conditional unlink against a malicious same-user writer. Retain the integrated
worker, host and live acceptance obligations.

### Installed archive qualification and concrete adapter control

Staged tree `469a462c518fa7dea5c22c71c59dbb6b939c3b07` contained package
`87dda89ef03644becc0f26dd27a2d34b9b2520ba`. Its `uv.lock` SHA-256 was
`65a4c6911c4999157429f1c8998a3e38ceb38e03061ea5f48eafcc98bea9f059`. The wheel
SHA-256 was `a71796a5cf306c08b9599e354c189907af1deb0de14a46aba07e28663bfe3886`.
All 82 package files matched source, wheel and installed bytes on CPython
3.14.7. From the leased `wheel83-469a462c` area, the following commands built
the wheel and ran 71 tests outside the source tree in 8.01 seconds.

```sh
cd src
uv build --wheel --no-sources --out-dir ../wheel
UV_PROJECT_ENVIRONMENT=../env uv sync --locked --no-install-project
uv pip install --python ../env/bin/python --no-deps ../wheel/*.whl
cd ../run
../env/bin/python -I verify.py
../env/bin/python -m pytest -q tests/test_archive_recovery.py tests/test_image_archive.py \
  tests/test_image_receipts.py tests/test_job_recovery.py --tb=short
```

The same installed package ran two warm builds and exports with rootless Podman
5.8.2 and restricted systemd user services. Each build checked the actual
invocation and the source fingerprint. Each export used `managed` and verified
the measured platform config against the built image identity. The retained
receipt has SHA-256
`25c765820d0e8029f50844657d62060a5d5a90eb8366e1db4d629fca10f198d5`.

- Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` built image
  `sha256:5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83`.
  The 116,431,360-byte archive had SHA-256
  `90c98b860ee45d6bd374cb5e1ac5f8831f1ca59f0ead7d9e407a8acfb2e7cdae`.
- Ghillie `fcd348bb52c7dd934aeca7973ce43e4a443657ae` built image
  `sha256:d16ae889d14b1aee27446200eb8715a6117882cfac20aa5af00da56fb29a8f21`.
  The 66,342,912-byte archive had SHA-256
  `78618ab4b97712ea78d139cad2317d7b175b6834e4d5be085d0510b75b077c06`.

Both services exited zero. Independent readers reopened the cleanup outcome and
export evidence. Both owned tags, stages and archives were absent and the four
base image digests were unchanged. Process-loss tests used controlled
observations. Live worker loss, installed CLI dispatch, cold builds,
authenticated node import, application operations and cluster teardown remain
unqualified. No platform lock or release was promoted.

Skylos reported the concrete `Archive.publish` and `Archive.resolve` methods as
unused behind the transfer protocol. The new adapter control passes a foreign
invocation against the exact published file. It requires the file and pending
intent to survive until the original owner closes the window. The same four
suites passed 72 cases in a separate source snapshot with this control. Pinned
Skylos and duplication checks passed without suppressions. This test and record
leave the installed package unchanged.

### Integrating image recovery and job controls

Hosted run 52461901952 exposed a 409-line `application/job_controls.py` when
integrating `535b0fbaad8c2e305aa5b0756c71a0a6be819a2b` with
`8812501c3dc09ee799cf64a31377a865e2a3f6c2`. Tree `48125594` reproduced the
excess. Move the pure interrupted-job outcome decision and latest-step failure
check into `domain.jobs`. The service still selects the recorded worker result,
rechecks history and ownership in the writer transaction, and records the
validated transition. Unresolved effects take precedence over worker failure.
The archive barrier still prevents generic replay.

The resulting job controls file has 383 lines. All tracked Python files except
the exempt vendored gate fit the 400-line limit. Qualifying the lifecycle store
annotations through the supervision port module removed the integrated
duplication finding without changing dispatch. Scoped Ruff, ty, Pylint, DF12,
Nose and the staged CodeScene delta passed. The installed wheel receipts above
apply to the earlier package. Repeat installed qualification on the integrated
candidate.

The integrated focused run passed 183 cases in 49.40 seconds.

```sh
.venv/bin/python -m pytest -q tests/test_archive_recovery.py tests/test_job_recovery.py \
  tests/test_image_recovery.py tests/test_job_controls.py tests/test_image_archive.py \
  tests/test_import_boundaries.py tests/test_jobs_stateful.py --tb=short
```

### Coverage runner repair on 29 December 2026

Hosted run 52464431764 on `8f93b36` reported 1,648 passes and 11 failures.
Every failure occurred before the archive worker began. Starting a Python
multiprocessing child lazily imported the frozen `runpy` module under
SlipCover. Its loader raised `AttributeError` on `get_resource_reader`. The
following focused command reproduced all 11 failures and two passes.

```sh
mkdir -p build
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml \
  --out build/archive.xml -m pytest -q -n 1 tests/test_archive_recovery.py --tb=short
```

The test now uses the existing real-pipe capture helper to start a fresh
interpreter. The child reads the exact image receipt from the reopened ledger
and verifies the frozen source and stage before entering the transfer window. A
timeout or startup failure cannot satisfy the required process exit code. This
reconstruction is limited to the controlled fixture with no build arguments.
Production recovery still requires a supplied frozen reservation.

The same command passed all 13 cases and emitted the existing pytest assertion
rewrite warning for SlipCover. All 13 also passed outside the checkout against
the installed package `dd061bd637656e4b59efb20b90001496ef3a3bd6` from the
integrated witness. The package is unchanged. Scoped Ruff, ty, Pylint, DF12,
Nose and CodeScene checks passed. No coverage exclusions were added. Full
integrated coverage remains subject to the hosted run.

### Coverage follow-up on the integrated image build base

Run `52466338316` on `7d547e69` passed 1,659 tests but measured 96.92% against
a 96.99% floor. Integrating `roadmap-2.3.1` at `d90ec597` brought in the
generated recovery cases, history checks and Buildah ignore correction.

Keep all five abrupt worker exits. Exercise the same worker in process to
verify normal return, the intent-bound digest and exception unwinding at each
boundary. Check direct recovery before ordinary resume, unsafe directory
permissions, missing ownership and replacement immediately after removal.
Repeated recovery must preserve the replacement and record one conflict.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml \
  --out build/arch-final.xml -m pytest -q -n 1 tests/test_archive_recovery.py \
  tests/test_job_recovery.py tests/test_image_archive.py tests/test_image_receipts.py --tb=short
```

The focused run passed 99 tests, up from 89, with the same assertion rewrite
warning. Across `archive_file.py`, `image_archive.py`, `archive_cleanup.py` and
`test_archive_recovery.py`, missed lines fell from 66 of 523 to 26 of 601. This
measurement omits unrelated modules. The full coverage gate remains pending.
The recovery test file occupies 375 of 400 lines.

### Review follow-up for replaced archive parents

On `a32ea41`, moving the intact marked inode into another private directory at
the original path left cleanup pending without recording the conflict. The
following control failed with zero receipts before the repair and passed
afterwards.

```sh
uv run --locked python -m pytest -q tests/test_archive_recovery.py -k replaced_parent --tb=short
```

The archive adapter now checks the open directory's scope before removal and
routes a mismatch through the existing conflict handler. Two successive
recovery attempts must preserve the inode and contents, retain the pending
intent and produce exactly one conflict digest bound to that intent. The
focused SlipCover command above passed 100 tests with the existing rewrite
warning. Ruff, ty, Pylint, DF12, Nose and CodeScene passed scoped checks. The
recovery test module now occupies 399 lines.

The earlier installed wheel for `a32ea41` had SHA-256
`7a7c904a67b25d1d40758a8823e9bb44370dd0812e20a038182861f2ab040155`. All 84
package files matched the checkout and installation. Both restricted warm
exports and reopened cleanup checks passed on that wheel. The repair changes
the package and requires fresh installed evidence.

### M4 amendment for descriptor-owned export

PR 83 review 8177937055 identified a check-to-unlink race. A lock cannot
exclude an uncooperative process under the same UID. Preserve the replacement
invariant. Remove the named output entry from new exports so that closing the
owned descriptor cannot remove a replacement. Keep pending historical named
reservations conservative. Report a conflict without deleting an existing
entry. Do not silently convert a legacy reservation into a successful import.

The installed wheel for tree `cd477be1` had SHA-256
`3dc1c0e9a693245c6f544ce9929f3bb87f7d4922f8bf9439ba42180b7cb90d09`. All 84
package files matched and 100 installed cases passed. Both warm exports
(Episodic `93d0a3b`, Ghillie `fcd348b`) reopened with cleanup evidence and
unchanged base images. Repeat after changing the adapter.

On 29 December 2026 rootless Podman 5.8.2 refused a procfs output path with
status 125. Streaming stdout to an anonymous private file instead produced a
verified 2,362,368-byte OCI archive. Cancellation closed the output but left
Podman's internal scratch files in a dedicated temporary directory. The lease
holds the probe under `anon83`. This is a separate cleanup obligation. Never
scan or delete guessed entries in a shared temporary directory.

1. Reproduce the replacement at the final unlink boundary in a private fixture.
   Assert that the foreign bytes and inode survive. Include the same control
   for recovery. Keep intent, outcome and conflict semantics for historical
   records. An interrupted dispatch remains unknown after descriptor loss.
2. Keep the existing private directory, lock and Cuprum boundary. Use an
   unlinked read-write temporary inode. Stream binary stdout to it without
   storing output in memory or passing it through textual observers. Refuse
   observation hooks. Discard stderr privately. Latch short writes and errors,
   drain to completion under the deadline and refuse partial output. Verify the
   archive and rewind before use. Validate unsupported filesystems, full disks,
   cancellation, worker death, competing names and closure on every exit.
3. For the controlled import, hold the descriptor through the child's lifetime
   and verify its process-specific procfs path against the open file before and
   after dispatch. Never resolve to a filename or retry by pathname. Block live
   qualification on actual kind, private Podman scratch containment and proof
   of child lifetime across worker loss. No public API or schema change.

Run the four focused suites before and after the amendment, then the nine
standard gates and the installed witnesses above.

```sh
.venv/bin/python -m pytest -q tests/test_archive_recovery.py tests/test_image_archive.py \
  tests/test_image_receipts.py tests/test_job_recovery.py
```

If streaming cannot preserve bounded private output, stop before import and
retain the unresolved intent. Roll back the adapter and its tests together with
dispatch disabled. Do not re-enable deletion of uncertain entries.

Review requires `O_TMPFILE | O_EXCL | O_RDWR` and zero links on both reserve
and export. Disallow publication via procfs and named fallbacks. Distinguish
anonymous inputs from legacy `archive-v1` in the intent digest while retaining
the step and idempotency key. Close all writer duplicates and the original
before completing cleanup. Test death before and after close. Neither a missing
pathname nor a dead worker proves descendant exit. Record containment of Podman
scratch separately on each installed run, including cancellations.

### M4 descriptor qualification

On 29 December 2026 the private late replacement control failed against the old
removal path. A second control caught acknowledgement while the original
descriptor was still open. Keep the pending intent through a rejected nested
reservation and acknowledge only after close. The focused command above plus
`tests/test_archive_stream.py` passed 105 cases. Staged CodeScene delta passed.

The CPython 3.14.7 installed wheel for package tree
`dd8e170a05c875e7739abde53d9a129979422d1e` matched all 84 files. Its SHA-256 was
`0a9c19d3bba74cba3ef1d50a6faac97a5f71f065beeb7b9d74b0b7b10bbbd58b`. The lock
digest was `8ba0c4abcdd325940dcbaf4c96265c10af4b1e45bf572407e38d342d4ee4954f`.
The leased receipt `wheel83-guard.jBB0mL5V/RECEIPT` records both supervised
warm exports and all seven independently verified layers per image.

- Ghillie `fcd348b` produced 66,342,912 bytes with archive SHA-256
  `4682bf2e9254b79015cd07475702ddcc0e5ebe1f6fd424eb9f4d253709ad7ebd`.
- Episodic `93d0a3b` produced 116,431,360 bytes with archive SHA-256
  `85928a2c12735cba5bad287ad994109cef514824932e08e3830505caa4dfb448`.

Both held mode 0600 with zero links. Both refused premature resolution and
nested publication, then reopened durable cleanup after descriptor closure.
Private temporary directories were empty. No controlled tag, stage or service
remained. Four base digests matched. Live kind import, child lifetime and
interrupted Podman scratch containment remain unqualified.

### M4 integration with supervised start and image recovery

On 29 December 2026 the merge of `dcf2f6c` with PR 77 at `ae6c9108`, tree
`3aefc48c31188a70da898b5604db7545aaccb4a8`, included PR 82 at `a64abae` and PR
76 at `06b588a`. Preserve the owner-aware cancellation guard and typed service
loss predicate. Check pending archive cleanup before image observations and
retain the transaction's owner and history recheck. Preserve the domain
decision on interruption and the explicit local start failure path.

The opened-descriptor death case initially refused recovery because its fixture
still supplied untyped service fields. Reuse `ABSENT_SERVICE` from the image
tests. In an isolated copy, removing the archive guard made
`test_interrupted[True]` return indeterminate before cleanup. The corrected
candidate passed 205 focused cases, scoped Ruff formatting and lint, ty and
Pylint.

```sh
.venv/bin/python -m pytest -q tests/test_{archive_recovery,image_recovery,job_controls,job_recovery}.py \
  tests/test_{job_recovery_sequences,supervision_replay,worker_supervision,stale_finalizer_witness}.py \
  tests/test_{image_archive,archive_stream}.py --tb=short
```

Repeat the standard gates and installed qualification. Earlier wheel receipts
cannot qualify this integrated package. Live kind import, child lifetime and
Podman scratch containment remain open.

### Installed archive qualification on 29 December 2026

At `12b083fa07942eac173bcbeece312ac016151f75`, the local suite passed 1861
tests and ten snapshots. Hosted
[lint-test](https://github.com/leynos/khufu/actions/runs/52480194520) and
[Act](https://github.com/leynos/khufu/actions/runs/52480194407) passed. The
installed wheel had SHA-256
`5fc0ab4d719093ba2f540a990e09a0eefb26622eec80d627cd45edd8c5962d43`. All 89
package files matched. The lease receipt `wheel83-12b083f/RECEIPT` records
seven layers per consumer, successful supervised exits and reopened cleanup
records for both Episodic and Ghillie. Both units, owned tags and stages were
absent. Private temporary storage was empty and four base digests were
unchanged.

Parent `2002737` adds partial stage recovery tests and corrects their SlipCover
startup path. The integrated package tree remains
`bf5fefd5e36d838c47a1145a7711a2f73e411f1d`. The successful exits above do not
demonstrate descendant exit after worker loss or prove live kind import.

### M4 descendant lifetime amendment on 29 December 2026

The lead accepts the independent review finding. Even after the worker exits, a
reader that opened the archive can retain the inode. Absence of the service or
pathname cannot prove that the last reader exited. The joined candidate passed
all nine gates with 1865 tests before this amendment.

- Model each reservation by job, invocation and cleanup intent. A successful
  outcome may replay without another effect. For an open intent, recheck
  ownership under the environment lock. Refuse acknowledgement when closure of
  all holders cannot be established. Keep the intent unresolved and block
  pruning. Do not equate an inactive manager observation with complete drain.
- First reproduce the defect with a real independent reader that opens the
  anonymous descriptor through the worker path and signals readiness. Stop only
  the test-owned worker. Confirm bytes remain readable after worker loss, and
  assert two recovery attempts leave cleanup pending. Release and reap the
  reader in a finally block. Cover absent and inactive observations. Removing
  the new guard must fail the surviving reader control.
- Preserve successful committed replay and normal supervised closure. Where
  no independent containment witness exists even after the reader exits,
  recovery must still refuse. Keep automatic dispatch disabled. Do not add a
  caller assertion of drain, new public port, guessed cgroup path or new ledger
  schema. Review any impact on cancellation and process cleanup.
- Run the existing focused command above with the reader tests, then all nine
  gates. Allow up to 300 additional test and implementation lines for this
  control and repair. Revert the increment together if the ownership checks
  regress, retaining the prohibition on unverified dispatch.

A positive lost-worker receipt still requires independent evidence for the
exact invocation, a closed admission boundary and every possible descendant.
Podman scratch containment remains a separate obligation.

### M4 reader evidence

Both surviving-reader controls failed before the repair. With the worker gone,
the independent reader still read the original bytes. Removing the publishing
frame check reproduced both false acknowledgements. With the guard, 102 focused
cases passed. A restarted observer cannot synthesize the original publishing
frame. It can replay a committed receipt but must leave an open intent
unresolved.

The load cancellation control separately failed when the local descriptor
closed without evidence that the external reader exited. Mark the handoff
pending until the command returns. Clear it on pre-launch selector refusal.
Keep it pending on cancellation or uncertain failure. The first version also
retained invalid pre-launch targets. The two command cases caught this and
passed after the correction. The four focused modules passed 54 cases.

```sh
.venv/bin/python -m pytest -q tests/test_{image_archive,archive_recovery,archive_holders,archive_stream}.py
```

The lease holds the red and green logs under `desc83`. This is a conservative
refusal. It does not supply independent proof of drain after restart.

### Reader refusal coverage

The nine gates passed on `035c8e7` with 1867 tests. Hosted run 52488069834 then
measured 96.94% against a 97.99% baseline. The isolated SlipCover 1.1.0 run
measured 97.01% and exposed missing reader and journal refusal paths. The lead
approves up to 160 further test lines for these controls. Exercise retry after
cancellation, changed identity and stale receipt handling. Remove guards in
disposable copies to prove detection. Keep coverage policy unchanged and repeat
both the local gates and hosted coverage. The earlier reference to successful
recovery after service loss is superseded by the publisher rule.

### Review follow-up on 29 December 2026

Integrate PR #77 at `e22770b` and retain the publisher rule. The lead raises
the additional test allowance to 185 lines for nine settlement cases covering
cancellation, journal ownership and terminal recovery. All nine passed in 182
lines. Four disposable mutations failed as intended. The lease records the runs
under `cancel82/83controls`.

The architecture review of comment 8127328660 identified further work.
Reconcile the following in separate changes, keeping live dispatch disabled.

- Separate descriptor ownership from archive transfer. Require explicit close
  success before settlement. Never infer closure on a failed close. Preserve
  the Linux adapter, original journal, single-use guard and current intent.
- Move stop classification to the typed application boundary. Keep the
  existing persisted values, unresolved-effect precedence and exit taxonomy.
- Exercise generated sequences of interruption, reconciliation and repeated
  recovery in the real ledger. Reopening must preserve an unresolved intent
  after publisher loss. An existing committed outcome must remain unique.
- Route bounded failure reasons through the existing diagnostics boundary.
  Never emit raw process output, paths, digests or unbounded identifiers.
  Rejecting diagnostics must leave the result and public streams unchanged.

Allow 550 net additional lines across the four changes. Gate each with the
focused tests, mutation controls and nine standard gates. Roll back each
independently on a regression. Keep the previous prohibitions on retry,
automatic adoption and unverified release.

### M4 descriptor ownership amendment

On `7585d6a`, review 8181258262 identified a late close failure that could
replace the primary error. The three new close controls failed against that
revision. A close error alone left an ambiguous local receipt. With a timeout
or cancellation already propagating, the close error masked that failure.

Use the private `archive_file.Handle` only for the lifetime of one anonymous
inode. It binds the original job, build, reservation path and inode, checks
private access and invalidates the stream before its single close attempt. Only
a successful close sets the positive release flag. On failed close retain the
cleanup obligation, propagate the original timeout or cancellation if present
and never retry the descriptor number. The archive transfer still owns the
publication frame, matching intent, reader barrier and journal. A reopened
observer cannot manufacture the original close observation.

```sh
.venv/bin/python -m pytest -q tests/test_archive_settlement.py -k unconfirmed_close --tb=short
.venv/bin/python -m pytest -q tests/test_{image_archive,archive_recovery,archive_holders,archive_settlement}.py \
  tests/test_{archive_stream,oci_archive,image_identity,image_receipts,job_recovery,import_boundaries}.py --tb=short
```

The focused run passed 255 cases before adding the separate timeout case. All
twelve settlement cases then passed, including all three late close controls.
In a disposable copy moving the positive flag before `os.close` made all three
fail. Each observed a forbidden journal completion call. Scoped Ruff, ty,
Pylint, DF12, Skylos, Nose and CodeScene checks passed. This amendment uses 96
net Python lines of the 550-line allowance. Repeat the nine gates and installed
qualification before advancing.

### M4 worker stop amendment

On `82b4551`, twelve characterization cases passed before refactoring. The
application settlement boundary now converts both persisted strings and typed
stop results to `supervision.Outcome`. It passes only the keyword argument
`worker_failed` alongside the run to `interrupted_outcome`. Signal, exit code
and timeout retain their previous meaning. Unresolved effects take precedence
over worker failure. The stored stop format is unchanged.

```sh
.venv/bin/python -m pytest -q tests/test_{job_controls,job_recovery,job_recovery_sequences}.py \
  tests/test_{archive_recovery,archive_settlement,worker_supervision}.py --tb=short
```

All 112 focused cases passed. In a disposable copy removing signal
classification failed both signal cases. Giving worker failure priority over
unresolved effects failed both pending timeout cases. Scoped Ruff, ty, Pylint,
DF12, Nose and CodeScene checks passed. This uses 53 net Python lines, bringing
the running total to 149 of 550. Full gates remain due.

### M4 recovery sequence amendment

On `1851f1b`, reuse the committed build fixture through a factory so each
Hypothesis example gets a fresh ledger. Exercise normal publication and a
publisher dying while an independent reader holds its anonymous descriptor.
Wait for the reader to prove the bytes remain accessible and then exit before
recording interruption. Permute a read, ordinary resume and two targeted
recovery calls. Reopen after every action and compare durable attempts. Require
the original successful outcome and exactly one bound evidence digest on the
committed path. On publisher loss require the pending cleanup intent with no
outcome throughout.

```sh
.venv/bin/python -m pytest -q tests/test_archive_{recovery,settlement,holders}.py --tb=short
```

All 40 cases passed. In a disposable copy, acknowledging the missing
publisher's close during reconciliation and rejecting committed replay each
failed the corresponding generated case. Scoped Ruff, ty, Pylint, DF12, Nose
and CodeScene checks passed. This amendment uses 58 net Python lines for a
total of 207 of 550. Full gates remain due.

### M4 archive diagnostic amendment

On `d4f1d0f`, reuse the image diagnostic sink from task 2.3.1. Observe the
first failed export, load or release inside the adapter. Publish its closed
reason after leaving the supervised scope. Keep the primary exception and the
ledger outcome independent of the sink. For targeted recovery, distinguish a
verified but unresolved attempt from an early refusal or a successful replay.
Offer the recovery reason through the observer sink after unlocking.

```sh
.venv/bin/python -m pytest -q tests/test_archive_settlement.py -k 'signal or quiet' --tb=short
.venv/bin/python -m pytest -q tests/test_{image_archive,archive_recovery,archive_holders,archive_settlement}.py \
  tests/test_{archive_stream,oci_archive,image_identity,image_receipts,job_recovery,import_boundaries}.py \
  tests/test_image_diagnostics.py --tb=short
```

Five cases failed on missing diagnostics before implementation. The silent
replay control passed. All six then passed, followed by 279 focused cases and
an 18-case settlement recheck. Removing the failed-load report in a disposable
copy failed the false return case. Allowing a later release fault to replace
the first reason failed both timeout and cancellation cases. A rejecting or
broken sink acquired an independent writer before recording each private offer.
Scoped Ruff, ty, Pylint, DF12, Nose and CodeScene checks passed.

This amendment uses 198 net Python lines for a cumulative 405 of 550. Repeat
the full gates and installed qualification before advancing.

### Installed archive qualification after the diagnostic amendment

At `3d4bf25` all nine gates passed with 1,930 tests and ten snapshots. The
staged tree `26ee599c76b04cf22ca912fad7a8882fcaae4ac7` supplied package
`152eec1dda5148ab7a899e3f64ddf2952a2c2965`. The installed wheel SHA-256 was
`4699e0e5c9c5083f6ca3954d4ece62b7053f78106dbdbd0b792a3402065eeb0d`. All 94
files matched. Repeat the supervised warm export procedure above. The three
probes verified anonymous archives with seven layers, nested guards, inode
identity and durable cleanup on reopen.

| Consumer revision                                   | Local image SHA-256                                                | Archive SHA-256                                                    |
| --------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------ |
| Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` | `5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83` | `5fa7499e845c3beeb2756caa6dcf82810d62f7c0f40016ace400bec75f1c3209` |
| Ghillie `fcd348bb52c7dd934aeca7973ce43e4a443657ae`  | `fde08ed59b535ea7f5782df759f2173db50a40567b6abe33429a94631d475bf6` | `1338d896dafda8bc443c1002ccc8d3b0beba4886a5c0c2cbd3ba3ac1b137c6b6` |
| Episodic `341e56ad06451a4de0db609b59e72045fc82ee04` | `c9158c0ca30b90a66d85790be737c8c961c5491d6f366b94e68245eba13e5051` | `69c23abb34139d65bf083f1bbb860421d8f1d386414f50701af76849011f69ba` |

All three units exited zero. The first wrapper exited one at the final scratch
check. A zero-byte uv lock remained. After verifying private ownership, inode
and exclusive access, removing it left the directory empty. The later wrapper
exited zero. Verified tags, stages and units were absent and base identities
unchanged. These runs did not exercise kind, cold builds or release adoption.
The bounded receipt SHA-256 is
`f3fef6d084cf8a78d216bd8a6c67c6409cf46e6a1c4d76a25623bb3c85761bcb`.

### Coverage repair after integrating the image diagnostics

The integrated `19c0789` passed 1,934 tests and all nine local gates. Hosted
run 52509621881 reported 96.96% coverage against a 96.99% floor. The repair
exercises reader EOF, child timeout and reap, absence of unlink attempts and
reopening a committed result after losing the reply. The six-module SlipCover
run passed 93 cases with 4,248 of 6,117 lines reached, compared with 90 cases
and 4,172 of 6,060 previously. This focused comparison has 19 fewer missed
statements. It cannot establish the hosted percentage. The three affected tests
failed on deliberate unlink or replay mutations. The change adds 91 net Python
lines for a cumulative 496 of 550.

The repaired candidate `2b103cf` passed the nine local gates with 1,937 tests
and ten snapshots.
[CI](https://github.com/leynos/khufu/actions/runs/52512564084) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52512564121)
passed against the comparison base `f4525d8`. This clears the hosted coverage
gate. Live kind loading and worker-death recovery remain outstanding.

### Directory release correction

The review of `9627a53` found that a failed close on the pinned parent can
replace a timeout or cancellation and leave a false archive release receipt.
Expand the 550-line allowance to at most 650 net Python lines for this
correction and its controls. Extend the existing close test across both
descriptors. Close the real descriptor before injecting the error. Require one
attempt, an unchanged primary exception, bounded secondary reporting and
unresolved cleanup after reopening. Run
`uv run --locked pytest -q tests/test_archive_settlement.py -k unconfirmed_close`
before and after the fix, then repeat the archive suites and ordinary gates.
Keep the change local to the archive adapter. Revert the correction and tests
together if ownership or replay behaviour changes outside this failure path.

The three new parent cases failed before the correction while all three archive
cases passed. Afterwards all six passed. The wider command
`uv run --locked pytest -q tests/test_archive*.py tests/test_image_archive.py tests/test_oci_archive.py`
passed 96 tests. A late parent error invalidates the handle's settlement flag.
It propagates on normal return and adds a fixed note to an existing failure
without leaking the path or operating system message. The tests confirm that no
acknowledgement is attempted and that recovery still refuses to settle the
intent. The correction uses 43 net Python lines for a total of 539, so retain
the original limit of 550 and release the extra allowance.

### Directory release verification

Both `1806d16` and `815a8ea` passed the nine local gates with 1,940 tests and
ten snapshots. The first version raised the complexity of the close test to
nine. Separating fault selection retained all 22 settlement cases, restored the
file score to 10 and left the total at 540 net Python lines against the
reviewed parent. [CI](https://github.com/leynos/khufu/actions/runs/52517551053)
and [Act Validation](https://github.com/leynos/khufu/actions/runs/52517550978)
passed on `815a8ea`. This evidence covers directory release under controlled
faults. The live kind and worker-loss cases remain open.

### M4 approved correction for normal load returns

[Review](https://github.com/leynos/khufu/pull/83#issuecomment-8185330210)
identifies a gap at `eaf0cb8`. The current reader guard survives cancellation,
but both normal return paths clear it. A command exit status says nothing about
the last independent reader. The earlier worker-loss control never exercised
that return. The lead approved this repair after expert review. It does not
establish that kind leaves a reader behind.

#### Settlement rule

For one publishing frame and its exact intent, an external handoff without
independent closure evidence prevents acknowledgement. Set the guard before the
possible handoff and keep it through either command result, descriptor
revalidation, release and recovery. Only a proven refusal before launch can
leave the reservation clear. Narrow the current broad mismatch exception path
to a distinct internal pre-launch refusal or validate selectors before arming.
A failure after launch must never masquerade as that refusal.

Keep the command result available as a command result only. Exit zero cannot
authorize another load, a Pod operation or a successful cleanup receipt.
Preserve the first failure on a nonzero result, timeout or cancellation.
Otherwise report the existing release failure after the lock is released. Close
the publisher's descriptors once. Keep cleanup retained, leave the durable
intent open and refuse further effects, pruning and unproved replay. Keep
no-load publication, proven pre-launch refusal and already committed replay
working. Never infer closure from a vanished pathname, an inactive unit or a
test reader's later exit. Keep automatic dispatch disabled.

ADR 0003 rules out adding another service for this repair. Use the existing
worker and adapter. Do not introduce a new provider, caller-supplied closure
flag, process inspection, host changes or a new journal schema. Proving a
bounded drain within the approved supervision model remains separate work.

#### Red controls and implementation checks

- Extend `tests/test_archive_holders.py` using its bounded child and pipe
  helpers. Inside the supervised load test, let a test-owned reader open the
  actual anonymous archive and acknowledge readiness before a controlled
  command exits with 0 or 1. Wait for the command exit and leave the publisher
  scope before asking the reader to return known bytes. Require exact bytes and
  status in both cases. Keep both children under test ownership with bounded
  waits and unconditional release and reap. An independent reader models the
  outstanding reference only. Do not claim real kind ancestry.
- On both paths require a blocked second handoff, zero journal completions,
  retained cleanup and a reopened pending intent. Repeat recovery before and
  after reader teardown. Require both cases to fail on the original code and on
  a mutant which clears the guard on normal return. Check the bytes and exit
  status before the decisive settlement assertion.
- In `tests/test_image_archive.py`, split the selector, platform and byte
  checks from the post-dispatch portion of `test_commands` so reader refusal
  cannot mask those assertions. Preserve exact CmdMox argv and status checks.
  Require a pre-launch rejection to permit an otherwise clean close.
- In `tests/test_archive_settlement.py`, update `test_transfer_signal` for
  the pending failed load. Verify first-failure priority, changed descriptors,
  timeout, cancellation, quiet replay and both close faults. Retain the
  existing worker-loss and committed-replay cases in the recovery suites. Split
  new cases into a focused module if needed for the 400-line limit.

Run the following checks, then the nine sequential gates listed above.

```sh
uv run --locked pytest -q tests/test_archive_holders.py -k returned_reader --tb=short
uv run --locked pytest -q tests/test_archive*.py tests/test_image_archive.py tests/test_oci_archive.py
cs delta --staged --error-on-warnings f4525d8
```

The lead approves up to 160 additional net Python lines for the two controls
and guard repair, raising the current 550 ceiling to 710 against `f4525d8`.
Recount before publication. If the repair breaks legitimate no-load closure,
keep dispatch disabled and revise the handoff boundary before landing. Live
loading, containment, runtime identity and completion remain open.

### M4 normal return evidence

The two new controls first reported false absence on `eaf0cb8` after the reader
returned the expected SHA-256 digest. The reader opens the archive before the
controlled command child starts. Both children are test-owned. Only the command
child exits before publication ends. The independent reader then measures the
archive and remains alive through the first recovery check. The control uses a
sibling to model a retained reference. It does not show that kind creates such
a descendant.

On staged tree `4b644fb61088866153b745f074455d20bf05dbf9`, the four focused
controls passed. Invalid selectors leave the descriptor unshared. A late
mismatch and both normal returns keep the intent open. The nonzero return
retains the load diagnostic. Exit zero reports unresolved release. In an
isolated export, clearing the guard immediately before descriptor revalidation
made both return cases call the completion method once and fail the zero-call
assertion. Both tests verify the status and reader digest before that assertion.

All 100 archive cases passed. Ruff, ty, Python 3.14 Pylint and the staged
CodeScene delta passed. Each changed Python file scored 10. The initial
unqualified Pylint interpreter rejected existing Python 3.14 syntax and its
result was discarded. This increment uses 134 net Python lines for a cumulative
674 of 710. No production containment witness exists yet. Even exit zero
therefore blocks a second node handoff and durable cleanup acknowledgement.

The full lint gate then identified repeated deadline handling in the reader
controls. Share the 20-second bound across both controls and replay. Running
`nose query tests/test_archive_holders.py all` reproduced one family before the
extraction and zero afterwards. The additional four lines bring the total to
678 of 710.

### M4 export after handoff

The nine local gates passed at `0829223` with 1,944 tests and ten snapshots.
Both hosted checks passed.
[Review](https://github.com/leynos/khufu/pull/83#issuecomment-8186045639) found
a second route to the same bytes. Repeating export during or after load can
inspect the tag and write the archive again. Require the same reader guard
before inspection and before saving. Keep the existing first failure and the
open cleanup intent. Exercise an active load and both normal returns with
inspect and save intercepted. Run the new tests before and after the repair,
then the focused archive suites and all nine gates. The lead approved a ceiling
of 740 net Python lines for a separate test module because the existing reader
module already occupies 390 lines.

Running `uv run --locked pytest -q tests/test_archive_reexport.py --tb=short`
on the original implementation produced three missing-refusal failures.
Repeating the final tests in an isolated export of `0829223` confirmed all
three failures. The shared reader check now runs before inspection, again after
inspection yields control and before save, and before any further load. On tree
`029765ef2a4d766b49e6dd9e435f11d260a7f355` all 103 focused archive cases
passed. Each new case checks the refusal and zero inspect and save calls. Ruff,
ty, Python 3.14 Pylint, scoped Nose and CodeScene passed. The increment uses 61
net Python lines for a cumulative 739 of 740. The command boundary remains
controlled. Live reader containment is still open.

The nine local gates on `e2b76da5` required a test retry. The explicit profile
history example took 438 ms against its 200 ms deadline. Both retry logs show
the complete suite ran, each with 1,947 passes and ten snapshots. The retries
used private temporary and Hypothesis directories, one worker and unchanged
deadlines. No profile implementation changed.

### Review amendment for concurrent writers

Review 8186731883 and independent inspection found the reverse interleaving on
`bda2a9b`. A second save can yield before writing while an earlier export still
admits a reader. A reader check after inspection cannot serialize two writers
either.

Each reservation represents one archive. Claim the export once, after checking
scope and outstanding readers but before the first await. Do not reuse a
cancelled or failed writer. Make the measured export available only after
successful journal evidence. Keep load target validation and the outstanding
reader barrier. Rejecting a second export before inspection prevents an overlap
without queuing a transfer or introducing another lock.

Pause a second save before writing on the original code and demonstrate reader
entry with the earlier export. Require the repaired path to refuse that second
export before inspect or save. Also pause the first save, try a second export
and verify one writer. Cover cancellation and failed evidence. Prove no
uncommitted export can load, count command calls and journal records and check
the original bytes. Retain the reader-first cases. Run the focused archive
selection and nine gates above. Revert the isolated patch if the existing
supervised path depends on re-export. Keep the candidate blocked until both
directions are safe.

Allow 900 net Python lines for the two controlled interleavings, persistence
failure and cancellation. This supersedes 740 after the additional finding.
Keep the single-use rule local to this private reservation. Multi-node runtime
observation and independent closure evidence remain separate.

### Concurrent writer evidence

Run `uv run --locked pytest -q tests/test_archive_reexport.py --tb=short`. The
original implementation failed five controls. Repeating the final tests against
an isolated export of `cea7844` reproduced all five failures. The first
inspection and first save each admitted a second writer. Pausing the second
save before writing admitted the reader with the first export. A cancelled save
ran again on retry. Failed journal evidence left a measured export usable for
load.

Claim the writer synchronously after the scope and reader checks. Preserve the
claim through cancellation and failures. Only publish the measured export after
the evidence call returns. The eight re-export cases now pass, including the
earlier reader-first controls. The successful cases compare the original bytes
and require a single digest receipt in the ledger. The two failure cases supply
an independently reconstructed export, require zero reader calls and check no
digest receipt exists.

Scoped Ruff, ty and Python 3.14 Pylint passed. The staged CodeScene comparison
against `f4525d8` exited zero and both changed modules scored 10. The repair
uses 126 net Python lines for a cumulative 865 of 900. These are controlled
interleavings within one reservation. They establish neither live reader
containment nor multi-node acceptance.

The focused archive selection above passed all 108 cases on staged tree
`31770e2a9e12966f84ee93b8b7d75126a9aad1fa` before recording this receipt.

The nine local gates passed on `a661f877`, including 1,952 tests and ten
snapshots with one worker. Formatting changed only this plan.

### Review amendment for writer lifetime

Review 8187315560 exposed an independent lifetime gap at `d20c23d`. The
original stream may close while a detached export still holds a duplicate
descriptor. A permanent export claim prevents overlap but cannot prove the
writer has finished.

Track the active writer separately from the one-shot claim. Apply one release
condition at both reservation exit and journal settlement. Require confirmed
original and duplicate closure, no active transfer and no unresolved reader.
Give the duplicate exactly one owner even if the Python wrapper fails to
initialize. Preserve the primary exception. Never retry a failed close by
number or infer release from a wrapper flag after an error. A later exit cannot
recreate publisher authority.

Use the real duplicate with a paused command and exit the scope before
releasing it. Require no completion calls, reopen the ledger and check the
unresolved intent. Exercise cancellation, construction failure, failure before
and after descriptor close, and simultaneous primary and cleanup failures.
Include normal closure and independent evidence failure. First prove false
acknowledgement on the parent. Run the focused transfer and archive cases and
all nine gates. If ownership cannot be proved, retain the reservation for
explicit reconciliation. Do not retry the transfer.

Allow up to 1,180 net Python lines for this lifetime repair and its failure
controls. Recheck the file limit and keep binary sink behaviour unchanged. This
allowance supersedes 900. External reader containment and automatic
reconstruction after worker loss remain open.

### Writer lifetime evidence

Run `uv run --locked pytest -q tests/test_archive_writer.py --tb=short`. On
`4025888`, both detached cases observed a completion call while the duplicate
still named the same inode as the original archive. The three constructor cases
observed zero close attempts. A separate diagnostic sink control reproduced
cancellation being replaced by a close error.

The archive adapter now owns one writer lifetime per reservation. Its active
interval starts before inspection. The transfer owns the duplicate before
constructing the binary writer. The wrapper borrows it with `closefd=False`.
Only a successful explicit close proves release. A failed close leaves the
duplicate unconfirmed whether or not its number has become invalid. Preserve
the primary exception and add only a bounded note about a secondary failure. An
exit after the publishing scope ends cannot acknowledge the lost intent.

The first focused run exposed missing conflict evidence for a replaced parent
after restart. Deferring the entire check until after directory inspection then
broke all three parent close controls. A local owner now checks release before
opening the directory again. A reconstructed observer still checks scope for
conflict evidence and cannot complete without the original pending reservation.

In separate exports of the repair, omitting only the active writer check failed
the paused inspection control. Removing the duplicate release check failed six
cases covering errors before and after the kernel close, with and without a
primary timeout or cancellation. The tests release only controlled descriptors
that the simulated pre-close failure left open. No supervisor state, external
process or live cluster is involved in these ownership tests.

The focused archive selection passed 124 cases on staged tree
`a8d37eb9795dc10300dc00044f011467473059b3`, including all 16 writer controls
and the existing evidence failure and binary stream tests. Scoped Ruff, ty,
Python 3.14 Pylint and Nose passed. The staged CodeScene comparison against
`f4525d8` exited zero. All three Python files scored 10 and remain within 400
lines. This increment adds 315 net Python lines for a cumulative 1,180 of
1,180. Run the nine local gates before publishing the repair.

Skylos reported the duplicate context manager as unused on the first lint run.
An explicit local type annotation did not resolve the finding. Moving the two
descriptor operations to private module functions with an explicit lifetime
parameter passed the Skylos scan without an exception. The 44 writer,
settlement, binary stream and replaced-parent cases passed on the revision with
the simplified command double. The revised increment uses 312 net Python lines
for a cumulative 1,177 of 1,180.

The duplication gate then identified overlapping release helpers. Register the
duplicate owner first on the existing sink stack. Its single `finally` runs
after the borrowers close. The stack already preserves the command failure if
cleanup raises. All 44 focused cases passed again. Scoped Nose reported zero
families, Ruff and ty passed and both revised files scored 10. The final
increment uses 302 net Python lines for a cumulative 1,167 of 1,180.

### Integrate the refreshed build and recovery base

All nine gates passed on `f11f3df` with 1,968 tests and ten snapshots. The
earlier profile history run exceeded its 200 ms deadline at 298.76 ms.
Replaying the focused property with its retained examples passed before the
full successful run. No deadline or health check changed.

Integrate #77 at `93e80e5`. The zero-context code and test additions and
removals matched the earlier comparison before switching the archive recovery
test to the parent's shared `tests.protocol_child.capture` helper. Rerun the
integrated gates. Earlier installed archive receipts remain specific to their
recorded package trees.

The integrated run on staged tree `fdfcbee7` passed 2,092 cases but the
installed protocol child exceeded the 20-second limit in
`tests/test_protocol_wheel.py`. The timeout occurred during the isolated
interpreter invocation after installation. Keep the deadline unchanged and
require a focused replay and a fresh complete test run.

The focused installed protocol case passed with the original 20-second timeout.
All nine gates then passed on tree `841b0726` with 2,093 tests and ten
snapshots. The failure and replay establish timing sensitivity. They do not
determine its cause or qualify a live kind transfer.

### M4. Retain every directory close failure

At `080130d`, the parent opened during journal reservation can fail to close
after the cleanup intent is committed. A later successful file close can
overwrite the earlier failure. The empty-directory inspection during release
can also fail before a later retry appears to succeed. Neither sequence proves
all descriptors settled.

The file close and every directory close are separate obligations. Make a
directory failure sticky for the lifetime of the handle. Associate each
publishing, finishing and scope-check directory with the same handle. A later
successful file or directory close cannot repair missing evidence. Preserve
primary exceptions and cancellation. Never retry a descriptor number or allow a
reconstructed publisher to complete a pending intent.

Run `uv run --locked pytest -q tests/test_archive_directory.py`. Inject a
one-shot failure before and after the kernel close, independently for each
stage. Confirm reservation first and check the exact intent after reopening.
Require retained status, no successful outcome, no double close, no primary
error replacement and no leaked test descriptors. Require fault-free success.
In isolated exports remove the sticky state and individual handle bindings.
Require the corresponding controls to fail before repeating all nine gates,
installed archive tests and hosted checks.

Allow 260 additional Python lines and 20 guide lines against `080130d`. Keep
the schema, command surface and reader guard unchanged. On failure withhold the
repair and leave unresolved intents pending. No new cluster operations or
production dispatch are authorized by this increment.

### M4 directory close evidence

The handle now retains a directory failure independently of its anonymous file
close result. The reservation owner, publishing frame, final inspection and
scope check share that handle. A failed close keeps release unconfirmed without
retrying a descriptor number or replacing a primary failure.

The initial controls failed ten cases. Applying all 21 final tests to an
isolated export of `0432a1a` reproduced 14 failures. The tests capture the
actual cleanup intent returned by the journal, inject one error on either side
of the real close and verify the same pending intent after replay. The probe
closes only an intercepted descriptor still owned by the test. It verifies the
kernel rejected access after close. Successful publication without a fault
confirms all four directory lifetimes and one outcome.

Run the directory command above in separate staged exports. Replace the
assignment to `handle.directory_failed` with `handle.closed = False` in
`_close_directory`. This loses both publication failures when the file closes.
In fresh exports remove just the handle argument from `directory` in each of
`publish`, `hold_archive`, `_finish_reservation` and `_check_scope`. The four
mutations failed two, six, six and six cases respectively. The scope mutation
lost failure state even though the initial error still stopped acknowledgement.
Each mutant exited 1. The unmodified suite passed all 21.

The increment uses 203 net Python lines and six net guide lines against
`080130d`. Scoped Ruff, ty, Python 3.14 Pylint and Nose passed. CodeScene
reported no new issues against `93e80e5`. All three Python files scored 10.

The focused archive selection passed 145 cases on staged tree
`403b47be0ebc01a2cc395d30dfb5d6612c9f50bb` before this receipt. Installed and
hosted qualification remain separate.

### Installed directory release evidence

Staged tree `2084b12f` produced wheel SHA-256
`ddadb4430cc73c7ddc760079e43c35fbaac02bb202c18511d9980f41ab725aad`. All 95
package members matched package tree
`a040edd5c2436145abb293c9e6f1b4781dc1a623`. The installed archive selection
passed 145 cases. This controlled run did not import an image into live kind.

The first lint run flagged two close-function assignments under DF12 C9105.
Direct imports preserve the original functions during fault injection. The
package tree remains identical. The full DF12 rule selection on all three
changed Python files, Ruff, ty and scoped Nose passed. The directory,
settlement and writer selection passed 59 cases. Formatting left the guide
increment at five net lines.
