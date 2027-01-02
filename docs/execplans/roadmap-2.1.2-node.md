# Inspect the exact created node and its image (2.1.2)

Status: Installed inspection and local and hosted checks passed on `7c43cf6`.
Live acceptance and qualification after the parent lands remain open.

## Purpose and context

Supply the first concrete Podman reads for the inspection callable in
`creation_window.Evidence`. A successful journal window still needs two fresh,
independent observations. A name, tag, or matching first digest cannot connect
an environment to the actual node. Both Episodic and Ghillie must use the same
path.

Branch `roadmap-2.1.2-node` starts at #92
`6f6e1ac3ffb9486fd04e7886952846feddf09f86` including #89 and #80. These are
unmerged candidates. See
[design §8.2](../khufu-design.md#82-kind-on-rootless-podman), §8.3, the
[creation plan](roadmap-2.1.2.md) and the [target plan](roadmap-2.1.3.md). Live
acceptance requires 1.2.1 and 2.1.1. The dedicated host still lacks IPv4
forwarding. Keep both tasks open.

## Invariants and scope

Given a validated frozen creation request and the full lowercase container ID
attributed by the worker, inspect exactly that ID on local rootless Podman.
Compare the returned ID before issuing an image command. Use only the validated
full config ID for image inspection. Require the exact same config ID and
membership of the frozen repository pin regardless of order. Never accept a
digest for another repository. Reject wrong platform, truncated, ambiguous,
malformed, missing, or excessive responses.

Use fixed Cuprum vectors, worker environment, and bounded streams. Project only
public fields with fixed templates. No ambient connection, fallback, raw
inspect logs, credential fields, installation dependency, or new port. Use a
private typed observation of those facts only. Keep the Podman reported digest
distinct from the platform manifest. Do not construct a complete bootstrap
observation, grant readiness, start a node, dispatch commands to Kubernetes, or
mutate a consumer. Backend, mapped port, CA, and both namespace reads remain
required before live use.

Allow up to 700 net Python lines, eight non-plan files, and 50 guide lines. Use
pure comparison where reusable. Check existing builders, captures, and
validators before adding code. Keep modules below 400 lines.

## Evidence and risk

On 29 December 2026 a temporary stopped container created without a pull,
network, or process from the cached kind image reported the following config ID
and image digest. The image reported the same digest, second in its repository
digest list. A separate local raw manifest measurement returned the first
digest and the same config ID.

```text
152b34afd8a2de5c8348a264426bc99b71058ee0e1a15eab9b30849605e4752d
sha256:3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5
sha256:21c46cf61fd45873f89e6a1bfcba4b7904dffa84c2bec88aeeca9a0409af4725
```

The exact created container
`ad071aef58553fc384c652d4b08e868b7d6a0498de9dd838a13a14de2c9b2be0` was removed
with its volumes and the existence check returned 1. This is a storage
observation only. Do not infer platform provenance from ordering or introduce
the independent measurement tool into Khufu.

## Milestones and acceptance

- [x] Reconcile the command catalogue, worker policy, inspection contract,
  and evidence above. Review the exact candidate and freeze the plan.
- [x] Add failing tests, then implement the typed adapter. Exercise CmdMox
  argv, environment, refusal before follow-up, stderr, exit, timeout,
  cancellation, bounded capture, and malformed output. Test pin order, aliases,
  and full identifier boundaries. A repeated inspection must issue fresh reads.
  Verify a replacement between reads cannot be mistaken for the original.
  Remove identity and membership checks separately and require the
  corresponding assertions to fail.
- [x] Verify installed module bytes in an isolated locked CPython 3.14
  environment. Repeat the focused cases there and exercise the real local
  adapter with a dedicated disposable stopped container, preserving the
  distinction from a running authorized node. Record candidate, image,
  assertions, and teardown. Document reuse and verify all gates.

```sh
uv run --locked pytest -q tests/test_node_inspection*.py
uv run --locked pytest -q tests/test_bootstrap.py tests/test_target_handover.py
uv build --wheel --out-dir build/node
make fmt && make check-fmt && make typecheck && make lint
PYTEST_XDIST_WORKERS=1 make test && make test-workflow-contracts
make audit && make markdownlint && make nixie
```

## Recovery and rollback

On uncertainty return the existing bounded refusal and perform no dependent
read. Preserve cancellation. If a probe fails, remove only its captured
container ID and owned volumes and verify absence. Never prune shared storage.
Revert this increment as one unit. Repeat installed and hosted qualification
when the predecessors land.

## Progress and retrospective

The parent verifies journal attribution before calling its injected inspection
twice. This increment supplies only the node and image reads. The full
inspector and live host qualification remain open.

## Review decisions

Take the full ID from the caller's existing `Origin.created_container`. The
journal window confirms an expected ID. It cannot discover one. The production
origin acquisition and backend recheck remain prerequisites to composing this
callable. Do not select by name, list order, or tag. Reuse the worker policy
and fixed executable catalogue with these vectors.

```text
podman --remote=false container inspect --format CONTAINER_FORMAT FULL_ID
podman --remote=false image inspect --format IMAGE_FORMAT CONFIG_ID
```

Project only container ID, image config ID, and ImageDigest from the first
read. Project image ID, Digest, OS, architecture, and the JSON repository
digest list from the second. Bound each stdout to 16 KiB, refuse any stderr,
enforce a five-second deadline per read, and reject extra records. Check the
platform against the verified packaged platform pin used by `freeze`. Require
both reported digests to agree separately from repository membership. Test
disagreement with equal config IDs. Return a private immutable record
containing container ID, config ID, reported digest, platform, and verified
repository pin. Do not fill `bootstrap.Image.manifest` with the reported
digest. The raw platform digest requires independent qualification. A second
observation can expose replacement between reads. Keep the pre-dispatch
verification even after two matching reads.

## Adapter verification

The first focused run on 873a593 exited 2 at collection because the adapter was
absent. CmdMox initially reused a single command double for both calls. The
test now clears the environment before interception, supplies ordered
responses, and checks every observed argument vector. On staged Python tree
`9eba76e39a80d3c8e4046f2c9e80bb0ceb442f56`, both focused pytest commands above
exited 0 with 44 and 33 cases respectively. Scoped Ruff, ty, Pylint, DF12, and
Nose checks passed. The two consumer names exercise the packaged candidate in
isolation. Their application builds remain unqualified here.

In a separate export, removing the container comparison permitted a dependent
read. Removing repository membership accepted a different repository and an
empty list. Ignoring the config ID or the reported digest independently
accepted a mismatch. Removing the size check accepted 16,385 bytes. Removing
the worker policy check tried to proceed after a connection override. Each
mutation exited 1. Restoring the tree passed all 44 cases. These checks cover
only the two Podman projections. The installed and host evidence belongs to the
next milestone.

### Installed operator evidence

On tree `9eba76e39a80d3c8e4046f2c9e80bb0ceb442f56`, package
`88e7bd5beba81625ec54c4b61dd698c7706cb5f2`, the locked CPython 3.14.7 wheel
SHA-256 was `e579fb9c674a531a96b96d668c4d16031d6197e15bc7f1918c263fbdeedcd66b`.
All 126 members matched. The installed node suite passed 44 cases and bootstrap
and handover passed 33 more without skips. The exact worker environment ran two
fresh pairs of local rootless reads against
`fab89b00e2df442072e8b14b4c49758f78e2cb74bd22b286417efb62285dfc65`.

Create a disposable container using the config ID above and retain the full
returned ID. Never start it. Use the installed adapter twice with that ID, a
controlled origin and `candidate("preview")`. Check both vectors on each call
and compare the five returned fields against the exact container, config,
reported digest, platform, and repository pin above.

```sh
podman --remote=false create --network=none --pull=never --entrypoint=/bin/true "$config"
podman --remote=false rm -v "$cid"
podman --remote=false container exists "$cid"
```

All fields matched. Removal succeeded, the existence check returned 1, and
another inspection raised `TargetMismatchError` without an image read. The CID
file had already gone. Teardown verified absence. The receipt digest is
`4c961191cbc8d79e2cca1eaa9201eff25f21f795cda5ebdcedade495a1d29f72`. This
controlled origin supplies no backend attestation or readiness.

### Integrated candidate verification

The following sequential commands each exited 0 on the candidate with index tree
`307555ec96d1c808135341e829db93b57bc5ff7e`. The test suite passed 2,758 cases
and eleven snapshots with one worker.

```sh
make fmt
make check-fmt
make typecheck
make lint
PYTEST_XDIST_WORKERS=1 make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

Formatting affected only documentation. The published tree was
`26703ccea7a0300ccbe738f29bdba04325a1f2f8` at
`7c43cf60e7b039c7f56bb24f88c03f89dcd3fb66`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52565633634) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52565633538)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.

### Repository alias review 8192870127

The
[pinned Podman grammar](https://github.com/containers/podman/blob/v5.8.2/vendor/go.podman.io/image/v5/docker/reference/regexp.go)
permits mixed-case registry labels and lowercase paths with one dot, one or
two underscores, or one or more dashes between alphanumeric components. The
[name length limit](https://github.com/containers/podman/blob/v5.8.2/vendor/go.podman.io/image/v5/docker/reference/reference.go)
is 255 bytes. Match these rules for repository names in the bounded SHA-256
projection. Keep the existing canonical digest restriction. Require the exact
frozen repository pin independently of any alias. Do not normalize case or
broaden the set of accepted image identities.

Allow up to 100 extra net Python lines for the parser and tests. Run the node
suite before and after repair. Vary registry case and port, domain labels,
repeated separators, mixed-case paths, name lengths 255 and 256, and the
position of an unrelated alias. A malformed alias must reject even alongside a
valid pin. A valid alias must not substitute for the expected pin. Keep pattern
repetition unambiguous. Restore the former parser and require failures for both
acceptance and rejection. Repeat installed checks, local operator probe, and
all nine gates above. Withhold publication on a changed identity or refusal
regression.

The previous grammar failed 16 of 24 alias cases. The new tests place a valid
unrelated alias before and after the pin. They also verify that changing only
the expected registry's case removes the exact match. The corrected
implementation passed 68 node cases. Restoring the old parser in an isolated
export failed the same 16 controls, including the mixed-case registry and
repeated-dot path. Restoring the new parser passed all 24.

The isolated export of `27fafcc4b0439725a2353e8564d1cb2f4504d2b3` produced
wheel SHA-256
`8c42b16b6d5417c1dcfb4b84d20085e80b201239d6169695f11eddb631b576f7`. All 126
members matched, 68 node and 33 bootstrap and handover tests passed without
skips. The operator procedure above inspected
`65dedaa9795d636637d2766e7ee9f8a02cd7a3f3284499de9bed27bfbfa092e3` twice,
matched all five fields, removed the stopped container, and verified absence.
The removed ID failed without an image lookup. Receipt SHA-256
`05adb70b495bf6fca2ffb827759d2a74a3695d07d497394df8354c476e1d45ad`.

### Repository alias verification

The following sequential commands each exited 0 on the candidate with index tree
`a57f3803d3c9cde2739f3eca69ee8c83d72991ba`. The test suite passed 2,782 cases
and 11 snapshots with one worker.

```sh
make fmt
make check-fmt
make typecheck
make lint
PYTEST_XDIST_WORKERS=1 make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

Formatting affected only documentation. The published tree was
`a57f3803d3c9cde2739f3eca69ee8c83d72991ba` at
`609e174d07bd9c4941dc119df7fec27682cfcb57`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52570964675) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52570964813)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.

