# 1.5.1. Discover versioned application contracts without executing code

Status: PR #66 integrates #64. The last section records the latest validation.
Formal review of the current head and qualification after landing remain open.

## Purpose / big picture

A consumer can describe its application in `.khufu.toml` and inspect the
validated description without a cluster. A misplaced operator selection must
fail at its precise location, even when nested. A chart path cannot read
another checkout. Demonstrate both outcomes with the installed library.

## Conformance basis

Follow [roadmap 1.5.1](../roadmap.md), [design](../khufu-design.md) sections
4.2, 5, 6.1 and 6.2 and ADR 0002 on the fixed substrate. Start from 1.4.2 at
`57c37172ac2863cc6b0b0fd280b766ed1e9dcfa2`. Verify its published base before
integration. Use the existing machine error taxonomy from 1.4.2. Read
AGENTS.md, the documentation contents, repository layout, developer and user
guides and the parent ExecPlan before implementation.

## Constraints

Discovery only reads an explicitly supplied consumer root. No module imports
from that root, hooks, external processes, network, chart rendering, writes,
interpolation or credential resolution. Keep platform selection fixed. No plain
credentials in contracts, diagnostics or test output. Do not add a second
parser for the same fields or duplicate the command registry. Leave workspace
pins to 1.5.2, check semantics and trust to 1.5.3, and CLI list/get and
pagination to 1.5.4. This task does not migrate any consumer.

## Context and orientation

The design's Corbusier example defines the v1 core. Use integer
`schema_version = 1`, an application ID, image context and Dockerfile, chart
directory and ordered values files, and chart binding paths for repository,
tag, pull policy and application Secret. Treat PostgreSQL and cache requests as
typed client requirements. Validate environment variable names and their source
and codec pairs against declared services. Never infer a provider from a
service name. Model health, migration, fixture, functional check, ingress,
writable mount and persistence declarations as closed typed data. Document the
exact accepted shapes, required and optional fields, enums and defaults in the
design and an example in the user guide. Keep check references inert. Container
mount names and endpoint paths are distinct from checkout paths.

Use CodeGraph to check for existing decoders and error adapters before adding
helpers. Keep the v1 field definitions and pure decoding in `khufu/schemas`,
immutable values in the domain, a narrow read interface in ports and filesystem
access in adapters. The application service coordinates these operations. Use
standard-library tomllib. Return structured problems carrying a stable code,
JSON Pointer and deterministic allowed alternatives. Map these to the existing
protocol at the client boundary. Do not include rejected values, file contents
or unfiltered parser exceptions.

### Version 1 optional declarations

Freeze the following data shapes for the first decoder. Omitted sections
declare no capability. Reject unknown keys within each declared table. An
application may use a subset of the following fields.

- `health.live` and `health.ready` are absolute HTTP path strings.
- `checks.migrations`, `checks.fixtures` and `checks.functional` are ordered
  arrays of distinct non-empty check IDs. They reference consumer operations,
  never command lines. Task 1.5.3 defines check declarations and enforces trust.
- `chart.bindings.ingress_enabled` and `chart.bindings.ingress_host` are dotted
  chart paths like the existing image and Secret bindings. Omit both when no
  ingress is requested.
- `storage.writable_paths` is an array of absolute container directory names
  without parent traversal. `storage.persistence_required` is a boolean.
  Neither field grants permission to access a host directory.
- `environment.<name>` contains only `source` and `codec`. PostgreSQL accepts
  `postgres.application-uri` with `postgresql-uri` or `postgresql-asyncpg-uri`.
  Cache accepts `cache.application-uri` with `redis-uri`. These names express
  URI requirements only. Do not construct a URL or install drivers here.

## Verification plan

Model a valid input as a finite typed tree and a root directory. A JSON Pointer
consists of slash-separated key or array-index components, escaping a tilde as
`~0` and slash as `~1`. Every closed table checks its local allowed set before
constructing values. A forbidden key added to a valid table must therefore fail
at the exact field pointer for the fixed infrastructure vocabulary. All other
unknown names fail at the containing table without echoing the key. Dynamic
mappings such as environment names may accept new names, and their children
remain closed. Reject booleans as integers. Unknown versions report
`/schema_version` and the supported set. Invalid UTF-8, duplicate keys and
malformed TOML fail at the document boundary.

For each checkout path reject absolute and parent traversal components. Resolve
existing paths including symlinks under the canonical root and verify
containment by path components, including the contract file itself before
reading. Check expected kinds, missing files, dangling links, loops, sibling
prefixes and a chart values array element escaping through a symlink. Run
discovery of the same absolute root from two unrelated working directories.
Compare complete typed results for valid input and serialized problems for
invalid input, including deterministic alternatives and stable ordering.
Include a symlinked contract pointing outside the checkout and one pointing
inside. Only the contained regular file may be read. Place fresh canaries in
rejected values and malformed TOML. Check structured errors, exception strings
and both captured streams for absence, using constant failure messages that
never print the canary. Trust Python's TOML parser and filesystem primitives.
Validation is a snapshot, never authorization for a later open. Future
execution must revalidate inputs. Hypothesis and real filesystem tests exercise
these properties directly. No solver or Rust dependency is warranted.

## Plan of work and milestones

