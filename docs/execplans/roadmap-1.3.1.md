# 1.3.1. Install the Khufu runtime from locked wheels

Status: COMPLETE for local implementation. Renew hosted checks after edits.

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
Exclude ExecPlans. Allow 100 code lines for tests and executable workflow
steps, 500 configuration lines across the workflow metadata, manifest and lock
(including platform wheel variants), and 60 documentation lines in the roadmap
and developer guide for reproduction and results. Reassess before exceeding any
limit or changing the distribution channel.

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
mkdir -p build/.venv
export UV_PROJECT_ENVIRONMENT="$PWD/build/.venv/runtime-red"
export UV_CACHE_DIR="$PWD/build/.venv/runtime-wheel-cache"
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
- [x] 2026-12-27 11:21 UTC. EP-M1 passed cold and repeat installation.
- [x] 2026-12-27 11:42 UTC. EP-M2. Automate policy and installation checks
      after review.
- [x] 2026-12-27 12:18 UTC. EP-M3. The workflow harness passed locally.
      Hosted runs 52106656150 and 52106656151 passed on `1b7d0a4`.
      The expanded fault matrix awaits fresh hosted checks.

## Surprises & discoveries

A fresh worktree selected CPython 3.15.2t and tried to build femtologging from
source. Selection depends on the available interpreters.

The registry offers a beta wheel for femtologging on this host.

## Decision log

Restrict the manifest to Python 3.14 and prohibit uv source builds of
femtologging. Request `cpython@3.14+gil` explicitly in the guide and CI. Keep a
separate default-selection probe to expose selection regressions.

Keep the existing Cyclopts version to isolate runtime qualification from the
open major upgrade. Test the beta as an explicit pin.

## Outcomes & retrospective

EP-M2 passed both cold installation paths. EP-M3 exercised the Bash step and
caught six independent mutations. After review, all nineteen focused cases
passed. Removing each runtime import or the implementation-name assertion
separately failed the corresponding test. Each bad installation now requires
its own import diagnostic or failing assertion. Renew hosted lint-test and
act-validation before merge.

On Linux x86-64, CPython 3.14.7 and uv 0.13.2, all four imports raised
`ModuleNotFoundError` on the planning commit. The new lock installed eleven
registry wheels from a cold cache. Every import exited zero. A second sync
checked eleven packages without installing any. Installed versions matched the
lock, which records each wheel filename and SHA-256 digest.

The femtologging wheel[^1] uses
`cp314-cp314-manylinux_2_17_x86_64.manylinux2014_x86_64`. Its SHA-256 is
`ecffec727358aa37bce18579707a5636420e3b35d76d3cbf9cdf9872ad8677dc`.

## Revision note

Peer review added isolated imports and a cold cache to exclude false passes.
Record the PyPI URL and platform tag for the beta wheel. This check covers the
dependency closure only. Khufu wheel and consumer tests remain separate.

EP-M1 recorded cold and repeat installation. Consumer qualification remains
separate.

The first Markdown check found third-party licences in the probe directories.
Use the existing excluded `.venv` directory name under `build` for both the
environment and cache so the example leaves repository checks usable.

## Default interpreter correction

A fresh worktree on 27 December 2026 selected free-threaded CPython 3.15.2 and
tried to build femtologging from source. Explicit interpreter selection in the
first probe had concealed that path. With a fresh environment,
`uv sync --dry-run --locked --no-dev --no-install-project --no-build` failed
because no matching binary existed. Restrict the manifest to Python 3.14 and
prohibit uv source builds of femtologging. The lock drops wheels for other
interpreter versions. The developer example now exercises default selection.
Repeat it with a new cache, then run the ordinary project sync.

- [x] 2026-12-27 11:30 UTC. Default selection chose CPython 3.14.7 with
  the global interpreter lock enabled. Eleven wheels installed, all imports
  passed and `uv sync --locked --no-dev` installed the editable project. This
  confirms the local development workflow only.

Revision note: include default selection in EP-M1 because a clean installation
must work without an interpreter override. Renew review on the repaired head.

[^1]: <https://files.pythonhosted.org/packages/de/50/604a16c0d83219f8f0e8dff137248fdd2a636657e10a29460b1e2e66dd2d/femtologging-0.2.0b1-cp314-cp314-manylinux_2_17_x86_64.manylinux2014_x86_64.whl>

## EP-M2. Automate the installation regression check

