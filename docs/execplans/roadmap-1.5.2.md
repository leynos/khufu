# 1.5.2. Validate local workspaces against the selected Khufu toolchain

Status: Integrated discovery at `e7873fa`. All nine local gates and both hosted
checks passed. Formal review and qualification after #66 lands remain open.

## Purpose / big picture

A developer should be able to inspect sibling applications from an unrelated
working directory. If the workspace names a floating toolchain or its identity
differs from the independently selected toolchain, discovery must refuse the
workspace before opening a consumer. A correct pin permits read-only discovery
of the declared applications in deterministic order.

## Conformance basis

Follow [roadmap 1.5.2](../roadmap.md), [design](../khufu-design.md) sections
4.3, 5 and 6.1, and [ADR 0001](../adrs/adr-0001-implementation-home.md),
especially the release identity and candidate rules. ADR 0002 continues to fix
the substrate. This worktree starts at 1.5.1 revision
`93f57e61b6d9b0b63d56243d345d4999a004a6a2`. Integrated with `b910a10`.
Reconcile the actual parent and its gates before publishing. Read AGENTS.md,
docs/contents.md, the 1.5.1 ExecPlan and the developer and user guides.

ADR 0001 lines 95–105 define the requirements file as the release lock and
require consumers to verify both its SHA-256 and the wheel SHA-256. Lines
127–132 distinguish the estate manifest's commit SHA from the workspace
requirement for an exact distribution version with hashes. Accordingly the
workspace carries both verified hash fields. Keep tag and commit provenance in
the release or candidate evidence, outside the workspace schema.

## Context and orientation

The 1.5.1 decoder reads a single application. Its closed-table helpers in
`khufu/schemas/contract_fields.py` already implement JSON Pointer escaping and
safe locations. A JSON Pointer identifies a field by slash-separated components
with tilde and slash escaped. Its application service
`khufu.application.contract.discover` reads a bounded checkout through
`ContractSource`, implemented by `khufu.adapters.contract.Checkout`. Reuse
those boundaries, including the shared failure envelope and exit taxonomy. Do
not apply the application's prohibition on parent paths to a workspace mapping.
Containment begins again inside each selected checkout.

## Constraints

Read only the explicitly selected local workspace and mappings. No implicit
search, network, registry queries, dependency resolution, installation, imports
from applications, hooks, prompts or credential interpolation. Never infer a
wheel hash from installed package metadata or use the workspace as its own
authority. Inputs must come from an independent local selection with known
identity. Fail closed if selection evidence is absent. Do not fetch a release
to make a unit test pass.

Keep estate governance, release receipts, runtime reporting, CLI list/get,
profile precedence, platform compatibility and check trust with their own
roadmap tasks. No new runtime or development dependencies. No release,
candidate adoption or deployment claims.

## Interfaces and dependencies

Define version 1 in the design and guides, using closed TOML tables.

- Require integer `schema_version = 1`, a non-empty `[applications]` mapping
  of application IDs to checkout directory strings and a `[toolchain]` table.
  Reuse the application identifier grammar. Resolve relative paths against the
  workspace file's directory. Permit explicit local absolute paths and sibling
  paths. Never expand shell variables or a home-directory shorthand.
- The toolchain requires `distribution` equal to `khufu-cli`, `version` in
  canonical ASCII `X.Y.Z` or explicitly selected `X.Y.ZrcN` form, and
  independent `wheel_sha256` and `release_lock_sha256` as 64 hexadecimal digits
  each. Normalize digest casing, preserve exact version spelling and reject
  tags, ranges, wildcards, URLs, local version suffixes and the unrelated
  `khufu` distribution. No implicit candidate selection or path override of a
  release pin.
- Keep immutable validated identity and workspace values in the domain.
  Share identity validation between the workspace and independent selection.
  The selection contains the actual distribution, version and both digests.
  Require the caller to supply it explicitly. An explicit local candidate may
  be used for testing via a caller-selected wheel path and independently
  measured local inputs. This does not constitute a release receipt.
- Keep TOML decoding pure in schemas. Reuse the safe field reader and separate
  workspace diagnostics from contract diagnostics. A narrow port provides
  workspace bytes and a consumer source per mapping. The filesystem adapter
  anchors mapping paths to the selected file. The application service checks
  the complete independent identity before even resolving a mapping. Until
  equality succeeds, never construct a Checkout, stat or canonicalize a
  consumer path, enumerate directories, read a contract or inspect consumer
  metadata. Then call the existing discovery service and compare each declared
  ID to its mapping key. Return immutable entries sorted by ID. Include no
  machine renderer in this service.

## Verification plan

Model a pin as a tuple of distribution, version and two digests. Both inputs
must be well formed. Acceptance requires equality of every component. Changing
even one component must prevent any consumer read. Equality is reflexive for
valid canonical values. Digest case normalization is idempotent. Trust Python's
TOML parser, standard digest implementation and the caller's independent
authority. The schema check cannot prove the identity of the bytes that were
installed. Exercise these finite rules with independent examples and generated
properties. No new solver or proof extension is warranted.

