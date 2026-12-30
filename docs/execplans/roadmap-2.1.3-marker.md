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
- [x] Establish red tests with both consumer names. Check explicit vectors,
  order, fresh reads and two matching markers. Change one UID, CA, endpoint,
  file identity and worker at a time. Exercise an invalid first selection,
  wrong ambient context, replacement after admin, replacement during the client
  read, malformed results, timeout, cancellation and repeated calls. Assert a
  failed prerequisite prevents subsequent commands. Exercise both paths with
  inert files and cleared environments.
- [x] Implement the shared observation and guide. Remove each equality check
  separately in private exports and demonstrate the corresponding test fails.
- [x] Recheck the installed wheel outside the checkout and record identities.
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

## Implementation evidence

The initial marker module was absent. With an empty module, all 20 original
cases failed. The first attempt at sharing an explicit client target also
failed eight cases because the kubeadm context uses an at sign. Sharing
argument formatting alone preserves the existing private context grammar.

Python tree `18fbae2792737698700fd96df0d9e891f191f8bf` passed scoped Ruff, ty,
Pylint, DF12 Python Lints, Nose and individual CodeScene checks. The following
command passed 210 cases in an isolated export.

```sh
python -m pytest -q tests/test_node_marker.py tests/test_node_admin.py \
  tests/test_node_ca.py tests/test_private_kubeconfig.py tests/test_command_builders_bdd.py \
  tests/test_bootstrap.py tests/test_node_inspection.py tests/test_node_route.py
```

The first mutation run did not detect the last of several equal-sized changes
to stamp comparison. Discard that run. A fresh export with bytecode writes
disabled detected all ten changes separately. Bypassing either reselection,
worker validation, UID equality or CA equality failed the corresponding case.
Excluding any one of the five metadata fields from comparison failed its
isolated case. Restoring the source passed all 39 marker and admin cases. Both
consumer names used inert private files and controlled commands. No live query,
dispatch or readiness write occurred.

### Initial installed verification

All nine sequential gates exited zero on tree
`d1325a54fdd0f53c35ea6625ea97245229ec42f0`. One worker passed 2,871 tests and
11 snapshots. The CPython 3.14.7 wheel had SHA-256
`bc4566d107763d3caf1de6d80ac25b2a2a4a3febc921c21cf1a6830f748372eb`. All 128
installed package files matched the wheel and archive. The initial regression
selection named a policy test only present on the newer parent and stopped
before collection. The corrected selection passed 280 tests without skips,
including 26 marker, 13 admin, 27 CA and 47 route cases. The receipt has SHA-256
`f800c2be84168cce096fcdb96dc4bdaeea8ada9a41fb264224bf7ef050710ec1`. Repeat
qualification after integrating the updated parents. These tests used
controlled observations and did not contact a cluster.

### Integrate fresh worker validation

On 30 December 2026 the parent transport began preserving bounded refusal
categories. Two new client tests failed because stderr and an unsuccessful exit
both lost the reason. Share the parent's bounded transport and validate the
account, platform and executable search path immediately before each command.
The sixth call uses the private client. The first five remain container, image,
route, CA and administrator observations.

Review identified a false positive in the changed-platform case. Removing the
platform comparison still caused a refusal when a later executable check
failed. Control that lookup, require the worker refusal and assert that neither
tool validation nor client construction began. In one export independently
change the account, substitute another search path, drop the client refusal
cause and omit platform agreement. The tests rejected all four changes. The
restored marker and administrator selection passed 39 cases. These controlled
commands do not establish live cluster identity.

Revision note. The shared transport replaces the earlier client capture path.
Repeat installed and repository checks on the integrated candidate.

Revision note. The installed wheel passed 114 route and 201 regression cases.
The duplication gate identified the same account and executable assertions in
both command tests. Share them with an explicit observation count and repeat
the checks. The production package is unchanged by this extraction.
