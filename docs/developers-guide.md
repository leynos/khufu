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

Khufu is designed but not yet implemented. Its developer-facing architecture
lives in the [Khufu design](khufu-design.md); this section records the
conventions a contributor must know before implementation begins.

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

The distribution is named `khufu-cli`; the planned package installs the `khufu`
import package and the `khufu` command, as
[ADR 0001](adrs/adr-0001-implementation-home.md) records. The current package
contains the template stub, and the command arrives with the roadmap 2.x
implementation.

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
application services to coordinate effects through ports. Keep espresso imports
inside `khufu/tui`. A machine-mode entry point importing `khufu.tui` would load
terminal code even when no inspector was requested.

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
concrete adapters outside them. The domain check includes explicit imports of
asynchronous subprocess APIs. Importing an unrelated asyncio primitive is
allowed. The check does not analyse attribute access at runtime.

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

The adapter checks ownership, permissions and symbolic links in executable
paths and compares file identities across fresh doctor probes. This assumes the
owner and system administrator are trusted. These metadata checks cannot
exclude a same-user replacement after the last check. The adapter fixes the
provider and pipes a dedicated catalogue's `printf %s` stage into kind. This
transports bounded public JSON only. Never use this argv technique for
credentials. Both output streams are discarded. A zero status still requires
authenticated observations. Treat interruption and timeout as uncertain effects
and reconcile before retrying.

### Inspecting candidate platform inputs

Use `khufu.platform.lock.PlatformLock(source)` for static inspection of TOML
bytes. Construction validates the closed format and freezes its complete
canonical JSON encoding. The lowercase SHA-256 `digest` covers the model,
including the evidence identifier. Preserve the receipt separately so that it
can refer back to this digest. A parsed model cannot authorize deployment.

Format `1` targets the current Linux amd64 candidate. It requires the complete
tool, image, chart, schema and shared fixture inventories. Use a two-component
HTTPS source repository, a full lowercase Git SHA-1 revision and a lowercase
SHA-256 artefact digest for each source. Null identifiers are invalid. Record
one exact three-part release per tool, image and chart. For Helm, the artefact
is the executable. The node version identifies Kubernetes. Keep the registry
repository free of tags and derive the immutable node reference from its
digest. The initial Podman and kubectl sets each contain one exact version.
Optional components require a reviewed schema extension before use.

Record all four application charts and both operator charts. Preserve each
source `kubeVersion` as `kube_version`, using the empty string for absence.
Parsing does not evaluate these constraints. Pin the CNPG Cluster and
Hyperspike Valkey schemas by exact group, version and kind. The fixtures table
binds the Nile Valley JSON bundle and schema sidecar to one revision with
distinct digest fields and versioned identifiers. Check authoritative bytes and
source ownership before populating any release.

For a resolved cluster configuration, `lock.fingerprint(configuration)` uses
the same versioned encoding as `Creation`. Only public, effective JSON inputs
belong in this mapping. The caller still resolves defaults and validates the
topology. A changed node, lock or effective setting changes the fingerprint.
The existing candidate remains independent of this unqualified inventory.

Production code must enter through `khufu.platform.resources.load_lock()`. It
accepts no paths or overrides. Missing or unreadable package data raises
`PLATFORM_LOCK_UNAVAILABLE`. Invalid TOML or schema violations raise
`INVALID_PLATFORM_LOCK`. Until receipt verification is implemented, even a
well-formed inventory raises `UNQUALIFIED_PLATFORM_LOCK`. The current wheel
deliberately ships no lock. Keep synthetic vectors in the test tree.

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

After protocol changes run the focused suite.

```sh
uv run --locked pytest -q tests/test_bounds*.py tests/test_page_identity.py tests/test_protocol*.py
```

Review the stable snapshots and the independent classifications in those tests.
The isolated wheel probe in `tests/protocol_wheel.py` checks both consumer
bindings, two-page listing and report reconstruction, terminal cursors,
generated help and rejection of invalid input without running a job.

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

Compose `application.profiles.Profiles` with the `ProfileStore` port in the
console. Resolve the host configuration root there and pass it to the file
adapter. The adapter serializes cooperating editors using an exclusive lock on
the private directory. Each change starts from a fresh bounded snapshot and
replaces it atomically. Readers get detached values. Keep the versioned storage
codec private to the adapter. The list revision covers sorted names because no
other content appears in a page.

The console passes its environment explicitly to separate inspection and
profile handlers. Inspection reads names only and maps unsafe storage to an
inventory failure. Only creation can initialize the directory. Update and
delete pass `create=False` to the store and check the target under the same
writer lock as the edit.

Use `cli.profiles.effective` to interpret a parsed profile inspection or a
future plan or run request. The service accepts sparse typed workspace and
application settings as separate layers for future readers. Always reuse
`domain.profiles.resolve`. It validates even shadowed values before returning
each winning value with its source. Unset budgets stay absent. The platform
lock remains outside this map. Avoid storing secrets in names or settings.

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
reads so an unavailable graph driver leaves the logging diagnosis intact.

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