The fresh-worktree failure demonstrated that a manually selected interpreter
can conceal a broken default. Review also identified a missing automated check.
Under the owner's authority to revise the plan, replace the original zero code
estimate with 100 net lines. The existing CI job installs uv and Python 3.14
before Rust. Allow 20 lines for a cold probe there and 80 for pytest cases,
including negative controls. Count executable workflow lines as code and
remaining workflow metadata as configuration. Keep the existing configuration
and documentation limits. The scheduled reporting jobs are already on the base
and outside this change.

- [x] 2026-12-27 11:48 UTC. Hosted probe passed on `c083dee` (run 52103576808).

Use `tests/test_runtime_wheels.py` to check the four exact direct pins against
the locked distributions, the Python range and the uv source-build guard. Run
`uv run --locked pytest -q tests/test_runtime_wheels.py` against a temporary
copy of the previous manifest and lock, then the current files. Require the
earlier configuration to fail on interpreter or build policy. Exercise a wrong
pin and a missing guard independently. These cases protect the known failure
without assuming the installer implements its flags.

In `.github/workflows/ci.yml` run the guide's isolated sync and imports before
Rust setup. A deliberately missing import must fail the probe. Repeat all EP-M1
gates, verify the hosted step on the repaired commit and renew assessment.
Revert the test and workflow change together if recovery is necessary. Retain
the working Python restriction and wheel policy.

Revision note: automate the observed regression and cold installation. The
original local evidence remains valid for its recorded host.

Peer review requires the current locked pytest environment to read the old
files as inputs. Verify each failure reason separately. Check the installed
versions and ordinary CPython 3.14 with the global interpreter lock enabled in
CI. Use one import statement with a missing first module as the negative
control. CI preselects 3.14, so retain the multi-interpreter host evidence.

EP-M2 local results on 27 December 2026. The test module run against copied
files from `e90529a` failed the interpreter and build policy cases. Replacing
only the cuprum version or removing only the source guard each failed exactly
one case. All six current cases passed. The extracted CI step failed on the
first missing import and passed unchanged in a fresh environment. Hosted
confirmation remains a separate check on the published revision.

Review identified a separate free-threaded 3.14 case. The version constraint
alone cannot distinguish that build. The guide and CI now request
`cpython@3.14+gil` explicitly. The earlier default-selection observation
applies only to the tested host.

## Review correction to EP-M2

The initial controls used local copies. The automated pytest suite now checks
the current policy and injects each of four faults into temporary copies. It
changes a direct pin, removes the build guard, widens the Python range or
changes a wheel URL. With injection disabled all four rejection cases failed
because the valid inputs raised no assertion. With injection enabled all eight
cases passed and each fault reached its own diagnostic.

CI runs the same temporary probe twice. Suppressing site packages with `-S`
must produce a missing Cyclopts diagnostic. The normal isolated run must then
succeed. Both outcomes were verified locally on 27 December 2026. Compare the
guide and workflow manually when changing either. Check that cache isolation,
interpreter request, sync flags and imports agree. CI adds the negative control
and checks installed versions programmatically.

Revision note: move the negative controls into repeatable tests. Within the
100-line ceiling, shift six lines from the pytest estimate to the CI step for
the missing-import check. Renew the hosted result before merging.

Review correction: the explicit probe alone cannot test default selection.
Repeat the isolated installation with a second empty cache and environment
after unsetting UV_PYTHON. Run the same interpreter, import and version checks
there. This uses five more workflow lines within the 100-line total. CI's
installed interpreters still bound the evidence. The two scheduled reporting
jobs remain outside the verified comparison with main.

## EP-M3. Guard the cold-install workflow

The assessment of 010be00 identified a gap. Removing the default installation
or either validation leaves the policy tests green. The real hosted checks
passed on that revision. They cannot detect their own deletion.

Exercise the actual Bash step in a temporary directory. Replace uv with a local
double recording the sync flags, cache, interpreter and environment. Run the
generated Python against controlled module and distribution data. Verify both
imports and installed versions, CPython 3.14 and the GIL check. Require the
site-disabled run to fail for the expected reason. Perturb each branch and
validation separately and require the harness to fail before restoring the
workflow. Use the existing workflow tests as a reference. No network or real
installation belongs in this unit check.

Run the new focused pytest file with the prepared interpreter, then repeat the
full EP-M2 gates and hosted cold checks. Revert this increment if the harness
cannot distinguish the deliberate defects. The original 99 lines leave one line
for this test. Following peer review allow 151 extra test lines, 250 total net
code lines against 568e19d. Other limits stand.

