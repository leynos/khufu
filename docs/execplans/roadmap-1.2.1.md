# 1.2.1. Capture the working Episodic preview

Status: IMPLEMENTED. The live baseline uses an Episodic migration candidate.

## Purpose and conformance basis

Record a reproducible rootless preview before extracting its infrastructure. An
authenticated create followed by a list must find the new series profile. A
successful health response alone cannot establish that the database has the
application schema.

At Khufu `568e19d79cd89776ad07c6241718c335a3df4f5e`, follow the terms of
reference, design sections 3.1, 7.1 and 16, roadmap 1.2.1 and accepted ADR 0002
(1.1.2). This captures an existing consumer. Later tasks implement the engine,
CNPG parity and release qualification.

## Context and orientation

Compare Episodic `baa4d21a4bb4e6e09807827d39872791b40dfe84` with
`93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c`. Read the local preview design,
`scripts/local_k8s.py`, its commands, config, manifests and orchestration
modules, the Dockerfile and `charts/episodic/values.local.yaml`. The
corresponding Corbusier baseline on PR #59 uses about 100 lines each of fixture
and tests. Here the build, commands and operation require extra space. No
earlier Episodic baseline budget was found.

## Constraints

Use Linux, rootless Podman, kind, kubectl and Helm. Never adopt an existing
cluster or use the ambient kubeconfig. Never record Secret data, request
headers or unfiltered logs. Do not change Episodic in this PR. No operator
migration, publication, persistent storage claim or production access.

## Tolerances (exception triggers)

Measure staged changes with `git diff --numstat 568e19d`, net lines by category
excluding ExecPlans. Allow 760 test lines, 240 configuration lines for the TOML
record and test dependency, and 80 documentation lines for provenance and
roadmap. Reassess before exceeding any limit. Stop the live attempt on identity
mismatch or if a prerequisite would require a substrate change.

## Risks

The default Make path selects a different stack. Use explicit flags and a
unique cluster. The helper deletes by name and unlinks an existing image
archive. Set a private temporary directory and verify identity independently
before teardown. Refuse an occupied image tag. Readiness can precede schema
installation. An absent migration path blocks parity.

## Verification plan

Model an observation as an ordered command sequence plus versions, digests,
outcomes and teardown. Check that creation precedes image load, application
resources precede Helm, and the profile list includes the new ID. Distinguish
the inspected source from actual run evidence. Use pytest with altered order
and a missing digest as negative controls. Trust Git object identities, the
container runtime and API observations. These I/O facts require a real run. No
abstract solver can establish their truth.

## Plan of work

EP-M1 starts with a missing fixture test in `tests/test_episodic_baseline.py`.
Use `UV_PYTHON=3.14 uv run --locked pytest -q tests/test_episodic_baseline.py`.
Require the expected missing-file failure before adding
`tests/fixtures/baseline/episodic/preview.toml`.

At the pinned consumer revision, inspect `podman info`, `kind version`,
`kubectl version --client`, `helm version` and
`systemd-run --user --scope -p Delegate=yes true`. Verify cgroup v2, rootless
operation and delegated execution. Create a private run directory outside the
checkout with mode 0700. Set KUBECONFIG to a new file under it and TMPDIR to a
dedicated child. Pick a fresh name and verify absence with
`KIND_EXPERIMENTAL_PROVIDER=podman kind get clusters`. Require
`podman image exists localhost/episodic:local` to return 1 before building.

Do not run the combined consumer `up` command. It mutates resources before the
identity check. Reuse its individual command builders and manifests. Build an
isolated image tag from the clean pinned checkout. Record the Dockerfile, lock
and pricing inputs, and compare the build image ID to the archive configuration
digest and the loaded and running identities.

Use the default node from kind v0.32.0 release metadata, pinned explicitly.
Verify the pulled digest before creation. Feed the consumer's single
control-plane configuration to kind on standard input.

```bash
node=docker.io/kindest/node:v1.36.1@sha256:3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5
podman pull "$node" || exit 1
expected="docker.io/kindest/node@${node##*@}"
podman image inspect "$node" --format '{{range .RepoDigests}}{{println .}}{{end}}' | grep -Fx -- "$expected" || exit 1
systemd-run --scope --user -p Delegate=yes env KIND_EXPERIMENTAL_PROVIDER=podman \
  kind create cluster --name "$cluster" --config - --wait 180s --image "$node" --kubeconfig "$KUBECONFIG"
```