## Operator admission

The environment worker owns one reconciliation boundary for CNPG and Valkey. Use
`khufu.application.operators.reconcile_operators` only with a qualified
packaged lock under the environment mutation lock. The current loader refuses
all candidate locks, so the coordinator remains unwired. Application charts
cannot override the pins.

The `OperatorInstaller` port binds reads and writes to the authenticated
environment. Its adapter must verify inventory ownership and account for every
expected CRD, deployment and webhook service from verified chart bytes. Report
complete absence only after checking every component. Raise on partial
inventory, uncertain reads or target changes. Project each required webhook
service to its count of ready endpoints and each controller to its generation,
observed generation and available replica count. The coordinator requires
non-empty sets and an established matching schema before returning.

Installation is create-only. Record intent before effects and the observed
outcome afterwards. Recheck absence before writing. If interrupted, retain the
inventory and restart from observation. A changed schema requires an explicit
platform upgrade plan or recreation. The ordinary worker cannot repair it by
reapplying a chart.

## Local database rendering

The CNPG projection in `khufu/platform/cnpg.py` accepts a validated lock, the
exact fixture bytes and an application target. The shared fixture reader checks
the SHA-256 digest, bundle identifier, operator version and resource identity.
Nile Valley owns schema validation. Before any worker submission the packaged
installation still needs to verify the locked CRD schema and the operator gate
must pass.

The small overlay preserves the estate resource budget, uses a digest-pinned
database image and requests a single instance with 1Gi of default storage. The
application label uses at most 50 lower-case DNS characters to reserve suffix
space. Hyphens become underscores only inside the prefixed database and user
names. For example, `demo-app` in `local` uses `user_demo_app`, Secret
`demo-app-pg-app` and service `demo-app-pg-rw.local.svc`. Keep HA, failover,
backups and restore out of coverage claims.

The test-only bundle in `tests/fixtures/platform/shared-fixtures.json` comes
from Nile Valley revision `b6d8df1f0e9ebe132c14a89fa0c81f772c14a34d` at
`fixtures/platform/shared-fixtures.json`. Its SHA-256 is
`9f9838fcb5d4e722a463179e6e587ce7b3919065985eb509574163176341d25b`. It carries
no qualification or release authority.

## Local Valkey rendering

Use `khufu.platform.valkey.render_valkey` with the same target, lock and
digest-checked fixture bytes as the CNPG renderer. Only the exact
`hyperspike.io/v1` Valkey shape with one node and zero replicas can serve
`single-primary`. A clustered request returns `UNSUPPORTED_SERVICE_TOPOLOGY`.
The projection requires the pinned password reference, disables anonymous
access and leaves the cloud storage class out of the local request. For
example, Corbusier in namespace `local` needs the `password` key of
`corbusier-valkey-auth` in that namespace.

The projection does not authorize creation. Qualification still requires schema
validation, authenticated service discovery and the application transaction
checks on the installed operator.

Both renderers call `encode_resource` in the fixture module. It carries only
admitted resource identity, fresh local metadata and the explicitly projected
specification into canonical JSON.

## Application URI bindings

Use `SqlIdentity` for explicitly declared application owner and database names
when calling the CNPG renderer. The generated names above apply when no pair
was declared. For example, Ghillie requests the database and owner `ghillie`, a
`postgresql-asyncpg-uri` and the application Secret key `GHILLIE_DATABASE_URL`.
Corbusier uses `postgresql-uri` and `redis-uri`. Redis credentials have an
empty username and no database path.

The worker passes the last completed binding and current metadata to
`khufu.application.bindings.refresh`. The `BindingWriter` port must confirm the
target, application Secret ownership, UID and resource version before reading.
It must transport encoded bytes through protected storage or stdin and redact
failures before logging. URI payloads are credentials even after percent
encoding. Only the binding metadata may enter a receipt. A changed source,
destination, codec or endpoint requires delivery and a successful workload
restart before recording the new receipt. The production worker and installed
services remain prerequisites for live delivery.

## Data-service observations

The worker must open a bounded in-cluster session with the application binding
and independently verify authentication before exposing the session. The
protocols in `khufu/ports/service_checks.py` require the observed binding,
including the actual Secret revision. A connection accepting anonymous requests
cannot satisfy the contract.

Use `check_postgres` to verify the effective role and database and
`check_cache` to verify authenticated PING and a namespaced write and read. The
cache probe requires exclusive creation with a 60-second lifetime. When
transactions are declared, issue MULTI, GET, STRLEN and EXEC on one connection.
Check both queue acknowledgements and both replies. Cleanup uses an atomic
compare-and-delete script to avoid removing a replacement. A denied script or
missing deletion acknowledgement fails the check. The expiry limits leftovers
after loss of the session.

These are application checks over a session port. Qualification still requires
a real in-cluster worker, supported client permissions and the consumer's own
transaction scenarios.