Revision note: add EP-M3 for review comments 8119874989 and 8119900475.

EP-M3 local evidence. The first run exposed two false passes because the
prepared interpreter could still import Cyclopts. Blocking that module
explicitly made the missing-import control effective. All eleven cases passed.
Removing the interpreter request, either sync, either positive validation or
the diagnostic check in temporary copies failed the corresponding test. The
unrelated-error case detects removal of the diagnostic check.

### Integration with the landed Episodic baseline

The candidate combining `0f5de0c` with `bf4d5c3` passed all nine local gates,
including 307 tests. The audit excluded the unpublished local package. The logs
use the prefix `/tmp/<target>-bb12e9bc-6458-4028-89d8-ebd9ea48ed1b` and suffix
`-roadmap-1.3.1.out`. Both procedures remain in the developer guide.

### Mutation working copy after assessment 8125410041

CI[^2] and Act Validation[^3] passed at
`ea08372602223ddb2881618c22eb692548ff05ff`. The pinned shared workflow at
`859416a90eb3987b46a57682c5d6b8964ad3f0a6` injects mutmut 3.6.0 with uv. Its
test working copy also needs the lock read by the wheel policy. Add `uv.lock` to
`tool.mutmut.also_copy` without changing the suite selection.

Run the following command on CPython 3.14.7 from separate fresh Git archives of
the original head and the corrected staged tree. Limit mutation execution to
one child on the shared host.

```sh
uv run --with mutmut==3.6.0 mutmut run --max-children 1
```

The original exited 1 during statistics collection after 237 passes. The
Cyclopts policy test raised `FileNotFoundError` on `mutants/uv.lock`. Staged
tree `5cfbb21b2847f21bd88899ebb307f02e71c0b97f` passed statistics collection,
clean tests and the forced failure control, then exited 0.
`uv run --with mutmut==3.6.0 mutmut results --all true` confirmed that all
three generated mutants in `khufu.pure.hello` were killed. Both copies of
`uv.lock` had SHA-256
`b8b8701a0ba1e2e6f5f9203ccbdbbabcb7cc1e5c0f1a21a84aa41df748eb9d06`. The lock
check and 27 focused runtime tests also passed.

This local run covers the pinned mutation baseline. It does not exercise hosted
change detection, publication or scheduled failure reporting.

### Registry and digest drift controls

Hosted mutation run 52141133760 passed on `27f286a` with three killed mutants.
The pre-merge review identified separate policy diagnostics needing explicit
controls. Decode an isolated lock and alter only the Cuprum entry, preserving
the other packages. Cover a directory source, absent or empty wheels, an
archive URL, a changed hash algorithm and a truncated digest. Check stderr as
well as the exit status when the site-disabled probe unexpectedly passes.

The absent list exposed a raw `KeyError` before the intended diagnostic (one
failed, 31 passed). Checking for wheels with `get` gives the same diagnostic
for a missing list and an empty one. All 32 cases passed with
`uv run --locked pytest -q tests/test_runtime_{wheels,workflow}.py`.

### Digest grammar and scoped runtime substitutions

On `c228690`, all nine gates passed with 312 tests. Hosted mutation run
52147235728 killed all three mutants. Review 6522829856 identified missing
generated coverage of malformed hash text. The initial property exposed a
`ValueError` on extra separators and non-hexadecimal input, and accepted
whitespace between bytes. Check the prefix, length and ASCII hexadecimal
alphabet separately. Keep the example table alongside generated checks. Use
scoped standard-library patches around the generated workflow runner so every
substitution is released when the probe exits.

### Revised EP-M3 tolerance and verification

The planning review reassessed the earlier 250-line limit retrospectively under
the delegated planning authority. The new ceiling is 319 net executable lines
against `bf4d5c3`, excluding the separately landed baseline in PR #72. The two
test files account for 143 and 145 lines and the workflow for 31. The extra
space keeps the malformed digest property, missing wheels diagnostic and scoped
substitutions independently testable. The guide adds 38 lines and configuration
shrinks by 62 net lines. All other limits stand.

At `7545813` all nine local gates passed with 313 tests. Hosted runs
52148198239 and 52148198218 passed and mutation run 52148234149 killed all
three mutants. The planning revision changes documentation only.

[^2]: <https://github.com/leynos/khufu/actions/runs/52139432024>
[^3]: <https://github.com/leynos/khufu/actions/runs/52139431986>