### Review follow-up on repository pins and inspection policy

The saved pre-merge report for `609e174` identifies a missing regression.
Splitting on the last colon preserves the port in `registry:5000/node:v1` but
loses it in the documented untagged `registry:5000/node` case. Test both
against an isolated packaged candidate and split the tag only in the last path
component. Do not relax the packaged identity check. Document platform lookup
failure. Correct the misleading 9,000 byte transport case and retain the exact
16,384 byte boundary test.

- [x] Add failing examples, then repair the tag derivation. Generate valid
  registry, port, and path components with Hypothesis. Independently check pin
  inclusion at varying positions, omission, duplicates, and malformed
  neighbours. Prove a wrong derivation and a weakened comparison fail.
- [x] Commit that repair before the separate refactor. Separate bounded
  Podman transport, projection decoding, and pure identity agreement. Share
  domain policy with bootstrap where the evidence is equivalent. Keep reported
  digest distinct from manifest provenance. Preserve exact worker revalidation
  per effect. Inject dependencies only at a private boundary assembled by the
  production adapter. Avoid a provider switch or public test hook. Replace
  empty failure sentinels with explicit refusal while retaining bounded
  diagnostics, cancellation, and the public mismatch type.
- [x] Repeat focused and installed checks, stopped-container verification, and
  all nine gates for each commit. Keep both consumer names and the original
  argv contract. Revert any increment that admits a stale observation or
  weakens revalidation.
