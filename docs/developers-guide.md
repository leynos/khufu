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

`make yamllint`, part of `make lint`, checks every tracked YAML file with
`yamllint --strict` (1.38.0). `make lint-actions` validates workflow syntax
with actionlint, composite actions with action-validator, and shell scripts
with shellcheck. `make markdownlint` runs markdownlint-cli2 and the spelling
gate. Spelling uses `typos-config-builder` with scope `all`.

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
never decide application policy. `make lint` checks these static import
boundaries. See [Checking package boundaries](#checking-package-boundaries).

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

Set `@settings(deadline=None)` on a property that reads or writes files or
starts a process. Hypothesis measures its default 200 ms deadline in wall-clock
time, so a busy host fails such a property without a defect. Keep the default
for properties that only compute.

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
  repository-wide spelling. CI provisions Rust/Cargo toolchains for installing
  CLI tools, then delegates coverage generation to the shared coverage action.
  Rust lint and test tools are installed and `rust_extension/Cargo.toml` is
  passed to coverage only when the Rust extension is enabled.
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

CI installs actionlint and ShellCheck with the shared `install-yaml-lint`
action. It also provisions stable Rust/Cargo for the `mdtablefix`
`cargo-binstall` installer in both pure-Python and Rust-enabled projects. These
prerequisites do not change the selected `python_version` application baseline.
In Rust-enabled projects, the Rust lint and test cache uses the
`rust_extension -> target` workspace while retaining the tool-cache
directories; Rust-specific cache configuration and tools remain conditional on
the extension.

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

The `cli` and `tui` packages are Khufu's two clients. Application services
depend on ports, never on adapters or clients. Ports cannot depend on their
callers or implementations. Only adapters may import `kubernetes` or
`kubernetes_asyncio`. Every other package and root module must use a port.
Adapters cannot depend on application services or clients. The `schemas` and
`platform` packages supply definitions to the other layers, so they cannot
import application services, adapters or clients. Keep the two clients separate
and wire concrete adapters outside them. The domain excludes `multiprocessing`,
`subprocess` and `pty`. It also rejects explicit imports of
`asyncio.subprocess`, `asyncio.create_subprocess_exec`,
`asyncio.create_subprocess_shell`, `concurrent.futures.process` and
`concurrent.futures.ProcessPoolExecutor`. For `os` and `posix`, the blocked
names are `fork`, `forkpty`, `popen`, `system`, `posix_spawn`, `posix_spawnp`
and the `exec` and `spawn` families with suffixes `l`, `le`, `lp`, `lpe`, `v`,
`ve`, `vp` and `vpe`. Wildcard imports from those two modules, `asyncio`,
`concurrent.futures` and `pty` are also forbidden. Other asyncio primitives
remain available. The check does not analyse attribute access at runtime.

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
descriptor grants authority to act. Parse through `parse_request`, which
accepts only the declared spelling of a command. Calling the Cyclopts app
directly would also accept folded names such as `skill_path` and `DOCTOR`. Two
names that differ only by hyphens, such as `doctor` and `doc-tor`, fail
construction because Cyclopts cannot tell their folded spellings apart.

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
the client boundary. Pass tokens without the program name. The operation is a
CLI callback. It receives a generated `Request` and translates an application
outcome into a `Success` or `Failure` from `khufu.schemas.envelope`. Keep these
wire types out of application services. Return only public data. Never print
child output, write progress directly to the result streams or include
credentials in received values. The parser drops untrusted argument text before
constructing an input error. It cannot sanitize a service's own payload.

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
dispatch. Reuse it for sequential calls. Supply `items` only to present a
different command set, such as a test vocabulary. Invalid descriptors raise
`ValueError` when the object is built, and `invoke` lets that error reach its
caller if it has to build one. A broken registry is a packaging defect, so it
must not look like a failed request. Each call obtains one opaque ID before
parsing. Supply a trusted factory independent of arguments and secrets. It must
return a plain string of 1 to 128 ASCII letters, digits or characters from
`._~-`. The default uses `req_` and sixteen hexadecimal digits. A failed
factory or invalid ID produces an internal error before the operation runs and
leaves the observer unbound.

The caller binds the optional private observer when constructing `Invocation`.
It receives `("INTERNAL_ERROR", command, stage, request_id)`. The command is
the canonical name or empty before selection. The stage is `parse`, `operation`
or `render`. Successful responses use the allocated ID. Public errors omit it.
Without a bound observer the CLI retains no diagnostic. An observer failure
cannot replace the public outcome. Never send tracebacks, exception names or
argument contents to the observer or write diagnostics to the result streams.

Select commands only through `khufu.cli.registry.select_command`. It returns
the declared path with the remaining arguments and rejects any other spelling,
so `DOCTOR --help` fails like `DOCTOR`. For CLI help, pass both values to
`help_command`, which validates supplied arguments without requiring missing
operation inputs. `khufu.cli.controls` reads global controls and resolves a
help path from raw tokens, including delimiter handling. `khufu.cli.help`
presents a resolved path. Only the protocol uses these two modules, and it
keeps output routing and error containment. Preserve the spelling of option
values and positional identifiers.

Run `uv run --locked pytest -q tests/test_protocol*.py` after protocol changes.
Review the stable snapshots and the independent classifications in those tests.
The isolated wheel probe in `tests/protocol_wheel.py` checks both consumer
bindings without running a job. This is a manual gate outside `make test`. From
the repository root, use a fresh directory, install the locked runtime
dependencies and run the installed package with isolated imports and closed
standard input.

```sh
mkdir -p build
out=$(mktemp -d "$PWD/build/protocol-wheel.XXXXXX")
uv build --wheel --out-dir "$out"
uv venv --python 3.14 "$out/.venv"
UV_PROJECT_ENVIRONMENT="$out/.venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$out/.venv/bin/python" "$out"/*.whl
timeout 15 "$out/.venv/bin/python" -I tests/protocol_wheel.py </dev/null
```

The probe must exit zero after checking both smoke bindings, invalid input and
generated help. Keep `Request`, `Exit` and suggested arguments in the CLI
adapter. Translate domain outcomes into envelope records there.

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
keys on every connection. A reader requires the complete version 2 schema,
including the job history table and index. Use a writer to upgrade version 1
before observing jobs. A reader refuses an initialized database using a
rollback journal. SQLite may initialize auxiliary WAL and shared-memory files
on a cold open. Never use immutable mode here because concurrent writers can
publish new frames. Reads leave the database and existing WAL contents
unchanged. The internal `ledger_reader.SQLiteReader` shares typed queries
between both access modes. Use the context managers for connection setup and
schema verification.

For writes, open `khufu.adapters.ledger.ledger(directory)` as a context
manager. It supplies both capabilities through `Ledger`. Pass only
`LedgerWriter` to `append(store, *records)` for a parent-first batch. Busy
writers report `ledger busy`, including contention while switching to WAL. A
busy migration transaction reports `ledger migration v2 busy`. A failed schema
statement reports `ledger migration v2 transaction failed`. Setup and query
errors expose no SQL, paths, record contents or credentials. Only adapter
operations translate SQLite failures. A caller exception inside a transaction
rolls back its writes and propagates unchanged.

Both open paths read the schema version and declarations in one snapshot.
Verification borrows an existing transaction, including the migration writer's
immediate reservation. Otherwise it starts a deferred transaction and releases
it on success or failure before any change to journal mode. In rollback journal
mode this shared lock can delay a competing commit or journal change until the
competing opener reports `ledger busy`. Retry from a fresh open. Under WAL, a
reader that observed version 1 still reports `unsupported ledger settings` even
if another opener upgraded the ledger during verification. The writer rechecks
the schema under its reservation.

The adapter uses `ledger_mount.is_local` for both database and object paths. It
classifies the opened mount independently of ancestor and file checks.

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
returns bytes. For example, with the plan above and a configured directory,
resolve the reviewed plan as follows.

```python
from functools import partial

from khufu.adapters.ledger_location import read_object
from khufu.application.ledger import resolve

reader = partial(read_object, directory)
reviewed = resolve(reader, plan)
```

Refuse missing or mismatched objects. Resolving a record does not authorize
cluster mutation. If schema creation fails with
`ledger migration v2 transaction failed`, preserve the database and sidecars.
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
transaction, before it inserts the event. The internal
`khufu.adapters.job_history` module reads and writes version 2 history through
the ledger adapter. Workers and observers reuse `recover`, which applies the
same relation to the committed changes.

The writer port enforces the relation too. `Ledger.record` checks the step and
event, replays the stored history in the same transaction, and raises
`TransitionError` before inserting an illegal change. A direct caller therefore
cannot store history that `recover` would reject. Let the error leave the
transaction so that the event rolls back with it. Catching it inside can commit
an event without a history row, which `recover` refuses to interpret. Prefer
`advance`, which also derives and inserts the event. Each advance replays the
history twice, so its cost stays linear in the length of that job's history.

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
Without a mapping, an absent plan or one belonging to another environment
returns `PLAN_NOT_FOUND`. If an existing mapping references a missing job or
plan, or one from another environment, the result is `LEDGER_BROKEN_REFERENCE`.
Other transaction failures return `LEDGER_FAILURE`. The four ledger refusals
use exit 7. The service performs no manager probe or dispatch and has no public
command in this increment.

For `LEDGER_BROKEN_REFERENCE`, stop retries and preserve the ledger. Open
`read_ledger(directory)` privately. Use `lookup` to follow the `Idempotency`
record by environment, scope and key digest, then the `Job` by its ID. Verify
the environment before looking up the `Plan` by plan digest and environment.
Report only the failure category. Keep paths, keys and record contents private.
Use the task 1.3.3 logging adapter for supplementary diagnostics when
available. The ledger remains the evidence for the reservation.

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

## Running uv through the helper

Every `uv` call in the Makefile goes through `scripts/uv_gate.py`, a copy of
the helper in
[shared-actions](https://github.com/leynos/shared-actions/tree/main/uv_gate),
with one exception, which does not use the helper: the spelling baseline
requires typos-config-builder at a release tag to be called directly. The
helper cleans the environment, uses the global uv cache, runs offline first,
and goes online at most once, only when uv proves a cache entry, a managed
Python or a Git source is missing. The copy is vendored byte for byte and is
never edited in place: the concordat `uv-gate-baseline` rule audits its digest,
so the repository's file-length and scripting-stack conventions do not apply to
it, and Ruff excludes it. A caller's `UV=/path/to/uv` is honoured by putting
that uv's directory on `PATH`, so the executable must be named `uv`. A
Git-sourced tool that is not cached yet needs uv 0.11.28 or newer; with an
older uv, running the tool once with `uvx` warms the cache. `uv.lock` changes
only through a manual `uv lock`; the gates never change it.
