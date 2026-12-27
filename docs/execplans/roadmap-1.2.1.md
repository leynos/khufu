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
excluding ExecPlans. Allow 395 test lines, 240 configuration lines for the TOML
record, and 80 documentation lines for provenance and roadmap. Reassess before
exceeding any limit. Stop the live attempt on identity mismatch or if a
prerequisite would require a substrate change.

## Risks

The default Make path selects a different stack. Use explicit flags and a
unique cluster. The helper deletes by name and unlinks an existing image
archive. Set a private temporary directory and verify identity independently
before teardown. Refuse an occupied image tag. Readiness can precede schema
installation. An absent migration path blocks parity.

## Verification plan

Model an observation as an ordered command sequence plus versions, digests,
outcomes and teardown. Check that creation precedes image load, application
resources precede Helm, and the read observes the write. Distinguish the
inspected source from actual run evidence. Use pytest with altered order and a
missing digest as negative controls. Trust Git object identities, the container
runtime and API observations. These I/O facts require a real run. No abstract
solver can establish their truth.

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

Initial draft names the evidence still needed for a real baseline.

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
digest, missing write visibility, lost persistence and incomplete teardown.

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
export SOURCE LEGACY MIGRATION
export PYTHONDONTWRITEBYTECODE=1
"$MIGRATION/.venv/bin/python" -I -B - <<'PY'
import hashlib
import os
import sys
import tomllib
from pathlib import Path

source, legacy, migration = (Path(os.environ[name]).resolve() for name in ("SOURCE", "LEGACY", "MIGRATION"))
sys.path.insert(0, str(source))
from episodic.cost.pricing_catalogue import PricingCatalogueError
from episodic.cost.pricing_catalogue._document import load_snapshot

assert Path(load_snapshot.__code__.co_filename).is_relative_to(source)
record = tomllib.loads(Path("tests/fixtures/baseline/episodic/preview.toml").read_text())
build, deployment = record["build"], record["deployment"]
inputs = {
    source / "Dockerfile": build["dockerfile"],
    source / "pyproject.toml": build["project"],
    source / "uv.lock": build["lock"],
    source / "charts/episodic/values.local.yaml": deployment["values"],
    migration / deployment["migration"]: deployment["migration_sha256"],
}
for path, digest in inputs.items():
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, path.name
cards = build["pricing_schemas"]
assert len(cards) == 3
for name, schema in cards.items():
    current = load_snapshot(source / build["pricing"] / name)
    assert current.schema_version == schema and current.service_kind.value == "llm"
    try:
        load_snapshot(legacy / build["pricing"] / name)
    except PricingCatalogueError as exc:
        assert "legacy document fields" in str(exc) and "pricing_snapshot_id" in str(exc)
    else:
        raise AssertionError("Legacy card accepted")
print("Five input digests matched, three current cards accepted, three legacy cards rejected")
PY
```

All five digests matched. The actual loader accepted three current cards as
version 1 and service kind llm and rejected all three historical cards for
legacy fields (exit 0, `/tmp/khufu-121-real-inputs.out`). This did not repeat
the live preview. The manual cluster witness above remains the source of the
recorded runtime identities.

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