Record the new control-plane container ID, node image digest, private context
and authenticated kube-system namespace UID. Match the private endpoint against
the container port mapping and the certificate authority against the
container's public cluster certificate. Repeat these checks before mutation and
teardown. Scope image loading to this cluster. Use the consumer namespace,
Secret and raw PostgreSQL manifests over standard input and Helm local values
with only the unique tag overridden. Verify the loaded image, StatefulSet,
Service, bootstrap and deployed migration revision. Confirm the application can
write under the temporary mount. Use the consumer's loopback port forward and
verify liveness and readiness. Follow
`tests/steps/source_intake_api_helpers.py` to create a series profile with a
unique slug and idempotency key. Expect 201, then 200 from the list and the
returned identifier among its items. Never copy the authentication value into
commands, reports or logs.

## Recovery and acceptance

Recheck the original container and cluster identities before running
`KIND_EXPERIMENTAL_PROVIDER=podman kind delete cluster --name "$cluster"`.
Verify absence and preserve sanitized failure evidence. Do not remove any
unverified resource. Retry with a fresh target. Revert the baseline commit to
withdraw invalid evidence. Mark 1.2.1 only after the actual operation, negative
controls and teardown pass. Run `make fmt`, `make check-fmt`, `make typecheck`,
`make lint`, `make test`, `make test-workflow-contracts`, `make audit`,
`make markdownlint`, `make nixie` and `git diff --check` sequentially with
UV_PYTHON set to 3.14. Require zero exits.

## Progress

- [x] 2026-12-27 11:53 UTC. Inspected consumer sources and host prerequisites.
- [x] EP-M1. Verified the authenticated operation and teardown on the candidate.
- [x] Verified the public pricing catalogue against fresh archives and ran
  the documented creation block with isolated command stubs.

## Surprises & discoveries

The migration check operates on temporary PGlite. It does not establish the
deployed PostgreSQL schema. The helper combines cluster creation and mutation,
leaving an identity check to resolve before the live run.

## Decision log

Keep the observed raw PostgreSQL path only in this extraction record. Retain
the ephemeral object store limitation.

## Outcomes & retrospective

See the later candidate witness for the successful application operation.

## Revision note

The candidate demonstrated the live baseline. Review added independent consumer
input checks, isolated creation guards and a read-only observation for future
replays. The new observer still requires a fresh live run.

Peer review replaced the combined preview invocation with separate steps so
identity verification can precede mutation. Reject a readiness-only record
whose list lacks the created ID. Record the actual migration command and schema
revision and run the existing consumer smoke checks before claiming success. A
missing migration path requires a separate consumer fix.

## Failed live witness on 27 December 2026