Distinguish `INVALID_TOOLCHAIN_PIN` for invalid syntax and
`TOOLCHAIN_PIN_MISMATCH` for a valid but different selection. Use stable field
pointers and the existing input and conflict exits respectively. Reject missing
evidence, unsupported schema versions, unknown fields, malformed UTF-8,
duplicate TOML keys, boolean versions, empty tables and wrong types. Return
safe deterministic alternatives without raw values, parser text or local paths.
Include invalid keys containing slash and tilde, missing checkouts and ID
mismatches. Reuse the consumer's contained-path refusal.

Generate canonical versions and one-field mutations with Hypothesis. Include
malformed digests, whitespace, Unicode digits, leading zeroes, wildcard and
range syntax, final versus candidate, and matching versions with different
hashes. A trap at the first consumer source construction records each call.
Require zero calls on invalid, missing or mismatched pins, including an
unresolvable mapping that would fail if statted. On a correct identity, require
the trap to fire so an inert fake cannot satisfy the control. Use pytest-bdd
with sibling directories, reversed declaration order, foreign working
directories and an application contract pointing outside its root. Pair a
focused syrupy snapshot with semantic assertions over code, exit, pointer and
alternatives. Verify canaries never reach errors or streams.

## Plan of work and milestones

EP-M1 delivers a usable installed workspace reader. Start with failing tests
for a valid workspace, malformed and mismatched pins and a trapped consumer.
Implement the identity model and strict parser first, then resolve checkouts
through 1.5.1 and document the public library call. In separate isolated tests,
disable the version guard and one digest comparison in turn. Require the
relevant negative case to fail on its substantive assertion. Restore only the
mutations and repeat green. Validate the documentation examples against the
actual API and check off 1.5.2 only after acceptance.

### Installed consumer witnesses

Prepare fresh sibling copies of the following revisions in the leased scratch
area. Overlay only the versioned fixtures from `tests/fixtures/contracts/` as
`.khufu.toml`. Preserve the real chart, Dockerfile and values references.

- Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` declares writable
  `/tmp`, Alembic bootstrap, the series-profile operation and the top-level
  `existingSecretName` binding.
- Ghillie `bbdfa6177783d620ec905c1f3171669bdb07c6a1` uses the nested
  `secrets.existingSecretName` binding, `GHILLIE_DATABASE_URL`, the async URI
  codec and the deterministic report operation.

Build a local wheel and a local hash-pinned requirements fixture from locked
runtime dependencies. Append a hash-pinned requirement for the actual candidate
wheel to the exported dependency list before measuring the file. Independently
read the distribution name and version from the selected wheel's single
dist-info METADATA file. Hash the entire selected wheel file and the completed
local lock with SHA-256. Compare the installed distribution version with the
selected wheel version. Never derive any of these expected values from the
workspace. Alter the wheel bytes and the lock bytes independently in separate
temporary copies and require refusal with the original workspace. Record the
candidate source revision separately. These measurements establish only a
selected local candidate. A release still requires the immutable tag commit and
both hashes verified against independent estate evidence. Exercise the
installed service from a third directory. Assert both identities and the
consumer differences above. Change one digest without changing the version,
require a mismatch, then restore and repeat. Record the exact local candidate
and commands. The local requirements fixture is test input only. It cannot
prove a published release, estate pin, driver availability, migrations or live
application behaviour.

## Concrete steps and acceptance

Run in the dedicated worktree on CPython 3.14. Capture statuses and bounded
logs with pipefail. Run gates one at a time through the designated runner.

```sh
git branch --show-current
git status --short
uv run --locked pytest -q tests/test_workspace.py tests/test_workspace_discovery.py
make fmt
make check-fmt
make typecheck
make lint
make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
git diff --check
uv build --wheel --out-dir build/workspace-wheel
uv export --locked --no-dev --no-emit-project --format requirements-txt --output-file build/workspace-wheel/runtime.txt
wheel=$(find build/workspace-wheel -maxdepth 1 -name '*.whl' -print -quit)
version=$(uv version --short)
digest=$(sha256sum "$wheel" | cut -d' ' -f1)
printf 'khufu-cli==%s --hash=sha256:%s\n' "$version" "$digest" >> build/workspace-wheel/runtime.txt
sha256sum "$wheel" build/workspace-wheel/runtime.txt
uv venv --python 3.14 build/workspace-wheel/.venv
UV_PROJECT_ENVIRONMENT=build/workspace-wheel/.venv uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python build/workspace-wheel/.venv/bin/python build/workspace-wheel/*.whl
```

Set `w` to the leased witness directory containing the prepared sibling
checkouts `episodic` and `ghillie` and empty directories `estate` and
`foreign`. Run the following command from the source root.

```sh
build="$PWD/build/workspace-wheel"
cat > "$w/estate/khufu.workspace.toml" <<EOF
schema_version = 1

[applications]
ghillie = "../ghillie"
episodic = "../episodic"

[toolchain]
distribution = "khufu-cli"
version = "$(uv version --short)"
wheel_sha256 = "$(sha256sum "$build"/*.whl | cut -d' ' -f1)"
release_lock_sha256 = "$(sha256sum "$build/runtime.txt" | cut -d' ' -f1)"
EOF
"$build/.venv/bin/python" -I - "$build" "$w" <<'PY'
import email, hashlib, os, sys, zipfile
from importlib.metadata import version
from pathlib import Path
from khufu.adapters.workspace import WorkspaceFile
from khufu.application.workspace import inspect_workspace
from khufu.domain.workspace import PinMismatchError, Toolchain
from khufu.schemas.workspace import inspection_failure

assert Path(sys.prefix) in Path(inspect_workspace.__code__.co_filename).parents
build, root = map(Path, sys.argv[1:])
os.chdir(root / "foreign")
wheel, = build.glob("*.whl")
lock = build / "runtime.txt"
with zipfile.ZipFile(wheel) as archive:
    entry, = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
    metadata = email.message_from_bytes(archive.read(entry))
assert metadata["Name"] == "khufu-cli"
assert version("khufu-cli") == metadata["Version"]
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def selection(w, requirements):
    return Toolchain(metadata["Name"], metadata["Version"], digest(w), digest(requirements))
pin = selection(wheel, lock)
assert f"khufu-cli=={pin.version} --hash=sha256:{pin.wheel_sha256}" in lock.read_text()
source = WorkspaceFile(root / "estate/khufu.workspace.toml")
first, second = inspect_workspace(source, pin)
assert first.application == "episodic" and first.storage.writable_paths == ("/tmp",)
assert first.checks.migrations == ("alembic-upgrade",)
assert first.checks.functional == ("series-profile-create-read",)
assert first.chart.bindings.application_secret == "existingSecretName"
assert second.application == "ghillie"
assert second.chart.bindings.application_secret == "secrets.existingSecretName"
assert second.environment[0].name == "GHILLIE_DATABASE_URL"
assert second.environment[0].codec == "postgresql-asyncpg-uri"
assert second.checks.functional == ("deterministic-report",)
for path, field in ((wheel, "wheel_sha256"), (lock, "release_lock_sha256")):
    altered = root / path.name
    altered.write_bytes(path.read_bytes() + b"\n")
    trial = selection(altered, lock) if path == wheel else selection(wheel, altered)
    try:
        inspect_workspace(source, trial)
    except PinMismatchError as error:
        assert error.field == field
        failure = inspection_failure(error)
        assert failure.code == "TOOLCHAIN_PIN_MISMATCH"
        assert failure.field == "/toolchain/" + field
    else:
        raise AssertionError(field)
assert inspect_workspace(source, pin) == (first, second)
print(first.application, second.application, pin.version, "both digest controls passed")
PY
```

Use the installed interpreter with `-I`, require both consumer assertions and
compare the mismatch to its exact pointer and code. Check CodeScene on changed
files and the published parent delta. Require zero exits except deliberate red
controls. Missing inputs block their checks.

## Tolerances (exception triggers)

Measure additions minus deletions by purpose with
`git diff --cached --numstat 93f57e6`, excluding ExecPlans and adjusting for
parent integration. Allow 950 Python lines comprising model and schema (261),
ports and discovery (146), tests and installed witness (540) and contingency
(3). Allow 140 fixture and snapshot lines, 120 guide and design lines and no
configuration changes. Keep code files under 400 lines. Reassess before
expanding any category or altering a design decision.

## Risks

A self-comparison would pass every well-formed pin. Require independent input
and prove each comparison matters. A workspace may legitimately name siblings.
Test that an application cannot use that freedom for its own chart paths. An
exact version alone cannot verify a wheel. Keep the two digest fields distinct
and document the caller's responsibility for provenance.

## Idempotence and recovery

Discovery performs no writes. Repeat against unchanged inputs from a foreign
working directory. Keep fixture copies and generated wheels scoped to this
task. Restore negative-control edits before staging. Repair failed gates and
repeat on the exact candidate. Revert only this task's commits on rollback. No
checkout, cluster or external release needs modification.

## Progress

- [x] 27 December 2026 13:41 UTC. Reconciled ADR 0001 and parent boundaries.
- [x] 27 December 2026. Incorporated expert review of pin provenance and access
      order.
- [x] 27 December 2026. EP-M1 installed reader and negative controls.
- [x] Integrated local gates passed with 476 tests on `c0f2e76`. Hosted runs
      52121427010 and 52121426959 succeeded on the same revision.
- [x] Repeated the installed witness and repaired malformed key diagnostics
      and workspace example placement after assessment 8122506082.
- [x] Repeated the integrated gates and installed witness on the review
      repair. See the candidate evidence for assessment 8123613955.
- [x] Local gates passed with 557 tests at
      `b1fb4e239a0c46ef87d0fe006b64e89afa7ac13b`.
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52129638247)
      and [CI](https://github.com/leynos/khufu/actions/runs/52129638254)
      passed on that head.
- [x] Repeated the installed witness for the domain repair.
- [x] Repeat integrated gates on the repaired candidate at `be2ae5a`.

## Surprises & discoveries

The release identity includes both wheel and lock hashes. Consumer contracts
remain independently rooted even when the workspace names siblings.

## Decision log

Keep a caller-selected identity separate from workspace data so the same
comparison can later use the estate manifest without network discovery.

## Outcomes & retrospective

The initial run failed to import the missing workspace modules. Replacing the
version expression with a match-all expression in one isolated pytest process
made all twelve non-exact cases fail (exit 1). Omitting the wheel field from
the comparison in a second process reached the checkout trap (exit 1). The
restored suite passed 40 workspace cases. The combined run including
application, package import and substrate checks passed 201 tests and two
snapshots. Focused Ruff, ty, DF12 Python lint and Nose passed.

At checkpoint 6479aa5 with the local implementation the wheel SHA-256 was
`a4b5a620749b734bf1fbffe9ab3a181048e066c9c83a51d307dae4d429824cca`. The
candidate requirements fixture SHA-256 was
`d488cd5b0e56ff97671d77f8b443cf3688152b0688f19b833972569195951799`. The
isolated interpreter on CPython 3.14.7 printed
`episodic ghillie 0.1.0 both digest controls passed` (exit 0). The witness
checked local selection and both pinned consumers. No release, cluster,
platform lock or application runtime was exercised.

## Revision note

Initial draft covers strict identity validation and actual consumer paths.

Expert review clarified that commit provenance belongs to release evidence.
Both hash checks now precede every consumer metadata access. The local
candidate witness measures selected files independently of workspace input.

The implementation shares the v1 TOML and identifier rules, keeps checkout
access behind exact selection and exercises both independent hash changes. The
remaining work is integration and review against the published parent.

Integration with parent `b910a109bf9bcaac402a57558307da61af469b64` passed 437
tests. Skylos flagged the adapter checkout method because the service calls it
through a protocol. A direct adapter test now changes the working directory to
a decoy after selecting a relative workspace and requires the original checkout
contents. All 41 focused workspace cases, Skylos, Nose and Ruff passed. Repeat
full gates after this repair.

The integrated wheel SHA-256 is
`1d502b122817bba19e67f157b880e05b2358910a7bb7175b819329f8dae44ba5`. The
corresponding local requirements fixture SHA-256 is
`33ff971493e5437eb412bd378121553f1fa27452c8750fb26fd7d9e14a633cfe`. The
reinstalled candidate passed both consumer assertions and both digest controls
in a fresh witness directory (exit 0).

### Integrated witness and diagnostic repair

Before editing, the clean source at `c0f2e76cf3c7f81187f6b86d789f4d955179c8a4`
had Git tree `690caae25a7ed65f52672705708458b16b370065`. Repeating the commands
above in `build/workspace-c0f2e76` produced wheel SHA-256
`f00a011ee53b634822319b8747f63b19306a8b34fca173e5ef8b4e307f86f930` and local
lock SHA-256
`2a05c7960ed320a181ead1c04f8258e1c380e79fb45daacda70105f34cf8f314`. The tree
remained clean. Both pinned consumer assertions passed, including Episodic’s
top-level binding and Ghillie’s nested binding, asynchronous URI and report
operation. Independently changing the wheel and lock bytes produced the
expected mismatch at each corresponding field. The isolated probe exited
0. These measurements establish local discovery only.

Malformed application identifiers now point to the applications table. Unknown
malformed root and toolchain keys likewise resolve to their containing table.
Valid identifiers retain their precise JSON Pointer. All nine generated key
cases failed before the repair. Restoring the original application pointer
alone failed all three application cases. After restoration, 50 focused cases
and one snapshot passed. CodeScene scored both edited Python files 10.00.

The same installed probe passed again in `build/workspace-keys` on the working
tree at the revision above with the schema and test edits. The only modified
package file was `khufu/schemas/workspace.py` with SHA-256
`eb46db14a81a6fca67e021815225c5e82e06667d85b09c74e3e2a57aaedeba3f`. The wheel
SHA-256 was `097ed00391cc99bacb3712775a7bc31e0edbae49f9d4af96e0f7d03bba239e3b`
and the local lock SHA-256 was
`c4ff659c5d6a45109de1f31deaf303a03540d24672587d0cbc7f0c250b6185f8`.

### Closed-table diagnostics after review 8122813281

At `c37bce189d3656de1b4b21e4dd0303a206640ed8` five focused cases failed.
Unknown keys matching the identifier grammar appeared in the root, toolchain
and downstream consumer diagnostics. Check generated keys after serialization
through the public envelope. The consumer case uses a real workspace file and
the Episodic checkout fixture. Preserve precise pointers for recognized schema
fields and valid application IDs.

The shared closed-table reader in task 1.5.1 now owns this decision. Remove the
workspace grammar filter, which could not distinguish a valid spelling from a
recognized field. Continue translating the public pointer and allowed
alternatives to the workspace failure without echoing the original key.

A diagnostic run loaded only the sibling `khufu/schemas/contract_fields.py`
(SHA-256 `b4ee774423c715fa3d8d8e70cda1215ae67f3d17d8136eabc054b8e4f7c2769b`)
before importing this branch's workspace and contract modules. The 53 tests in
the two workspace modules and one snapshot passed. Ruff, ty and CodeScene
passed on all three Python edits. The integrated checks below supersede this
diagnostic run.

### Integrated candidate evidence for assessment 8123613955

The nine local gates ran before the merge commit, with the working tree
containing the staged merge of `d3ea0e3` into `d92d1b1`. No unstaged changes
remained at publication. The test invocation did not capture a separate
working-tree status at startup. The suffix `khufu152-d3ea0e3.out` identifies
the incoming parent. The merge became
`526ed580dce93c4202514ee4c1820aedf05c4d37`. Running
`git merge-tree --write-tree d92d1b1 d3ea0e3` reproduced its exact tree
`1e784c402fb1dea7ff3d991af7622151f9ab1a59`. All nine gates passed, including
557 tests and six snapshots.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52127231625) and
[CI](https://github.com/leynos/khufu/actions/runs/52127231645) passed on that
commit.

With `git status --short` empty before and after the checks on that revision,
the focused workspace command passed 53 tests and one snapshot. The installed
probe above used `build/workspace-526ed58`, CPython 3.14.7 and the two fresh
consumer copies at the revisions listed under Installed consumer witnesses. The
measured SHA-256 digests were

- `khufu_cli-0.1.0-py3-none-any.whl`
  `f4efbf9971f6b80c977670edb137a82f045733436a49ea07795efec848dd7814`.
- Local candidate lock `runtime.txt`
  `a3d29617f502ab14c9968be6f04c12121f40dff2c6e53ab26b981a3cbc1cd571`.
- Source `uv.lock`
  `b02b1f76eb9ba933200156b77814f4e80a8339ef92a281811a671da253581f88`.

The isolated interpreter discovered Episodic with its writable path, migration,
series-profile operation and top-level Secret binding. Ghillie retained its
nested Secret binding, database environment name, asynchronous URI codec and
deterministic report operation. Appending a newline to a copy of the wheel
alone raised `TOOLCHAIN_PIN_MISMATCH` at `/toolchain/wheel_sha256`. Changing
only the local lock raised the same code at `/toolchain/release_lock_sha256`.
Restoring the original selection returned both identical contracts. This
qualifies installed discovery only. No cluster, platform lock, application
execution, publication or pinned adoption was involved.

## Domain boundary repair after b1fb4e2

The pre-merge warning on PR #69 still applied. The new import check failed on
the service's direct dependency on `khufu.schemas.envelope`. The model now
compares toolchains before checkout access. Discovery raises errors naming the
failed concept and leaves the exit class, pointer and public code to
`inspection_failure`. The installed probe checks both the differing component
and its translated diagnostic. Malformed declarations retain their existing
schema errors.

Reallocate unused discovery capacity and contingency to test error translation
independently. Against `d3ea0e3` the model and schema add 250 lines, ports and
discovery add 147 and tests add 538, totalling 935 of 950 Python lines. Run the
following focused check before repeating the installed probe.

```sh
uv run --locked pytest tests/test_workspace{,_discovery}.py tests/test_import_boundaries.py -q --tb=short
```

The first run passed 139 tests and exceeded the Hypothesis deadline in the
existing generated package tree test. An unchanged repeat passed all 140 tests
and one snapshot. Focused Ruff, ty, Pylint and the CodeScene comparison of the
three workspace modules passed.

### Installed domain repair witness

The probe used staged Git tree `869a92001b5b744a5d91597f10e40930575d2e8d` from
the worktree based on `b1fb4e2` exported with `git archive`. The package
subtree is `39e18697913bd75758016e8157a97e64c8077c99`. The build and probe
commands above ran against this export and fresh Git archives of both revisions
under Installed consumer witnesses, with only the named contract fixtures
overlaid. The CPython 3.14.7 isolated interpreter exited 0 with both consumers
and both digest controls passing. The measured SHA-256 values were

- `khufu_cli-0.1.0-py3-none-any.whl`
  `d055887fca46e2af6c00eedb00809bd94cdef9217adc47e50d2d14cef0478821`.
- Local requirements fixture `runtime.txt`
  `888216af1c266c18358bfe08a79144cbc1cffa0a0accef1ad4718336cbd6e9b0`.
- Source `uv.lock`
  `b02b1f76eb9ba933200156b77814f4e80a8339ef92a281811a671da253581f88`.

The altered wheel and lock each raised `PinMismatchError` on their own field.
Translation retained `TOOLCHAIN_PIN_MISMATCH` and the matching pointer.
Restoration recovered both original contracts, including the distinct Secret
bindings, migration and functional checks. This verifies installed discovery
only. No cluster or application was started.

### Integrated repair with e1f246c

The integrated run exposed DF12 R9101 in the diagnostic mapper and a missing
workspace module in the seeded import test's temporary package. The mapper now
matches domain errors structurally. The fixture copies the actual service so
the workspace import assertion runs on both the seeded and repaired trees.
Against `e1f246c` the model and schema add 254 lines, ports and discovery 147
and tests 540, totalling 941 of 950 Python lines. Four contingency lines now
cover the exhaustive match.

Focused Ruff, ty and pinned DF12 checks passed on the mapper and package test.
Adding `tests/test_package_boundaries.py::test_seeded_lint_boundary` to the
focused command above passed 141 tests and one snapshot. The installed probe
repeated on staged tree `5a1981af24deb7f5e45fed36222eb9ab925753c6`, package
subtree `d77eabbffde12ea777c79aa3c92604ba22cd6796`, before this evidence
update. Fresh archives of the same two consumers passed discovery, both digest
controls and restoration on CPython 3.14.7 (exit 0). The source lock was
unchanged. SHA-256 values were

- `khufu_cli-0.1.0-py3-none-any.whl`
  `a31664a45df917ce7930930438122d44a59c3e5739a01fa2c48818ea87f2659b`.
- Local requirements fixture `runtime.txt`
  `7184e24b554d2fe25d6e1a98ce688057fda068bac7ef3cfd4f8c083a2bf285b5`.

### Explicit domain comparison

Skylos reported SKY-U001 for the comparison reached through the nested
toolchain attribute. Discovery now calls the pure domain function
`require_match` directly with the declared and selected identities. This moves
one line from discovery to the model and keeps the total at 941. Pinned Skylos
4.33.2, Ruff, ty and the same 141 focused tests and snapshot passed.

The CPython 3.14.7 installed probe passed again on staged tree
`51ede0945d399cc292658d40b4b9f52186436cfd` with package subtree
`0d7d148e6ed80a3b8a818bd40d0b5ca0791181db`. Both consumer archives, both digest
mutations and restoration passed (exit 0). The source lock remained unchanged.
Wheel SHA-256 was
`7504b4392e7c35c0ca9ede917f6db6a98b6e6ccfd4216909a42137cf7e5694d0` and local
requirements SHA-256 was
`39bceb89f92fa29af207fea7c60dcfb51db94487977e1b13cf72509f82478344`.

### Shared diagnostic initialization

Nose reported two pairs of duplicated error constructors. Location-bearing
workspace errors now share initialization that replaces exception arguments
with a fixed message. A direct check confirmed each of the four errors omits
the location from its string and representation. Model and schema now add 261
lines, discovery and ports 146 and tests 540, totalling 947 of 950. Pinned Nose
0.20.0, Skylos 4.33.2, Ruff, ty, Pylint and DF12 passed, as did the 141 focused
tests and snapshot.

The same installed probe passed on tree
`bf8d90d7dec9b1a5b117ebbb3c09665b661ac64c`, package subtree
`020bc91af575fd89221bb20c486ee9f5ab96241b`. Both consumers, both digest
controls and restoration passed on CPython 3.14.7 (exit 0). The unchanged
source lock produced wheel SHA-256
`9021449553f08bc01722089de45986fc85035c891b6bbe0058a2c34713c33cc3` and local
requirements SHA-256
`e53a272eb9d3a23d03647429a29f5566091160ae6c09c792b6106897ee057d1d`.

The staged repair on `b1fb4e2+e1f246c` passed all nine local gates, including
578 tests. Hosted checks and review remain separate.

The integration of `7d97453` into `e5ebc92` produced `be2ae5a`. All nine Make
targets passed, including 583 tests. The local logs for `fmt`, `check-fmt`,
`typecheck`, `lint`, `test`, `audit`, `markdownlint` and `nixie` are at
`/tmp/<target>-khufu-roadmap-1.5.2-2.out`. The workflow contract log is
`/tmp/test-workflow-contracts-khufu-roadmap-1.5.2.out`. The audit excluded the
unpublished local package.

The follow-up combined `e482efb` and `4158b7b`. All nine local Make gates
passed, including 600 tests, six snapshots and 85 import-boundary checks. The
logs are at `/tmp/<target>-khufu-pr76-roadmap-1.5.2-merge4158b7b.out`.

## Installed discovery after assessment 8125647258

Hosted runs 52140843243 and 52140843265 passed on
`2c9fcd0c155fc52aeb711d6def02b15d4c018ed5` with package subtree
`060865121fc55743129578a40763dc18c4df78f4`. Repeat the installed procedure
above using `build/workspace-2c9fcd0` for the output directory. With fresh
copies of the two pinned consumers and CPython 3.14.7, both discoveries passed
from the foreign directory. Independent wheel and requirements mutations each
produced `TOOLCHAIN_PIN_MISMATCH` at the correct field. Restoring the original
selection reproduced both contracts (exit 0,
`/tmp/khufu-152-2c9fcd0-wheel.out`). SHA-256 digests were

- Wheel `9419a86eecbc840fa601a8130d433769de3603a313c8ecb23f585683390ee163`.
- Local requirements
  `7af601e32e99713fb83a24fbfc0363fc9312c838bb231117898f5a3c1430fb2c`.
- Source lock
  `b02b1f76eb9ba933200156b77814f4e80a8339ef92a281811a671da253581f88`.

## Workspace properties and operator guidance

The lead approved 1,095 Python lines for module documentation and generated
controls. Against the integrated predecessor `4158b7b`, the revised work uses
1,051 Python lines and 116 guide and design lines. Seven docstrings explain the
access boundary. The users' guide shows the Python reader and actions for each
refusal. This introduces a reader without changing a released workspace format.
No separate migration guide is indexed.

Generate non-empty reverse-ordered mappings with distinct checkout paths.
Require the sorted pairs from decoding and ordered contracts from inspection.
Exercise quoted arbitrary text against the identifier grammar and canonical
release candidates against padded parts and unsupported suffixes. In separate
scratch edits, remove mapping sorting, reverse inspection order, bypass the
identifier check, allow zero padding and restrict release candidates to `rc0`.
Each edit failed the intended property (exit 1,
`/tmp/khufu-152-props-mutations.out`). The following command passed 144 tests
and one snapshot (exit 0, `/tmp/khufu-152-props-final.out`).

```sh
uv run --locked pytest -q tests/test_workspace.py tests/test_workspace_discovery.py \
  tests/test_import_boundaries.py tests/test_package_boundaries.py::test_seeded_lint_boundary --tb=short
```

Ruff, ty, Pylint, DF12 lint, Vulture, Interrogate and Nose passed. CodeScene
scored all seven changed Python modules 10.00. The installed probe repeated on
staged tree `f8e5bff0b168da993c316b9b1ad8f53509eab0e6`, before this evidence
update, and package subtree `ef4003c6302158e6976048259dbdc1cd1811a2c4`. In
`build/workspace-props` the source lock remained unchanged. The wheel SHA-256
was `bbffd970718dc4c82e1ee6f1fc476e79bb3aff041cfa886b36fb1aef4819737a` and
local requirements SHA-256 was
`e06158321335043d96d49c9342e2ba9867f8e7faf3a7282f6609f1fb1c18fc75`. Both
consumer discoveries, independent digest controls and restoration passed (exit
0, `/tmp/khufu-152-props-wheel.out`). With the same installed interpreter and
measured selection, run the Python block after the `workspace-reader` marker
from the sibling checkouts' parent directory. Calling
`read_estate(pin.distribution, pin.version, pin.wheel_sha256, pin.release_lock_sha256)`
returned both contracts in order. The first declared writable `/tmp` and the
second declared `GHILLIE_DATABASE_URL` (exit 0, `/tmp/khufu-152-guide.out`).
These receipts qualify local discovery only.

## Combined candidate after assessment 8126193918

The merge of `6f6b7d1` and `0a35070` produced
`1f7298a1264d8a207fb3ec4ebbd9034dc4317afc`. All nine local gates passed,
including 631 tests and six snapshots. The local logs use
`/tmp/<target>-khufu152-merge0a35070.out`. Hosted
[lint-test](https://github.com/leynos/khufu/actions/runs/52144234945) and
[act-validation](https://github.com/leynos/khufu/actions/runs/52144234955) both
passed on that revision.

With a clean worktree, export that commit using `git archive`. The source tree
was `3548890a106c9906bd8143958d57faef0c3720f1` and its package subtree was
`4a458ed9e5ba59525d42747b2c6cd84f07e64fa5`. Run the installed procedure above
from the fresh export with `PYTHONPATH` unset and `build/workspace-1f7298a` as
the build directory. The CPython 3.14.7 run measured these SHA-256 digests.

- Wheel `dbeb2036eec8f1372b93875eebe89c208453aff2f48674e41c7be5af710fc3c1`.
- Local requirements
  `8e538fea111dacef65fe30a23bf77f96936f0b892ec1ee735ca50aec16090f8e`.
- Source lock
  `b02b1f76eb9ba933200156b77814f4e80a8339ef92a281811a671da253581f88`.

Fresh copies of both pinned consumer archives passed the ordered discovery
assertions from the foreign directory. Appending a newline to a wheel copy
alone produced `TOOLCHAIN_PIN_MISMATCH` at `/toolchain/wheel_sha256`. Changing
only the requirements copy produced the same code at
`/toolchain/release_lock_sha256`. Reusing the original selection reproduced
both contracts (exit 0, `/tmp/khufu-152-1f7298a-wheel.out`). The installed
`workspace-reader` example also returned both contracts with the expected
writable path and runtime variable (exit 0,
`/tmp/khufu-152-1f7298a-guide.out`). Publication and adoption remain separate.

### Integrate the current discovery contract

Merge #66 at `31ca66e` into `851af6a`. The zero-context diff for `khufu` and
`tests` has the same stable patch ID before and after the integration,
`541a1ecdb4c4fbccf8592c9f4dd4e504fa3e41ce`. Run all nine gates against the
combined implementation. Keep 1.5.2 open pending qualification after #66 lands.
If integration fails, keep the published branch intact while repairing the
candidate.

Local gates began on staged tree `25a73c5c`. The formatter updated this plan.
All nine gates passed, including 899 tests. The published tree is
`6eb227875bcea88752621e9c51b8a1fa19db3af0`.
[CI](https://github.com/leynos/khufu/actions/runs/52520518174) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52520518220)
passed at `e7873fa`. Earlier installed evidence remains scoped to its wheel.

### Repeat installed discovery on the integrated branch

At `3db4dd980748aa85f6565433e804e45721eceb99`, repeat the isolated procedure
above with CPython 3.14.7. The SHA-256 digests were:

- Wheel `89394eb053090a90d7ef4a523db4a6a18ca82b51f59edf039225b4718dc64fc1`.
- Requirements
  `1fd79c6d002f1d4f66b9c9661b9d5732b30c4369f75ebf8212d018c852df9a4a`.
- Unchanged source lock
  `114d7710bec977a60dd1a437c1274d160e7e9858c437bf3f607a7bec45d7113e`.

Episodic `93d0a3b` and Ghillie `bbdfa61` passed ordered discovery. Mutating
each digest independently raised `TOOLCHAIN_PIN_MISMATCH` at the matching
`/toolchain/wheel_sha256` or `/toolchain/release_lock_sha256` pointer.
Restoring the selection recovered both contracts. The private exports and
installations were removed. Repeat this check after #66 lands.

### Published workspace reader regression

[Review 5088969843](https://github.com/leynos/khufu/pull/69#discussion_r5088969843)
identified a gap between the installed experiment and the ordinary suite. The
reader already had a marker. The old mapping test split the Markdown locally
and never invoked the documented Python function. The documentation style guide
requires a shared loader and refusal of ambiguous examples.

Use `tests.guide_examples.example` for both the behaviour scenario and the
integration test. It checks every fence before returning the requested language
and source. The initial test rejected the unmarked guide. Mark the six
remaining fences without changing their bodies. Reverse the order of the
published workspace mappings to preserve the original scenario's ordering
control. The reader runs with prepared sibling checkouts, checks both consumer
binding paths and refuses an independently changed wheel. This exercises the
two workspace examples. It does not qualify unrelated planned commands, a live
deployment or an installed release.

On tree `4f40ff559a2c068780847f357e6c3721e3f898d7`, the following selection
passed 71 cases and one snapshot after restoring four isolated mutations.

```sh
python -m pytest -q tests/test_guide_examples.py tests/test_workspace*.py
```

Ignoring the supplied wheel, returning only the first contract, removing the
reader marker and duplicating it later in the guide each failed the reader
test. Eight loader controls include an unterminated fence and an absent
identifier. Scoped Ruff, ty, Pylint, DF12, Nose and CodeScene checks passed.

The nine sequential gates passed on `ecf61c307125baa9c45e7bb1462e082cf080f667`.
One worker passed 908 tests and six snapshots. The merge of `3800608` changed
only the parent plan. It adds installed checks of both consumers' image
bindings and proves that the external overlay exists before discovery refuses
the link.

### Instrumented reader collection

[Hosted run 52585328006](https://github.com/leynos/khufu/actions/runs/52585328006)
failed during collection on `d06ffc3`. In a fresh CPython 3.14.7 environment,
the same `runpy` import raised `AttributeError` for the SlipCover loader's
missing `get_resource_reader`. Use a file specification and execute the
published snippet as a temporary module. The test still invokes its
`read_estate` function and checks the consumer bindings and pin mismatch.

With `CHECK` set to a fresh leased directory, reproduce the focused check.

```sh
UV_PROJECT_ENVIRONMENT="$CHECK/venv" uv sync --locked --python 3.14
uv pip install --python "$CHECK/venv/bin/python" slipcover==1.1.0
"$CHECK/venv/bin/python" -m slipcover --branch --xml --out "$CHECK/result.xml" \
  -m pytest -n 1 tests/test_workspace_discovery.py
```

The original command exited 1. On tree
`24de3cb41451a5e3564692b6d28c36be8e692040` it exited 0 with 17 tests and one
pytest assertion rewriting warning for SlipCover. Returning only the first
contract from the guide in an isolated export failed the instrumented reader
test. Restoring the guide passed it. The focused run makes no claim about
overall coverage.
