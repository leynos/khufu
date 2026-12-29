# Observe the node-admin namespace marker (2.1.2)

Status: Approved for implementation after review.

## Purpose and constraints

Branch `roadmap-2.1.2-admin` starts at `30cf490` and follows
[the CA comparison](roadmap-2.1.2-ca.md). Tasks 1.2.1 and 2.1.1 remain
prerequisites for creation. Implement the node half of
[design §8.3](../khufu-design.md#83-kubeconfig-and-target-identity). An
Episodic or Ghillie deployment must not rely solely on a private client's view
of a named namespace. Before any workload, the creation worker needs an
independent observation of the fresh cluster's `kube-system` UID.

## Evidence

On 29 December 2026 the version tag alone did not resolve in local storage. The
pinned repository digest was present on config ID
`152b34afd8a2de5c8348a264426bc99b71058ee0e1a15eab9b30849605e4752d`. A
disposable rootless container using this ID, no network, no mounts and
`--pull=never --entrypoint kubectl` ran `version --client=true --output=json`.
It reported v1.36.1 on linux/amd64 and exited 0. Inspection confirmed the
config ID. Removal by full ID with volumes succeeded and the existence check
exited 1. This establishes executable availability only.

The [kind action][action] supplies the cluster name to the
[kubeadm template][template]. The [kubeadm admin configuration][admin] names
the client `kubernetes-admin`. Its [context builder][builder] joins client and
cluster names with an at sign. The [kind client exporter][exporter] reads the
generated admin file. Confirm these facts on a fresh qualified node before
claiming an authenticated observation.

[action]: https://github.com/kubernetes-sigs/kind/blob/v0.32.0/pkg/cluster/internal/create/actions/config/config.go
[template]: https://github.com/kubernetes-sigs/kind/blob/v0.32.0/pkg/cluster/internal/kubeadm/config.go
[admin]: https://github.com/kubernetes/kubernetes/blob/v1.36.1/cmd/kubeadm/app/phases/kubeconfig/kubeconfig.go
[builder]: https://github.com/kubernetes/kubernetes/blob/v1.36.1/cmd/kubeadm/app/util/kubeconfig/kubeconfig.go
[exporter]: https://github.com/kubernetes-sigs/kind/blob/v0.32.0/pkg/cluster/internal/kubeconfig/kubeconfig.go

## Invariant and non-goals

Start every call with the existing selection, node, image, route and CA checks.
Retain the attributed full ID and the public digest together. Never accept
either as caller evidence. Invoke a single fixed query through the verified
worker and bounded Cuprum policy. Use the actual kind cluster name from the
creation request. The command shape is shown below.

```sh
podman --remote=false exec "$id" kubectl get namespace kube-system \
  --kubeconfig /etc/kubernetes/admin.conf --context "kubernetes-admin@$name" \
  --request-timeout=3s --output 'jsonpath={.metadata.uid}'
```

Return only a typed administrator observation containing the exact ID and
marker. Reuse the domain UID grammar. Reject ambiguous, empty, non-canonical or
overlong output, errors, stderr and timeout. Preserve cancellation and avoid
raw command output in errors. Assume a trusted, freshly provisioned node and
kubeadm configuration. The observed public CA is from the node file, without
separate validation of the admin configuration contents. Do not read that
configuration on the host. A client observation is still required. Do not write
readiness, substitute an admin result for a client result, expose mutation
dispatch or mark 2.1.2 or 2.1.3 complete.

## Milestones and acceptance

- [x] Review the command boundary, node provenance and UID contract.
- [ ] Establish failing tests. Exercise real private file checks, exact
  ordered commands for both consumer names, wrong selection, CA mismatch,
  changed node, valid UID, empty, duplicate, malformed and oversized results,
  cancellation, timeout, nonzero exit and stderr. Prove a failed prerequisite
  prevents the admin call. Change the second observation to prove freshness.
- [ ] Implement and document the shared adapter. In isolated exports bypass
  the CA comparison, change the target ID or context, and accept a malformed
  UID separately. Require each control to fail and restore the passing suite.
  Test a built wheel outside the checkout and record exact identities.
- [ ] Run these commands sequentially and record all results before review.

```sh
uv run --locked pytest -q tests/test_node_admin.py tests/test_node_ca.py
uv build --wheel --offline
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" || exit 1
done
```

Discard a refused observation. Retry only from fresh selection. Revert this
adapter if the query or refusal contract changes. No stored schema changes or
cleanup authority follow from this increment.

## Review decisions

Derive the admin context from the validated `request.environment_id` used for
creation. Assert the exact full ID, context, namespace, admin path and absence
of host paths for both consumers. Extend the existing closed command boundary
with its five-second outer timeout. Retain the three-second inner request
timeout. Compare the returned ID, CA and UID together. Reject a valid UID
accompanied by stderr or a nonzero exit. Never trim output or impose extra UUID
version requirements. Change only the UID on the second call and require that
new value. The admin observation pairs a node-file CA with the UID reported by
the trusted kubeadm client. It cannot independently establish which CA the
admin file actually used.