EP-M1 delivers one installed read-only discovery operation. First write pytest
and pytest-bdd cases for the design example, both pinned consumers, malformed
input and trapped application modules. Establish a failing import before
implementing the domain decoder, then exercise the filesystem adapter and
service from a foreign working directory. Compare file contents and directory
entries before and after. Require a sentinel to remain absent, a valid typed
result and no imports from the checkout. Exercise repeated discovery and
injected unreadable files independently of host permissions.

Generate valid contracts and inject cluster engine, kind configuration,
operator chart, controller image, chart version, raw manifest, readiness
override and infrastructure lifecycle hook keys at root and nested tables.
Assert exact pointer and sorted local alternatives. Include escaped key names
and wrong types. Pair focused syrupy diagnostics with semantic assertions.
Temporarily disable one field check and one path guard in separate edits.
Require the corresponding test to fail for its intended reason, restore only
the mutation and repeat green. Document the evidence and reusable field
definitions in the developer guide. Check off the task only after acceptance.

### Consumer witnesses

Use the leased marathon snapshots at these exact revisions. Both build from
context `.` and repository-root `Dockerfile`. Check both real chart directories
and values files against the declared paths before running discovery.

- Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c`. Use
  `charts/episodic`, `charts/episodic/values.local.yaml`, `existingSecretName`
  and `DATABASE_URL`. Assert writable `/tmp` for `/tmp/episodic-object-store`,
  `/health/live`, `/health/ready`, an Alembic bootstrap reference and the
  create/read series-profile operation under `/v1/series-profiles`. The pinned
  preview lacks deployed migrations. Its temporary PGlite check cannot
  establish schema readiness. Assert the requirement only.
- Ghillie `bbdfa6177783d620ec905c1f3171669bdb07c6a1`. Use
  `charts/ghillie` and `tests/helm/fixtures/values_local.yaml` from
  `scripts/local_k8s/config.py`. Assert `secrets.existingSecretName`, `/health`,
  `/ready` and a deterministic report check. Bind the PostgreSQL URI only as
  `GHILLIE_DATABASE_URL` using `postgresql-asyncpg-uri`. The old helper supplies
  `DATABASE_URL`, which leaves the runtime in health-only mode. The packaged
  wheel lacks the runtime asyncpg dependency. Correct those consumer defects
  separately. No host dependency can prove parity.

Use minimal contract fixtures derived from those paths for CI. For local
qualification place the fixture over a fresh private copy of each pinned
snapshot outside the checkout. Resolve the real referenced files. Assert each
distinct binding and check identity explicitly. Record candidate, wheel digest,
consumer revision and commands. No cluster, image or lock is exercised here.
This evidence covers installed discovery only.

## Concrete steps and acceptance

Run in the dedicated worktree on CPython 3.14. Capture separate logs and exit
statuses with pipefail. Run each gate to completion before the next.

```sh
git branch --show-current
git status --short
uv run --locked pytest -q tests/test_application_contract.py tests/test_contract_discovery.py
make fmt
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=1
make test-workflow-contracts
make audit
make markdownlint
make nixie
git diff --check
uv build --wheel --out-dir build/contract-wheel
sha256sum build/contract-wheel/*.whl
uv venv --python 3.14 build/contract-wheel/.venv
UV_PROJECT_ENVIRONMENT=build/contract-wheel/.venv uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python build/contract-wheel/.venv/bin/python build/contract-wheel/*.whl
export WITNESS_PYTHON="$PWD/build/contract-wheel/.venv/bin/python"
"$WITNESS_PYTHON" -I - "$EPISODIC_ROOT" "$GHILLIE_ROOT" <<'PY'
import json, secrets, shutil, sys, tempfile
from pathlib import Path
from khufu.adapters.contract import Checkout
from khufu.application.contract import discover
from khufu.schemas.contract import ContractError
from khufu.schemas.envelope import encode

assert Path(sys.prefix) in Path(discover.__code__.co_filename).parents
e, g = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
episode, report = (discover(Checkout(p)) for p in (e, g))
for item in (episode, report):
    assert (item.image.context, item.image.dockerfile) == (".", "Dockerfile")
    assert item.chart.path == "charts/" + item.application
    assert item.chart.bindings.image_repository == "image.repository"
    assert item.chart.bindings.image_tag == "image.tag"
    assert item.chart.bindings.image_pull_policy == "image.pullPolicy"
    assert len(item.environment) == 1
    assert item.environment[0].codec == "postgresql-asyncpg-uri"
    assert item.environment[0].source == "postgres.application-uri"
    assert not item.checks.fixtures and not item.storage.persistence_required
assert episode.application == "episodic"
assert episode.chart.values == ("charts/episodic/values.local.yaml",)
assert episode.storage.writable_paths == ("/tmp",)
assert episode.checks.migrations == ("alembic-upgrade",)
assert episode.checks.functional == ("series-profile-create-read",)
assert episode.chart.bindings.application_secret == "existingSecretName"
assert episode.environment[0].name == "DATABASE_URL"
assert (episode.health.live, episode.health.ready) == ("/health/live", "/health/ready")
assert report.application == "ghillie"
assert report.chart.values == ("tests/helm/fixtures/values_local.yaml",)
assert report.chart.bindings.application_secret == "secrets.existingSecretName"
assert report.environment[0].name == "GHILLIE_DATABASE_URL"
assert report.checks.functional == ("deterministic-report",)
assert not report.checks.migrations and not report.storage.writable_paths
assert (report.health.live, report.health.ready) == ("/health", "/ready")

def rejection(root, pointer, allowed, canary):
    try:
        discover(Checkout(root))
    except ContractError as error:
        rendered = encode(error.failure, command="app get", request_id="probe")
        assert canary not in rendered and canary not in str(error)
        problem = json.loads(rendered)["error"]
        assert problem["code"] == "INVALID_CONTRACT" and problem["field"] == pointer
        assert problem["allowed"] == allowed and problem["received"] is None
    else:
        raise AssertionError("Expected installed discovery to reject input")

with tempfile.TemporaryDirectory(dir=e.parent) as temp:
    bad = shutil.copytree(g, Path(temp) / "nested", symlinks=True)
    escape = shutil.copytree(e, Path(temp) / "escape", symlinks=True)
    canary = secrets.token_hex(18)
    contract = bad / ".khufu.toml"
    marker = "[services.postgres]"
    text = contract.read_text()
    contract.write_text(text.replace(marker, marker + f'\nkey{canary} = true'))
    rejection(bad, "/services/postgres", ["database", "instances", "owner", "storage"], canary)
    contract.write_text(text.replace(marker, marker + f'\noperator = "{canary}"'))
    rejection(bad, "/services/postgres/operator", ["database", "instances", "owner", "storage"], canary)
    overlay = escape / episode.chart.values[0]
    overlay.unlink()
    external = (g / report.chart.values[0]).resolve(strict=True)
    assert external.is_file() and not external.is_relative_to(escape)
    overlay.symlink_to(external)
    assert overlay.is_symlink() and overlay.samefile(external)
    rejection(escape, "/chart/values/0", [], canary)
print("episodic ghillie installed discovery and all rejection cases passed")
PY
```

The two root variables point to the prepared copies. Run the witness with
assertions over the same application service and no checkout imports. Both
distinct cases must reach their assertions. A missing input blocks the witness.
Require zero exits except for deliberate red controls. Run CodeScene on changed
Python files and compare the published delta against the parent.

## Tolerances (exception triggers)

Measure net additions with `git diff --cached --numstat 57c3717` and exclude
ExecPlans. Allow 1400 Python lines covering decoder and model (500), service
and filesystem (200), tests and witness (600) and contingency (100). Allow 250
fixture and snapshot lines, 150 guide and design lines, no dependency or
configuration changes. Keep each code file under 400 lines. Reassess before
expanding any category or altering a design decision.

## Risks

The illustrative contract leaves optional declaration shapes unspecified.
Record concrete choices and verify both consumer examples before freezing them.
A syntactically valid binding may reference the wrong chart key. Assert the
actual consumer paths without introducing chart-specific validation in the
shared decoder. Ambiguous authority over infrastructure must fail closed.

## Idempotence and recovery

Repeat discovery against unchanged inputs without side effects. Keep witness
copies and build products scoped to the task. Recover from failed gates by
repairing the first diagnostic and rechecking the candidate. Restore seeded
edits before staging. Revert the isolated task commit if rollback is necessary.
No consumer or cluster state needs reversal.

## Progress

- [x] 27 December 2026 13:13 UTC. Reconciled dependencies and pinned inputs.
- [x] 27 December 2026. Revised optional shapes and consumer controls after
      review.
- [x] 27 December 2026. EP-M1 implementation and installed discovery.
- [x] 27 December 2026. Passed repository and hosted gates and published
      EP-M1 in PR #66 at b910a10.
- [x] Addressed assessment 8122062983 and requalified installed discovery.
- [x] Integrated with `53ff379`. All local gates passed with 435 tests and
      five snapshots. Hosted runs 52120947058 and 52120947134 succeeded on
      `bc8382d`.
- [x] Requalified the integrated wheel and strengthened the import control
      for assessment 8122413207.
- [x] Revised tests and evidence at `f9a3b2d` passed 437 tests and the local
      gates. Hosted runs 52122336511 and 52122336588 passed on that revision.
- [x] Reproduced the unknown-key disclosure and verified the corrected
      installed candidate against both consumers.
- [x] Candidate `bfc5511` passed 475 tests and hosted runs 52124616248 and
      52124616240. The earlier redaction evidence predates the fixed
      infrastructure vocabulary below.
- [x] The fixed vocabulary and assigned flags passed all nine gates at
      `d3ea0e3d6641997b0da1a746b9a8d006ef013a88`, including 504 tests.
      Hosted runs 52126830860 and 52126830793 passed. Local logs use
      `/tmp/*-khufu151-flags.out`. The installed witness below predates only
      the protocol change, which did not alter discovery or encoding.
- [x] 27 December 2026. Parent `ce9b896` added generated routing tests.
      Parent `4f0f1c6` corrected their assertion formatting.
- [x] 27 December 2026. Head `e1f246c` integrated `4f0f1c6`, checked both
      directory roles and passed the nine local gates with 518 tests.
- [x] 27 December 2026. Head `ba1259c` verified ingress field combinations.
      All 521 tests and five snapshots passed. Hosted CI 52133933418 and Act
      Validation 52133933476 passed.
- [x] Verify the decoder mapping controls at `4158b7b` with 540 tests.
- [x] Verify `0a35070` with 568 tests, five snapshots and both hosted runs.
- [x] Reproduce the constructor and ordering defects from 8126109003 and
      verify the corrected domain in source and installed tests.
- [x] Verify `ec82f7a` with 580 local tests and both hosted runs.
- [x] Reproduce the primitive type exceptions from 8126435518 and verify
      the fixed diagnostic on source and installed models.
- [x] Verify the integrated primitive type repair at `51bd036`. The local
      suite passed 600 tests and five snapshots with one pytest worker. Logs
      are at `/tmp/<target>-khufu-roadmap-1.5.1-primitive.out`. The audit
      excluded the unpublished local package.
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52147616159)
      and [CI](https://github.com/leynos/khufu/actions/runs/52147616367)
      passed on test merge `bd4d0553ed162283a41954220884edc98b13b987`
      into `88bcf41f537e37c0af15d8669cc3303bec65a536`. Hosted CI recorded
      742 passes and 98.20% coverage. The assessment comparison base was
      `4f0f1c61f16b3247a51009c5a0765bf5c2116097`. Recheck the integrated
      base and pre-merge testing result before merge.
- [x] Verify the decoder repair at `1d16546` and record the separate GitHub
      merge results below.
- [ ] Complete formal review of the integrated candidate.

## Surprises & discoveries

The example covers core fields but leaves some optional capabilities in prose.
The later roadmap explicitly separates check trust and CLI discovery.

## Decision log

Keep the first executable witness at the application-service boundary. This
allows real path resolution without introducing duplicate CLI behaviour.

## Outcomes & retrospective

The first focused run stopped at the missing modules (exit 2). The valid
fixtures then passed. In separate isolated pytest processes, replacing
`Table.closed` and `Checkout.require` with no-ops made the forbidden-field
property and escaping-link scenario fail respectively (both exit 1). The
unmodified 47 tests passed with one snapshot. Focused Ruff and ty checks
passed. CodeScene returned 10.00 for the seven executable modules and no score
for the domain records.

At planning checkpoint 47d5ad1 with the local implementation, the installed
wheel had SHA-256
`5fcb43adf343111c220be8f57b288ef2dd2d719231cf2f1e72d531b239a8fd0d`. The
isolated interpreter on CPython 3.14.7 printed
`episodic ghillie installed discovery passed` after reading both pinned
checkout copies (exit 0). The witness is inline so it cannot import test
helpers. Neither pinned application was run or changed.

The staged integration of `93f57e6` and `fd8dc48` had tree
`74ff7a3d79a1ecfba0e1e5d3e3a51135edf6db48` before this evidence update. All 47
focused tests and one snapshot passed. CodeScene again scored seven files 10.00
and returned no score for the domain records. Repeating the wheel commands
above with `build/contract-integrated` as the output directory gave SHA-256
`ca7de4ca50c4e88918de9ef63ecb3c5c097fca65a4e0f62e1a3fa8070b177fb9`. On CPython
3.14.7 the isolated interpreter printed
`episodic ghillie installed discovery passed` (exit 0) using fresh private
copies of both pinned revisions. This proves installed discovery only.

### Published candidate and review repair

PR #66 at `b910a109bf9bcaac402a57558307da61af469b64` passed 397 tests with one
worker. Hosted runs 52118722919 and 52118722897 passed. The audit ran pip-audit
against the locked development environment. The unpublished local khufu-cli
0.1.0 was excluded. The other 62 installed package pins are reproducible from
this revision's `uv.lock` with SHA-256
`b02b1f76eb9ba933200156b77814f4e80a8339ef92a281811a671da253581f88`. The sorted
inventory below has SHA-256
`725652590ca5a11bf6cbe246d28a3c9d850bf0de4ff0601daa800656db29469e`.

```sh
uv pip list --python .venv/bin/python --format freeze | grep -v '^khufu-cli==' | LC_ALL=C sort | sha256sum
```

Assessment 8122062983 showed that a directory predicate admitted invalid HTTP
paths. Twenty new cases failed before separating HTTP syntax and decoded parent
checks from container paths. The generated examples now vary valid application
names, counts and optional tables. Each baseline must decode before injecting a
forbidden field. A separate inventory specifies all sorted local alternatives.
Compare serialized errors across directories and check encoded failures for
generated canaries. All 77 focused tests and one snapshot passed without
changing Hypothesis deadlines. The four changed Python files scored 10.00 in
CodeScene.

The revised installed witness above ran in `build/contract-review` on fresh
copies of both pinned consumers, with wheel SHA-256
`820de8caf6262d597c0a244e69bea9d17916e1c728bb5e61ce3b68469c590047`. It printed
`episodic ghillie installed discovery and all rejection cases passed` (exit 0).
Both extra copies were removed on exit. This evidence qualifies the discovery
library only.

### Integrated candidate and import control

The clean PR #66 source at `bc8382dac7dacf874b6bdddc606b57628199ff93` had Git
tree `65452df5636e66cfa3881a6b30a8fc698e94feae`. Repeating the installed
witness in `build/contract-bc8382d` produced wheel SHA-256
`14cd3a18da4efd3b86a5408b6422fffa27fb648025d35302fd704a752359819a`. The
isolated interpreter exited 0 on fresh copies of the pinned consumers.

- Episodic preserved its local chart values, writable mount, migration and
  series checks, database binding and live and ready paths.
- Ghillie preserved its chart overlay, nested Secret binding, asynchronous
  database URI declaration, report check and health and readiness paths.
- The installed service rejected the unknown PostgreSQL operator field at
  `/services/postgres/operator` with the exact local alternatives and the
  escaping overlay symlink at `/chart/values/0` with no alternatives. Both
  failures passed the serialized error checks. No release was published.

The discovery scenario now monitors filesystem import origins and package
search locations during both calls. A subsequent deliberate sentinel import
must register and execute. Injecting an unrelated checkout module and removing
it from the module cache after each import failed the no-import assertion.
Without that mutation all 77 focused tests and one snapshot passed.

## Revision note

Initial draft incorporates Wyvern findings and the two pinned source trees.

Expert review fixed the optional declaration shapes and exact consumer paths,
added deterministic error and canary checks and clarified the limits of
installed discovery. The CLI remains assigned to 1.5.4.

The review revision adds HTTP path validation and installed refusal cases. The
integrated gates for that revision completed at `f9a3b2d`.

## Shared diagnostic correction

Review 8122813281 identified a disclosure in the shared table reader. Four new
cases failed before the repair. A valid identifier can be an unknown key, so
the public pointer stops at its containing table, including the empty pointer
for the root. Known schema fields, valid variable names and array indexes
retain their locations. Invalid variable names stop at `/environment`.

The two focused application contract and discovery modules passed 81 tests with
one snapshot. Ruff and ty passed. CodeScene scored all three changed Python
files 10.00. The updated installed probe above passed on the pinned consumer
copies with a generated unknown key in the Ghillie PostgreSQL table. The wheel
in `build/key-wheel` had SHA-256
`4843b198e8b14a8f31c7a511b423cd2241517df1c0d8f47ae1d7bfa0d864a9e7`. The
historical operator pointer recorded above predates this correction.

## Fixed infrastructure vocabulary

Review 8123000981 distinguishes the §4.2 names from arbitrary input. The
decoder supplies a fixed tuple to its closed tables. Other schemas default to
no reportable forbidden names. The generated property and both mixed-key cases
failed before correction. All 91 focused contract and discovery tests then
passed, including a snapshot and serialized near-miss canaries. Ruff and ty
passed. CodeScene scored the three changed Python files 10.00.

The updated installed witness used base
`bfc55112d3455d09bbabcbd814f96d6c0cee7fac` with the corrected `khufu/` package
tree `104e4252401d3fc9cd1da25330250973b39a2703` and unchanged `pyproject.toml`
blob `7984a5f4b5e89953a13c456c94abd13df400cff4`. Compare
`git rev-parse HEAD:khufu HEAD:pyproject.toml` after committing. The wheel in
`build/vocabulary-wheel` had SHA-256
`bd39dd611905d66625787ac4ed4db23cc84b65f6797e88f88860b1457eaf2b7b`. The
isolated interpreter passed both pinned consumer probes, the escaping overlay
refusal and both PostgreSQL key cases. Only the exact fixed operator field
extended the table pointer. This supersedes the earlier key-wheel witness.

## Directory checks and generated inputs after review 8121966753

The original 91 contract and discovery tests passed on
`7d1a7526acb1887319088372c934b67c2357ead3`. Reassessing the tolerance for the
review findings gives 1469 Python lines across the eight task files, 69 above
the initial estimate. The additional 134 test lines cover two omitted input
roles and generated properties. Each file stays below 400 lines. No runtime
dependency or configuration changed.

Both directory roles now start with a valid consumer and exercise an external
symlink, missing directory and regular file, with an exact pointer in every
case. Removing the image context yield from the in-memory discovery module
failed exactly its three cases. Removing the chart path yield instead failed
the other three. Both mutation runs exited 1. Generated tests cover symlink
chains through the public checkout port, path grammar and spelling, pointer
round trips, unknown-key redaction and arbitrary input bytes. TOML requires
escaping DEL even when the JSON string writer leaves it literal.

The developer guide records the existing boundary. The pure schema decoder
enforces v1 policy before constructing data. The domain type now describes the
data without claiming that direct construction validates the contract.
Discovery retains its documented field diagnostics and delegates protocol
failure construction to the schema. This preserves the workspace caller's error
handling and the approved application-owned chart bindings.

The two contract modules and both import boundary modules passed 185 tests and
one snapshot with one worker. Ruff and ty passed. CodeScene scored each test
module 10.00 and returned no score for the data classes. The installed probe
above passed in `build/contract-directories` on both pinned consumer copies and
all three refusal cases. The only package edit relative to the revision above
was the domain docstring. The staged package tree was
`e47501d1865f9394db0c055f48c7fdaea592424a` and the wheel SHA-256 was
`db8a2319d32af80cb43b0e78d4d23811ce04b456e32b414affca6eaac02f3504`.

Integrating `4f0f1c6` into `7d1a752` and correcting the assertion and match
style passed all nine local gates, with 518 tests and five snapshots.

## Candidate evidence and review 8124541960

At `ba1259c7a2345599b5b545e63ae6f8822d31bd32` on
`4f0f1c61f16b3247a51009c5a0765bf5c2116097`, the reported gate sequence was
`make fmt`, `make check-fmt`, `make typecheck`, `make lint`,
`make test PYTEST_XDIST_WORKERS=1`, `make test-workflow-contracts`,
`make audit`, `make markdownlint` and `make nixie`. The audit excluded the
unpublished local project. Hosted CI confirmed 521 tests and five snapshots.

Omitting either directory role independently defeated its three checks for
external links, missing directories and files. Omitting either ingress binding
defeated both the corresponding incomplete-pair test and the complete-pair
test. Ignoring a lone host binding defeated its incomplete-pair case. All five
mutation runs exited 1. Assessment 8124541960 found no confirmed runtime defect
and requested this record.

Reassess before expanding the positive mapping coverage. The integrated task
uses 1522 Python lines across eight files. Allow 1580 for direct decoder and
filesystem discovery assertions against `4f0f1c6`, retaining the existing
fixture and guide limits. Keep the approved schema and public API unchanged.

The Corbusier example declares identical database and owner names. A second
checkout uses distinct names, a different size and instance count, nested image
bindings and ordered mount paths. The original fixture checks the omitted
persistence flag and Redis protocol. A separate declaration supplies different
sequences in each check category, in a different table order.

Fourteen isolated mutations exited 1 at the intended assertions. Redirect each
check category, database and owner, and each of the three image bindings to
another field in turn. Substitute the fixture defaults for instance count and
storage, change the cache protocol, invert the persistence default, discard
explicit persistence and reverse the mount order. The unmodified focused
command above passed 106 tests and one snapshot. Ruff, ty, both Pylint checks,
Interrogate, Ambrleaks, Skylos, Vulture and Nose passed. CodeScene scored both
399-line test modules 10.00. The task now uses 1577 net Python lines.

The staged repair on `ba1259c` passed all nine local gates, including 523
tests. Hosted checks and review remain separate.

## Pre-merge controls and discovery errors after 7d97453

Review 8121966753 identified rejection cases missing from the positive mapping
checks. The revised allowance is 1,770 net Python lines for the diagnostic
boundary and a separate refusal test module. The candidate uses 1,751 lines
across nine Python files relative to `4f0f1c6`. No dependency change is
required.

The discovery service reports inaccessible declarations and inputs using
`UnavailableInputError` with field components. The port reports `SourceError`
and the adapter translates filesystem refusals there. The public entry point
maps the domain refusal through the schema, preserving `discover(source)`,
`ContractError.failure` and the workspace caller's expectations. As in
workspace discovery, retain one pure schema decoder. A replaceable decoder
would let application discovery diverge from direct validation. The import test
permits only the decoder and refusal mapper from schemas. The existing package
check forbids importing adapters.

The new import check first failed on the direct wire error dependency (exit 1,
`/tmp/khufu-151-guard-red.out`). The unreadable file control now injects the
refusal at the underlying read and confirms it was attempted. The generated
malformed document test appends an invalid UTF-8 byte to every prefix and
requires the root pointer and fixed invalid-contract code.

In fresh copies, remove each grammar independently for storage, the three
identifiers and five binding paths. Replace each protocol or codec choice with
unrestricted text, allow relative mount paths and bypass chart path validation.
Then remove the absolute and traversal checks independently. All 15 mutations
failed at the intended cases. Reintroducing the application import of
`ContractError` failed the boundary test. Each run exited 1
(`/tmp/khufu-151-guard-mutations-final.out`). The unchanged candidate passed
205 tests and one snapshot (exit 0, `/tmp/khufu-151-guard-final.out`).

```sh
uv run --locked pytest -q tests/test_application_contract.py tests/test_contract_discovery.py \
  tests/test_contract_refusals.py tests/test_import_boundaries.py tests/test_package_boundaries.py --tb=short
```

Ruff, ty, Pylint, DF12 lint, Interrogate, Vulture and Nose passed. CodeScene
scored the eight changed Python files 10.00. The installed probe above used
`build/contract-refusals` and fresh copies of the pinned consumer snapshots.
The staged package tree was `20f02c484fcc632274a84556a24d217e4f4ab54c`. Wheel
SHA-256 `add7458bb68c32f7a7c696a7f93a36ea449d32687cf12850ea9bec3a93f7c6c9`
passed both consumer discoveries and all three refusal cases (exit 0,
`/tmp/khufu-151-guard-wheel.out`). The integrated results follow.

All nine local Make gates passed on the candidate published as `4158b7b`. The
regular and instrumented runs passed 540 tests. Tracked coverage was 98.26%.
Logs use `/tmp/<target>-khufu-roadmap-1.5.1-2.out`. Hosted CI 52139271068 and
Act Validation 52139271076 passed.

### Constructor invariants after review of 6504820

The lead approved 2,100 net Python lines for shared domain validation, typed
path roles and direct construction controls. The staged change uses 1,984
against `4f0f1c6`. This supersedes the earlier decoder-only validation
decision. Every model enforces its requirements on construction. The schema
shares the domain patterns, choices and predicates to preserve leaf
diagnostics. Static path roles preserve the installed string interface. Section
6.2 requires the application binding names, which select no Helm operation.

The public discovery wrapper retains its documented schema exception so
workspace callers can handle decode and source failures together. The inner
operation raises a domain error for unavailable inputs. A rejecting source
double and a missing overlay exercise both refusal points without selecting
wire failures. Neither the domain nor the inner operation constructs a JSON
Pointer or assigns an exit code.

The focused command above first failed all 25 direct construction controls on
the prior implementation (exit 1, `/tmp/khufu-151-guard-domain-red.out`). After
the repair and additional role, persistence and source checks, 233 tests and
one snapshot passed (exit 0, `/tmp/khufu-151-guard-domain-final.out`). Focused
Ruff, ty, Pylint, Interrogate, DF12 lint, Vulture and Nose passed. CodeScene
scored all four changed Python files 10.00.

The installed probe above used fresh copies of the pinned snapshots and
`build/contract-domain` with package tree
`a44754ec1723b094e5d6dcd014a30eef920e9319`. Wheel SHA-256
`2756c43f109e45509141e404c009970c78db73de6cfc039c6fbde2270e2fd6f8` passed both
consumer discoveries and all three refusal cases (exit 0,
`/tmp/khufu-151-domain-wheel.out`).

All nine integrated gates passed on `0a350707d200f889f38433d06dc52d370b21cd43`.
Local logs use `/tmp/<target>-khufu-pr76-roadmap-1.5.1-domain-controls.out`.
The suite passed 568 tests and five snapshots.
[CI](https://github.com/leynos/khufu/actions/runs/52143820483) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52143820570)
passed on this revision. The audit excluded the unpublished local package.

### Nested requirements and canonical environment after 8126109003

The original direct constructor failed all twelve new controls. Eleven
replacements supplied the wrong model, including a Boolean in place of
PostgreSQL and invalid services with no environment references. Reversing the
two valid Corbusier variables also broke equality. Require the nested types
before following references and canonicalize environment order in the domain.
Keep the decoder's ordered traversal for deterministic invalid field
diagnostics.

The same focused command passed 245 tests and one snapshot. Ruff, ty, Pylint,
DF12, Nose and CodeScene passed. The Python change totals 2019 of 2100 net
lines against `4f0f1c6`. The installed command above ran against staged tree
`195117b9dbd841d7316034701b795dea0a35baa5` and package subtree
`26689f1a417cef660c88876ca368a783e8ecd2ab`. The CPython 3.14.7 wheel SHA-256 was
`411058395e83ea87b8c48bf767499170a74e1f8c0a5e8dbdaaf7408a7a1b210c`. Both fresh
consumer archives and all three refusal cases passed (exit 0). An isolated
installed check also reversed the Corbusier bindings and confirmed equality
after reconstruction. A Boolean database, absent chart, database in place of
cache and null variable each raised the fixed ValueError. These checks cover
discovery and direct construction only.

### Primitive type refusal after assessment 8126435518

All nine local gates passed at `ec82f7a4d74cfdaad1a70f430eb8c3710e45765b` with
580 tests and five snapshots. Local logs use
`/tmp/<target>-khufu-roadmap-1.5.1-final.out`.
[Hosted CI](https://github.com/leynos/khufu/actions/runs/52145180738) reported
722 tests, five snapshots and 98.19% coverage. Its audit excluded the
unpublished package.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52145180779) also
passed. These results precede the following repair.

The first focused direct-construction run produced 16 failures. Non-text
arguments reached path or regular expression operations, and unhashable values
reached set or dictionary lookups. Validate the primitive type before those
operations and require the complete fixed ValueError message. The focused
command above passed 265 tests and one snapshot after the repair. Ruff, ty,
Pylint, DF12, Nose and CodeScene passed. The Python change totals 2046 of 2100
net lines against `4f0f1c6`. The domain module has 338 lines.

The installed probe used a fresh Git archive of staged tree
`b07e8bc0be999c97f10b83903f0e2f0519ad58ea`. Compare the following Git objects
with the candidate using the following command.

```sh
git rev-parse HEAD:khufu HEAD:pyproject.toml HEAD:uv.lock
```

- Package subtree `8bf55fd66b95283fcb7d66c791debf9488b47f32`.
- Project metadata `7984a5f4b5e89953a13c456c94abd13df400cff4`.
- Dependency lock `7d734d3d6d7dc90436e15e5e1b36b599aaeb9203`.

The CPython 3.14.7 wheel SHA-256 was
`df37e02c8f4f81fffc793273aff33f705c30e4222aa37b6539b9ff630337c0b2`. Both fresh
consumer archives and all three refusal cases passed (exit 0). From outside the
checkout, the isolated interpreter also verified equality after reversing the
Corbusier environment and rejected nine malformed direct inputs with exactly
`Invalid application requirement`, including a null image context, unhashable
sequence elements and a list used as a variable source.

## Discovery boundary follow-up

The lead approved one private orchestration module and a revised ceiling of
2,280 net Python lines against `4f0f1c6`. Malformed declarations still carried
a schema exception through discovery. Separate that path from the public
compatibility facade and check that invalid bytes never reach input checks.
Keep the one decoder, exact public errors and the domain vocabulary in §6.2.
Run the focused refusal and boundary suites and the installed probe above.

Both new malformed-input controls first failed because discovery exposed
`ContractError.failure` for invalid encoding and an incompatible codec. The
private use case now accepts a callable from the existing facade, which binds
only the fixed schema decoder. A malformed declaration reaches discovery as
field components and ordered alternatives without exception context. The schema
creates a failure only when requested. Escaped keys round-trip, and an opaque
in-memory source proves the supplied decoder drives all four input checks in
order. The public signatures and wire taxonomy remain unchanged.

The five focused modules above passed 270 tests and one snapshot. Ruff, ty,
Interrogate, Pylint, DF12 lint and Nose passed. CodeScene scored each touched
Python file 10.00. The change totals 2,168 net Python lines against `4f0f1c6`.
Staged tree `8482f9e70ad4b17ef764224b5b023008a217278d` produced wheel SHA-256
`21f3599075f70fa955a74fd32a346b68685e489ee85f8ed63da08cefc2276c8a`. The
isolated probe above passed both pinned consumer copies and all three negative
cases on CPython 3.14.7. Logs are `/tmp/r66-red.out`, `/tmp/r66-green.out` and
`/tmp/r66-wheel.out`. No cluster was involved.

### Decoder repair gate results

PR #66 head `1d16546642537751c7d3d438647c7be2c273a3c3` has local gate tree
`0b891a4d46d96287a9dc9d6ba9d93d5ee121f949`. All nine Make targets exited zero
in sequence. Logs are `/tmp/<target>-khufu-roadmap-1.5.1-0b891a4d.out` for
`fmt`, `check-fmt`, `typecheck`, `lint`, `test`, `test-workflow-contracts`,
`audit`, `markdownlint` and `nixie`. Pytest passed 605 tests and five snapshots
in 32.82 seconds with one worker. The audit excluded the unpublished local
package `khufu-cli` 0.1.0.

GitHub tested merge `f1aafcfd7cea28e105e690a8565750c72b1d00f8` of that head into
`91abde7b86628f14b47b7b173359dad9004f5000`.
[CI](https://github.com/leynos/khufu/actions/runs/52152629079) reported 760
passes, five snapshots, one warning and 98.12% coverage. Its separate workflow
suite passed 84 cases.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52152629248)
passed 760 tests and five snapshots. Refresh the user documentation, property
and proof, and domain architecture warnings before merging.

### Integrate the reviewed protocol boundary

Merge #64 at `1afad43` into `041e51c` without rewriting the published history.
The resulting tree before this note and the roadmap correction is
`4618fd701b408322f38c955d5e9aebf687508ad5`. The contract modules and contract
tests retain their existing content. Run all nine gates against the combined
registry, protocol and discovery implementation. Check the real predecessor
after it lands and keep 1.5.1 open until then. A failure during integration
must leave the published head intact until the repair passes.

Tree `58ce6c848ff3a110307597200a9a764cb7394f2d` passed the nine local gates
with 836 tests and five snapshots. Lint included 145 boundary cases. Logs use
`/tmp/<gate>-khufu-roadmap-1.5.1-58ce6c84.out`.
[CI](https://github.com/leynos/khufu/actions/runs/52518350588) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52518350550)
passed on `ec9b875`. The installed consumer evidence above concerns earlier
wheel builds.

## Installed witness review follow-up

The
[image binding review](https://github.com/leynos/khufu/pull/66#discussion_r5089197462)
and
[containment review](https://github.com/leynos/khufu/pull/66#discussion_r5089197468)
identified two ways for the installed witness to pass without exercising the
claimed behaviour. The witness now checks all three image bindings on each
consumer and verifies that the escaping link resolves to the intended external
regular file before calling discovery.

A fresh Git archive of `31ca66e7a90a667f240cca9e7ac6adf854a0a63b` produced
wheel SHA-256
`6d28e1afb319c36bd25df7e05cb261d71bf04704e0ffb80ba113fa2946ce1f7e` on CPython
3.14.7. The package tree was `7c0d20676b5825891bab8b5157f16f938da46191`. The
two consumer archives used the exact revisions above. Each received the
corresponding `tests/fixtures/contracts/<name>.toml` as `.khufu.toml`. From the
directory containing these copies, run the witness above with these arguments.
Set `WITNESS_PYTHON` from the repository root first, as the command block does,
so that the isolated interpreter has an absolute path.

```sh
export EPISODIC_ROOT="$PWD/episodic"
export GHILLIE_ROOT=ghillie
```

For each consumer separately, prefix one image binding at a time with `worker.`
in its contract copy. All six changes passed the old witness and failed the
revised assertion for the changed field. Restore the original fixture after
each change. With the relative root, an added existence check failed on the
previous link. Substituting a dangling link or a link to the escape copy's own
Dockerfile failed the new precondition before discovery. Both restored fixtures
matched their originals byte for byte. With both relative and absolute Ghillie
roots, the revised witness exited zero after checking both applications and all
three refusal cases. This establishes installed discovery only. No cluster or
image build was involved.

### Recheck the protocol parent

After integrating `a94d5fa`, all nine gates passed on `ed6d7c47` with 867 tests
and five snapshots. The CPython 3.14.7 wheel SHA-256 was
`5eaad8a5336475266edb6b7245bcf58ddac8e2a0f7e6bad6a77de5a7db4e0a36`. All 23
package files matched. The pinned archives passed discovery and three refusals
with mixed, absolute and relative roots. All six altered bindings escaped the
old witness and failed the revised one. Both invalid link controls failed.
Restored fixtures matched and cleanup completed. The receipt SHA-256 was
`48cef8f1840deb9e4003486bc9d03a7cdac22bf01990ba9e11ad7d83b38b3cb7`. The open
parent still requires qualification after landing.

### Formal review of 2 January 2027

The review of `aff4c5b396862a996cec5bc2a5cfba0694eb6a33` found that no suite
test used a relative checkout root, so the suite could not detect a root that
followed the caller's directory. `tests/test_contract_roots.py` now places a
different application at the same relative path in a second directory. The test
fails when `Checkout` keeps the unresolved root. A property test also covers
every construction order of four environment bindings. The witness instructions
now set an absolute interpreter path.