At Khufu planning commit `e601c878779f02b8105a1d91a4d7293c8b3b1d30`, use
Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c`. The unique image
`localhost/episodic:khufu-bb12e9bc-93d0a3b` built with rootless Podman. The
image ID, saved archive configuration and loaded runtime ID agreed on
`5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83`. There was
no Khufu platform lock at this checkpoint.

Use kind 0.32.0 with the v1.36.1 node manifest
`sha256:3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5`. The
private config had mode 0600. The loopback port, CA, control-plane container
and authenticated kube-system UID matched before applying the namespace,
Secret, PostgreSQL and Helm release, and again before deletion.

The Helm command with the local overlay and unique tag exited zero. Both pods
became ready and a temporary file opened for writing under `/tmp`. The two
health requests returned 200. The authenticated profile creation and listing
both returned 500. PostgreSQL reported a missing `series_profiles` relation.
The following query returned zero and false.

```sql
select count(*) from pg_tables where schemaname = 'public';
select to_regclass('public.alembic_version') is not null;
```

The installed distribution included the temporary migration check but no
revision tree. Stop the port forward, verify identity and delete only the owned
cluster. Deletion returned zero, kind listed no clusters and Podman reported
the original node absent. This failed witness requires a separate Episodic
correction before the operation can qualify.

## Corrected candidate witness on 27 December 2026

The documented host migration in the Episodic users' guide supplies the missing
bootstrap step. Adding a chart job would change the observed workflow. On the
unchanged source the migration rolled back at revision 20261010_000013. The
asyncpg driver returned a byte for the PostgreSQL constraint type. The
validator expected text. The real two-driver regression failed for asyncpg and
passed for psycopg before the fix. Casting the catalogue field to text allowed
both to pass, including offline SQL execution.

At Khufu `73007a8`, the same application image ran against a fresh database.
The separately corrected host migration reached `20261123_000019` twice. Helm
succeeded. A temporary file was writable and both health endpoints returned
200. Profile creation returned 201 and the listing returned 200 with the
created ID. After a further upgrade the same ID was still present. Record these
comparisons as observed booleans. The live assertions compared actual
identifiers in memory. No identifier was retained for replay.

The dedicated driver test database was dropped. After rechecking the control
plane and database identities, deletion returned zero. The original container
was absent and kind listed no clusters. The record in
`tests/fixtures/baseline/episodic/preview.toml` includes the migration file
digest. [Episodic PR #505](https://github.com/leynos/episodic/pull/505)
contains the exact host migration tested, at
`9692aaa32c73a0974ddef17e5ec81743c1496816`. The consumer suite passed the
Granian health scenario. Its 3,246 passing tests and 18 skips are separate from
the two required live driver checks, which both ran and passed.

The missing fixture test failed with FileNotFoundError. Six focused cases
passed after recording the witness, including altered order, missing node
digest, missing profile readback, lost persistence and incomplete teardown.

## Review 8122561442

At `94e4bc7`, 144 tests and hosted runs 52121865348 and 52121865313 passed.
Render both source snapshots from their respective roots with the same local
overlay selection.

```sh
helm template episodic charts/episodic -f charts/episodic/values.local.yaml --show-only templates/deployment.yaml
```

The comparison rendered RollingUpdate and the tested revision rendered
Recreate. The overlay inherits the chart default. The loaded CRI repository
manifest digest matched the running pod image ID. Record this pair separately
from the configuration digest comparison. The retained Podman image with the
recorded configuration ID supplied the runtime base digest through its OCI
annotation. Mutable tags, unrecorded builder identity and changing apt inputs
limit exact replay. The PostgreSQL manifest was observed, but the server
version was not collected.

Two controls initially failed because the validator accepted swapped migration
and Helm bodies and an unrelated running manifest. Bind each step to its
command or observation and compare the manifest pair. All eight focused tests
then passed. Ruff, ty and CodeScene passed, with a score of 10.00 for the test
module.

## Pricing inputs after assessment 8122732545

At `e099aa2`, hosted lint-test 52122930903 and Act validation 52122930908
passed. Compare all three YAML cards under `config/pricing-snapshots`. The
Anthropic May and OpenAI May and August 2026 cards at `baa4d21a` began with
`pricing_snapshot_id`. At `93d0a3b`, each declares schema version 1 and service
kind llm. The tested parser calls `_reject_legacy_document` from
`load_snapshot` before building a snapshot. Reusing the older directory in the
image would therefore break catalogue loading during startup.

The new test failed on the missing card inventory. Require the exact three
filenames, their schema versions and the compatibility note in the record. All
nine focused tests passed after correction. Ruff, ty and whitespace checks
passed. CodeScene scored the test module 10.00.

## Node selection on replay

Candidate `a492dd8` passed 147 tests and hosted runs 52124200050 and
52124199981. Review 8122912147 identified the missing pre-creation check in
the replay instructions. Pull the digest-qualified reference and require the
expected repository digest among all local manifest identities before creation.
The retained Podman image passed the exact comparison. This recheck cannot
establish when the original pull occurred. The old recipe failed the new
ordering test. All 12 focused tests passed after correction, including missing
pull, disabled verification and late verification controls.

## Pre-merge controls at `80fde81`

Hosted runs 52125819909 and 52125819899 passed for
`80fde8110a4ddd8855c7e62ccc4e0c78fc21d7e2`. Both GitHub's PR file list and
`git diff --name-only 568e19d...80fde81` show only this plan, the roadmap, the
record and its test module. The audit and mutation workflows have identical
blobs on both sides. Scheduled issue reporting is outside this change.

The live witness is the manual run on `khufu-dasc6r6c` above. The saved record
identifies the node, cluster UID and tested consumer revisions. Use fresh
identities for any new run. The test-only file boundary `verify_preview(path)`
accepts the real record and rejects a corrupted temporary copy. It neither
launches the preview nor runs the pricing parser.

The original verifier accepted all three broken pull guards and a masked node
inspection. Four cases failed before repair. Require the exact pull and
repository digest comparison, with explicit failure propagation. Check
independent mutations of each revision, digest, status, image link and replay
step. Generate non-identity orderings, valid lowercase digests, missing
algorithm prefixes and invalid digest values. The test allowance increases from
180 to 395 lines to accommodate the controls and the public file check and the
documented command controls within one test module.

```sh
uv run --locked pytest -q tests/test_episodic_baseline.py
```

All 75 cases passed (exit 0, `/tmp/khufu-121-controls-final.out`). The earlier
red run exited 1 (`/tmp/khufu-121-controls-red.out`). Focused Ruff, ty, DF12
lint, Vulture and duplication checks passed. CodeScene scored the test module
10.00.

## Formal review 6522002321 and 6522002727

Unit checks on the fixture cannot prove that the consumer parser accepted a
card or that a container ran. The integration below exercises the actual
Episodic parser and five external files. Run it at the Khufu repository root.
Set `SOURCE` and `LEGACY` to clean source exports of the record's `application`
and `comparison` revisions. Set `MIGRATION` to the corrected Episodic checkout
at `deployment.migration_revision` with its locked Python environment
installed. The consumer parser is outside Khufu, so this check is manual and
separate from the ordinary test suite. Missing inputs block it.

Export all three paths before starting Python. Isolated mode ignores Python
environment settings, so also pass `-B` to keep the source exports pristine.

```sh
set -eo pipefail
test "$(git -C "$MIGRATION" rev-parse HEAD)" = 9692aaa32c73a0974ddef17e5ec81743c1496816
test -z "$(git -C "$MIGRATION" status --porcelain)"
scratch=$(mktemp -d "${SCRATCH:?set leased scratch root}/pr72-check.XXXXXXXX")
SOURCE=$scratch/source
LEGACY=$scratch/legacy
mkdir "$SOURCE" "$LEGACY"
git -C "$MIGRATION" archive 93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c | tar -xf - -C "$SOURCE"
git -C "$MIGRATION" archive baa4d21a4bb4e6e09807827d39872791b40dfe84 | tar -xf - -C "$LEGACY"
export SOURCE LEGACY MIGRATION
export PYTHONDONTWRITEBYTECODE=1
"$MIGRATION/.venv/bin/python" -I -B -m pytest --disable-plugin-autoload \
  -c /dev/null -p no:cacheprovider -q tests/manual/episodic_inputs.py --tb=short
