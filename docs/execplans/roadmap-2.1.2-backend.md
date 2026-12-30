# Bind a worker observation to the local Podman store (2.1.2)

Status: Approved for implementation under delegated roadmap authority.

## Purpose and scope

Start branch `roadmap-2.1.2-backend` at the private marker candidate
`50bec9fe8a0f87c7a84566322e031d30fa974e0c`. This branch supplies the
[creation plan](roadmap-2.1.2.md) with one independently observed
`bootstrap.Backend` value. Tasks 1.2.1 and 2.1.1 remain prerequisites for
creation. Neither this increment nor the open parent proves them.

Follow
[design sections 8.1 to 8.3](../khufu-design.md#82-kind-on-rootless-podman).
Both Episodic and Ghillie must refuse a changed local engine even if a
container name and endpoint still match. Leave doctor non-activating. Keep
dispatch, ownership, readiness writes, manifest provenance and authenticated
marker comparison separate. Add no provider interface.

## Evidence and invariants

On 29 December 2026 three warm local worker probes returned identical
projections with no stderr. Both default directories were canonical,
worker-owned and mode 0700 with stable device and inode. The driver was
overlay. The fixed argument after `--format` is one string.

```sh
projection='[{{.Host.Security.Rootless}},{{json .Store.GraphRoot}},{{json .Store.RunRoot}},{{json .Store.GraphDriverName}}]'
podman --remote=false info --format "$projection"
```

A sample consists of a verified worker, the local tool selection, default graph
and run directories and an engine projection. Accept only if the preconditions
still hold after capture and the independent projections agree. Equal
observations do not prove uninterrupted ownership. Require the caller to retain
the environment lock and repeat before each effect.

Use distinct versioned canonical encodings and SHA-256 for the storage and
connection fields. Bind storage to worker UID, canonical graph path, device,
inode and qualified driver. Bind the connection to the same UID, explicit local
selection, canonical run path and its device and inode. Reject changed runtime
directories after logout or reboot until reconciliation. Compare selected tools
across the sample. Tool upgrades require fresh validation. Never use directory
timestamps or unrelated tool metadata as durable identifiers. Equality is
evidence about these inputs only. No solver or native extension is needed.

## Milestones and acceptance

- [x] Reuse the worker environment, tool identities, local engine admission,
  default storage and active store checks. Require positive evidence before and
  after capture. Refuse missing, redirected, foreign or non-private
  directories. Keep filesystem and command effects in adapters. Reuse the
  bounded command transport on the integrated route parent.
- [x] Test strict decoding of exactly four typed fields and comparison with
  independently selected paths. Reject malformed, oversized, duplicate or extra
  data, stderr, timeout, nonzero exit and unexpected driver. Preserve
  cancellation. Expose bounded refusals without engine output or paths. Use
  CmdMox for argv, environment and zero-command refusal. Use pytest-bdd for
  both consumer names and Hypothesis for changed fields and stable encodings.
  Check existing helpers first. Document reuse in the developer guide. Do not
  edit the roadmap checkbox.
- [ ] In private exports remove the admission, directory identity and
  projection checks separately. Each corresponding test must fail. Restore and
  run the selection below. Run the nine gates in order and repeat after
  integrating parent changes. Keep logs outside the worktree.

```sh
uv run --locked pytest -q tests/test_node_backend*.py
make fmt
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=1
make test-workflow-contracts
make audit
make markdownlint
make nixie
uv build --wheel --out-dir build/backend
```

- [ ] Install the wheel with locked dependencies in a private environment.
  Compare package bytes and rerun the selection outside the checkout. Record
  digests, counts, failures and cleanup. Compare two real warm observations
  around creation and removal of a disposable stopped container from the cached
  candidate node image. Use only its returned full ID and verify absence.
  Record the exact command and result. If warm admission fails, stop the probe
  and record the blocker. Never initialize a cold store to satisfy a test. Keep
  cold and redirected refusals separate from live rootless kind qualification.

## Recovery and review

No persisted schema or active caller changes. Revert the isolated increment if
integration fails. Preserve failure evidence, remove only owned fixtures and
report uncertain cleanup. Requalify after the parent lands. Review identified
the need to exclude mutable timestamps and recheck both default roots. The
original host observations do not cover a reboot or cluster.

### Review decisions

Derive the account from the effective non-root UID and passwd. A consistent
worker object alone cannot establish that identity. Require `local_engine`,
`default_storage` and `active_store` to return true. Test false and unknown
separately with zero commands. Compare one projection per sample against the
worker's default `$HOME/.local/share/containers/storage`,
`$XDG_RUNTIME_DIR/containers` and overlay driver. Replace a directory at the
same path with unchanged output and require refusal. Timestamp changes alone
must pass. Live integration still needs the positive 2.1.2 receipt.

Only the operator control changes the warm store. Verify the pinned cached
image before creation. Capture and validate the returned full ID before
cleanup. Compare observations before creation, after creation and after removal.

```sh
image=152b34afd8a2de5c8348a264426bc99b71058ee0e1a15eab9b30849605e4752d
id=$(podman --remote=false create --pull=never --network=none --image-volume=ignore \
  --entrypoint=/bin/true "$image")
```

If identity changes, preserve the original receipt and stop cleanup until the
original backend and full ID are verified again. On the verified backend run
`podman --remote=false rm --volumes "$id"` and require exit zero. Only exit one
from `podman --remote=false container exists "$id"` confirms absence. Never use
name matching.

### Implementation checkpoint

The adapter reuses the bounded `node_inspection._capture` and Podman catalogue
command available on parent `934d0c77`. On integration with the route transport
at `41290035`, migrate capture to `node_transport.read` with the same sink,
deadline and limit as the other node queries. Repeat qualification after that
change. No dispatcher or live consumer was enabled.

The focused selection initially failed to import the missing adapter. The first
implementation exposed six CmdMox expectations that required a command during
refusal. Setting the expected count explicitly to zero made the control enforce
the intended behaviour. All 41 tests then passed, including the two named
consumer requests over inert directories. Scoped Ruff 0.17.8 and ty 0.0.56
checks passed. CodeScene scored both Python files 10.00.

With the staged sources in a private index export, each of these changes
independently made the named pytest selection exit one.

- Removing active store admission made
  `-k 'test_preconditions and active_store'` report two unexpected commands.
- Removing directory comparison made `-k 'test_revalidation and graph'`
  accept the replacement inode (one failure).
- Omitting projection matching made `-k test_changed_projection` accept all
  five changed projections.

After restoring the original adapter the exported suite passed all 41 tests.
Full repository gates, installed qualification, the warm operator control and
real rootless kind evidence remain separate obligations.

### Lint repair

The first repository lint run flagged missing slots on `Root` and `Store`
(R9111) and a constant comparison chain in the refusal test (R9103). Added
slots to both frozen dataclasses and matched on the fault name. The scoped DF12
check passed and Nose 0.20.0 found no duplication across the two changed Python
files. Ruff, ty and all 41 focused tests passed again. The repository gates
still require a fresh run on this repair.

### 30 December 2026 verification

The full Vulture gate could not recognize the aliased pytest-bdd decorator. Use
its normal name and qualify Hypothesis decorators instead. Five unrelated
worker loss cases failed during subprocess timeouts in the first full suite.
Repeat on the revised candidate without weakening the timeouts. Audit, workflow
contracts, Markdown and diagram checks passed on the first attempt.

### Installed qualification on 30 December 2026

All nine gates passed on tree `e11d7473c3fb5d3f26aff0b431794050534a3c50`. The
focused recovery run still missed one process boundary, but the subsequent full
suite passed all 2,912 tests with the original deadlines. The wheel built from
that tree had SHA-256
`42be26e349dcc54795bcf6fa68300ce176a04f7c6c940bd9937d68ed47d916c8`. Outside the
checkout on CPython 3.14.7 with locked dependencies, the installed adapter
matched the source bytes and all 41 backend tests passed.

The operator control above returned stopped container
`430bdb8eaaeb41f683812721738e1af191368b9871a227a58e24c0f1d1231ae8`. The
installed observation agreed for Episodic and Ghillie requests before, during
and after the control. Removal exited zero and the exact container existence
check exited one. No cluster or application ran. Integration still requires
migrating the capture transport and repeating these checks.

### Integrate marker transport on 30 December 2026

Merging parent 9052593 exposed four failing query cases. The new capture
function requires an account, platform and deferred command builder. Reuse its
bounded transport so validation precedes command construction. All 42 focused
tests passed. In an isolated export, omitting the platform comparison failed
with the explicit premature command assertion. Repeat the wheel control and
repository gates against this integration before publishing it.
