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
- [x] Establish red tests with independently generated public certificates.
  Check a match, two valid distinct CAs, a leaf, identical garbage, trailing
  bytes, bundles, incorrect framing, bad padding, truncation and overflow.
  Exercise the real private file checks, competing replacement, wrong context,
  changed route, exact argv and command order, stderr, timeout, cancellation
  and changed second observation. Assert stable public errors, unchanged files
  and absence of dependent effects. Never persist test keys.
- [x] Implement the shared comparison and document its reuse and limits in
  the developers' guide. Run the tests from a clean wheel installation with the
  checkout excluded. Record the wheel digest, interpreter and counts. Remove
  each comparison and bypass CA parsing separately in disposable exports and
  require the relevant assertion to fail.
- [x] Run the following sequential gates and record the results.
- [x] Reconcile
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

## Focused implementation evidence

The initial focused command on a3d6c13 exited 2 at collection because the trust
anchor module was absent. The public fixtures in `tests/fixtures/node_ca` came
from separate OpenSSL invocations with `-keyout /dev/null`. Two certificates
have CA basic constraints and the third is a leaf. OpenSSL independently
reported this digest of the first certificate converted to DER.

```text
6623c940e9ab73c70b2c03c3c1f7480e8e784a8287bb99426d69e945162c1da4
```

Staged Python tree `4cf972215c274d5891538c265ec4a9e1522939d7` passed 74 focused
cases. The node inspection, client document, private selection, bootstrap and
handover selections passed 120 cases on the same runtime. Scoped Ruff, ty,
Pylint, DF12 and Nose passed. The two consumer names use controlled worker
reads and actual private files. Neither application was deployed.

Seven independent scratch mutations exited 1. Removing either route or
fingerprint comparison accepted stale evidence. Skipping CA classification
allowed a leaf to reach the worker. Removing the size guard reached decoding.
Skipping the empty-store check reused a populated context. Bypassing canonical
PEM or definite minimal DER framing reached the worker with invalid input. A
trailing byte alone failed to distinguish the framing mutant because OpenSSL
already rejected it. OpenSSL accepted the same certificate with a redundant
leading length octet, so that case now exercises the explicit framing guard.
Restoring the source passed all 74 cases.

### Installed qualification

Tree `4cf972215c274d5891538c265ec4a9e1522939d7` produced wheel SHA-256
`af71b4d5e5820a3a10a80b06f1f6509f688c2474c17e88a878dd452c8b3273f3`. All 127
package members matched, including the trust anchor module. The three public
certificates matched the archived tests and remained outside the wheel.
Isolated CPython 3.14.7 passed 27 CA, 47 route, 44 inspection and 20 client
document cases without skips. The receipt digest is
`bb83c78023026c272052ca63dca1fb6403923f35f7f582ad3886bc10c98459cd`. Temporary
resources were removed. No live cluster was contacted.

### Initial gate run

Eight gates passed on `805a7b20`. The suite passed 2,831 cases and failed the
seeded lint boundary. The nested generated package tree test took 257.95 ms
against its 200 ms deadline after removal of the seed. Repeat the boundary test
and full gates with the same deadlines. Keep this failure separate from the
installed checks.

The seeded boundary passed in isolation and in the suite on `738317d5`. An
automation interruption required restarting the suite. Of 2,832 cases, one
exceeded the installed protocol fixture's 20 second timeout at
`uv build --wheel`, before protocol invocation. The fixture then passed alone
in 5.67 seconds. The first successful suite replay used 24 workers because the
environment setting did not override the Make target. Retain that run
separately from serial verification. No limits changed.

The explicit `make test PYTEST_XDIST_WORKERS=1` replay passed 2,832 cases and
11 snapshots on the unchanged tree. The other eight gates passed. Reconcile the
route parent after the pending inspection refactor.

### Integrate the shared route transport

Merge `7f2513d` into `30cf490`. The public CA read now uses the same command
factory, per-command worker and executable checks, bounded sinks and deadline
as the three preceding inspections. The first integration lost the typed stderr
refusal at the final read. The new assertion failed on that missing cause, then
passed after preserving the bounded category.

On Python tree `33d50d8ce37d19fc5460a150131d66f9983a65c5`, all 75 CA and route
tests passed. In a separate export, omitting the final executable check,
accepting a changed valid CA and discarding the refusal cause each failed a
distinct assertion. Restoring the source passed 223 cases.

```sh
python -m pytest -q tests/test_node*.py tests/test_bootstrap.py \
  tests/test_client_document.py tests/test_private_kubeconfig.py
```

Scoped Ruff, ty, Pylint, DF12, Nose and CodeScene checks passed. These
controlled checks do not establish live cluster authentication.

### Integrated verification

All nine sequential gates passed on `c6f567dc` with 2,867 tests and 11
snapshots using one worker. On Python tree `33d50d8c` the installed CPython
3.14.7 wheel SHA-256 was
`b841944aed271ad7401772c5754cbb6705dc5c2694c5a0e320c0a6c0ee9a5d8b`. All 129
package files matched. The installed suite passed 27 CA, 48 route and 201
regression cases without skips. Three public certificate fixtures and import
origins were verified. No cluster was contacted. The receipt SHA-256 was
`82412f48e653fb536b0a492658675d3041f30640218328d8d49aa2b85cd36b2a`.

### 30 December 2026 parent integration

Merged #97 at `3ca9022c4787ba644293bb811b4f103aed4576f8` into `4129003`.
Preserved both the attributed route result and independent trust anchor
selection. The developer guide now documents both observations.

The assessment identified retained parser exceptions. On the prior revision two
direct selector tests failed because YAML marks and a Unicode decoding error
remained attached to the public refusal. Raise the bounded refusal after the
handler returns control so it carries neither parser context nor cause. This
change addresses exception chaining only. Never log traceback locals containing
private input.

The combined CA and route selection passed 79 cases. A clean CPython 3.14.7
installation from tree `224176b79d08763e9daa6acf0ecf240032bc56c2` verified all
129 package members against the archive and wheel. The wheel SHA-256 was
`0cfad3a83c3a799ab97dedc73f97794af19dc854b0a3650aa2f0e8d564dd43c4`. The
installed selection passed all 79 cases and 205 regression cases without skips.
No live cluster was contacted.
