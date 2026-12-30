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
- [x] Add failing tests then implement the comparison. Use actual private
  files and CmdMox to verify exact vectors and call order. Check a running
  positive, changed second observation, invalid context, unsafe file, stale
  endpoint, stopped and paused containers, independent binding disagreement,
  duplicate fields and port boundaries. Assert public error classification
  without input text, no mutation and no dependent follow-up. Include competing
  private file replacement and bounded cancellation.
- [x] Mutate the state check, second binding and endpoint comparison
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

## Focused evidence

The first focused run on 7299afb exited 2 at collection because `inspect_route`
was absent. On staged Python tree `470d0e22b9dc5045fb6617d47e488b99c3d7f87d`
both focused selections above exited 0 with 47 route and 77 regression cases.
Running
`uv run --locked pytest -q tests/test_client_document.py tests/test_private_kubeconfig.py`
also exited 0 with 43 cases. Scoped Ruff, ty, Pylint, DF12, Nose and CodeScene
checks passed.

The CmdMox controls cleared the environment before interception and checked
three ordered argument vectors for both consumer names. The replacement test
swapped the private file after reading its bytes and confirmed selection used
the first document exactly once. These tests use inert private files and
controlled engine responses.

In an isolated export, accepting a stopped node, ignoring the observed binding
and accepting any valid endpoint each broke the expected refusal in
`test_changed`. Independently ignoring the container ID, config ID or duplicate
JSON fields also broke that assertion. All six mutations exited 1. Restoring
the source passed all 47 cases. Installed and real host checks remain separate.

### Installed and stopped-container qualification

The export of tree `470d0e22b9dc5045fb6617d47e488b99c3d7f87d` produced package
tree `570e5fa6ab6e2615d13fbdd95b73b53713bf3912` and wheel
`0f6b7c5456075110a6f3f958ee7af63dcd2a95bf670e5e0f6a146675dbfc8739`. All 126
members matched. The isolated CPython 3.14.7 installation passed 47 route and
77 regression cases with no skips.

The exact worker environment inspected stopped container
`4eac90169e90c4774b11560685054111b5b4652c8848c2d0a76cc803d504ff79` created as
above with the #96 node config. Both singleton mappings for TCP 6443 matched
the inert private fixture at `127.0.0.1:38551`. Running and paused were both
false. Each of two calls reached fresh container, image and route reads and
raised `TargetMismatchError`. Changing only the running bit in memory admitted
the exact endpoint in the parser control. This establishes refusal only. The
container never started. Removal by full ID with volumes succeeded, the
existence check exited 1 and the unchanged private file was removed. Receipt
SHA-256 `a75e6976eb298bd0321c8a0f78ac1cdbfc4d1345b096af3c3b9fe642f275364b`.

### Integrate the parent alias repair

Checkpoint `18287fa` passed all nine gates with 2,805 tests and 11 snapshots on
index tree `956ba1dc`. Integrate #96 at `609e174` before publishing the route
increment for review. The combined tree `4c2b9c7e` includes the stricter
repository name grammar. Repeat the nine gates, installed checks and stopped
container experiment. Confirm that reaching the route comparison still requires
a valid repository pin.

The combined installed wheel from `4c2b9c7e` had SHA-256
`511c9a57f45a49246965d5ea8bb0b7d14f45858fa60d998e670ed6ecbfc34597`. All 126
members matched. CPython 3.14.7 passed 47 route and 101 regression cases
without skips. Both real observations refused the stopped container despite
matching bindings at port 42317. The container and inert private file were
removed. Receipt SHA-256
`387f4178162496ac16194874b5c5022aa595c6668bb62a22fda114de9cb555a3`.

Eight gates passed on `922a1f38`. The suite passed 2,825 cases and failed four.
Installed protocol and systemd receipt tests timed out. Keyword order exceeded
its deadline and the submission sequence test reported inconsistent draws after
a timeout. Recheck all four with the original limits and repeat the gates.

