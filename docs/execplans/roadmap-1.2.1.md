# 1.2.1. Capture the working Episodic preview

Status: APPROVED for evidence capture. Live parity remains unverified.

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
excluding ExecPlans. Allow 180 test lines, 240 configuration lines for the TOML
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
podman pull "$node"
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
- [ ] EP-M1. Resolve migration and identity checks, capture and verify parity.

## Surprises & discoveries

The migration check operates on temporary PGlite. It does not establish the
deployed PostgreSQL schema. The helper combines cluster creation and mutation,
leaving an identity check to resolve before the live run.

## Decision log

Keep the observed raw PostgreSQL path only in this extraction record. Retain
the ephemeral object store limitation.

## Outcomes & retrospective

No live deployment or successful operation has been recorded yet.

## Revision note

Initial draft names the evidence still needed for a real baseline.

Peer review replaced the combined preview invocation with separate steps so
identity verification can precede mutation. Reject a readiness-only record
whose list lacks the created ID. Record the actual migration command and schema
revision and run the existing consumer smoke checks before claiming success. A
missing migration path requires a separate consumer fix.
