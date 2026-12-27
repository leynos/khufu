# 1.3.1. Install the Khufu runtime from locked wheels

Status: APPROVED under the owner's marathon instructions.

## Purpose and context

A Linux user with CPython 3.14 must be able to install the four runtime
libraries without building Rust extensions. A wheel is a prebuilt Python
distribution. A fresh environment must import all four without developer tools.

## Conformance basis

At main `568e19d79cd89776ad07c6241718c335a3df4f5e`, the terms of reference,
design sections 5.3 and 5.4 and accepted ADR 0001 (task 1.1.1) govern roadmap
1.3.1. EP-M1 tests the installation prerequisite. Adapter behaviour, terminal
restoration, consumer migration and publishing remain separate work.

## Context and orientation

The root `pyproject.toml` has empty runtime dependencies and a development pin
for Cyclopts. The 1,010-line `uv.lock` supplies the resolved dependencies for
Make. The previous decision work offers no comparable lock budget. The
developer guide records local qualification commands.

## Constraints

Keep CPython 3.14, registry wheels and exact direct pins. Keep optional
acceleration optional. Never use a source build to rescue a missing wheel.

## Tolerances (exception triggers)

Use `git diff --numstat 568e19d` with additions minus deletions per category.
Exclude ExecPlans. Allow zero code, 500 configuration lines across the manifest
and lock (including platform wheel variants), and 60 documentation lines in the
roadmap and developer guide for reproduction and results. Reassess before
exceeding any limit or changing the distribution channel.

## Risks

A development environment can conceal missing dependencies. Use a new
environment without development packages. Record the platform and explicitly
identify any pre-release. A missing distribution blocks qualification.

## Verification plan

Model the runtime as the dependency closure of four exact registry pins. Each
selected distribution must have a matching hashed wheel. The installer checks
compatibility and hashes under locked resolution. Trust CPython, the registry
and uv's enforcement of locked, binary-only installation. Check the lock
entries and import the actual modules in isolation. An empty runtime must fail
the same import command. This tests packaging directly. There is no algorithmic
lemma to prove or new application behaviour for a behaviour-driven feature file.

## Plan of work and acceptance

EP-M1 starts at the repository root. Set `export UV_PROJECT_ENVIRONMENT` to a
new absolute path under the checkout's ignored build directory. Run the
following before editing and expect a missing import.

```bash
export UV_PROJECT_ENVIRONMENT="$PWD/build/runtime-red"
export UV_CACHE_DIR="$PWD/build/runtime-wheel-cache"
uv sync --locked --no-dev --no-build --no-install-project --python 3.14
for module in cyclopts cuprum femtologging espresso; do
  "$UV_PROJECT_ENVIRONMENT/bin/python" -I -c "import $module"
done
```

Move Cyclopts 4.25.2 into project dependencies alongside cuprum 0.1.0,
femtologging 0.2.0b1 and espressoTUI 1.4.0. Run `uv lock`, inspect the registry
and hashes, then repeat both checks with a fresh `runtime-green` path. Expect
four missing modules before and four zero exits after. Use an empty cache on
first green sync to exclude locally built wheels. Compare
`uv pip freeze --python "$UV_PROJECT_ENVIRONMENT/bin/python"` with the pins and
record selected wheel filenames and SHA-256 hashes. Repeat in place to check
reuse. Run `unset UV_PROJECT_ENVIRONMENT UV_CACHE_DIR` before Make. Record the
results and mark 1.3.1 only when installation succeeds. Check the diff against
ADR 0001.

Run `make fmt`, `make check-fmt`, `make typecheck`, `make lint`, `make test`,
`make test-workflow-contracts`, `make audit`, `make markdownlint` and
`make nixie` sequentially. Every gate must exit zero. Inspect
`git diff --check` and the category counts before committing.

## Idempotence and recovery

Retry a failed installation with a fresh path. Preserve the previous lock and
manifest together by reverting the implementation commit if necessary. No
cluster, published version or consumer pin changes here.

## Progress

- [x] 2026-12-27 11:19 UTC. Resolved all four wheels in a dry run.
- [ ] EP-M1. Verify installation and record the result.

## Surprises & discoveries

The registry offers a beta wheel for femtologging on this host.

## Decision log

Keep the existing Cyclopts version to isolate runtime qualification from the
open major upgrade. Test the beta as an explicit pin.

## Outcomes & retrospective

Installation evidence is pending. A dry run establishes resolution only.

## Revision note

Peer review added isolated imports and a cold cache to exclude false passes.
Record the PyPI URL and platform tag for the beta wheel. This check covers the
dependency closure only. Khufu wheel and consumer tests remain separate.
