# Compare independent namespace observations (2.1.3)

Status: Approved for implementation after review.

## Purpose and constraints

Branch `roadmap-2.1.3-marker` follows the
[node-admin observation](roadmap-2.1.2-admin.md) at `442df3b`. This increment
implements the private-client side of
[design §8.3](../khufu-design.md#83-kubeconfig-and-target-identity). The
[target plan](roadmap-2.1.3.md) M3 requires the recorded private path, explicit
context, one controlled user and a cooperating environment lock through
dispatch. Full 2.1.2 remains a prerequisite for live acceptance. Episodic and
Ghillie have the same namespace identity requirement regardless of their own
charts and operations.

## Invariant and review decisions

Require the already reviewed selection and node-admin path. Retain the
endpoint, context and public CA digest from that selection. Never manufacture a
marker from a namespace name. After fresh successful node and admin checks,
revalidate the same private selection immediately before issuing the client
query and again before returning. Compare file device, inode, size,
modification and change timestamps using the already open file descriptor. All
metadata and public projections must agree. Keep the stamp internal. Reject a
replacement even if the new public fields match. Do not retain or return raw
config bytes, client keys or child output on error.

Preserve the exact recorded path. A descriptor alias changes the explicit path
promised by M3. The application must hold the shared lock in production. These
checks detect persistent change and serialize only through the caller's lock.
They cannot exclude a hostile same-user process racing a path lookup. No claim
of atomic protection against such a process.

Use the existing typed command catalogue and namespace builder. The client
query must use the exact private path, explicit context and only the
`kube-system` namespace. Revalidate worker identity before spawning and apply
the bounded reader and sanitized environment policy. Use the same three-second
request timeout, five-second outer timeout and UID projection as the admin
query. Require clean status, empty stderr and one canonical UID without
trimming. Preserve cancellation and mismatch classification. Compare the two
markers using pure domain logic. Return the independent typed observations for
later composition. Do not write readiness, authorize dispatch, assume
membership of a previous cluster or mark either task done.

## Milestones and acceptance

- [x] Review the existing selector, admin observation and typed command.
- [ ] Establish red tests with both consumer names. Check explicit vectors,
  order, fresh reads and two matching markers. Change one UID, CA, endpoint,
  file identity and worker at a time. Exercise an invalid first selection,
  wrong ambient context, replacement after admin, replacement during the client
  read, malformed results, timeout, cancellation and repeated calls. Assert a
  failed prerequisite prevents subsequent commands. Exercise both paths with
  inert files and cleared environments.
- [ ] Implement the shared observation and guide. Remove each equality check
  separately in private exports and demonstrate the corresponding test fails.
  Recheck the installed wheel outside the checkout and record identities.
- [ ] Run the following gates in order. Resolve parent changes and repeat
  qualification before review. Live acceptance requires a fresh dedicated
  rootless cluster and remains distinct from controlled output.

```sh
uv run --locked pytest -q tests/test_node_marker.py tests/test_node_admin.py
uv build --wheel --offline
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" || exit 1
done
```

Discard failed observations. Restart from selection on retry. Revert the
increment if it weakens file ownership or command isolation. No persistent
state changes require rollback.

## Selection lifetime and command review

Capture the stamp during each verified read, before closing its descriptor.
Reopen the recorded path through the same safe selector on each recheck. The
returned internal token contains metadata and the public projection only. No
descriptor remains open through the external command. A change and restoration
between checks can escape detection. Production composition must hold
`EnvironmentLocks.hold` across observation and dispatch. The adapter alone
cannot enforce that precondition. Do not enable dispatch here.

Add the timeout and UID projection at the typed command boundary. Preserve
existing namespace query behaviour for ordinary callers. Check the exact argv
and allowed environment and revalidate the worker on the client effect.