- [ ] Requalify the route and CA children against the new
  boundary before requesting their reviews.

```sh
uv run --locked pytest -q tests/test_node_inspection.py tests/test_bootstrap.py
uv run --locked pytest -q -k 'node or bootstrap or handover'
```

Keep `inspect_node(request, origin)` and `NodeFacts` stable. Assemble a private
reader using a fresh worker lookup before each invocation. Test that changing
the worker on the second lookup prevents image inspection. Use closed failure
reasons without exposing command results or ambient values. Retain the
five-second bound at composition. Keep Podman syntax in the adapter and share
the exact identity decision in the domain. Use a separate property test module
to respect the 400 line limit. Check generated valid and near-miss names
against an independent component oracle. Include a valid image with padding
over the limit, so an overflow cannot pass solely because parsing failed.

### Repository port repair evidence

With the original domain module from `906ab46` in a private export, the
untagged example and generated component property failed. The tagged control
passed. Python tree `5ca2e2182aa05b2bd2ef2676297287b868a74ffe` strips a tag
only within the last component. The generator constructs valid names from
independent components and introduces invalid separators by construction.

Four separate mutations in that export failed. Removing pin membership or
uniqueness broke the exact membership property. Bypassing grammar checks
accepted a malformed neighbour. Raising both sink and acceptance limits to
32,768 bytes admitted the valid 16,385 byte image in the transport test. After
restoring the implementation, the following command passed 101 tests.

