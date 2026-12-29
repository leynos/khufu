# Developer guide

This guide explains the contributor workflow for the generated project and the
architecture conventions for Khufu itself.

## Local workflow

The public entrypoint for formatting, linting, typechecking, tests, and
spelling is `make all`. Narrower Make targets may be invoked when investigating
a specific failure, and changes should be reconciled with the aggregate gate
before being considered complete.

`make lint` checks tracked and untracked Python sources discovered by Git,
including sources under hidden action directories. It runs Ruff 0.17.8,
Interrogate for 100% docstring coverage, Pylint, the DF12 Python lint plugin,
Ambrleaks on `tests/`, the strict Skylos gate and Vulture on test helpers, the
shared Nose duplication gate, and workflow/action validation. Pylint's base
sweep runs on PyPy 3.12 when the selected Python baseline is exactly 3.12; for
a newer baseline it runs on CPython at that baseline. The baseline is the
selected `python_version`, with 3.12 as the minimum supported version. The DF12
Python Lints v0.4.0, Ambrleaks, Skylos, Vulture, and duplication tools run as
isolated tools on Python 3.14.

With default Git source discovery, `fmt`, `check-fmt`, `lint-python`, and
`typecheck` stop with a diagnostic before running tools if Git or repository
metadata is unavailable. GNU Make 4.2 or newer captures one Git result and
checks its `.SHELLSTATUS` immediately; the tools share that captured source
list. `help` and `build` do not depend on source discovery; initialize the
generated project with `git init` before its first quality-gate run.

Rust-enabled projects declare only the PyO3 module initializer as a runtime
entrypoint. The native import tests exercise that boundary, and unused sibling
functions remain blocking.

`make typecheck` runs `ty`, pinned at `0.0.56`: unpinned installations broke
repositories when ty 0.0.56 landed. Bump the pin deliberately — update the
version and fix any new diagnostics in the same pull request.

Ruff and `ty` run from isolated tools on Python 3.14; their versions are pinned
to Ruff 0.17.8 and `ty` 0.0.56. `make check-fmt` and `make fmt` also check or
apply Markdown table formatting with mdtablefix 0.6.1.

`make lint-actions` validates YAML under `.github/` with yamllint 1.38.0,
workflow syntax with actionlint, composite actions with action-validator, and
shell scripts with shellcheck. `make markdownlint` runs markdownlint-cli2 and
the spelling gate. Spelling uses `typos-config-builder` with scope `all`.

Run `make audit` as the dependency vulnerability gate. It runs `pip-audit` for
Python dependencies, and Rust-enabled projects also run `cargo audit` from the
`rust_extension` crate directory.

## Khufu architecture and toolchain

Khufu implements the command registry and the protocol for rendering operation
outcomes. The [Khufu design](khufu-design.md) describes the complete system.
Check the [roadmap](roadmap.md) and the operation's application service before
relying on a command listed in generated help.

### Runtime and dependencies

Khufu targets ordinary CPython 3.14 and uses `uv` for environment and lockfile
management. The planned dependency stack is Cyclopts for command parsing,
cuprum as the sole external-command execution boundary, femtologging behind a
narrow logging adapter, and espressoTUI (imported as `espresso`) for the
optional inspector (design §5.3). The lockfile pins exact versions and
distribution hashes; minimum-version metadata does not establish compatibility
(design §5.4). Do not introduce an alternative cluster engine, command runner,
or logging facade; drift between those seams is the problem Khufu exists to
remove.

