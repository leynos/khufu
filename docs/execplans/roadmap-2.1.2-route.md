# Verify a running node's private API route (2.1.2)

Status: Approved for implementation after review.

## Purpose and context

After [the node and image inspection](roadmap-2.1.2-node.md), establish whether
the same container is running and exposes the loopback route in the verified
private kubeconfig. Both Episodic and Ghillie need this independent of chart
behaviour. This is a prerequisite for the two authenticated observations
required by
[design §8.2 and §8.3](../khufu-design.md#83-kubeconfig-and-target-identity).

Branch `roadmap-2.1.2-route` starts at #96
`7c43cf60e7b039c7f56bb24f88c03f89dcd3fb66`. Tasks 1.2.1 and 2.1.1 remain the
creation prerequisites. The parent is an unmerged candidate. Keep 2.1.2 and
2.1.3 open. Real qualification requires the dedicated host and verified
backend, provenance, independent CA, authenticated namespace reads, readiness
transaction and pre-dispatch recheck.

## Evidence and risk

On 29 December 2026 a disposable stopped rootless Podman container from the
cached candidate node image was created with
`--publish 127.0.0.1::6443/tcp --pull=never --entrypoint=/bin/true`. Both the
configured and observed bindings reported loopback port 46663 while
`State.Running` was false. A matching port alone cannot authorize a read. The
container was never started. Removal by full ID with volumes succeeded. The
existence check returned 1 for
`88e526a16e94f75cd758e380f90e61642063d837d074b9b018206c4173ad8807`.

## Contract and non-goals

Given the existing creation request, attributed origin and private target,
obtain fresh node and image facts. Reuse the fixed Cuprum policy of #96.
Inspect only the full ID with a bounded public projection including ID, config
ID, running state and the two bindings for TCP 6443. Refuse a changed ID or
config, stopped or paused node, ambiguous fields, missing or extra bindings,
malformed JSON, wildcard or remote hosts, non-canonical ports and disagreement
between the two views. Require exactly one address `127.0.0.1` and one decimal
port from 1 through 65535 in each.

The selected context must be `kind-<environment_id>`. Compare the expected
endpoint with the one from the same bounded, verified file descriptor through
`private_kubeconfig` and `client_document`. Do not reopen the document, weaken
any existing check or return private bytes. Preserve existing selector
diagnostics and validate before dependent effects. Each invocation obtains
fresh facts. Never manufacture a platform manifest, cluster identity or
readiness from this result. No API connection, logging of raw fields, provider
extension, workload, credentials in receipts or consumer changes. No atomicity
claim after the last read.

## Milestones and acceptance

- [x] Review the existing private file reader, typed target and worker
  policy. Preserve the stopped-container metadata path separately from running
  route validation. Allow up to 700 net Python lines, nine non-plan files and
  55 guide lines. Keep each code file within 400 lines.
- [ ] Add failing tests then implement the comparison. Use actual private
  files and CmdMox to verify exact vectors and call order. Check a running
  positive, changed second observation, invalid context, unsafe file, stale
  endpoint, stopped and paused containers, independent binding disagreement,
  duplicate fields and port boundaries. Assert public error classification
  without input text, no mutation and no dependent follow-up. Include competing
  private file replacement and bounded cancellation.
- [ ] Mutate the state check, second binding and endpoint comparison
  separately in isolated exports. Require failures at the specific assertions.
  Install the exact locked wheel outside the checkout, verify all module bytes
  and rerun the selections. Repeat the stopped-node probe on the installed
  candidate. Document reuse and run the nine gates.

```sh
uv run --locked pytest -q tests/test_node_route*.py
uv run --locked pytest -q tests/test_node_inspection*.py tests/test_bootstrap.py tests/test_target_handover.py
uv build --wheel --out-dir build/route
make fmt && make check-fmt && make typecheck && make lint
PYTEST_XDIST_WORKERS=1 make test && make test-workflow-contracts
make audit && make markdownlint && make nixie
```

## Recovery and rollback

On uncertain observations fail closed, propagate cancellation, and leave the
private file untouched. Remove only the test-owned full container ID and
volumes. Verify absence and clean private fixtures. Revert this unit if
existing selector behaviour changes. Requalify after the parents land.

## Progress and retrospective

The parent obtained the expected config and repository pin with a stopped
container. Existing private selection validates the endpoint syntax and
discards it. This increment must compare the exact route before any later
authenticated reader can use it.

## Review decisions

Validate the selectors and the file before any Podman command. Preserve
`select` for current callers. Reuse its policy and pinned descriptor for the
endpoint-returning path. A replacement must retain the first validated endpoint
or refuse, never compare a second file. Keep selector refusal distinct from
`SELECTION_FAILED` for unexpected I/O. Use the existing `TargetMismatchError`
on uncertain node evidence without private exception text. Require the exact
container and config IDs from `NodeFacts`, including when a replacement reports
an otherwise valid route. Require exact running and paused booleans and
canonical ASCII decimal ports. The real stopped probe establishes refusal only.
The positive controlled command case must reach the comparison and return the
exact endpoint.