The refreshed parent is `6e9657e`. Only documentation changed.

The suite on `64d22ffb` passed 2,829 tests and 11 snapshots after an automation
interruption. Formatting moved the parent reference to a line that Markdown
lint interpreted as a heading. Reword it and rerun the documentation gates
before the checkpoint.

### Integrate the shared capture and identity policy

The merge of `edbbd04` into `43673ca` keeps the closed projection mapping
inside the command factory. All three invocations use the same bounded
transport with fresh worker and executable checks. The route comparison retains
the attributed facts for later checks in the same observation. The first
resolution lost the typed cause of the last command refusal. The new refusal
test failed before preserving that cause and then passed.

The route selection passed 48 tests. On Python tree
`5fc531b09360f35c45d6049eb7f2f7af87f6f87c`, skipping the final executable
check, ignoring the observed binding or dropping the refusal cause each failed
a separate control. Restoring the source passed 196 tests in an isolated export
with the following selection.

```sh
python -m pytest -q tests/test_node*.py tests/test_bootstrap.py \
  tests/test_client_document.py tests/test_private_kubeconfig.py
```

Scoped Ruff, ty, Pylint, DF12, Nose and CodeScene checks passed.

All nine gates above exited zero on tree
`161c6202fc4a780d4c160c6e81989ff2b6177c94`. With one worker the suite passed
2,840 tests and 11 snapshots. The CPython 3.14.7 wheel had SHA-256
`71a2e359be7483cd3e0ea70055de50beb86e1358a609471524db16f139ff532a`. All 128
installed package files matched the wheel and archive. The installed selection
passed 48 route and 201 regression cases without skips.

The installed probe refused the stopped container twice despite matching
loopback bindings on port 37503. The private fixture stayed unchanged. Removal
of the fixture, container and volumes was verified. The backend identity was
controlled. No live readiness or application deployment was established. The
receipt has SHA-256
`7733a0abd8c586b2a54ab1a967a6097937c1e2e4681cb6933d9fb3c95ccf5e46`.

### Retain facts and interrupt the final route command

Integrate parent `05c2a16` into `7f2513d`. Return the exact endpoint together
with the attributed `NodeFacts` from `inspect_route`. The internal
`_verified_route` still takes the selected endpoint and returns facts for the
independent certificate check. No command output or schema changes.

Both consumer vectors failed against the previous endpoint-only result. A
controlled executable now serves the first two projections and blocks on the
route projection. The tests observe its live process through the shared Cuprum
transport and check it has exited after either cancellation or the five-second
deadline. Cancellation must propagate within two seconds. The outer nine-second
limit covers all three commands.

In a private export, shortening the deadline to half a second failed
`test_in_flight[deadline]`. Delaying cancellation by three seconds failed
`test_in_flight[cancel]`. Both exited 1. Restoring the source passed the 202
cases in the node and selector command above, including the 50 route cases.
Scoped Ruff, ty and Python 3.14 Pylint passed. CodeScene scored both changed
Python files 10.00. Repeat the full gates and installed qualification for this
candidate. The controlled child establishes transport behaviour only.

### 30 December 2026 recovery

Recovered the interrupted merge with #96 at `05c2a16`. The two outstanding
assessment findings concern preserving attributed facts and observing actual
child exit. The staged repair addresses both. The installed qualification
receipt for tree `da55bc74196c2f9a2c5b6cdabf205aea72dc5ae4` records SHA-256
`29a8c28d7d85fd9bea09a9dd46971d4d92685d1c858cef8edc32c52fb50f2d6a` for the
wheel. The 128 installed members matched. The route and regression selections
passed 50 and 205 tests respectively. Two observations refused a stopped node
on loopback port 34203. The private fixture and owned stopped container were
removed and absence was verified. The backend was controlled. This is no live
readiness claim.

Only Markdown wrapping and this receipt changed after that qualification. The
source, tests and lock match that tree. Repeat the full gates on the reconciled
merge before publishing and renew the assessment against its new base and head.