```

Remove only the new scratch directory after verification.

In the earlier loader probe all five digests matched. The actual loader
accepted three current cards as version 1 and service kind llm and rejected all
three historical cards for legacy fields (exit 0,
`/tmp/khufu-121-real-inputs.out`). This did not repeat the live preview. The
manual cluster witness above remains the source of the recorded runtime
identities.

The focused suite additionally compares the first Bash block in this plan to
the validated record. Removing or delaying the pull or digest comparison failed
its precondition check in all four controls. All 80 tests passed (exit 0,
`/tmp/khufu-121-controls-review.out`).

## Review 6522058734

At `d41bd847c92f446e286b2b04b80b8eb6db71c5ce`, the local suite passed 218 tests
(exit 0, `/tmp/test-khufu121-pr72-premerge.out`). Hosted runs 52127470650 and
52127470570 passed on the same candidate.

The corrected integration block above ran from the repository root with fresh
Git archives, initially unexported shell variables and the clean migration
checkout. All five digests matched, all three current cards loaded and all
three legacy cards failed for the expected reason (exit 0,
`/tmp/khufu-121-real-inputs-reassessment.out`). Comparing the source trees
against the archives confirmed the same entries, file contents and link
targets. Neither export acquired a bytecode cache.

## Review of the record and replay

Review expanded the test allowance from 395 to 650 lines for a separate manual
consumer check, independent recipe expectations and isolated Bash tests. Eight
new negative controls initially accepted a failed temporary write or commented
instructions. After correction, the following command passed 98 tests,
including removal and movement of each line of the creation block. Only the
matching digest reached the stub kind command.

```sh
uv run --locked pytest -q tests/test_episodic_baseline.py tests/test_episodic_creation.py
```

The manual public catalogue check above passed on fresh archives. It compared
five digests, loaded all three current cards and rejected each legacy card with
the expected diagnostic. These tests are separate from live execution.

## Live observation

This optional read-only check has not run on the historical cluster, which was
deleted. Use it only during a fresh owned preview. Verify the private
kubeconfig, authenticated endpoint, certificate authority and node as in
`run.identify`. Set `cluster_uid` and `pod_uid` from independent evidence of
the original cluster and the deployed application pod. Set `profile_id` from
the successful POST. Opt in with `KHUFU_E2E_PREVIEW=1`. Run the following in
Bash before and after the repeat migration, rechecking identity each time. Keep
the two outputs distinct. Stop on any failure. The token stays inside the pod.
This observation supplements the existing forward checks.

```sh
set -eu
test "${KHUFU_E2E_PREVIEW:-}" = 1
test "$(stat -c %a "${KUBECONFIG:?}")" = 600
k=(kubectl --kubeconfig "$KUBECONFIG" --context "kind-${cluster:?}")
test "$("${k[@]}" get ns kube-system -o jsonpath='{.metadata.uid}')" = "${cluster_uid:?}"
test "$("${k[@]}" -n episodic get pod "${pod:?}" -o jsonpath='{.metadata.uid}')" = "${pod_uid:?}"
"${k[@]}" -n episodic exec -i "$pod" -- python -I -B - "${profile_id:?}" <<'PY'
import http.client
import json
import os
import sys