The `khufu-cli` distribution provides the `khufu` import package.
[ADR 0001](adrs/adr-0001-implementation-home.md) specifies the public command
name. To test the protocol independently of the installed entry point, bind an
operation to `khufu.cli.protocol.invoke` as described in
[Rendering operation outcomes](#rendering-operation-outcomes). Keep command
parsing and wire formatting at this boundary. Application services own the
operation and return its result without writing to either public stream.

### Package boundaries

The package lives at `khufu/` and follows the hexagonal layout in design §5.1:
dependencies point inward through `domain`, `application`, `ports`, and
`adapters`, with `cli`, `tui`, `schemas`, `platform`, and `skills` as
supporting packages (design §5.2). Domain code must not import terminal,
subprocess, Kubernetes-client, or logging code; adapters implement ports and
never decide application policy. The roadmap requires an import-boundary check
that enforces this rule.

All external commands go through cuprum's approved-program catalogue and typed
builders. There is no arbitrary `exec` escape hatch, and a catalogue entry for
`kubectl` is not blanket approval for every subcommand (design §5.3). Command
descriptors, CLI registration, `agent-context`, and skill examples are
generated from the same Khufu-owned descriptors, so a new command is added in
one place.

### Sources of truth

- [Khufu design](khufu-design.md) for architecture, contracts, protocol, jobs,
  suites, evidence, and verification.
- [Roadmap](roadmap.md) for delivery order and the acceptance criteria of each
  numbered task.
- [Terms of reference](terms-of-reference.md) and [context](context.md) for
  product scope and vocabulary.
- [Decision records](contents.md#decision-records) for accepted decisions;
  record a decision in the design and, when substantive, in an ADR before
  implementing it.

Keep this section current as implementation lands: when a package appears, a
dependency is added or removed, or a decision is ratified, update the design
and this guide together.

### Decision records

Accepted ADRs live in `docs/adrs/`, named `adr-nnnn-title-slug.md`. Each record
starts with `# Architectural decision record (ADR) nnnn: Title`, then
`## Status`, `## Date`, and `## Context and problem statement` in that order.
The first non-blank line of Status begins with `Proposed`, `Accepted`,
`Superseded`, or `Deprecated`; an `Accepted` status carries a parenthesized ISO
date and a summary, and the first non-blank line of Date is an ISO date.
`tests/test_decision_records_repository.py` and
`tests/test_decision_records_bdd.py` enforce these rules, and every accepted
ADR must be linked from design §18 and from the contents index.

To amend an accepted ADR, add an `Amended by ADR-nnnn (YYYY-MM-DD)` banner to
its Status section and an `## Amendments` section that preserves the original
decision. To replace it, write a new ADR that supersedes the old one and mark
the old one `Superseded`.

The substrate fitness rules in `tests/test_substrate_fitness.py` refuse a
cluster-provider plug-in surface: entry-point groups, `entry_points` API use,
plug-in libraries, provider-style parameters, and `--provider` or `--engine`
literals. Test doubles are never production extension points.

The pure grammar rules live in `tests/decision_records.py`. The truth-table
builder's `RecordSpec` and `record_text` live in
`tests/test_decision_record_rules.py`, which the behavioural module imports.
The scope analysis used by the substrate fitness rules lives in
`tests/substrate_scopes.py`; `tests/substrate_fitness.py` composes it with the
provider-surface checks.

### Test tooling

The development group pins `pytest-bdd==9.0.1` and `hypothesis==6.170.42` in
`pyproject.toml`. Use the locked development requirement `syrupy>=7.0.4` for
snapshot assertions in `tests/test_command_registry.py` against
`tests/__snapshots__/test_command_registry.ambr`. The same test module binds
`tests/features/command_registry.feature` with pytest-bdd. Run
`tests/test_registry_validation.py` for generated registry invariants.

`pythonpath = ["."]` under `[tool.pytest.ini_options]` lets the test modules
import namespace packages such as `tests.decision_records`. Hypothesis drives
the properties in `tests/test_decision_record_rules.py`; pytest-bdd binds
`tests/features/decision_records.feature` in
`tests/test_decision_records_bdd.py`. The other decision-record modules are
listed under "Decision records".

## Automation scripts

The [Scripting standards](scripting-standards.md) document provides guidance
for adding or updating helper scripts. New and updated scripts are expected to
use `Cyclopts` for command-line interfaces, `cuprum` for typed and
catalogue-bound external command execution, `pathlib` for filesystem paths, and
`cmd-mox` for tests that mock external executables.

Script changes should update the scripting guide when they introduce a new
convention, command catalogue, testing pattern, or operational expectation that
future contributors need to follow.

## GitHub Actions

The generated repository includes GitHub Actions workflows and local composite
actions under `.github/`.

- `.github/workflows/ci.yml` runs on pushes to `main` and on pull requests. It
  sets up the selected `python_version` baseline (at least 3.12), installs
  `uv`, validates the generated `Makefile` with `mbake`, installs CLI tools,
  then runs `make build`, `make check-fmt`, `make lint`, `make typecheck`,
  `make markdownlint`, and `make audit` except for Dependabot pull requests via
  `if: github.actor != 'dependabot[bot]'`. The Markdown target includes
  repository-wide spelling. CI provisions Go and Rust/Cargo toolchains for
  installing CLI tools, then delegates coverage generation to the shared
  coverage action. Rust lint and test tools are installed and
  `rust_extension/Cargo.toml` is passed to coverage only when the Rust
  extension is enabled.
- `.github/workflows/audit.yml` runs `make audit` against the default branch
  weekly as the compensating control for the Dependabot CI bypass.
- `.github/workflows/act-validation.yml` runs rendered workflow validation in a
  separate workflow. It installs `act`, checks Docker availability, and runs
  `make test WITH_ACT=1` outside the coverage path.
- `.github/workflows/release.yml` publishes wheels when a `v*.*.*` tag is
  pushed. It builds a pure Python wheel, creates a GitHub release with
  generated release notes, downloads wheel artefacts, and uploads them to the
  tag release.
- `.github/workflows/build-wheels.yml` is a reusable workflow for extension
  builds. It accepts a Python version and builds wheels across Linux, Windows,
  and macOS architectures via `.github/actions/build-wheels`.
- `.github/workflows/coverage-main.yml` is the one CodeScene publisher; see
  "CodeScene coverage publication" below.

- `.github/workflows/mutation-testing.yml` runs daily at 09:30 UTC and supports
  manual dispatch. It delegates to reusable workflows from
  `leynos/shared-actions`; stagger the generated cron schedule before adopting
  it alongside other repositories.

  The mutmut job is generated only when the minimum Python version is 3.13 or
  newer because the shared workflow helpers require Python 3.13 or newer.

- `.github/actions/build-wheels` wraps `cibuildwheel` with `uvx` and uploads
  architecture-specific wheel artefacts.
- `.github/actions/pure-python-wheel` builds a pure Python wheel with
  `uv build --wheel` and uploads the resulting artefact.
- `.github/dependabot.yml` enables dependency update pull requests for GitHub
  Actions and Python packages. Rust-enabled projects also receive Cargo updates.

CI provisions Go 1.27 before installing Actionlint 1.7.12, whose minimum is Go
1.25; module caching is disabled because the project has no Go module. It also
provisions stable Rust/Cargo for the `mdtablefix` `cargo-binstall` installer in
both pure-Python and Rust-enabled projects. These prerequisites do not change
the selected `python_version` application baseline. In Rust-enabled projects,
the Rust lint and test cache uses the `rust_extension -> target` workspace
while retaining the tool-cache directories; Rust-specific cache configuration
and tools remain conditional on the extension.

The `CS_ACCESS_TOKEN` secret belongs in the `codescene` environment, whose
deployment policy admits `main` alone. Without it the publisher skips the
upload, writes a warning and still succeeds. If a repository- or
organization-level `CS_ACCESS_TOKEN` also exists, move it into the environment
and delete the broader copy: GitHub makes broader secrets available to
workflows outside the environment, and the publisher falls back to them when
the environment has none.

## Shared spelling configuration

Run `make spelling` to enforce en-GB-oxendict spelling. The shared
`typos-config-builder` gate regenerates `typos.toml` from the live estate
dictionary in `leynos/agent-helper-scripts` and the `typos.local.toml` overlay
on every run, then checks tracked Markdown. A word added to the shared
dictionary therefore needs no change here, and `typos.toml` must never be drift
checked in continuous integration. `typos.toml` is generated output, but it is
tracked: commit the regenerated file after a `make spelling` run changes it.
The local cache that keeps the gate usable when the authority is temporarily
unreachable is ignored by Git. Add only narrow project-specific terms and
exclusions to `typos.local.toml`; never edit generated `typos.toml` by hand.

The builder requires Python 3.14 or newer, so the Makefile passes
`--python 3.14` to `uv tool run`; keep it when the interpreter matrix changes.

Every other uv call goes through the vendored `scripts/uv_gate.py` helper
(`UV_GATE`), which `make` runs with `python3` 3.9 or newer. It finds `uv` on
`PATH` (outside `~/.lody`), uses the global uv cache and runs offline first
with at most one online attempt; there is no `UV` override. `make build` runs
`prepare`, so a stale `uv.lock` fails the build instead of being rewritten.
`scripts/uv_gate.py` is the shared-actions helper copied byte for byte: update
it by copying the canonical file, never by editing it, and it is excluded from
the Python targets and from the duplication gate. A `uv` that reports only
`Git operation failed` for a Git source missing from the cache is not retried
online by the helper: warm the cache once with `uv tool run` on that source.
The helper was verified here with uv 0.13.7, which names the offline reason for
a cold cache; an older uv needs that warm-up before the first `make` run.

## CodeScene coverage publication

Main owns CodeScene (CV-005). Nothing a pull request can start talks to
CodeScene or holds its credential.

- **Pull requests** (`.github/workflows/ci.yml`) run the tests, then measure
  coverage and ratchet it with the shared `generate-coverage` action over the
  whole tree, as it measured before the move. The report is not uploaded
  anywhere.
- **Main** (`.github/workflows/coverage-main.yml`) is the one publisher. It
  runs on each push to `main` and on manual dispatch (which must target `main`:
  the `codescene` environment, whose deployment policy admits `main` alone,
  refuses a dispatch from any other branch before the job runs). It generates
  the same coverage, writes the ratchet baseline that pull requests compare
  against, and uploads through the shared `upload-codescene-coverage` action.
  With no `CS_ACCESS_TOKEN` in the environment, the upload step is skipped and
  a separate step writes a warning, so the run still succeeds and the publisher
  works before a CodeScene project exists.
- **Known exception.** Merges made with `GITHUB_TOKEN`, such as Dependabot
  automerge, fire no push event, so they reach the publisher only through a
  later push or a manual dispatch. A manual dispatch uploads coverage but does
  not save the ratchet baseline, which the shared action writes only on a push
  to `main`; pull requests keep comparing against the older baseline until a
  later push advances it.

The `generate-coverage` selection in both workflows must match field for field
(format and interpreter), and `.github/cv005.toml` names the interpreter.

`tests/test_codescene_publisher_wiring.py` states the same invariants as
behavioural checks in this repository's own terms: the pull-request workflow
never names CodeScene, the coverage lane runs on pull requests only and
publishes no artefact, the publisher runs for `main` alone in the `codescene`
environment, the upload needs both the token check and the main ref, the token
reaches the uploader as an input rather than an environment, a missing token is
a warning and not a failure, and the contract checker is pinned to a full
commit. Each fails when its wiring is removed.

### The CV-005 contract check

`make test-workflow-contracts` runs the shared `cv005-contracts` checker
against this repository's workflows. `make all` includes it, and CI runs it.
The checker is fetched from the `leynos/shared-actions` commit named by
`CV005_CONTRACTS_REF` in the `Makefile`, so the first run needs network access.
Always pin a full 40-character commit: a fix to the contract arrives as a pin
bump, never as a local copy of the rules. The command exits 0 when every clause
holds, 1 with one `clause: message` line per violation, and 2 when the tree or
the configuration cannot be read.

## Manually recheck the Episodic preview

The [preview record](../tests/fixtures/baseline/episodic/preview.toml) pins one
run on Rocky Linux 10.2 x86_64, kernel 6.12.0-211.62.1.el10_2.x86_64, systemd
257, rootless Podman 5.8.2, kind 0.32.0, kubectl 1.36.2, Helm 4.1.1, CPython
3.14.7 and uv 0.13.2. Live replay requires cgroup v2, user scope delegation,
loopback forwards and registry access.

Start at the Khufu repository root. Set `MIGRATION` to the clean Episodic
checkout at `deployment.migration_revision` with its locked Python environment.
Use fresh exports of `application` as `SOURCE` and `comparison` as `LEGACY`.
Follow the
[manual checks](execplans/roadmap-1.2.1.md#formal-review-6522002321-and-6522002727)
to verify five inputs and run the real pricing catalogue. Missing inputs block
verification. Ordinary CI checks the record and runs creation guards against
isolated stubs. It never needs an Episodic checkout or cluster.

For live replay follow the plan and the record's ordered instructions. Create a
fresh private target, verify its authenticated identity before each mutation
and use the
[read-only observation](execplans/roadmap-1.2.1.md#live-observation) after
profile creation and again after migration. Keep only the observed status codes
and equality results. Never save tokens or response bodies. Record teardown
separately. The temporary file check proved a successful write only. The
profile list demonstrated readback and persistence across migration.

For a replay, require the temporary file to close successfully. A buffered
write can report success before a flush fails. The record tests use the
development dependency tomli-w to write altered witnesses and pass them to
`verify_preview(path)`. Keep this helper confined to evidence tests.

## Qualifying runtime wheels

Use a fresh environment and empty uv cache to check the locked runtime on Linux
with CPython 3.14. A warm cache can contain locally built wheels. Run this from
the repository root in Bash.

```bash
(
  set -eu
  mkdir -p build/.venv
  root=$(mktemp -d "$PWD/build/.venv/runtime.XXXXXXXX")
  export UV_CACHE_DIR="$root/cache" UV_PROJECT_ENVIRONMENT="$root/venv"
  export UV_PYTHON=cpython@3.14+gil
  uv sync --locked --no-dev --no-build --no-install-project
  "$root/venv/bin/python" -I -c 'import cyclopts, cuprum, femtologging, espresso'
  uv pip freeze --python "$root/venv/bin/python"
)
```

The manifest restricts Python to the 3.14 series. The uv configuration refuses
to build femtologging from source if a wheel is missing.

The imports must succeed and the installed versions must match `uv.lock`. The
espressoTUI distribution provides `espresso`. The current femtologging pin is a
PyPI beta with a CPython 3.14 Linux x86-64 wheel. This check covers the
dependency closure. Qualify the packaged Khufu application separately.

The CI job runs this cold installation before setting up Rust. It checks the
interpreter, imports and installed versions. The policy tests in
`tests/test_runtime_wheels.py` independently check the Python constraint, the
source-build restriction and the four direct pins against hashed wheels. With
an existing development environment from `make build`, run
`.venv/bin/python -m pytest -q tests/test_runtime_wheels.py` to diagnose a
failure without downloading the runtime again.

CI also repeats the cold installation in a separate environment with
`UV_PYTHON` unset to check default selection on the runner.

## Checking package boundaries

Run `make lint` to check the package layout and static import direction. For a
focused run use the following command from the repository root.

```sh
uv run --locked pytest -q tests/test_import_boundaries.py tests/test_import_boundaries_bdd.py
```

All nine packages in [the design](khufu-design.md#52-package-layout) need an
initializer. Keep the domain independent of the surrounding Khufu layers,
command execution, logging, Kubernetes clients and terminal rendering. Use
application services to coordinate effects through ports. Keep imports of
`espresso`, `curses`, `prompt_toolkit`, `pty`, `rich`, `termios`, `textual` and
`tty` inside `khufu/tui`. A machine-mode entry point importing `khufu.tui`
would load terminal code even when no inspector was requested.

The test helper `tests/import_boundaries.py` parses Python syntax without
loading the modules. It resolves relative imports from the containing package
and checks imports inside functions and conditionals. For example, an adapter
import on the first line of a domain module produces this diagnostic.

```text
khufu/domain/plan.py:1: domain imports khufu.adapters
```

Extend the rule and its examples together when adding effect libraries. Dynamic
imports and dependencies loaded transitively by third-party libraries need
separate review. The helper is for repository checks only.

Application services depend on ports, never on adapters or clients. Ports
cannot depend on their callers or implementations. Adapters cannot depend on
application services or clients. Keep the two clients separate and wire
concrete adapters outside them. The domain excludes `multiprocessing`,
`subprocess` and `pty`. It also rejects explicit imports of
`asyncio.subprocess`, `asyncio.create_subprocess_exec`,
`asyncio.create_subprocess_shell`, `concurrent.futures.process` and
`concurrent.futures.ProcessPoolExecutor`. For `os` and `posix`, the blocked
names are `fork`, `forkpty`, `popen`, `system`, `posix_spawn`, `posix_spawnp`
and the `exec` and `spawn` families with suffixes `l`, `le`, `lp`, `lpe`, `v`,
`ve`, `vp` and `vpe`. Wildcard imports from those two modules, `asyncio`,
`concurrent.futures` and `pty` are also forbidden. Other asyncio primitives
remain available. The check does not analyse attribute access at runtime.

## Constructing infrastructure probes

Use the named operations in `khufu.adapters.commands` inside the command
adapter. The private cuprum catalogue permits four programs. The constructors
limit each program to an approved operation. `podman_info()` requests JSON
engine information and `kind_version()` requests the version. Neither command
chooses a provider. Cluster queries take an explicit target.

```python
from khufu.adapters.commands import ClusterTarget, namespace_query, release_status

target = ClusterTarget("/private/preview", "kind-example")
namespace = namespace_query(target, "episodic")
status = release_status(target, "reports", "ghillie")
assert namespace.argv[-2:] == ("--context", "kind-example")
assert status.argv[-2:] == ("--kube-context", "kind-example")
```

Construction performs no process or filesystem I/O. The config path remains a
single argument even with spaces. Never concatenate a shell string or expose a
general command builder. Keep cuprum objects inside the adapter. Add one typed
constructor per new operation and assert the complete argument vector in
`tests/test_command_builders.py`. Check malformed inputs, option injection and
conflicts with the ambient kubeconfig. A validated name and absolute path alone
cannot authorize a mutation. Verify file privacy and authenticate the cluster
separately before any future mutation.

### Frozen creation inputs

The internal `khufu.domain.environment.freeze` operation binds the explicit
environment identifier to the 1.2.1 Linux amd64 candidate. Supply observed
doctor readings, the observed platform and the single control-plane Cluster
mapping. Resolve it before submission and again in the worker. Compare the
result with the committed request under the creation lock. Only the exact
candidate tool versions and topology qualify. Task 3.1.1 must requalify the
full platform lock before replacing these pins.

Persist `Creation.configuration` and `Creation.fingerprint`. The latter hashes
versioned, compact, key-sorted ASCII JSON including the candidate digest,
qualified node reference and effective configuration with loopback explicit.
Array order matters. Environment identifiers, allocated ports and observed node
identities remain separate. Matching fingerprints cannot prove ownership.

The domain module owns the canonical form. Under design §§5 and 8.2 the fixed
kind topology and qualified image determine whether plans are compatible. Both
admission and worker revalidation need the same deterministic encoding. Moving
that decision into the command adapter would make application policy depend on
an adapter. The domain reads no environment variables. Doctor's typed readings
supply observed tool versions. The adapter passes the frozen configuration
verbatim to kind and never generates a second representation.

The candidate resolves kind v0.32.0 IPv4, loopback, automatic port selection,
Pod CIDR `10.244.0.0/16`, Service CIDR `10.96.0.0/16`, default CNI and iptables
proxy mode. An explicit empty `dnsSearch` removes inherited search domains. The
assigned API port belongs to the later observed identity. See the
[kind defaults][kind-defaults], [configuration schema][kind-schema],
[Podman provisioning][kind-engine] and [node entrypoint][kind-entrypoint].

[kind-defaults]: https://github.com/kubernetes-sigs/kind/blob/v0.32.0/pkg/internal/apis/config/default.go
[kind-schema]: https://github.com/kubernetes-sigs/kind/blob/v0.32.0/pkg/apis/config/v1alpha4/types.go
[kind-engine]: https://github.com/kubernetes-sigs/kind/blob/v0.32.0/pkg/cluster/internal/providers/podman/provision.go
[kind-entrypoint]: https://github.com/kubernetes-sigs/kind/blob/v0.32.0/images/base/files/usr/local/bin/entrypoint

The private `khufu.adapters.commands.creation` adapter accepts the public
request and absolute private destination. Cuprum overlays inherited variables.
Launch the dedicated worker with the exact values derived by
`khufu.adapters.commands.worker_inputs.worker_environment(account)`. It selects
the account home and user, local runtime directory and session bus, C.UTF-8
character locale and a fixed search path of `/usr/bin` followed by the account's
`.local/bin`. Extra variables or changed values cause refusal.

The command entry point collects the account, live environment, fixed path and
platform. Before starting its pipeline the worker calls
`khufu.adapters.commands.creation_host.probe_and_revalidate` with these inputs
and the host observation function. It rejects changed settings on both sides of
that probe. Treat `WorkerPolicyError` as a refusal and `WorkerInspectionError`
as an inability to read host evidence.

Use `creation.create` as the process boundary. It resolves the actual worker
and host probe and passes both explicitly into the private command unit. The
unit revalidates the live worker mapping before and after the probe.
`creation.check_worker` remains available for standalone preflight. Never reuse
a preflight result as authorization to run a pipeline.

The adapter checks ownership, permissions and symbolic links in executable
paths and compares file identities across fresh doctor probes. This assumes the
owner and system administrator are trusted. These metadata checks cannot
exclude a same-user replacement after the last check. The adapter fixes the
provider and pipes a dedicated catalogue's `printf %s` stage into kind. This
transports bounded public JSON only. Never use this argv technique for
credentials. Both output streams are discarded. A zero status still requires
authenticated observations. Treat interruption and timeout as uncertain effects
and reconcile before retrying.

### Admission and bootstrap identity

Call `khufu.application.environment.admit` with fresh host readings before
reserving any work and again under both locks before mutation. Treat a
`Failure` as a refusal. Compare the second frozen request against the durable
one. Unknown Boolean prerequisites cannot authorize creation even when doctor
reports their raw values as observations. Missing lingering remains advisory.
The `khufu.domain.preflight.unconfirmed` check returns the first mandatory
Boolean prerequisite lacking positive evidence. Use `Report.failure_codes` for
the ordered blocking findings. Worker and foreground checks share the same
probe selection. The passive store reading must be positive even when cached
evidence suggests a ready engine. The worker may check the Podman client
version only after doctor admits it. Compare each tool pin with a fresh release
reading from the shared doctor decoder. Missing version evidence blocks
admission and revalidation. Build metadata is permitted, while a pre-release
sharing the numeric core cannot satisfy a pin.

The internal `khufu.application.creation_job.request` binds the environment
digest, frozen configuration and platform to the existing submission scope. Use
`CreationWorker.execute` after a supervised worker wins the claim. Under the
environment lock it checks the worker and submission, commits a single
deployment intent, and awaits the bound command. The ledger records a digest of
the exit status as an ambiguous observation. A missing reply leaves the
original intent unresolved. Recover through `lifecycle.resume` without
repeating the command. Neither path establishes ownership. The public command
remains unavailable pending authenticated verification and safe cleanup.

Use `khufu.adapters.creation_origin.matches_create` only for private journal
evidence from one supervised creation. Supply the expected UID, verified Podman
executable, unit, invocation and independently inspected full container ID. The
adapter compares one newline-terminated JSON object in at most 8 KiB. It
requires the selected event and process fields plus the observed journal
metadata for boot, cursor, sequence number and sequence ID, and both clocks. A
missing executable, duplicate field, unexpected payload or second event makes
the evidence unusable. Never include event contents in diagnostics.

The internal `khufu.adapters.commands.creation_window` reader uses the
supervision catalogue's fixed `journalctl` selection. In a known supervised
invocation, generate `Fences.fresh(uid, unit, invocation)`. The caller must
send the start marker and await `confirm(pair)` before any effect. Refuse
creation without an anchor. After the child exits and the caller sends the end
marker, await `observed(anchor, expected)`. This reader never sends markers or
creates a node. Worker dispatch remains disabled.

The reader filters by invocation alone and rereads inclusively from the exact
start cursor. It accepts a single matching container creation before the end
marker and checks every retained row, including later cleanup events. Markers
require matching unit, UID and invocation. The creation also requires the
approved executable. Both share the private `khufu.adapters.journal_projection`
decoder for duplicate-key refusal, journal metadata and the 8 KiB per-record
bound.

Each read has a five-second deadline. Cuprum drains into private capped sinks
with capture disabled. A reversible Latin-1 mapping counts each transport byte
once before strict UTF-8 decoding. A 65th record or a byte beyond 128 KiB
invalidates the response. Stream failure or an ambiguous window supplies no
evidence. Retained events cannot establish complete journal delivery, prior
absence, authenticated ownership or readiness. Keep the bootstrap checks and
environment lock independent of the reader.

Use `khufu.domain.bootstrap.confirm_agreement` only for fresh creation. Its
typed inputs carry public observations. The adapter must independently prove
prior absence, attribute a full container ID to the committed creation intent
and authenticate both namespace reads. Verify the private kubeconfig and its
credentials before connecting. Read the other marker through the full node ID
and node administrator context. Never construct both views from one response.

The policy checks both samples against the same local rootless owner, storage
and connection fingerprints. It requires the pinned repository digest among
those observed for the actual image config ID and separately retains the
platform manifest. It also checks the loopback route, context, node CA and
namespace UID. Only matching results yield an `Identity` for the readiness
transaction. Treat `TargetMismatchError` as a refusal and leave uncertain
effects for reconciliation. The policy itself performs no probes or writes.

### Application diagnostics

Construct `khufu.adapters.diagnostics.Diagnostics()` at the composition
boundary. The caller owns that instance and passes it through the
`khufu.ports.diagnostics.DiagnosticSink` port. Call
`khufu.application.publication.publish_diagnostic` with the original command
outcome, a `khufu.application.diagnostics.Event` and the sink. Publication calls
`khufu.application.diagnostics.serialize` before invoking the sink. Unpack the
result as `outcome, accepted`. The first item preserves the original object.
The second reports sink acceptance and is false for invalid events, rejected
writes and ordinary diagnostic exceptions. Pass known credentials separately
for removal from text and keys. The serializer removes sensitive subtrees, URLs
and known literal, percent-encoded and base64 forms before dispatch. It ignores
empty registrations, deduplicates spellings and masks longer spellings first to
avoid leaving a visible suffix. Percent escape hex digits can use either case.
Credential fields include access keys, private keys, passphrases and password
hashes. Never include raw process output or unregistered secrets in free text.
Unsupported values invalidate the observation.

Serialize access and call `close()` in a finally block. The adapter flushes,
detaches and closes its own stderr handler. A successful enqueue cannot prove
delivery. Ordinary diagnostic exceptions cannot replace command outcomes.
Interrupts still reach the caller. Keep the adapter disabled when stderr forms
part of a machine contract.

## Command descriptors

The 33 commands in [design section 9](khufu-design.md#9-command-surface) are
registered from `khufu.cli.descriptors.COMMANDS`. Use the same records for
introspection and workflow examples. The parser constructs a request without
dispatching application code. If the parser selects help instead of a command,
`parse_request` raises `khufu.cli.registry.NoOperationError`, a subclass of
`ValueError`. To inspect a smoke-plan request in a prepared development
environment, run the following command.

```sh
uv run --locked python - <<'PY'
from khufu.cli.registry import build_app, parse_request
request = parse_request(build_app(), ["plan", "create", "--app", "ghillie", "--suite", "smoke", "--json"])
assert request.command.path == ("plan", "create")
assert request.values == {"app": "ghillie", "suite": "smoke", "json": True}
PY
```

Define a shared parameter once in `khufu/cli/descriptors.py`. A command
declares its effect, required and optional arguments, submission mode and
examples. Its path determines the logical request and result schema names.
These names do not guarantee schema availability. The registry checks examples
and vocabulary before returning a Cyclopts app. A submitted job has separate
execution and observation timeouts. Neither a parsed force flag nor a
descriptor grants authority to act.

Declare the expected typed values alongside each example in the descriptor. For
instance, `example("--limit 100 --json", limit=100, json=True)` supplies the
option tokens and their separate expectations. Include only explicitly supplied
values. The registry checks command ownership, key sets, values and exact
Python types. Consumers continue to read token tuples from `Command.examples`.

Add each command to the independent effect and submission expectations in
`tests/test_command_registry.py`. Run
`uv run --locked pytest -q tests/test_command_registry.py`. Keep the syrupy
snapshot focused on stable metadata. Review snapshot changes alongside the
semantic assertions. The machine envelope and execution services are separate
roadmap tasks.

## Rendering operation outcomes

Call `khufu.cli.protocol.invoke(argv, operation, stdout=out, stderr=err)` at
the client boundary. Pass tokens without the program name. The operation
receives a generated `Request` and returns a `Success` or `Failure` from
`khufu.schemas.envelope`. Return only public data. Never print child output,
write progress directly to the result streams or include credentials in
received values. The parser drops untrusted argument text before constructing
an input error. It cannot sanitize a service's own payload.

The boundary selects a stream after encoding the complete record. An invalid
result, including a non-finite number, therefore produces an internal error
without a partial success. An operating system write failure may interrupt
delivery. Do not retry by appending another document. The outer schema version
is independent of the operation's result schema. Leave absent resource
identifiers unset. Use the accepted status only for an acknowledged submission.

For deterministic request identifiers or private diagnostics, pass
`Invocation(check, request_id_factory=make_id, report_error=observe_fault)` as
the operation. Import `Invocation` from `khufu.cli.protocol`. This object owns
a single parser generated from the same command descriptors for help and
dispatch. Reuse it for sequential calls. The factory supplies the complete
public request ID. The optional error observer receives only
`(code, command, stage)`, where the command is the canonical name or empty
before selection. Unexpected faults use `INTERNAL_ERROR` at stage `parse`,
`operation` or `render`. At render time it also receives
`CONTINUATION_UNAVAILABLE` and `RESPONSE_TOO_LARGE` for exit 70. The version
1.0 error envelope omits the command and request ID. Route these fields to the
private diagnostic sink at composition time. Without an observer no diagnostic
is retained. An observer failure cannot replace the public outcome. Never send
tracebacks, exception names or argument contents to the observer or write
diagnostics to the result streams.

Profile failures use the same observer at stage `storage` with the canonical
command. The fixed categories are `PROFILE_UNSAFE` for a policy or validation
failure, `PROFILE_IO` for an operating system error and `PROFILE_UNCERTAIN` for
a failed directory sync after publication. The internal `StorageFault` enum
classifies these failures. `StorageFailure` carries the classification outside
the serialized envelope. Keep the public `PROFILE_STORAGE` and
`CONTEXT_INVENTORY_UNAVAILABLE` diagnostics independent of these categories. No
observer is installed by default.

After protocol changes run the focused suite.

```sh
uv run --locked pytest -q tests/test_bounds*.py tests/test_page_identity.py tests/test_protocol*.py
```

Review the stable snapshots and the independent classifications in those tests.
The isolated wheel probe in `tests/protocol_wheel.py` checks both consumer
bindings, two-page listing and report reconstruction, terminal cursors,
generated help and rejection of invalid input without running a job.

Paging classifies an invalid limit or cursor as `INVALID_PAGE` (exit 2), a
changed source revision as `STALE_PAGE` (exit 5), an indivisible oversized
response as `RESPONSE_TOO_LARGE` (exit 70), and an unavailable continuation as
`CONTINUATION_UNAVAILABLE` (exit 70). The revision remains producer-owned; a
cursor checksum detects accidental changes but does not authorize a read.

The pytest case in `tests/test_protocol_wheel.py` runs this probe as part of
`make test`. It builds a wheel in a temporary directory under `build`, installs
the locked runtime dependencies and checks installed dispatch in fresh child
processes. It uses the protocol with test operations for paging and the
installed console for `agent-context` and `skill-path`. The additional
`tests/test_installed_context.py` check runs outside the checkout with an
isolated configuration directory. To reproduce the probe from the repository
root, use a fresh directory, install the locked runtime dependencies and run
the installed package with isolated imports and closed standard input.

```sh
mkdir -p build
out=$(mktemp -d "$PWD/build/protocol-wheel.XXXXXX")
uv build --wheel --out-dir "$out"
uv venv --python 3.14 "$out/.venv"
UV_PROJECT_ENVIRONMENT="$out/.venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$out/.venv/bin/python" "$out"/*.whl
timeout 15 "$out/.venv/bin/python" -I tests/protocol_wheel.py </dev/null
```

The probe must exit zero after checking both smoke bindings, continuations, the
exact wire ceiling, one extra byte, conflict exit 5, invalid input and
generated help. Keep `Request`, `Exit` and suggested arguments in the CLI
adapter. Translate domain outcomes into envelope records there.

## Command metadata and packaged instructions

Use `khufu.cli.agent_context.agent_context` with a parsed request and an
`Inventory` containing only public application and profile IDs. No deployment
settings or Secret paths belong in this input. The projection deduplicates and
sorts IDs. Its version describes the index. Descriptor schema names identify
logical contracts. Expand the parsed request as JSON Schema from each parameter
and its required set. Include the shared response schema once per expanded
projection to avoid repeating the same envelope for every command. Keep encoded
response limits in the shared writer.

Use the same descriptors for the compact index and expanded contracts. Record
process and network requirements when declaring inputs. Submission implies
execution and network access. Keep cluster writes separate from submission.
Cancellation can stop owned Jobs without submitting another job. Endpoint
forwarding changes local state only. File delivery makes report retrieval a
potential local write. The reported effects describe potential operations
before dry-run handling. The workflow path resolves beside the installed
package. Do not extract it into a temporary directory that vanishes when the
CLI exits.

Keep each command in `khufu/skills/SKILL.md` on its own line inside a shell
fence marked `sh`. Run `uv run --locked pytest -q tests/test_agent_context.py`
after any change. The behavioural test parses every invocation with Cyclopts
and checks both smoke plans independently.

The console script calls `khufu.console.main`, which passes the original
arguments and streams to `khufu.cli.protocol.invoke`. Extend the dispatcher
with an operation returning a shared success or failure object. Never render a
response in a handler. Unavailable commands must fail without attempting work.
The console supplies validated profile names to the context projection. It
pages names alongside commands and application IDs with the same cursor. The
revision covers the full index, including its public identifiers and selected
command details. Render terminal profile listings only after page selection so
hidden records cannot appear in the summary.

## Reusing host profiles

Use `khufu.profile_host` to compose `application.profiles.Profiles` with the
`ProfileStore` port. Its `profile_root` selects the absolute XDG root or the
supplied absolute home plus `.config`. The console entry point binds the
environment once per invocation. When the process has no absolute XDG root and
`HOME` is unset, it supplies the standard account home if available. Call
`dispatch(request, env=mapping)` to use only an injected mapping. An injected
environment never consults ambient account information. The adapter serializes
cooperating editors using an exclusive lock on the private directory. Each
change starts from a fresh bounded snapshot and replaces it atomically. Readers
get detached values. Keep the versioned storage codec private to the adapter.
The list revision covers sorted names because no other content appears in a
page.

The `FileProfiles` constructor accepts a byte source for staging identities.
Production uses `secrets.token_bytes` for 16 random bytes. The adapter owns the
prefix and hexadecimal encoding. Use deterministic bytes in collision tests
only. Never let a contract supply staging filenames or identities.

The exclusive staging descriptor stays open throughout publication and cleanup.
If the initial descriptor stat fails, the adapter attempts to identify that
same open inode through Linux `/proc/self/fd`. It removes an unpublished name
only if the directory entry still matches. If both identity checks fail, the
adapter closes the descriptor and leaves the unverified entry alone.
Investigate it before any manual cleanup.

The console passes its environment explicitly to separate inspection and
profile handlers. Inspection reads names only and maps unsafe storage to an
inventory failure. Only creation can initialize the directory. Update and
delete pass `create=False` to the store and check the target under the same
writer lock as the edit. Keep inventory and get in the query path of
`cli.profiles` and edits in the command path. Only the terminal presenter
builds the list summary after pagination.

Use `cli.profiles.effective` to interpret a parsed profile inspection or a
future plan or run request. The service accepts sparse typed workspace and
application settings as separate layers for future readers. Always reuse
`domain.profiles.resolve`. It validates even shadowed values before returning
each winning value with its source. Unset budgets stay absent. The platform
lock remains outside this map. Avoid storing secrets in names or settings.

Keep diagnostic pointers at the CLI boundary. In `khufu.cli.registry`,
`argument_pointer` identifies an allowlisted field after a parser error and
`setting_pointer` maps a recognized setting to its public location. For
example, a failed `--cpu` conversion points to `/cpu`. Omit the pointer for an
unknown setting so rejected text cannot enter a diagnostic.

Keep collection-specific pagination in `khufu.cli.context_page`. Each entry
names its destination array. Both byte accounting and rendering use that name
so an application and a profile can share an identifier. Reuse the shared page
selector for limits and cursors. The console binds
`khufu.skills.workflow.skill_path` as its locator. Tests can pass a callable to
`main` or `dispatch` and use `workflow.require_skill` with an isolated path to
exercise real file metadata errors without altering module globals.

The installed inspector has no configured private diagnostic destination. Keep
the optional observer unset until the roadmap 1.3.3 femtologging adapter can
route redacted fields to a private handler and flush it on shutdown. A standard
logger can fall back to stderr and corrupt the error envelope. For
`skill-path`, missing files yield `SKILL_UNAVAILABLE`. Other filesystem
exceptions remain internal errors because they do not prove absence and may
contain private paths.

## Selecting bounded records

Operations that expose a listing, log or pageable summary return
`khufu.schemas.bounds.Page` to `khufu.cli.protocol.invoke`. Supply an
authorized, immutable ordered sequence, a public revision, the collection key
and any additional success metadata. For example,
`Page(("episodic", "ghillie"), "apps-1")` uses the default `items` key. Reserve
that key for the collection. Supply log lines without CR or LF. Change the
revision whenever record order, contents or metadata change. A plain `Success`
represents an indivisible response.

Declare the shared limit and cursor options on every command offering a
pageable summary, as in `report get`. The command adapter
`khufu.cli.paging.resolve_response` selects from the operation's result without
running the operation again. It rejects a continuation when the command cannot
parse a cursor. The pure selector can raise TypeError or ValueError for invalid
producer data, including non-JSON values and multi-line log records. The
protocol handles these faults before writing either stream.

The selector uses fixed-width request identifiers and cursor tokens. The
default request identifier occupies 22 JSON bytes including quotes. Injected
factories must preserve that encoded width for pageable responses so that a
fresh identifier cannot change the page boundary on replay. A mismatch fails at
rendering with exit 70 and no partial standard output. Other responses retain
the ordinary identifier contract.

The selector belongs beside the envelope encoder because it must account for
the exact serialized metadata, identifiers and framing when choosing a page.
The selector measures the encoded empty page, then charges each complete JSON
item and separator once. The escaped string representation costs at least the
UTF-8 line length. Thus the 65,536-byte wire cap also enforces the aggregate
log budget, including separators. No separate log byte limit is specified in
design table 3. Check the terminal candidate independently because dropping the
token can make it fit. The renderer checks the whole machine document,
including the newline, before choosing a destination.

Machine output uses the destination's binary buffer when available. It writes
UTF-8 and one LF, bypassing text encodings and newline translation on stdout
and stderr. A text-only sink such as `StringIO` receives the framed string. If
forwarding that string to a transport, preserve UTF-8 and LF unchanged. Human
summaries use the text stream directly.

The cursor binds the offset, source revision, command, collection key, resource
filters and effective limit. The producer owns revision accuracy. A revision
mismatch yields `STALE_PAGE`. Reusing a revision for changed records can
silently mix pages. The public checksum detects accidental token changes. It
cannot authenticate a caller. Always authorize access before returning records,
even for an apparently valid continuation. Recomputing a token can only
reposition within the authorized source. Keep all records, revision inputs and
error codes safe for publication. Supply short stable error codes so that
removing oversized detail preserves the original code.

The context handler supplies a single ordered collection to the shared page
selector. It groups selected records back into command, application and profile
arrays. A tuple marks each profile internally so an application and profile
with identical names stay distinct. Measure each emitted string without the
marker. Charge a comma only after an earlier record in the same contiguous
group. The revision covers all public data. Supply both ID sets in one
Inventory so neither requires a second cursor. Declare local writes explicitly
on non-submitting command inputs, even when the highest effect is a cluster
write. Submitting a job writes local state.

When a Page implementation changes the representation of an item, its
`record_cost` method must measure the exact bytes added to the rendered page.
Use the same empty envelope and shared selector. The installed context test
runs the protocol probe with closed input. Other wheel witnesses can reuse the
`installed_python` context manager in `tests/test_installed_context.py`.

### Application contract discovery

Use `khufu.application.contract.discover` with a `ContractSource` from
`khufu.ports.contract`. The filesystem adapter `Checkout` binds a single
consumer root. It checks canonical containment before reading the contract,
then checks each referenced input without loading charts or application code.
The immutable values in `khufu.domain.contract` preserve overlay order and sort
environment bindings by name. Do not treat successful discovery as a durable
authorization to use a path.

Use the domain constructors for in-memory requirements. Supply the typed nested
records even when no variable references a declared service. The constructors
enforce the v1 version, service references, codec pairings, instance counts,
paired ingress fields and lexical path rules. The decoder shares these
predicates and vocabularies so it can locate an invalid leaf before
construction. Direct construction raises a fixed ValueError without the
rejected value. Preserve the distinction between the static types
`CheckoutPath` and `ContainerPath` when passing requirements to adapters. Their
string representations retain the original spelling. Only the checkout adapter
verifies physical containment. Chart bindings describe application requirements
and carry no Helm execution behaviour. Discovery uses the same pure decoder as
in-memory validation.

The filesystem adapter checks containment and translates access failures to
`SourceError` at the `ContractSource` port. Discovery reports an
`UnavailableInputError` with field components, for example
`("chart", "values", "0")` for the first overlay. An empty tuple identifies the
application declaration. Keep host paths and underlying diagnostics out of
these components. The private `khufu.application._discovery` module takes a
decoder callable. The public `discover(source)` facade binds only
`khufu.schemas.contract.decode_requirements`. This schema adapter translates
malformed declarations into `InvalidDeclarationError` with field components and
sorted alternatives before returning control to discovery. The facade passes
either refusal to `khufu.schemas.contract_fields.reject_input`. Only the schema
builds the JSON Pointer and `ContractError.failure`. Existing workspace
consumers can handle checkout and decoding failures identically. Reuse this
translation for application discovery only. Workspace identity errors retain
their own diagnostics.

Reuse `khufu.schemas.contract.decode` for in-memory application contracts. The
local table reader in `khufu.schemas.contract_fields` tracks escaped pointers
through closed tables and array indexes. It is specific to these contract
diagnostics. Each decoder reports `ContractError.failure` through the shared
input-error taxonomy. Pass that failure to the existing renderer without
including raw parser exceptions or rejected values. Exercise the installed
witness in the [ExecPlan](execplans/roadmap-1.5.1.md) separately from live
application qualification.

## Local ledger storage

At the composition boundary, call
`khufu.application.ledger.ledger_directory(os.environ, Path.home())`. Open
`khufu.adapters.ledger.read_ledger(directory)` for observers. It supplies
`LedgerReader` queries over a SQLite `mode=ro` connection, rejects missing
storage and never runs a migration. Both access modes enable and verify foreign
keys on every connection. A reader requires the complete version 11 schema,
including the job history and control indexes. Use the
[writer upgrade procedure](users-guide.md#upgrade-an-earlier-job-ledger) before
observing jobs from an earlier ledger. A reader refuses an initialized database
using a rollback journal. SQLite may initialize auxiliary WAL and shared-memory
files on a cold open. Never use immutable mode here because concurrent writers
can publish new frames. Reads leave the database and existing WAL contents
unchanged. The internal `ledger_reader.SQLiteReader` shares typed queries
between both access modes. Use the context managers for connection setup and
schema verification.

For writes, open `khufu.adapters.ledger.ledger(directory)` as a context
manager. It supplies both capabilities through `Ledger`. Pass only
`LedgerWriter` to `append(store, *records)` for a parent-first batch. Busy
writers report `ledger busy`, including contention while switching to WAL. A
busy migration transaction reports `ledger migration v11 busy`. A failed schema
statement reports `ledger migration v11 transaction failed`. Setup and query
errors expose no SQL, paths, record contents or credentials. Only adapter
operations translate SQLite failures. A caller exception inside a transaction
rolls back its writes and propagates unchanged.

### Refused local starts

Schema version 11 adds the strict `local_refusals` table. Its closed reason
`LOCAL_ARGUMENT` records a definite local validation failure before a manager
request. The application rechecks queued state while holding the ledger writer.
Only the supervised start service should call `reserve_local_refusal(attempt)`.
In the same transaction, it must append the interrupted, reconciling and failed
transitions on successful reservation. Losing the reservation leaves history
untouched.

The adapter checks the latest worker key, empty invocation and stop fields,
absence of denial and the open control for this job and environment. A
finalizer event for this attempt contradicts an untouched reservation, even if
the worker row has no stop fields. Both connections share
`local_refusal(attempt)` to read the exact receipt and verify the terminal
sequence in one snapshot. A missing receipt leaves the cause unknown. A stored
refusal prevents replacement or direct discard. Preserve the worker reservation
even when inspection finds no unit. Use the separate target evidence below only
for already authenticated workers.

An exact supervised replay can report a retained local reason through its
private sink even when the manager is absent. The service verdict remains
unknown. This read does not dispatch, inspect a unit or update evidence.

### Supervised target refusal storage

Schema version 10 adds the strict `target_refusals` table. Its only meaning is
a target policy refusal before dispatch. The primary key permits one receipt
per job. A composite foreign key identifies the worker attempt and a separate
invocation value must agree with the worker. No free text, command arguments or
target data belong here.

Call `save_target_refusal(owner)` only inside a reserved writer transaction.
The application owns the decision and the failed transition. The adapter checks
the current supervised attempt and its control slot against the environment
recorded on the job, both on insert and on lookup. A stopped worker cannot
insert a receipt. A later stop preserves an existing one. `target_refusal(job)`
returns the verified attempt or `None` if no receipt exists. Inconsistent
retained evidence raises a ledger error. Authorized pruning removes the receipt
before the worker.

### Creation requests and readiness

Schema version 9 adds `creation_requests` and `readiness` after the version 8
plan-body table. Migration preserves prior rows and does not invent creation
evidence for legacy jobs. Creation requests use strict tables and foreign keys
to bind a job to its environment and plan. They store a scoped key digest, the
bounded name and canonical request bytes. SQLite byte-length constraints
enforce name, request and identity limits on write. The adapter filters name,
request and identity lengths before projection. Its
`creation_records.restore_creation` checks the stored request against the
canonical encoding of `environment.candidate`. The latter reconstructs the
pinned topology from a typed name without asserting that the host is ready.

Use `ControlStore` for ordinary worker control. Only the creation reader
capability exposes typed creation records. `RetentionStore` combines these
capabilities so pruning can check creation evidence before discarding detail
under the same writer. `CreationStore` adds creation writes and rival queries.
Do not infer that a job is safe to prune merely because its request is gone.

Use `CreationFacts` only within the writer that will act on the evidence. The
projection reports readiness and inventory for the environment separately from
readiness, request and original creation scope for the job. The creation
service checks both environment facts before streaming rival jobs. It closes
the stream even on the first unresolved rival. Retention checks readiness when
its row exists or when a successful job has either creation witness. A missing
child must never erase the independent evidence.

The readiness table records the originating job, environment, identity and
resource digest. A table row alone does not establish that the current target
is owned or ready. The application must verify live target identity and the
claimed job before authorizing work. The supervision ports carry a typed
`bootstrap.Identity`. The domain derives its resource fingerprint with
`identity_codec.resource`. The adapter verifies the digest against the stored
body and decodes canonical bytes before returning an identity. The application
then checks the registered request and any unpruned success history.

After doctor admission, `creation_job.submit` shares manager checks and the
single collision reread with regular submissions. Replay validates the stored
creation mapping. Only same-environment `jobs resume` aliases may accompany it.
`creation_job.reconstruct` requires a running claim. Recheck it under the
intent writer and reject cancellation, pruning, retained inventory, existing
readiness or another unresolved creation before any effect. An orphaned
inventory is a reason to stop, never permission to recreate the target.
Production dispatch remains disabled.

Construct `creation_job.CreationWorker(store, locks, sink)` once for the
controlled execution or observation. The optional diagnostic sink receives one
serialized `creation` event after the writer and environment lock have unwound.
Its only fields are the phase and outcome. No request values, observations,
identifiers or exception text enter the handler. A failed handler or a full
queue cannot change the application result.

The `claim`, `intent`, `child` and `reply` phases identify progress towards a
command reply. Even a zero exit leaves an `indeterminate` outcome. The
`pending`, `observe` and `readiness` phases cover completion of an existing
intent. Only the committed readiness path reports `succeeded`. Other outcomes
classify transition, target, ledger, unexpected or interrupted failures. A
process crash can prevent delivery. Recover from the ledger.

When reconciling interrupted work, call `readiness.requires_readiness` before
dispatching any generic observer. Either the job's reserved creation step or
the creation observer digest suffices to keep the attempt open, even when the
request is missing. A matching success or failure cannot establish cluster
identity. Reuse these markers from `readiness.intent` for creation. Other
deployments must use their own steps and observer identifiers. If both markers
are lost the intent alone cannot establish creation provenance.

An application caller can pass `Observers(sink=sink)` to `lifecycle.resume`.
After a creation hold commits, the observer offers one `creation` diagnostic
with phase `reconciliation` and outcome `held_pending_readiness`. No job or
attempt identifiers enter the event. An ordinary deployment, a rolled-back hold
or a repeat resume emits no such event. The CLI supplies no sink for this path.
A crash or handler failure can prevent delivery. Consult the ledger and
investigate the original attempt before taking further action. A hold does not
establish readiness or authorize another launch.

Use `CreationWorker.complete` only for an open intent. Its evidence port
requires a verified prior origin and two authenticated inspections. The journal
adapter checks the complete anchored window against the supervised unit,
invocation, rootless user, executable and full container ID before returning
the observations. The caller must independently verify prior absence, retain
the original anchor and supply a trusted inspection source. Production wiring
and live-host proof remain outstanding. Never call this path after recording an
ambiguous command reply.

Use `readiness.read` with the retention store for internal inspection. This
operation takes a short writer reservation to check all links in one snapshot
without changing the ledger. It neither claims a worker nor authenticates a
live target. Before pruning it requires matching history, events and evidence.
An explicit tombstone preserves the request, inventory and canonical identity
after terminal details have been removed.

Reuse the ledger connection and writer transaction for submission and
completion services. Keep canonical construction in the domain and schema
enforcement in the adapter. Do not add a second database, transaction owner or
public request codec for this feature.

### Immutable plan bodies

Back up the ledger before upgrading. The writer verifies the exact schema again
under the migration lock. Version 8 adds `plan_bodies` after version 7
execution modes. The indexed version 6 declarations and version 7 modes table
must match the recorded version. A development version 7 containing plan bodies
instead of modes is incompatible. It leaves earlier plan references intact
without inventing their contents. A different schema with the same version is
incompatible. Restore a pre-upgrade backup to roll back. Never drop populated
plan tables.

The internal `khufu.adapters.plan_records` helper binds only immutable plan
references and canonical bodies on the writer's existing connection. It never
opens a database or owns a transaction.

Use `body = freeze(inputs)` from `khufu.domain.plans`. Given an existing
environment digest, construct `key = Plan(body.digest, environment)` and call
`store.save_plan(key, body)` inside `with store.transaction()`. Let failures
escape that block so the ledger rolls back both inserts. Replaying the same
body is safe. Use `reader.plan_body(key)` for verified immutable bytes without
a write transaction. Missing bodies, bad digests and wrong environments raise
`LedgerError`. Use this interface only for canonical redacted plans.

The implementation bounds the complete canonical encoding at 1 MiB. Names and
collection counts have no common fixed width. For sizing, a host check with a
40-byte ASCII identifier and two 64-digit commitments occupies 231 bytes in
compact JSON. Allowing one separator per entry, 4,096 such checks use 950,272
bytes, leaving 98,304 bytes for all other fields and framing. This example sets
no separate check count limit. The limit covers the full encoded projection,
including bindings, ranges, image, overlays and effects. The writer refuses
larger plans and the reader filters by byte length before fetching. The 64 KiB
response summary limit never truncates stored data.

### Ledger transaction example

For example, the following transaction creates an environment and plan.

```python
from khufu.application.ledger import append
from khufu.domain.ledger import Digest, Environment, Plan

owner = Digest.of(b"preview")
plan = Digest.of(b"canonical plan")
append(store, Environment(owner), Plan(plan, owner))
assert store.lookup(Plan, plan, owner) == Plan(plan, owner)
```

Version 1 uses SHA-256 references, event sequence numbers and typed event
kinds. Supply canonical non-secret identities to `Digest.of`. Never manufacture
digests from credentials. A hash of a low-entropy secret can still identify it.
The adapter verifies exact schema definitions and typed, 32-byte values. It
cannot distinguish a forged 32-byte value from a genuine digest. An allowlist
and generated canary tests verify the supported write paths.

Each environment has plans and inventory entries. A job references both its
environment and plan. Steps belong to jobs. Events belong to steps and link to
content-addressed artefacts. A key is unique per environment and operation
scope, and must point to a job in that environment. Relationships restrict
parent deletion. Use a forward migration to add new state fields, never an
unbounded text or JSON payload. Sections below describe the job history and
submission APIs.

Start recovery with `store.lookup(Job, job_id)`. Enumerate every step with
`store.steps(job_id)`, including steps with no events. Read intents and
outcomes in insertion order across steps with `store.events(job_id)`. For each
event, discover its evidence with `store.artefacts(event.event)`. Use
`store.owned(Plan, environment)` or `store.owned(Inventory, environment)` to
enumerate each environment's references. These four two-digest relations share
a private reader for child and parent pairs in the closed schema. Use a
separate reader when ordering depends on sequence, as for events.

For event evidence, `store.artefacts(event_id)` searches the covering
`artefacts_by_event` index on `(event, digest)`. It returns only matching
references in digest order. Primary lookup keeps the original `(digest, event)`
argument order. The index belongs to the initial version 1 schema. A database
made by an earlier unpublished build without the index fails verification.
Preserve that database and its sidecars for inspection. Use a fresh private
directory for a new development ledger. Opening a ledger never silently repairs
a missing or altered index.

Inventory lookup requires both identities, as in
`store.lookup(Inventory, resource, environment)`. Two environments can
reference identical content. Neither the digest nor a scoped reference proves
live resource ownership. Verify the authenticated cluster, resource identity
and ownership before acting on a reference.

Stage immutable, redacted plan and resource objects before appending their
references. Name each private file with its lowercase SHA-256 hex digest in a
dedicated local object directory. Both state and object directories require
absolute paths without parent traversal. The filesystem adapter checks every
ancestor for symlinks and repository markers before it reads private bytes.

At composition time bind the object directory to the filesystem reader. Use the
same `ObjectReader` port for plans, inventory and evidence. A test may
substitute a reader. The application always verifies the digest before it
returns bytes. For example, with the job above and a configured directory,
resolve the reviewed plan as follows.

```python
from functools import partial

from khufu.adapters.ledger_location import read_object
from khufu.application.ledger import resolve

reader = partial(read_object, directory)
reviewed = resolve(reader, job.plan)
```

Refuse missing or mismatched objects. Resolving a record does not authorize
cluster mutation. If schema creation fails with
`ledger migration v11 transaction failed`, preserve the database and sidecars.
The diagnostic identifies the failed migration without exposing row contents.

Both `Digest(identity)` and `Digest.of(identity)` hash their inputs, including
32-byte inputs. The adapter's `ledger_schema.restore_digest` validates the type
and width of stored references before reconstructing them. Never use this
storage codec to construct identities from input. This boundary cannot defend
against a process modifying its own Python objects or making unsupported direct
writes to the database.

State requires a private 0700 directory and 0600 files. The Linux adapter uses
mount IDs from procfs and accepts ext4, XFS, Btrfs, F2FS and ZFS. It checks the
nearest existing directory before creation, then qualifies the directory and
existing files individually. An unsupported ancestor mount may contain a
separate supported mount. All ancestors remain subject to symlink and Git
repository checks. Keep the parent directory hierarchy trusted and stable
during use. Path checks cannot protect against concurrent replacement by
another process with the same permissions. Do not repair a failed migration by
deleting the database. Preserve all SQLite sidecars and restore from a verified
backup if needed.

## Recording job and step progress

Ledger version 2 adds an ordered job history and an index for reading one job.
The migration keeps every version 1 table and row. Back up the database before
upgrading. An older reader refuses the new schema. If an old job has effect
records without attempt metadata, preserve them for manual review. The job
service refuses to infer intent policy or completion from those rows.

Use `khufu.application.jobs.advance` for one transition and `recover` to read
the state by job identity. A job starts queued. The service reserves the writer
before replaying prior transitions. For an intent or an observation, it writes
the existing ledger event and classified history row in the same transaction.
The service and storage adapter share `khufu.domain.jobs.effect_event`. The
fingerprint hashes the job, step and attempt digests in that order, followed by
one byte for the event kind. The adapter verifies step ownership, recomputes
the fingerprint and requires the stored event to have the expected step and
kind. It rejects a mismatch before classifying the event. The history is the
sole source of current state. Only after a successful commit may an executor
start its effect. For example, with a registered step in a running job, the
following records an observation.

```python
from khufu.application.jobs import advance
from khufu.domain.jobs import Observation, Result

advance(store, job, intent)
# The executor runs the effect here and obtains a verified evidence reference.
advance(store, job, Observation(intent.step, intent.attempt, Result.SUCCESS, evidence))
```

An intent names the effect, immutable input and observer references and the
retry and recovery policies. Keep evidence and input objects redacted.
`Retry.SAFE` permits an explicit retry after a confirmed failure. Reuse the
step and declarations but allocate a fresh attempt identity. `Retry.NEVER`
forbids replay. If an interruption left no outcome, first record interruption
and enter reconciliation. A verified absent effect releases a fresh attempt
only with both `Retry.SAFE` and `Recovery.OBSERVE`. A confirmed result is
recorded against the original attempt. Ambiguity or unsafe replay ends the job
as indeterminate. An observer reading an intent alone cannot distinguish a live
worker from a lost worker or tell whether an external effect ran.

### Transition and history boundaries

`khufu.domain.job_transitions.transition(run, change)` is the pure transition
relation. It has no adapter dependencies. An illegal change raises
`TransitionError` with reason `illegal_transition` and appends nothing.
`khufu.application.jobs.advance` calls it inside the reserved writer
transaction. The internal `khufu.adapters.job_history` module reads and writes
version 2 history through the ledger adapter. Workers and observers reuse
`recover`, which applies the same relation to the committed changes.

### Diagnosing an interrupted job

For a known job digest `job` and private ledger directory `directory`, inspect
the latest committed state through an independent read-only connection. The
following example selects only step and attempt identities and phases requiring
attention. The attempt identity is a digest.

```python
from khufu.adapters.ledger import read_ledger
from khufu.application.jobs import recover
from khufu.domain.jobs import Phase

with read_ledger(directory) as reader:
    run = recover(reader, job)
state = run.state.value
attention = [
    (item.intent.step.value.hex(), item.intent.attempt.value.hex(), item.phase.value)
    for item in run.attempts
    if item.phase in {Phase.NEEDS_RECONCILIATION, Phase.INDETERMINATE}
]
```

A step in `needs_reconciliation` requires observation before deciding whether
to retry. An `indeterminate` job is terminal. Preserve its evidence for manual
review. A running job with an open intent alone proves neither worker loss nor
effect completion. On `LedgerError`, treat the state as unavailable. Never
infer success from an empty list or a failed read.

The example is an internal query. It emits no logs or alerts. Avoid dumping the
run, inputs, observer references, evidence or exception text. A rejected write
has no committed transition to observe. Handle the refusal at the calling
boundary. Replaying a history must never emit a fresh transition for each
previously committed change.

### Observing committed job changes

Task 2.2.2 provides durable history and read-only recovery. It emits no
transition logs, metrics or traces. Lifecycle reporting is deferred to the
callers that own submission (2.2.3) and worker supervision (2.2.4). Use the
following boundaries when integrating those callers.

- At submission, the transaction that creates the queued job and associates
  its scoped key establishes the initial state. Report a new job only after
  that commit. If the reply is lost, a matching retry returns the existing job
  identity. A conflicting plan leaves history unchanged. Neither case creates a
  second queued event.
- At supervision, start the unit only after the job and attempt are durable.
  After a lost start reply, reconcile the unit name and recorded invocation
  identity before classifying the worker. A name match alone cannot establish
  ownership. Use committed changes from `advance` for lifecycle reporting,
  including interruption, reconciliation and indeterminate outcomes. A unit
  exit alone cannot establish whether an external effect completed.

A caller reporting a committed change should use the operation, job digest,
applicable step and attempt digests, previous and new state, and phase. A
refused transition or ledger error belongs at the caller as a bounded error
category. A failed migration leaves the state unavailable to that reader. Keep
identifiers out of metric labels. Use only bounded states or phases for counts.
Never report raw inputs, evidence, credentials or exception text. A process can
exit after commit but before reporting. Recover from the ledger even if a
notification is missing.

### Internal job submission

The pure domain module `khufu.domain.submission` owns `Request`, `Manager`,
`Decision`, `Receipt`, `Refusal` and `decide`. Given a request and the
previously mapped plan or `None`, `decide` selects creation, replay or conflict
without reading or writing storage. For a registered plan and a verified
caller, use the application service as follows.

```python
from khufu.application.submission import submit
from khufu.domain.submission import Manager, Request

request = Request(plan, ("run", "create"), key_digest)
expected = Manager(plan.environment, owner_uid)
outcome = submit(store, request, expected, observed)
```

Pass `None` as `observed` when no manager probe result exists. Otherwise pass
the independently observed `Manager`. The caller supplies the registered plan,
the submitting descriptor's canonical path and a digest of the caller key. For
example, both Episodic and Ghillie use `("run", "create")`, hashed as
`run.create`. Their environment digests keep the key spaces independent. The
manager evidence is a trusted input from the caller. Absent evidence or a
mismatch in user or environment returns `USER_MANAGER_UNAVAILABLE` before
storage access.

A new receipt represents a committed queued job. An identical request returns
the same job with `created=False`. The injected ledger provides
`find_submission`, `new_job_id` and `reserve_submission` under the same writer
transaction. The adapter verifies the referenced environment and plan before
replay. Reuse these methods for submissions so a new operation cannot insert a
job without its key.

The service returns a domain `Receipt` or `Refusal`. At the transport boundary,
use `khufu.cli.submission.acknowledgement` to encode a receipt as `accepted` and
`khufu.cli.submission.failure` to classify a refusal. Observe the job
separately to determine its outcome. A changed plan yields
`IDEMPOTENCY_CONFLICT` (exit 5). A busy writer returns retryable `LEDGER_BUSY`.
A uniqueness collision without a resolvable winner returns `LEDGER_INTEGRITY`.
A missing job or plan, or a job from another environment, returns
`LEDGER_BROKEN_REFERENCE`. Other transaction failures return `LEDGER_FAILURE`.
All four storage refusals use exit 7. The service performs no manager probe or
dispatch and has no public command in this increment.

For `LEDGER_BROKEN_REFERENCE`, stop retries and preserve the ledger. Open
`read_ledger(directory)` privately. Use `lookup` to follow the `Idempotency`
record by environment, scope and key digest, then the `Job` by its ID. Verify
the environment before looking up the `Plan` by plan digest and environment.
Report only the failure category. Keep paths, keys and record contents private.
Use the task 1.3.3 logging adapter for supplementary diagnostics when
available. The ledger remains the evidence for the reservation.

### Supervising a committed job

The internal `khufu.application.supervision.supervise` service calls
`Supervisor.probe` before the existing submission boundary. A fresh receipt
permits one start after the worker intent commits. A replay only inspects the
deterministic unit. A crash before dispatch leaves an uncertain reservation.
Never infer permission to launch from a missing service.

Use `Worker.confirmed_loss` to distinguish evidence of loss from an uncertain
service result. Keep manager calls outside writer transactions. Recheck the
worker record and job state before applying an inspection. The existing denial
flag survives a failed inspection, so replay can finish the failure path after
confirming absence without starting another service.

Version 3 adds the `workers` table to the existing ledger, preserving versions
1 and 2 through additive migration. Back up the database before upgrading. Keep
a compatible reader when rolling back. The `WorkerStore` port extends the
ledger for this purpose. Its writer transaction binds one attempt to a verified
invocation and records a single terminal event. Pending, partial, denied and
complete service outcomes are distinct. A service outcome alone does not
establish the application's result.

Version 7 adds a strict `execution_modes` table keyed by job. The existing
reservation writer inserts the job, scoped key and mode in one transaction. Use
`store.execution_mode(job)` for ownership. An absent row leaves legacy
ownership unresolved. A writer adds this table after worker events (version 4),
cancellation controls (version 5) and image receipts (version 6).
`ledger_schema.migrate` rechecks the declarations under the writer reservation
and preserves earlier evidence. Readers never migrate storage. The superseded
development version 4 mode table is incompatible. Keep a backup and the
matching reader for rollback. Never change a version marker by hand.

`UserServices.session` classifies local evidence before a start attempt. With
no session environment or overrides, a missing canonical runtime directory
provides evidence of absence. A directory that exists but cannot be inspected,
an unexpected address or a failed manager probe cannot authorize foreground
work. The detached adapter returns a manager for reachability, an explicit
session for verified absence and no evidence for unsafe or ambiguous
observations. New submissions require supervised ownership. An explicit
`Session` with confirmed absence and matching user and environment can replay
an existing key through `submit`. It cannot create a job. A missing probe
result alone does not establish absence. Read the stored mode through
`LedgerReader`. Supervision returns uncertainty before service inspection when
a legacy job lacks that mode, even if an old worker record survives.
Cancellation and resume do not consult systemd without a persisted supervised
mode. Verified absence allows exact replay through the supervisor without
dispatch or inspection.

Pruning requires a persisted supervised mode before service inspection and
again inside the deletion transaction. The first check prevents a service query
for a legacy job. The second protects direct callers of `prune`. Report missing
authority as `JOB_RETAINED` even for terminal jobs. Reserve the retryable
inspection failure for supervised jobs whose service cannot be queried.

Use `supervise_with_receipt` when a caller needs the committed job identity. It
returns a refusal or a pair containing the receipt and the service verdict.
Pass the receipt to `acknowledgement` for the client response. An exact replay
can return the original job ID and `created=false` even when the verdict is
`UNKNOWN`. This acknowledges admission only. Existing observers can continue
using `supervise` for the verdict or refusal. Neither path retries dispatch.

Use the same private directory for `ledger(directory)` and
`UserServices(directory)`. The adapter uses the installed interpreter and the
local user bus. Use absolute paths containing only letters, digits, slashes,
dots, underscores, plus signs and hyphens to avoid systemd expansion. The
service name uses the full 64 hexadecimal digits of the job digest. The display
prefix `job_` would exceed the accepted component limit.

The worker confirms its own cgroup and compares systemd's invocation ID with
the manager before recording the running transition. A waiting client can
disconnect without sending the service a signal. Only the installed test
fixture performs bounded local work here. The production entry refuses to
report success until application operations are connected. Future operations
must use this same claim and the existing step intent and outcome boundary.

### Worker start receipts and finalizer replay

The supervision adapter requires `systemd-run --json=short` to return the
requested unit and a non-zero invocation ID. The worker may start before that
receipt arrives. It waits up to 16 seconds and checks the recorded invocation
against both its environment and the live manager before claiming the job. A
missing receipt cannot be reconstructed from a unit name.

Use `khufu.adapters.commands.service_argv.unit_name(attempt)` when constructing
a manager command or checking the cgroup suffix. The name only locates a unit.
The command adapter maps manager properties to `Load`, `Activity` and `Outcome`
before classification. Controlled supervisors use the same bounded values.
Unknown properties leave ownership uncertain. A local command construction
error gives `Start.INVALID`. Only explicit manager refusal gives
`Start.DENIED`. If construction fails before dispatch, a writer rechecks the
unchanged intent and queued state, then records interruption, reconciliation
and failure together. With confirmed absence the replay verdict is `STOPPED`.
The failed job history is durable. The reason is diagnostic only. No denial,
invocation or finalizer is invented. A transport failure leaves an uncertain
intent. Neither case permits redispatch.

Read the manager before opening the writer transaction. The claim then checks
the stored attempt, invocation and queued state inside that transaction. A
collected unit with a stop record still needs a valid stored invocation for
completion. The adapter bounds finalizer fields before writing the existing
string values. Unknown results and statuses cannot prove success.

Schema version 4 adds `worker_events` alongside the version 3 service rows.
Preserve the finalizer event ID when retrying the same write. An independently
invoked finalizer generates a new ID and cannot replace a committed event.
Existing version 3 stop records remain readable without invented event IDs.

### Private supervision diagnostics

Call `Supervision(sink).supervise` and `Supervision(sink).finalize` from
`khufu.application.supervision`, or pass the same kind of caller-owned sink to
`khufu.worker.main(sink=sink)`. The installed private
`python -m khufu.worker run` and `python -m khufu.worker finalize` processes
each open and close their own standard error handler. Ordinary module calls
remain silent by default. Keep these private streams separate from machine
responses. The application publishes through the existing serializer after
releasing the ledger writer. A failed enqueue leaves the verdict, exit status
and ledger unchanged. Inspect the ledger for the authoritative outcome.

The fixed message `supervision` carries only `operation`, `state`, `reason` and
`attempt`. The attempt number (1 to 9,999) relates observations within a known
job. It cannot correlate unrelated jobs. Neither job nor invocation identity is
emitted. The following codes describe observations, with no delivery or
transition guarantee.

- For `start`, `LOCAL_ARGUMENT` means invalid input and `ACCESS_DENIED` means
  explicit denial. `NO_REPLY` covers timeout or unavailable transport.
  `MANAGER_EXIT` covers other non-zero exits. `INVALID_RECEIPT` covers a bad
  successful reply. These last three leave the launch uncertain.
- For `worker`, `CGROUP_MISMATCH`, `INVALID_IDENTITY`, `RECEIPT_DEADLINE` and
  `CLAIM_REFUSED` each mean refusal and exit 7. A successful claim alone also
  exits 7 until application work is connected.
- For `finalize`, `FINALIZER_STALE` means the attempt is missing or replaced,
  `IDENTITY_MISMATCH` means a different or invalid invocation, and
  `FINALIZER_REJECTED` means an invalid or conflicting event. All exit 7.
  Accepted finalization and exact replay exit zero.
- For `inspect`, `ORPHAN` means a unit without matching ownership. `UNKNOWN`
  means insufficient evidence. `STALE_INSPECTION` returns the same unknown
  verdict when a concurrent commit supersedes the read.

A lingering warning from `doctor` is separate from user-manager availability.
Use the combined installed witness to check both. It does not simulate logout.

### Installed user-service witness

`make test` exercises the process observer with a real child and a controlled
manager boundary. Run `tests/test_supervision_wheel.py` separately to test an
installed wheel against the real user manager. Require locked CPython 3.14, a
reachable local systemd user manager, delegated memory and process controllers,
and a private directory inside the current scratch lease. A missing
prerequisite blocks this gate.

Start from a fresh source copy. Reserve a new build directory for this run
because `uv venv --clear` resets it. Replace the example scratch assignment
with the private directory in your lease. Only the isolated verification
environment receives the finite barrier module. The claim and finalizer run
from the wheel.

```sh
set -eo pipefail
b=build/supervision
scratch="$(git rev-parse --git-common-dir).scratch/experiments/khufu-224-probes"
uv build --wheel --out-dir "$b"
uv venv --clear --python 3.14 "$b/.venv"
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$b/.venv/bin/python" "$b"/*.whl
sha256sum "$b"/*.whl
cp tests/test_supervision_barrier.py "$b"/.venv/lib/python3.14/site-packages/
"$b/.venv/bin/python" -I tests/test_supervision_wheel.py "$scratch"
```

Also run the following manual control against the same installation. It creates
four short-lived user services without a finalizer, reads their private streams
directly and checks collection. Only the matching receipt may record a running
job. The missing receipt waits up to 16 seconds, within a 25-second unit
lifetime and a 30-second client deadline.

```sh
"$b/.venv/bin/python" -I tests/test_worker_refusals.py "$scratch"
```

Record the wheel digest and the generated unit name. The observer reads the
running job independently before termination. The fixture releases its worker
even on a failed assertion. The barrier expires after 30 seconds. After
collection a test timer starts a three-second replacement under the same name
to challenge ownership. The witness waits up to ten seconds per observation and
checks collection of both service and timer. It removes its private fixture
directory. A separate service for attempt two runs the installed finalizer with
a ten-second runtime limit. The witness checks exit 7, empty standard output,
one bounded `FINALIZER_STALE` diagnostic and an unchanged worker. Check that
service separately using its printed name. Do not stop a unit based on its name
alone.

Set `unit` to the recorded service name. Expect `LoadState=not-found` and
`ActiveState=inactive` for both units after teardown. Count recent journal
records without printing messages, paths or credentials.

```sh
systemctl --user show "$unit" --property=LoadState,ActiveState
systemctl --user show "${unit%.service}.timer" --property=LoadState,ActiveState
journalctl --user -u "$unit" --no-pager -n 10 -o json --output-fields=PRIORITY | wc -l
```

The earlier combined doctor and jobs candidate passed 83 focused cases and one
snapshot. Its worker survived observer termination and was collected. It
neither simulated logout nor changed lingering policy. Repeat these checks on
the landed parents before claiming integration.

### Job control service boundaries

Reuse `tests.service_fixture` for controlled live and absent service samples.
Only command adapter tests should supply raw manager properties. Cancellation
may close an unclaimed queued intent after confirmed absence. An interrupted or
running worker requires a verified invocation for loss or stop evidence. Keep
an unverified stop record for investigation. It cannot authorize pruning.

Use `application.job_controls.mutation` around the worker's effect window.
Supply `EnvironmentLocks` rooted at the same private directory as the ledger.
The worker checks the durable attempt before and after the bounded lock wait.
The worker uses a five-second lock budget and reserves exit 5 for contention.
Until an executor is installed, an acquired lock alone cannot establish
success. The worker refuses the operation with exit 7. Keep the SQLite writer
free during the wait. Leave lock files in place so that all contenders open the
same inode. A process exit releases the kernel lock when the last descriptor
closes.

Use `application.job_observation.observe` on a separate reader for classified
outcomes. Each call to `JobObserver.observation()` pins one SQLite snapshot
while replaying history and checking the refusal and lock evidence. Release it
before sleeping. Otherwise a blocked waiter could miss a later commit, or
pruning could separate a terminal edge from its reason. A retained refusal
requires a running to failed transition. Reject contradictory evidence even
when the caller requests only the public state.

State-only application callers can keep using
`application.job_controls.observe`. Both paths share one polling loop and the
same transition relation. An expired wait returns `None` and leaves the worker
untouched. For listing, pass the last digest from the previous page as `after`
to `job_ids`. Each page holds at most 100 job identities.

Use the same `application.job_controls.Clock` for observer polling and
finalizer waits. Inject a monotonic counter and sleeper together in tests. The
console supplies the system clock. Resume returns a state before the caller
opens a separate reader for optional waiting. Use `lifecycle.inspect_ownership`
for pruning. An unavailable inspection and an observed orphan both prevent
deletion, with different retry advice.

Use `application.lifecycle.fail_start` inside the writer transaction to record
a definite failure after the attempt check. It shares the legal transition
sequence for local command refusal and confirmed denial. An unverified intent
still prevents pruning, even when the job has failed.

Use `application.lifecycle` for explicit control requests. Cancellation records
the request before calling the stop adapter. A reserved worker can be waiting
for a start reply even while the unit is absent. Use `Observers.gone` to
evaluate loss outside the writer transaction. Recheck the attempt and state
inside the transaction before settlement. An unconfirmed launch stays queued
with cancellation recorded until the start resolves.

Resume checks the saved job and enters reconciliation only once the old worker
is known to have stopped. Callers must still establish the outcome of uncertain
effects. Prune accepts one terminal job at a time and preserves its submission
key.

### Job command integration

The console binds the five registered job operations in `khufu.job_console`. Use
`read_ledger` for inspection, including dry runs. The read-only `SQLiteReader`
projection supplies the same exact lookup and keyset listing to readers and
writers. The `control_records` module adds the writer-only cancellation and
retention methods. Schema version 5 preserves the version 4 worker event table
and adds controls in the same forward migration transaction.

`NamePage` in `khufu.cli.paging` serves both profile names and job identifiers.
Use `list_window` for job requests. The v2 cursor carries the last returned key.
`SQLiteReader.job_page` returns the revision and up to the requested limit
plus one identifier using a partial index. The latest control sequence supplies
a fresh revision on registration or pruning. An idle marker is null, a
cancellation request is zero and a tombstone is one. Clearing a pending request
leaves the revision unchanged. This unpublished version 5 shape supersedes the
earlier development schema. Older version 5 drafts are refused unchanged.
Retain their writer or restore a version 4 backup before upgrade.

The common response writer owns byte limits, stream selection, and interruption
handling. The process test waits for the observer to open the private ledger
before sending SIGINT. It checks the original invocation again after each
observer exit. See the [job control ExecPlan](execplans/roadmap-2.2.5.md) for
the installed-wheel qualification commands.

## Freezing image inputs

Use `khufu.ports.images.FrozenBuild` for one frozen build. Its `plan` exposes
the immutable declaration. Call `verify()` before entering the effect boundary.
The `build()` method checks the inputs again, submits one local build and
returns the verified image ID. A `BuildFailedError` means the process returned
a definite non-zero exit. Other exceptions leave the outcome unconfirmed.
Preserve the pending attempt for reconciliation in that case.
`khufu.adapters.image_records` stores the receipts behind
`khufu.ports.ledger.ImageLedger`.

For a private, bounded context use the internal
`khufu.adapters.supervised_stage.supervise` adapter when the caller must
observe staging loss. The interpreter must have Khufu installed. For example,
the following helper waits for publication and returns a verified reservation.

```python
from khufu.adapters.supervised_stage import supervise


async def prepare_supervised(source, parent, settings):
    async with supervise(source, parent, settings) as ticket:
        return await ticket.publish_stage()
```

The supervisor creates one private workspace and controls one non-forking
child. The Cuprum catalogue fixes the isolated interpreter and module. A
private Unix socket checks peer credentials against the Cuprum launch. The
child receives a bounded request of at most 8 KiB. After closing the first
copied file it acknowledges the reservation and waits. The supervisor pins the
workspace, reservation and pending directory before releasing the child. Allow
ten seconds for the initial handshake and thirty seconds for the child to
receive release and for each wait. No asynchronous job uses this path yet.

Keep child ownership in `supervised_stage`. The `stage_peer` adapter checks
peer credentials and implements the one-shot acknowledgement. The copier
invokes its release callback only after the first regular file closes.
`stage_handles` pins the three directories and verifies their lineage. Keep the
launch identifiers and deadlines private to the supervisor. They grant no
independent authority to remove files.

If the acknowledged child dies before release, await `ticket.wait_for_stager()`
inside the context. Only an observed exit by `SIGKILL` permits an explicit
one-shot `ticket.discard_partial()`. This checks the process result, all three
inode identities, effective ownership, private modes and pending-only layout.
It removes the partial tree relative to the pinned reservation and confirms
absence. Leave both parent directories intact. A published ticket cannot
authorize cleanup. Context exit revokes the ticket without deleting files.

This assumes cooperating writers and an exclusive workspace. On timeout,
supervisor loss, uncertain writer lifetime or changed ownership, retain the
workspace. Never infer ownership from a name or scan for abandoned stages. The
ordinary adapter below supplies no process-loss recovery on its own.

Use `khufu.adapters.frozen.freeze(source, workspace, settings)` before handoff
to an asynchronous worker. Supply an existing private local workspace outside
the context, a normalized recipe path and public build arguments. Never pass
credentials through build arguments. Keep the returned reservation private.
Only the image plan is public. Reuse this adapter and the single Podman
catalogue across applications.

```python
from pathlib import Path
from khufu.adapters.frozen import freeze
from khufu.domain.images import Inputs

def prepare_image(source: Path, workspace: Path):
    return freeze(source, workspace, Inputs("linux/amd64", "Dockerfile"))
```

The version-one hash starts with the ASCII bytes `khufu-build-v1` and a NUL
byte. Subsequent fields each start with an unsigned eight-byte big-endian byte
count. Text uses UTF-8. Write platform, recipe path and effective ignore bytes,
then sorted tuples of `arg`, key and value. Visit directories top-down in
sorted order. Within each directory emit all immediate children in sorted name
order before visiting its subdirectories. Each record contains `entry`,
relative POSIX path, type, four-byte big-endian permission bits and payload.
The payload is empty for a directory, the literal target for a link and exact
bytes for a file. The recipe is a regular file in this stream. Modes, additions
and untracked inputs therefore affect the identity. No timestamp or Git
revision substitutes for content.

The staging matcher targets Podman 5.8.2 with Buildah 1.43.1. With an explicit
recipe, check its appended `.dockerignore` and `.containerignore` names first,
then root `.containerignore` and `.dockerignore`, in that order. Use the first
existing file. Root-relative slash patterns support shell globs, recursive
double stars and ordered exceptions. An excluded directory is traversed when an
exception names it as a literal parent. For example, after `cache/`,
`!cache/keep.txt` and `!./cache/keep.txt` restore the file and its parent. Use
UTF-8 without a byte-order mark and LF or CRLF endings. Start comments with `#`
in column one. Leave rules unpadded. After an optional `!`, allow one leading
`/` or `./` and one trailing slash. Refuse repeated separators and all other
dot segments before staging. The pattern `!**/keep.txt` alone does not reopen
`cache/`. Backslash escapes and parent traversal are unsupported. Use word
characters, spaces, dots, hyphens, slashes, `?`, `*` and simple bracket lists
of ASCII letters, digits and underscores. Use `**` as a whole path component.
Reject ambiguous expressions such as `foo+` and `[!a]` before staging because
Buildah and Python disagree on their meaning. Nested ignore files are ordinary
inputs. Explicitly exclude `.git` and nested caches when appropriate. Always
stage the recipe, effective ignore file and their ancestors, even beneath
excluded paths. Keep the rules unchanged for the builder to apply to `COPY` and
`ADD`. Finish writing the private copy before hashing it. Verify the source
against that fingerprint before handing the reservation to the worker.

Use `khufu.application.images.ImageWorker(owner, locks, timeout)` to bind the
claimed worker, the ledger directory's `EnvironmentLocks` and the lock wait in
seconds. Pass this context to
`khufu.application.images.execute(store, worker, step, frozen)`. The service
enters `job_controls.mutation`, checks ownership on both sides of acquisition
and uses the persisted job identity for the registered step. Contention or a
stale claim prevents reservation. The lock covers verification, intent,
dispatch and the final transaction. Never acquire the same lock outside this
call. The service verifies source and stage before recording intent. The
adapter verifies again immediately before and after Podman. The worker owns the
stage exclusively. Linux change times detect edits that restore the original
bytes during the command. A changed stage invalidates the result. This check
provides no isolation against another process with the same UID. Create a fresh
plan after drift and reconcile any unconfirmed effects before proceeding.

The ledger links intent to the fingerprint and attempt-specific image name. The
outcome references the independently confirmed image ID. Keep the reservation
and its ID file until the owner records the receipt and finishes using the
image. An unresolved intent forbids automatic replay. Observe it through the
existing job reconciliation path. Never infer success from a tag. The future
export path is reserved only. This task does not export archives.

Reuse `khufu.adapters.image_ignore` for rule selection and
`khufu.adapters.image_snapshot` for source and stage traversal.
`khufu.adapters.frozen` owns the private reservation. The Podman catalogue in
`khufu.adapters.commands.images` compares the ID file with a separate lookup.
The runtime adapter allocates random reservation IDs. Tests can pass an
`allocate` callable returning a UUID to reproduce collisions. Command builders
validate inputs without reading host state. The adapter checks local rootless
execution immediately before each command. A build returns a verified ID or
raises `BuildFailedError` on definite process failure. Other exceptions leave
the outcome unconfirmed. Keep deterministic controls at these boundaries.

The build and image inspection each call `require_local()` immediately before
running Podman. `sample_local_engine()` reads the current effective UID and
whether a connection override is present. The immutable observation checks
these values without retaining connection strings. Never cache a successful
check or allow callers to substitute process identity. Tests can isolate the
sampler without replacing the operating system module.

### Private image diagnostics

Pass the existing private diagnostic sink to `ImageWorker` and `Observers` using
`sink=`. Bind `supervise(on_refusal=stage_refusal(sink))` using
`khufu.application.image_diagnostics`. The stage callback accepts no data.
Omitting the sink keeps these internal services silent.

An `image` event contains only operation, phase, reason, worker attempt when
known and a build exit code from 1 to 255 when applicable. Interpret the reason
alongside the durable receipt.

- `PREFLIGHT_DRIFT` means verification refused an input before the command.
  Review the plan before starting a fresh build.
- `COMMAND_DRIFT` means the process ran and inputs changed. Preserve the
  pending reservation for reconciliation.
- `BUILD_EXIT` means the failed receipt was committed. Investigate the
  bounded Podman exit before planning a new attempt.
- `IDENTITY_UNAVAILABLE` means the ID was malformed or inspection failed.
  `IDENTITY_MISMATCH` means the inspected ID differed. Neither proves success.
  Preserve both the reservation and local evidence.
- `UNRESOLVED` means recovery committed an indeterminate decision with
  missing image evidence. Supply an authoritative observer before retrying.
- `STAGE_REFUSED` records a failed staging operation. Only the live owning
  supervisor may discard an interrupted copy after proving writer loss.

Sink refusal and exceptions never authorize a retry. The ledger remains
authoritative even when no event arrives. File access and decoding failures
retain their original exceptions. The events do not cover every I/O error.

### Recovering image builds

For interrupted builds, supply `Observers(image=...)` with a check that returns
a terminal receipt for the exact reservation or `None` if uncertain. The
reconciler derives the event from the receipt and saves both in one
transaction. Generic observations lack an image ID and cannot settle a reserved
build. Legacy builds without a receipt retain their existing observation path.

Back up the ledger before migrating to version 6. The writer adds image
receipts after the version 5 controls and retains worker events and
cancellation markers. `khufu.ports.ledger.ImageLedger` groups the receipt
methods on the existing transactional ledger. Use it with the step writer so
the history and receipt change together. Pruning a completed, finalized job
removes its receipts with its steps and preserves the retention marker. A
missing receipt for an older job cannot rule out a previous build. Read
`reader.image_receipt(job, step, attempt)` inside `read_ledger(directory)` to
check the tag, nonce, fingerprint, recipe, platform, argument digest and
outcome without writer access. A SQLite savepoint keeps the declaration and
history on one snapshot. The next independent query sees subsequent commits.
The same query inside a transaction preserves its caller's snapshot.

Keep the public `Inputs` in the reviewed build plan. Compare
`receipt.arguments` with `argument_digest(inputs)` from
`khufu.adapters.image_declaration`. This adapter owns the sorted argument
encoding and local tag format. The domain owns the allowed transitions through
`ImageReceipt.advance` and `follows`. The writer checks the persisted
predecessor inside the transaction. Compare the platform, recipe and
fingerprint separately. The ledger cannot reconstruct argument values. Match
the private reservation by nonce and fingerprint. The writer commits `reserved`
with intent and records `dispatching` before the command. That phase cannot
tell whether a process started or is still running. Reconcile before any retry.

A `succeeded` receipt carries the verified image ID. A `failed` receipt for a
normal Podman exit carries its non-zero status. Use that bounded code and the
step identity to locate the failed operation. Child output can contain
credentials, so no stderr tail or raw argument values enter the receipt. The
existing job history records transitions. A drift refusal raises
`StaleBuildError`, invalid configuration raises `ValueError` and unreadable
input propagates `OSError`. A preflight refusal records no intent. A later
interruption or identity mismatch leaves the dispatch unconfirmed.

### Verify the installed image worker

Run `uv run --locked pytest -q tests/manual/installed_image_build.py` on a
rootless Podman host with a functioning user manager. The explicit test uses a
minimal offline context and checks the installed worker, image identity and
teardown twice. Missing host support is a failure. Keep the separately recorded
Episodic and Ghillie builds for application evidence.

A busy operation lock produces the private `LOCK_BUSY` reason and preserves the
original exception even when the diagnostic sink refuses the event. The sink
does not publish metrics or traces. Reopening stored evidence needs no process
or ledger write.

### Check imported image identity

The 2.3.2 policy compares observations supplied by trusted adapters. It does
not export an image, import an archive, schedule a Pod or validate a cluster.
Keep those effects behind the existing worker, authenticated target guard and
command catalogue.

1. Reopen the build's `ImageReceipt` and independently inspect its complete
   local tag and immutable config ID. Give `khufu.domain.image_export.Export`
   the measured archive digest and its parsed platform descriptors. Exactly one
   descriptor must match the built platform and config. A local manifest digest
   can change during transport even when the config ID is stable. Never
   substitute the source manifest or an OCI index for the selected archive
   manifest. Call `check_archive` with a fresh digest before import.
2. Take a nonempty snapshot of schedulable nodes. Bind names to full provider
   IDs and platforms with `khufu.domain.image_nodes.Node`. Supply one
   `Inventory` per observed node, keeping each load outcome, tag, CRI config ID
   and repository digests together. Never combine fields from different runtime
   records. `khufu.domain.image_identity.Imports` retains successful and failed
   nodes. Missing observations fail their nodes. Foreign and duplicate
   observations invalidate the report.
3. Recheck the target and pass a fresh scheduling snapshot to `deployable`
   immediately before Pod creation. Any added, removed or replaced node blocks
   dispatch. Repeat verification before using a new snapshot. Never pull on
   failure. Both witnessed charts support `Never`. No alternative policy is
   qualified yet.
4. Call `verify_pod` for each observed application container. Supply its actual
   scheduled node, image, pull policy and status image ID. The currently
   supported form is the repository qualified by the selected manifest digest.
   Require that exact reference in the node's CRI inventory for the expected
   config. Other forms fail closed pending live runtime qualification. `Proof`
   records this association. A single proof cannot certify the entire
   deployment.

Use the same pure checks in controlled tests and installed qualification.
Archive ownership, cleanup and authenticated target observations remain
separate obligations. No image transport command is exposed yet.

### Export a worker-owned image archive

Within a supervised mutation, use the concrete
`khufu.adapters.image_archive.Archive(job, frozen, build)` for the successful
build receipt and its private stage. Enter `with archive.reserve()` before
awaiting `archive.export()`. Each attempt owns an anonymous temporary inode
inside its private staging directory. The archive path remains unoccupied and
the descriptor stays open through export and import. `O_TMPFILE | O_EXCL` and
the zero-link check prevent publishing the inode through a procfs link. A
pre-existing archive path refuses the reservation. A conflicting entry during
use or cleanup remains untouched. Read `archive.cleanup` after leaving the
context, including on cancellation. The handle records file and directory
release independently. The first failed directory close blocks settlement even
if a later close succeeds. Never retry a close by descriptor number. Check
Podman's scratch files separately.

The Cuprum adapter checks the local tag and streams an OCI image archive to a
duplicate of the reserved descriptor. It disables capture and rejects
observation hooks, which would interpret binary output as text. Short writes
and storage errors are latched while the child output is drained. Any such
error makes the export fail. Stderr goes to `/dev/null`. `oci_archive.decode`
accepts a single named manifest, hashes every blob, checks descriptor lengths
and reads the platform from the config. It never extracts archive paths. The
index need not provide platform metadata. Whole-archive hashes apply to that
export only. Independent exports of the same image can have different tar bytes.

Before import, compare every manifest layer with the corresponding ordered
`rootfs.diff_ids` entry in the verified config. Require the same number of
entries. The digest of a plain tar blob is its DiffID. For gzip, stream the
decompressed bytes through SHA-256. Reject unknown encodings and malformed
streams. Rewriting the manifest to match a substituted blob cannot change the
filesystem declared by the built config.

`archive.load(export, cluster, node)` measures the file again before targeting
one named node through kind with the Podman provider. It passes a process-local
`/proc/<pid>/fd/<n>` path while retaining the descriptor, and checks that the
path still identifies the open inode after the command. A true result means
only that kind exited successfully. Require the independent inventory and Pod
checks above. Do not retry by pulling from a registry. Each actual dispatch
still requires fresh target verification. Production dispatch remains unwired
until that guard and supervised recovery are integrated. The in-memory receipt
does not survive process loss. Real kind descriptor access and child lifetime
after worker loss still need qualification. A Podman cancellation probe left
internal scratch files in a private test directory. Installed runs must
separately verify their containment and cleanup.

### Recovering a worker-owned image archive

For supervised transfers, use `application.archive_cleanup.managed` with the
verified worker, build step and `adapters.image_archive.Archive`. The transient
`reserve` context used in local transport tests has no durable job and cannot
qualify worker recovery. The `ports.archive.Transfer` and `Journal` protocols
connect this application service to the existing ledger and filesystem. Reuse
them only for the single-use image archive. The adapter owns descriptors and
names. The service owns job history, lock admission and worker checks.

Reuse `job_controls.is_supervised` for lifecycle and worker ownership checks. A
matching service invocation alone cannot authorize an effect. The shared
`verified_job` guard verifies the persisted mode in the writer transaction. The
mutation guard checks that claim before waiting for the environment lock and
again under the lock. Creation, target verification, image builds and archive
publication use the same boundary. A foreground operation would need its own
execution contract.

Archive recovery checks the mode before manager inspection, after observing
loss and inside the locked writer transaction. A missing mode or a foreground
record makes recovery return false even for a committed replay. Malformed mode
data is a ledger error. Journal reservation, evidence and completion each
recheck supervised ownership in their own transaction. If ownership changes
before completion, keep the cleanup intent unresolved. Worker loss alone cannot
establish that all readers released the descriptor.

The private directory must support anonymous temporary files and user extended
attributes. Missing support refuses the operation before export. The ledger
stores commitments to ownership and content, never the private path or marker.
Anonymous reservations use a distinct scope from historical named archives.
Only the original publisher can acknowledge a newly completed cleanup. Require
confirmed release of the original descriptor, its writer duplicate and every
directory opened during reservation, publication and verification. An active
writer or a failed directory close leaves the cleanup intent open. An actual
load handoff also retains the intent, even on exit zero, because the command
result cannot establish reader closure. A selector rejected before launch has
no reader. After worker loss, `recover_cleanup` can replay an existing success.
It cannot infer release from a missing path, a stopped unit or reconstructed
inputs. A new success would require proof that the exact invocation admits no
more readers and all its descendants have exited. The current adapter has no
such proof. Leave the intent unresolved, blocking dispatch and pruning. Never
delete a rediscovered pathname.

Keep the pending archive check before generic image and effect observation. An
interrupted job must remain in reconciliation while descriptor cleanup is
unresolved. Use the same typed service observations for build and archive
recovery. An absent unit during a reserved start cannot establish worker loss
until the manager resolves the attempt. Cancellation stays pending across a
late receipt and prevents that worker from claiming the job.

### Observing supervised archive failures

Bind the existing private diagnostic sink on `ImageWorker` for publication and
on `Observers` for targeted recovery. Within one anonymous reservation,
`Transfer.publish` yields a `TransferStatus` that remembers the first transport
failure. Reuse this record only for that supervised transfer. A refused export
records `EXPORT`. A failed load records `LOAD` even when the command simply
returns false. An unconfirmed release records `RELEASE` only if no earlier
transport failure was recorded.

After leaving the mutation lock, `managed` offers the first reason through
`application.image_diagnostics.report`. Targeted recovery offers
`CLEANUP_UNRESOLVED` only after a verified pending attempt fails to settle.
Successful replay and missing attempts stay silent. The private image event
contains the archive operation, phase, reason and attempt number. Keep paths,
selectors, command output and exceptions out of the event. Sink failure never
changes the original result or authorizes cleanup.

## Comparing direct Helm ownership

Use `khufu.domain.releases.permits` for one read of a release's ledger and live
state. A `Release` scopes the name to the environment digest, namespace and
application instance. A `Revision` describes the recorded executor and
immutable chart and image inputs. The observer must establish Flux absence and
corroborate the exact executor and Helm revision on upgrade. Supply a zero
revision and absent executor only for confirmed absence. An unavailable
observation is `None` and always refuses. Labels confer no authority. Do not
cache the decision or use it as evidence of a lock or authenticated target.

Use `overrides` with the validated contract's `chart.bindings`, a Secret name,
verified `Imports` and the current scheduling snapshot. It maps declared paths
to nested values, including the imported tag and pull policy `Never`. It
reserves declared ingress fields without changing them. Supply the result as a
final values document over the consumer overlays. Never pass credential
contents. This pure comparison and projection performs no cluster operation.
Recheck the target under the worker lock and verify running Pods separately.

### Preview a local chart

Use `khufu.adapters.commands.chart.render` only with a trusted, immutable
checkout and a sanitized worker environment. Its `Preview` carries a selected
private client, chart, current import evidence and one release comparison. The
adapter reuses the release selector checks, refuses conflicting ownership and
stale scheduling evidence before dispatch, and resolves checkout paths. It
passes each values filename as a single CSV field because Helm splits
`--values` even within one argument. An owner-only temporary document contains
the projected overrides and is removed when the command scope exits.

Supply an independent `Projection` for the expected runtime variable. Its key
identifies a required direct Secret field. A missing key selects one unprefixed
whole-Secret import with no explicit variable shadow. Use `DATABASE_URL` and
`database-url` for the direct Episodic preview, and `GHILLIE_DATABASE_URL` with
no key for the Ghillie preview. Whole-Secret projection cannot attest to the
contents of the Secret.

The 30-second `helm template --dry-run=client` probe returns only a digest. The
manifest adapter uses the locked PyYAML 6.0.3 safe loader at runtime. Before
construction it rejects aliases, explicit tags, duplicate mapping keys, nesting
above 64 levels, over 50,000 parser events and renders above 2 MiB. These
limits apply after capturing Helm output. This extraction requires a single
application Deployment with one container, the imported image name, `Never`
pull policy and the exact projection. The adapter binds the release namespace
and Secret name in `SecretTarget`. An omitted resource namespace inherits the
Helm release namespace. An explicit namespace must match it.

Use `chart_workload.application_container` only for this preview. It accepts one
`apps/v1` Deployment without init or ephemeral containers. Reject image
volumes regardless of their pull policy. The container import evidence does not
cover an independent volume image. The two qualified chart shapes also allow
core v1 Services, ServiceAccounts and ConfigMaps, and `networking.k8s.io/v1`
Ingresses. Refuse other resource types until their workload semantics have been
checked. A digest covers only the rendered input, before admission or
controller changes.

A successful preview cannot verify a target, authorize a mutation, or prove
readiness. Keep child output private. Acquire the actual worker lock and repeat
authenticated observations before any future install or upgrade.

## Freezing semantic validation plans

Use `khufu.domain.plans.freeze(inputs)` to compute a plan from one resolved,
validated snapshot. The pure function neither obtains these inputs nor
authorizes a run. It produces `FrozenPlan.encoding` and a ledger `Digest` over
those exact bytes. This internal projection has version 1. It is independent of
response pagination, display and storage metadata. No `plan create` or
`plan get` handler is registered by this increment.

Pass opaque digests of the validated contract and effective workspace and
profile settings. Preserve the source revision, ordered chart overlays and
public Secret bindings. For example, an Episodic binding uses
`existingSecretName` and key `database-url`. Ghillie uses
`secrets.existingSecretName` with no individual key because the chart imports
the Secret through `envFrom`. In either case record the expected variable name.
Keep Secret contents out of the input types.

Supply the original `ImagePlan`, its successful `ImageReceipt` and the source
manifest. The reservation must match, including its attempt nonce, before
projection. Only stable identity fields enter the result. The recipe and
argument identities are digests. The build tag and nonce never enter the
encoding. The source manifest does not authorize loading or deploying an image.
Imported image identity still requires separate verification.

The compatibility input is a resolved lock digest, platform, exact node version
and a mapping of normalized inclusive version intervals. Include the application
`chart` and each required operator. The locked version must fall inside every
interval. This check operates on validated integer triples. It does not parse
Helm constraints or establish the provenance of a lock. A resolver must refuse
missing evidence and ranges it cannot represent exactly.

Preserve ordered check declaration digests and the corresponding reviewed
authorization digest for each host check. A Job has no host authorization. The
resolver must validate each declaration and bind the review to the exact
revision before calling the domain function. The presence of a digest alone
cannot authorize execution. Effects use the existing job effect vocabulary.
Never serialize the transient input object. The explicit projection encodes
compact, key-sorted ASCII JSON, preserving sequence order. Generated IDs and
timestamps belong outside this projection.

## Extending the host check

Use `khufu.adapters.doctor.inspect_async` to run the admitted probe set in an
existing event loop. The synchronous `inspect_host` wrapper calls the same
function through `asyncio.run`.

`khufu/adapters/host_files.py` reads bounded Linux metadata.
`khufu/adapters/host_session.py` inspects existing manager and bus evidence.
`khufu/adapters/commands/host.py` owns the command allow-list check, timeout
and output parsing. Keep these adapters outside the pure domain.
`khufu.domain.preflight` selects permitted probes and qualifies storage, log
drivers, controller names and systemd scopes. Its scalar `Readings` mapping and
string statuses preserve the public codes and diagnostic serialization. `Unmet`
names filesystem and mapping failure values. Discard unrecognized process
fields before presentation.

`khufu.adapters.host_engine` reads the existing schema-one SQLite `DBConfig`
graph driver for the selected root through a read-only immutable connection. It
checks for journals and changed metadata around the query. The observation is
advisory evidence for the instant sampled, never a transactional snapshot of a
running engine. Match the filesystem device to mount information, inspect the
pause scope, and use explicit log settings. A missing setting cannot be
replaced with a distribution guess. Isolate configuration, database and process
reads so an unavailable graph driver leaves the logging diagnosis intact. Pass
no runtime to `host_engine.observe` until the store is verified. This retains
unambiguous local settings without reading store or process state.

Use `host_metadata.directory` for ownership checks and `host_metadata.marker`
for typed Linux markers. Only a missing entry proves absence. A failed metadata
read leaves the observation unavailable. Boolean path predicates remain
suitable when either result withholds a command or a text reading.

Use `khufu.adapters.host_storage` for passive Podman store admission. It
recognizes the default rootless layout and the observed Rocky Linux
`catatonit -P` process by owner, executable inode, root UID mapping and exact
arguments. Unknown layouts must withhold engine queries. These checks are a
point-in-time observation. A process could still exit before invocation. Never
use them as proof of cluster ownership.

For
[kind rootless prerequisites](https://kind.sigs.k8s.io/docs/user/rootless/),
`host_files.packet_filters` combines the running kernel's configuration, loaded
modules and installed IPv4 and IPv6 module files. A file on disk does not prove
loading will succeed. Do not invoke a loader to test it.

The console supplies UID and environment to `khufu.adapters.doctor.collect`.
The resulting evidence separates metadata and tool availability from the pure
`permitted` decision. Compose `inspect_host` with
`khufu.application.doctor.diagnose`. The adapter reads Linux metadata and
selects a subset of the fixed Cuprum host catalogue. It rebuilds each command
from the catalogue before execution. Cluster queries are outside this subset,
even when the caller provides a complete cluster target. The session tools
share that catalogue but have a separate project from the four substrate tools.
Extend the single catalogue and the independent CmdMox vectors together.

Collect public scalar observations only. Discard unrecognized process data,
paths and child diagnostics. Each process has a five-second deadline and
bounded stream capture. The pure policy in `khufu.domain.preflight` supplies
the ordered check inventory, severity and remediation. The CLI adapter
`khufu.cli.doctor.response` serializes the findings through the shared
diagnostic redactor before building the existing machine response. Never send a
diagnostic stream alongside that machine document.

Keep `loginctl` outside live admission because its default bus call can
activate a service. Query the login manager using
`busctl --system --auto-start=no` for its unsigned stop delay. Withhold the
command unless an existing session and logind are observable. The effective
`systemd-oomd` watch list can differ from unit preferences and depends on
ancestor slices. Querying the daemon risks activation, so report
`OOMD_UNAVAILABLE` until a non-activating effective observation is qualified.
Treat ambiguous configuration, including rootless drop-ins, as unavailable and
withhold Podman entirely. Check both `containers.rootless.d` and
`containers.rootless.conf.d`, plus `storage.conf.d` at each configuration root.
For explicit log and manager observations, pass the vendor, system and user
roots to `host_engine.settings` in that order. Apply the system
`containers.rootless.conf` after the system `containers.conf` and before the
user file. A rootless override in an unknown location, an unreadable file or
invalid syntax prevents qualification.

Run `uv run --locked pytest -q tests/test_doctor*.py` for controlled probes.
CmdMox is development-only. Separately test an installed wheel with closed
stdin on a previously active local engine and with an isolated cold home.
Record service ownership, child activity, changes in monitored paths and both
output channels. The only permitted Podman invocation is `podman --version`
after existing runtime and storage checks. Trace failures separately from
successful opens. On Podman 5.8.2 the client attempts to create an existing
runtime directory. It must return `EEXIST`. A successful creation fails the
qualification.

## Selecting private Kubernetes clients

Under the environment lock, pass the recorded `ClusterTarget` and the submitted
environment to `khufu.adapters.private_kubeconfig.select`. A conflicting
explicit context, `KUBECONFIG` or `HELM_KUBECONTEXT` refuses selection before
any file access. Use `selectors` to project the two pinned values into an
independently sanitized child environment. Never merge the submitted
environment into that child. The kubectl and Helm builders also require
explicit arguments for both path and context. Missing or unsafe paths return
exit 6. An unrelated I/O error while opening or inspecting the private
configuration returns `SELECTION_FAILED` with exit 7.

The private path ends in `kubeconfig` within the environment's owner-only
directory. Every ancestor must belong to root or the effective user. Shared
write permission requires the sticky bit so another user cannot replace the
checked child before the client opens it. Select the original kind-generated
file without rewriting it. For an already authenticated configuration supplied
as bytes, `publish` uses an exclusive temporary file and a no-replacement link
within the pinned directory. Unsafe paths and collisions return exit 6. An I/O
failure before the link returns exit 7. After linking, a failed cleanup,
directory synchronization or verification returns exit 10. Reconcile the
destination before retry. File checks establish privacy only. The caller must
separately authenticate the node, endpoint, certificate authority and namespace
marker before effects.

Each selection reads the checked regular file through its pinned Linux
descriptor. Reuse `khufu.adapters.client_document.validate` for the private
kind shape only. PyYAML 6.0.3 supplies the event stream and syntax tree without
constructing objects. The parser bounds input to 64 KiB, 128 events and ten
collection levels. It requires a single matching cluster, context and user,
empty preferences, a loopback HTTPS endpoint at `127.0.0.1` and inline base64
data. It refuses duplicate keys, aliases, explicit tags, additional fields,
file references and credential providers. This checks structure. The observer
still has to verify TLS and compare the endpoint, CA and marker against
authenticated creation evidence.

## Checking a recorded target before effects

Use `khufu.application.target.dispatch` under the caller's environment lock. It
calls `guard` immediately before invoking the bound command once. Supply the
creation identity and private path as `Recorded` from the same authenticated
readiness record. The observer returns `Live | Failure | None`. Each call must
independently check the selected private file, inspect the pinned local
backend, obtain authenticated client and node-admin views, and report the
current effective input fingerprint. The domain function
`khufu.domain.bootstrap.recheck` shares creation checks without manufacturing a
second claim of initial absence.

For controlled worker checks, use
`TargetWorker(owner, locks, timeout).dispatch(store, recorded, observe, command)`
as the sole owner of the mutation window. The worker uses
`khufu.application.job_controls.mutation` and rechecks the claim after each
observation and before dispatch. Missing claims, changed workers, unresolved
effects, missing controls and pending cancellations raise `TransitionError`. A
busy environment raises `LockBusyError`. Keep the same ledger directory for the
worker and its lock adapter.

Only the supervised entry records a target mismatch. It checks authority again,
appends the failed transition, writes the receipt and verifies the retained
attempt inside one transaction. Any failure rolls both writes back. A failure
returned by the observer or command remains unclassified even when its exit
code matches the refusal. The standalone guard has no ledger effects.

The controlled fixture hashes the ASCII creation name with `Digest.of` and
checks it against the submitted job's environment. This only tests agreement.
An authenticated creation receipt must establish provenance before live use. Do
not nest this entry point inside `khufu.worker.main`, which already owns the
lock. Keep production dispatch disabled until a qualified observer is available.

A missing observation or mismatch returns a policy refusal. A classified host
failure retains its category. Only two matching observations let the caller
continue. Keep the same backend, client selectors and lock until the single
effect completes. Do not retain or reuse the result. The lock only coordinates
cooperating workers. The check cannot exclude external replacement after
dispatch. Live mutation dispatch and host qualification remain outstanding.