```sh
.venv/bin/python -m pytest -q tests/test_node_inspection*.py tests/test_bootstrap.py
```

The isolated wheel of tree `5ca2e2182aa05b2bd2ef2676297287b868a74ffe` had
SHA-256 `fe3be29ffb05564470018de30eff02dc82a5f3a2a9de5485c8251c2eccf5aded`. All
126 members matched. CPython 3.14.7 passed 74 node and 33 regression cases
without skips. The gated tree adds only plan evidence to this export. Two fresh
rootless inspections of the stopped container matched all five fields. Removal
and absence were verified. Looking up the removed ID failed before image
inspection. Backend identity remained controlled. Receipt SHA-256
`60337afd253f6784d3721f898f3e7feb0903e35eca6135a0dc4014c7ef84989f`.

On `a8714ed7`, eight gates passed. The first suite run missed the expected
system manager invocation in the doctor test. Three consecutive isolated runs
passed all three invocation cases. The full one-worker replay passed 2,788
tests and 11 snapshots unchanged. The original cause remains unconfirmed.
Repeat these checks after the separate inspection refactor.

### Inspection policy refactor evidence

The four independent domain cases initially failed on the missing projection
type. The new `bootstrap.InspectedImage` and `require_image` separate observed
digest agreement from later manifest checks. The command factory obtains a
fresh worker on every invocation, including the second image read. The
transport accepts the factory, deadline, limit, and sink constructor. Its fixed
refusal categories preserve the public target mismatch diagnostic.

Python tree `f37d89327a08962fcbd178f44d2d4d35efea05a3` passed 178 cases with
`.venv/bin/python -m pytest -q -k 'node or bootstrap or handover'`. Scoped
Ruff, ty, Pylint, DF12, and the CodeScene delta passed. Separately removing
config, digest, platform, or pin agreement in disposable exports failed the
corresponding domain test. Reporting stderr as a process status failed the
transport test. Installed and operator evidence remain separate.

### Shared capture correction

The lint gate on `cfc8e24c` found duplicate execution setup in the journal and
node readers. Extract `creation_window.run_bounded` for the shared Cuprum
context and child execution. Keep caller-selected sinks, deadlines, and
distinct refusal handling. On `60ed5564083ca1171a1c2523cc7698cc29a4fac3`, Nose
0.20.0 reported no duplicate family. Ruff, ty, Pylint, DF12, and the CodeScene
delta passed. The following selection passed 152 cases.

```sh
.venv/bin/python -m pytest -q tests/test_node*.py tests/test_bootstrap.py tests/test_creation_window.py
```

The installed wheel of `5af7397bb6218835038aba8fc5a393342a952410` had SHA-256
`2b2002b3c0ebffad12a932f10a2a24e43438ac5d17bd1e93a9aa66e9a99eb9bf`. All 128
members matched. CPython 3.14.7 passed 158 cases without skips, including four
domain policy and 47 creation-window cases. Two independent inspections of the
stopped container matched all five public fields. Removal and absence were
verified. The removed ID failed before image inspection. Backend identity
remained controlled. Receipt SHA-256
`7bc1530d6a43c43572426b30969623d796ee4b09367d1dce147f6f23f9c0e1d8`.