def observe():
    results = {}
    for key, route in (("live", "/health/live"), ("ready", "/health/ready"), ("list", "/v1/series-profiles")):
        client = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
        try:
            headers = {}
            if key == "list":
                headers["Authorization"] = "Bearer " + os.environ["API_AUTHORIZATION_BEARER_TOKEN"]
            client.request("GET", route, headers=headers)
            response = client.getresponse()
            results[key + "_status"] = response.status
            if response.status != 200:
                break
            if key == "list":
                items = json.loads(response.read(1048576))["items"]
                results["created_id_listed"] = any(item["id"] == sys.argv[1] for item in items)
        finally:
            client.close()
    print(json.dumps(results))
    return results.get("created_id_listed") is True

try:
    passed = observe()
except Exception:
    raise SystemExit("Observation failed") from None
raise SystemExit(0 if passed else 1)
PY
```

## Replay verification after assessment 8123887408

The earlier checks accepted a commented Helm command with an active values line
and missed a delayed failure on closing the temporary file. Both controls
failed before repair. The verifier now requires the whole Helm instruction. The
replay explicitly closes the file. The close failure control runs the verified
Python fragment with a stub temporary file. It checks that a write occurred
before the close raised an error. The historical preview was already removed.
The new control cannot retroactively attest to its flush.

The lead approved 760 test lines, up from 650, for public file verification,
inactive command controls and the simulated delayed failure. The three modules
total 682 lines. The development group now explicitly declares the already
locked tomli-w 1.2.0 for writing altered TOML files. No runtime dependency
changed. Every altered record reaches `verify_preview(path)`. The pricing
catalogue remains a deliberate manual gate by policy because it requires
independent consumer archives and a locked consumer environment.

The following command passed 135 tests on 27 December 2026.

```sh
uv run --locked pytest -q tests/test_episodic_baseline.py tests/test_episodic_creation.py
```

In a temporary copy, replacing `marker in lines` with `marker in recipe` caused
35 of 43 selected checks to fail. All 14 controls that preserved the complete
marker inside a comment or echo detected the mutation. The other eight still
rejected the altered record because commenting each line or retaining only the
first line had removed the full marker. The disabled Helm command control
independently detected the weaker check.

GitHub's comparison from `568e19d` to `ad5efa7` listed seven changed files.
Neither scheduled reporting workflow was among them. This repair changes the
recorded replay and its tests only, with no change to reporting jobs.

The integrated review repair on `ad5efa7` passed the nine local gates,
including 273 tests. The manual archive check passed separately. The live
observer still requires a new authenticated preview after teardown.

Hosted run 52132181487 reported five duplicate mutation pairs. The pinned Nose
0.20.0 check reproduced all five locally. A shared field rejection helper now
writes the altered record and checks the public diagnostic. The same
duplication command and all 135 focused cases passed afterwards.

Hosted run 52132819096 failed while importing runpy under SlipCover 1.1.0. Four
xdist workers reproduced the collection error locally. The close failure test
now loads the verified probe using a source module specification. The same
four-worker run with branch instrumentation and XML reporting passed 135 tests,
including the close failure control. No exclusions were added.

## Pricing record controls after assessment 8124531646

On `e7a9558`, seven new mutations reached `verify_preview(path)` and failed to
trigger rejection under SlipCover (seven failures, 135 passes, exit 1,
`/tmp/khufu-121-pricing-red.out`). The verifier now checks the pinned
inventory, integer schema versions and recorded compatibility findings.
Controls cover renamed and missing cards, a different version, a Boolean
substituted for integer one, and changes to the legacy rejection, field name
and service kind. The independent manual catalogue probe remains separate.

The node command and recipe swap controls moved to the creation module. The
three modules total 707 lines within the 760-line allowance. Both the ordinary
focused command above and the following instrumented command passed 142 tests,
including the simulated close failure. SlipCover emitted the already-imported
plugin warning and produced branch XML. Both commands exited zero
(`/tmp/khufu-121-pricing-plain.out` and `/tmp/khufu-121-pricing-final.out`).

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml \
  --out /tmp/khufu-121-pricing-final.xml -m pytest -n 4 -q \
  tests/test_episodic_baseline.py tests/test_episodic_creation.py --tb=short
```
