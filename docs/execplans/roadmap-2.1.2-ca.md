# Compare the node and selected client trust anchors (2.1.2)

Status: Approved for implementation after review.

## Purpose and constraints

Branch `roadmap-2.1.2-ca` follows `roadmap-2.1.2-route` (initial checkpoint
`18287fa`). See [the route plan](roadmap-2.1.2-route.md) and
[design §8.2 and §8.3](../khufu-design.md#83-kubeconfig-and-target-identity).
Tasks 1.2.1 and 2.1.1 remain prerequisites for creation. A matching port can
lead either Episodic or Ghillie to a different trust domain. Compare the public
certificate in the selected file against an independent observation from the
attributed node before any namespace read.

The [kind v0.32.0 initialization action][kind] names the public CA path.
[Kubeadm v1.36.1][kubeadm] embeds a PEM certificate in the client document.
Confirm the path on a fresh qualified node before claiming live acceptance.

[kind]: https://github.com/kubernetes-sigs/kind/blob/v0.32.0/pkg/cluster/internal/create/actions/kubeadminit/init.go
[kubeadm]: https://github.com/kubernetes/kubernetes/blob/v1.36.1/cmd/kubeadm/app/phases/kubeconfig/kubeconfig.go

## Invariant and implementation

Each successful call returns a lowercase SHA-256 digest of one DER CA
certificate. Decode the embedded data from the same bounded descriptor and
validated context as the endpoint. Keep the existing route-only operation.
Share selection and route checks. Refuse invalid client material before
external effects. After fresh node, image and route checks, run only
`podman --remote=false exec FULL_ID cat /etc/kubernetes/pki/ca.crt` through the
same checked local worker, typed Cuprum policy, bounded sinks and deadline.
Compare the two independently parsed digests. Request only the public path.
This assumes a trusted node filesystem. The command follows symlinks, so
attribution and provenance remain preconditions for production use. Never
expose raw material in errors, exception chains, logs or return values.

Require a single canonical PEM certificate within 16 KiB, strict base64, exact
DER framing and acceptance as a CA by an isolated standard library SSL context
without default roots. Equality of invalid blobs must fail. This proves
agreement at observation time only. It cannot establish provenance, possession
of a key, server authenticity, marker UID or readiness. Do not write a ledger,
invoke kubectl, mutate a cluster or mark 2.1.2 or 2.1.3 complete. Repeat the
entire observation on each call.

## Review decisions

Wyvern and architecture review identified two missing checks. Add a private
selection result containing only the endpoint and fingerprint. Preserve
existing selectors and reject invalid client anchors before invoking Podman.
Use a fresh `SSLContext(PROTOCOL_TLS_CLIENT)` for each certificate. Check that
its initially empty store contains exactly one certificate and one CA after
loading. This establishes OpenSSL classification only. It does not validate
dates or signatures. Reject even identical leaf certificates and exercise a
valid call followed by invalid client material without reusing the previous
result.

## Milestones and verification

- [x] Review the selection and command boundaries and commit this plan.
- [ ] Establish red tests with independently generated public certificates.
  Check a match, two valid distinct CAs, a leaf, identical garbage, trailing
  bytes, bundles, incorrect framing, bad padding, truncation and overflow.
  Exercise the real private file checks, competing replacement, wrong context,
  changed route, exact argv and command order, stderr, timeout, cancellation
  and changed second observation. Assert stable public errors, unchanged files
  and absence of dependent effects. Never persist test keys.
- [ ] Implement the shared comparison and document its reuse and limits in
  the developers' guide. Run the tests from a clean wheel installation with the
  checkout excluded. Record the wheel digest, interpreter and counts. Remove
  each comparison and bypass CA parsing separately in disposable exports and
  require the relevant assertion to fail.
- [ ] Run the following sequential gates and record the results. Reconcile
  the exact parent before opening the dependent PR.

```sh
uv run --locked pytest -q tests/test_node_ca.py tests/test_node_route.py
uv build --wheel --offline
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" || exit 1
done
```

On refusal discard the observation and repeat from selection. Preserve
cancellation. On a regression revert this increment and keep authenticated
creation disabled. No durable state or credential migration is involved.