All nine gates passed on that tree. The one-worker suite passed 2,792 tests and
11 snapshots. Repeat qualification after the parent lands.

### Worker and replacement review evidence

Against `6f6e1ac`, `edbbd04` used 874 net Python lines, 12 non-plan files, and
49 guide lines. This follow-up uses 891 net Python lines, 12 non-plan files,
and 50 guide lines by `git diff --cached --numstat 6f6e1ac`. That is 191 lines
over the initial 700 and 91 over the amended 800, four files over eight, and at
the guide limit. The separate projection, transport, and policy tests and the
shared bounded runner expanded the original scope. Under the delegated planning
authority, revise the estimate to 891 net Python lines and 12 non-plan files
for these changes. Keeping transport and projection separate avoids a second
runner and keeps the larger test module below 400 lines. Retain the guide
limit. No runtime changes are included in this follow-up.

Run the following selection before and after the new controls.

```sh
.venv/bin/python -m pytest -q tests/test_node*.py tests/test_bootstrap.py \
  tests/test_creation_window.py tests/test_target_handover.py
```

The selection passed 158 cases before and 162 after on Python tree
`3d360f6dacdad25f9a54c8f9a5285367e2eafcc4`. Removing only the platform
comparison allowed both mismatches to succeed. The final control provides valid
responses for both commands, avoiding the initial mock exhaustion. Replacing
the container ID with the environment name failed four cases. Restoring the
adapter passed all seven targeted cases. Both consumer names exercise renewed
full-ID reads. A retained image can still resolve after container removal. The
next observation refuses a missing or substituted container before reading its
image. Ruff, ty, and scoped CodeScene passed.

The isolated CPython 3.14.7 wheel SHA-256 was
`2b2002b3c0ebffad12a932f10a2a24e43438ac5d17bd1e93a9aa66e9a99eb9bf`. All 128
members matched and 162 installed cases passed without skips. Two rootless
inspections of stopped container
`34b7dfb3bd45fbf388976b53de98837651c754fd6e91302dc4f3f80a8c5d0bf2` matched all
five fields. Removal with volumes succeeded and the existence check exited 1.
The next read refused before image inspection. Receipt SHA-256
`348d9fc7476a0a5379fa1b418a310bacb9bc8d6f5e3ceb1db2e52867b5770878`. Backend
evidence was controlled. Full gates, hosted checks, and landed qualification
remain separate.

All nine gates passed on `7de62e31` with one worker, 2,796 tests and 11
snapshots. The formatted guides add 50 lines against `6f6e1ac`. Repeat
verification after the predecessor lands.

### Formal review 6589300282

The review of `05c2a160` found that a launched worker could not pass
`check_worker`, because systemd adds variables that the strict environment
check refused. The repair is in the #80 layer at `4ceee34c`. The launcher and
the check now use one environment policy, and a real transient user service
passed it.

Decisions from this review:

- Pass the effects through `node_host.Host` in place of the separate factories.
  A controlled host can then change the account, platform, or tools at either
  read and supply a shorter deadline for a real child.
- Move `ByteSink` and `run_bounded` from `creation_window` to `bounded`,
  because the journal and node adapters both use them.
- Chain each refusal to its original error.
- Record the image-reported digest decision and the inspection boundary in
  [design §8.3](../khufu-design.md#83-kubeconfig-and-target-identity). The
  reported digest is not provenance for a platform manifest.
- Publish no event from this adapter. No production code calls `inspect_node`.
  The caller that composes it must publish one redacted event with the
  operation name, the fixed refusal category, and the read that failed, and
  must test it. The error does not yet identify the read, and a refusal before
  the first read has no cause. The composing change must add that information.

| Check                                               | How it runs                             |
| --------------------------------------------------- | --------------------------------------- |
| Exact argv, both consumer names, and refusals       | Automated, with a mocked `podman`       |
| Worker, platform, or tool change before either read | Automated, with a controlled `Host`     |
| Deadline on a stalled child                         | Automated, with a real Python process   |
| Installed adapter against a stopped container       | Manual, in the operator procedure above |
| Running node in an authorized cluster               | Manual, blocked on host qualification   |

The refactor changes the Python and guide line counts recorded above. Measure
them again when the parents land. Repeat the installed and operator checks on
the landed stack. Roadmap task 2.1.2 stays open.
