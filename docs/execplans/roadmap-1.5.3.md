# 1.5.3. Declare checks and enforce host trust

Status: Integrated discovery at `364ae00`. All nine local gates and both hosted
checks passed. Formal review and qualification after #66 lands remain open.

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Branch: `roadmap-1.5.3`

Roadmap item: `1.5.3` in `docs/roadmap.md`

## Purpose / big picture

Applications already describe check IDs in their versioned `.khufu.toml`
contracts. This task gives those IDs typed declarations and makes planning
refuse a trusted host operation unless the reviewed plan explicitly authorizes
it. A Kubernetes Job check may be planned from declared data. A host entrypoint
is trusted application code and may perform migrations, fixtures, or
assertions. It cannot provision or tear down infrastructure.

After this work, malformed declarations produce stable field diagnostics, a
valid declaration produces a deterministic typed check, and a host entrypoint
without exact reviewed authorization is refused before any effect boundary.
Authorization is bound to the reviewed application revision, check ID, and
complete declaration including entrypoint.

## Conformance basis

- Roadmap item 1.5.3, which depends on 1.5.1.
- `docs/khufu-design.md` §6.2 for inert check references and §6.3 for required
  check fields, Kubernetes Job defaults, Secret references, explicit host
  trust, and the prohibition on shell execution and infrastructure lifecycle
  work.
- Accepted ADR 0002 for the fixed substrate and ADR 0003 for the shared
  execution engine and dependency direction.
- `docs/terms-of-reference.md` and `docs/context.md` for the project boundary.
- Predecessor candidate `93f57e61b6d9b0b63d56243d345d4999a004a6a2` contains
  the 1.5.1 application contract implementation. Integrate and verify the
  actual predecessor before implementation; this candidate is not evidence that
  1.5.1 has merged or been released.

## Constraints

- Preserve one shared contract decoder and diagnostic path from 1.5.1. Extend
  its closed schema rather than adding a second parser or consumer-specific
  execution route.
- Keep schema and domain validation pure. Filesystem, command, and future
  Kubernetes effects remain behind existing ports and adapters.
- Check declarations remain inert data. This task does not execute checks or
  call Cuprum.
- Host authorization is attached to the reviewed application revision, check
  ID, and exact declaration/entrypoint. Changes to any of these invalidate
  authorization and require review again.
- Authorization is not a sandbox. The schema must reject host capabilities for
  infrastructure provisioning, cluster or namespace creation/deletion, and
  other environment lifecycle operations.
- Do not invoke host commands or evaluate templates in this task. Never
  introduce shell execution or Python expression evaluation.
- Preserve the fixed Linux, rootless Podman, kind, kubectl, and Helm substrate.
  Do not add a dependency unless the existing locked dependencies cannot
  express the contract. No dependency change is currently expected.
- Keep file size within repository guidance and do not modify accepted ADRs.
- The owner has authorized implementation without a separate plan approval.
  Planning and design review still precede implementation.

## Tolerances

Comparison base: the verified immediate predecessor after 1.5.1 is integrated.
Count non-ExecPlan files using `git diff --name-only BASE...HEAD`; count net
lines by purpose with `git diff --numstat BASE...HEAD` and classify hunks in
mixed-purpose files. Production and test Python count as code. TOML or workflow
settings count as configuration. Prose outside this ExecPlan counts as
documentation. The ExecPlan is excluded from all budgets.

Reconnaissance found 1.5.1 contract code and tests in the schema, domain,
application, ports, adapter, and test trees. The check contract should fit
those boundaries. No comparable 1.5.3 budget revision history exists yet.

- Files: stop above 25 changed non-ExecPlan files.
- Code: stop above 1,600 net lines.
- Configuration: stop above 80 net lines.
- Documentation: stop above 200 net lines, excluding ExecPlans.
- Interface: stop if consumer execution or infrastructure lifecycle APIs are
  required.
- Dependencies: stop if a new dependency is required.
- Architecture: stop if implementation needs shell execution, a second engine,
  implicit host trust, or a change to the substrate.
- Iterations: stop after three focused repair rounds for a milestone.
- Time: stop and reassess if a milestone takes more than eight hours.
- Ambiguity: stop if trust authorization cannot be attached to the reviewed
  plan without changing an accepted contract.

## Risks

- Risk: a check schema could accidentally become an execution language.
  Severity: high. Likelihood: medium. Mitigation: allow only the design's
  declarative fields and opaque entrypoint references; reject command strings,
  interpolation, and infrastructure actions.
- Risk: plan authorization could be mistaken for sandboxing. Severity: high.
  Likelihood: medium. Mitigation: expose explicit trust state in the typed plan
  and diagnostics, bind it to the revision, ID, and complete declaration, and
  keep the command port untouched in all tests.
- Risk: consumer check references could drift from declarations. Severity:
  medium. Likelihood: medium. Mitigation: use the actual Episodic and Ghillie
  declarations and assert reference resolution without executing application
  code.

## Progress

- [x] Read roadmap 1.5.3 and design §6.3.
- [x] Inspect the 1.5.1 plan and establish its application contract boundaries.
- [x] Review this plan for architectural fit, test reachability, and consumer
  impact.
- [x] Implement declaration parsing and validation with red/green tests.
- [x] Implement reviewed-plan host trust and pre-effect refusal.
- [x] Verify consumer fixtures, negative controls, wheel, and installed
  candidate behaviour.
- [x] Local gates passed after integration with `b910a10`, including 421 tests
      and six snapshots with one pytest worker. Hosted runs 52119925130 and
      52119925103 passed at `9c9fbc1b031c167f6b8b33fcfd4770a6ce387cd8`.
- [x] Local gates with 463 tests and hosted runs 52121772140 and
      52121772202 passed at `7358b35ce704e6f2685409b49f1d35b7bdba5ff1`.
- [x] Address review 8122551885 and repeat installed discovery.
- [x] Local gates with 478 tests and hosted runs 52123837346 and
      52123837652 passed at `45dbe683f86ce0001a180e3988a0608e6b6abd3f`.
- [x] Address review 8122885952 and verify installed discovery with the
      revised containing-table diagnostics.
- [x] Local gates with 530 tests and hosted runs 52125233663 and
      52125233681 passed at `63ebe2a4a3c16726154e9fed6d55fb21741125a1`.
- [x] Integrate the parent at `7d97453` and verify 592 tests on `3cd5d72`.
- [x] Repeat all gates after review 8125126974 on `1fa7691` (658 tests).
- [x] Address review 8123103208 and verify installed orphan key rejection.
- [x] The orphan key repair passed 549 tests at
      `74ec54d783e99543958c2efb5855bea5bcd90783`. Hosted runs 52126373515 and
      52126373406 passed on that revision.
- [x] Integrated protocol flag handling from
      `d3ea0e3d6641997b0da1a746b9a8d006ef013a88`. Local gates passed after a
      test rerun with 568 tests and six snapshots. Hosted runs 52127449609
      and 52127449533 passed at `04733b789abb827c54c5b70d43b0180ba909f4ff`.

- [x] `27aa28f` reconciled bounds and evidence. CI 52129471327 and Act
      52129471346 passed.
- [x] `17ff2cc` strengthened ordering and approval tests. No separate hosted
      run was found. The integrated successor `3cd5d72` retained discovery
      controls and passed 592 tests, CI 52137718719 and Act 52137718828.
- [x] `b0a9b4f` separated planning from wire failures. CI 52143292742 and Act
      52143292740 passed.
- [x] `90ef014` enforced typed group ordering. CI 52144921754 and Act
      52144921760 passed.
- [x] `6331289` separated ordering and consistency. Act 52145601471 passed.
      CI 52145601526 failed the integrated module length check.
- [x] `1fa7691` moved typed declarations and order validation into the
      checks module. CI 52146435226 and Act 52146435228 passed.
- [x] Reconcile `51bd036`, exercise all approval fields, run targeted
      mutations and repeat installed discovery for review 8126576195.
- [x] Verify `cb4c029` after merging `51bd036`. All local gates passed with
      708 tests. CI 52149494015 and Act 52149494054 passed.
- [x] Verify the numeric repair at `8da3c6f` locally and on hosted runners.
- [ ] Refresh formal review and verify the landing candidate.

## Surprises & discoveries

- CodeGraph search did not identify an existing check declaration or trust
  implementation. The 1.5.1 plan states that `checks.migrations`,
  `checks.fixtures`, and `checks.functional` are ordered IDs that remain inert
  until this task defines declarations. Confirm concrete reusable symbols on
  the integrated 1.5.1 candidate before implementation.

## Decision log

- Authorization is exact reviewed-plan approval over the application revision,
  check ID, and declaration/entrypoint. It cannot be reused after any of these
  change.
- `HostApproval` is a typed assertion supplied by the trusted application
  caller, not reviewer authentication. The caller must issue it from review of
  the downstream plan and bind that plan to the exact application revision and
  complete declaration. `plan_checks` revalidates directly constructed domain
  declarations and dependency order before consuming approvals; it adds no
  execution port.
- This task models and validates trust only. It does not execute authorized
  requests or call Cuprum.

## Outcomes & retrospective

The predecessor accepted an unresolved Ghillie reference. The focused
missing-declaration regression failed before implementation. The decoder now
checks a one-to-one mapping between category lists and declaration tables.
Planning compares immutable reviewed declarations before returning any host
request. There is no execution port.

The test fixtures are typed representations for Episodic
`93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` and Ghillie
`bbdfa6177783d620ec905c1f3171669bdb07c6a1`. These characterize the documented
host migration, series profile assertion and deterministic report at the
contract boundary. They do not prove execution or adoption.

At the public planning boundary, schema decoding is not assumed: direct domain
construction must still satisfy the declaration fields, one-to-one category
references, pinned Job image rule, known Secret references, and topological
dependency order. A matching typed host assertion cannot make malformed values
planable. The assertion remains caller-trusted input; downstream plan review
and exact revision binding are the caller's responsibility.

The integrated code at `364ae00` passed all nine gates with 946 tests and both
hosted workflows. The installed probe at `91cd453` checked both pinned
consumers. See “Repeat installed planning after integration” below for the
wheel digest and negative controls. Requalify after #66 lands.

### Historical baseline

On the working tree based on `bb339c2`, the following commands passed.

```sh
uv run --locked pytest -q tests/test_checks.py tests/test_application_contract.py tests/test_contract_discovery.py
uv build --wheel --out-dir build/check-wheel
uv venv --python 3.14 build/check-wheel/.venv
uv pip install --no-deps --python build/check-wheel/.venv/bin/python build/check-wheel/*.whl
```

The 71 tests included two snapshots. Bypassing the membership check failed
`test_trust` with implicit permission. Returning declaration order directly
failed the cycle case in `test_bad_declaration`. All 24 focused tests passed
after restoration. Ruff, ty and CodeScene passed on the new modules. The
isolated interpreter with `-I` decoded both fixture byte streams, verified
policy refusal for Episodic without approval, then consumed its exact approval
and returned migration before profile creation. Ghillie planned the report
without host approval. The wheel SHA-256 was
`78e168bdbdcec7134452b71b61c96569390a48ecc7edf512790a31e723135016`.

## Verification plan

Model a declaration as a finite immutable value with a non-empty stable ID, a
known category, a finite dependency list, one executor, a positive finite
deadline, required or optional status, a closed result schema, and finite
expected artefact declarations. A valid plan has an authorization set that is
explicitly reviewed and bound to the application revision, check ID, and exact
declaration including entrypoint. The key invariant is that a typed approved
request can be constructed only when all three identity components match.
Changing any component invalidates approval. No request path invokes a command.

Test the following obligations:

1. Valid values decode to the same typed declaration independent of mapping
   insertion order.
2. Missing, unknown, mistyped, duplicate, cyclic, or unresolved declaration
   fields fail with a stable code and exact JSON Pointer, without serializing
   rejected values.
3. Dependencies resolve only to declared check IDs and produce deterministic
   ordering. Cycles and duplicate IDs fail before planning effects.
4. A host entrypoint without explicit authorization is refused before the
   Cuprum command port is called. An authorized host entrypoint is represented
   as trusted code, still without shell or infrastructure lifecycle access.
5. Kubernetes Job checks retain image pinning and Secret references as data;
   no credentials are read or printed during validation.
6. Existing 1.5.1 check references in Episodic and Ghillie resolve against
   declarations and preserve their application-specific operations.

Use pytest and pytest-bdd for behaviour, syrupy for narrow stable diagnostic
variants, and Hypothesis for dependency order, duplicates, malformed fields,
and bounded responses. A command sentinel must remain untouched for both
approved and rejected requests. Add one negative control that bypasses the
refusal predicate and proves the refusal assertion fails while the command
remains unexecuted. Add one that weakens dependency-cycle detection and proves
the cycle test fails. Do not introduce Verus or CrossHair obligations unless a
real implementation invariant benefits from them.

## Interfaces and dependencies

Reuse the 1.5.1 schema decoder, domain validation, structured problem type,
application service, and protocol diagnostic adapter. Add check-specific
immutable domain values and validation functions in the existing contract
feature modules, subject to confirming exact names on the integrated tree.
Authorization belongs to the reviewed plan model and is keyed by application
revision, check ID, and exact declaration/entrypoint. It must not be a field
that a consumer contract can silently self-authorize. The public result is a
typed approved request. Neither it nor planning invokes a command port here.

No new dependency is planned. Keep executor references declarative and bounded.
Use the existing Cuprum catalogue and command effect tests for any host command
boundary that is already available in this milestone.

## Plan of work

### EP-M1: Check declaration contract

Add red tests for all required fields, closed nested tables, stable IDs,
dependencies, finite deadlines, status, result shape, and expected artefacts.
Add actual Episodic and Ghillie check declaration fixtures using their
application-specific IDs and operations. Validate them through the installed
contract service without importing consumer modules. Verify exact diagnostics
for malformed declarations and dependency cycles. Only then add the typed
schema and domain decoder. Acceptance requires every valid fixture to decode
and every invalid fixture to fail at its expected pointer.

### EP-M2: Explicit host trust

Test an untrusted host entrypoint and prove planning refuses before any effect
boundary. Test exact reviewed authorization and assert it produces the typed
approved request. Run both cases with a command sentinel and prove it remains
untouched. Change the revision, check ID, and entrypoint independently and
prove each invalidates approval. Assert schema rejection of cluster creation,
deletion, and other infrastructure lifecycle capabilities. Check execution and
Cuprum calls remain out of scope. Acceptance requires authorization evidence to
be visible in the reviewed plan and a stable refusal diagnostic.

### EP-M3: Installed contract witness and documentation

Build and install the candidate wheel into an isolated runtime-only
environment. Feed the actual consumer declarations or generated typed
representations through the public contract API. Confirm check data and trust
diagnostics are bounded, deterministic, and free of generated secret canaries.
Update developer and user guidance only where the new declared contract is
visible to them. Record the exact consumer revisions, wheel digest, commands,
results, and limitations in the ExecPlan and PR.

## Concrete steps

Working directory: repository root of the `roadmap-1.5.3` worktree. Confirm the
exact predecessor and branch before each milestone. Run focused tests first,
then the repository gates sequentially in this order:

```sh
make fmt
make check-fmt
make typecheck
make lint
make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

Capture each command's exit status and log. Red tests must fail on the intended
missing validation or authorization assertion, not collection errors. Do not
mark a required check passed when it was skipped or deselected. Run the
installed-wheel test after building the wheel from this candidate, not by
importing from the checkout.

## Validation and acceptance

- Every roadmap-required declaration field is enforced with stable typed
  errors and field pointers.
- Unknown fields, malformed values, unresolved references, duplicate IDs, and
  dependency cycles are rejected before side effects.
- An unauthorized host entrypoint is refused before any effect boundary.
- Exact approval produces a typed approved request bound to revision, ID, and
  declaration. A change to any bound value invalidates it.
- The command sentinel remains untouched for rejected and approved requests.
  No Cuprum invocation occurs.
- Infrastructure lifecycle capabilities are rejected by the schema.
- Episodic and Ghillie check declarations are exercised as actual consumer
  inputs while preserving distinct migration, fixture, and functional semantics.
- All local gates and applicable hosted checks pass on the final candidate.
- An isolated wheel demonstrates the public contract and diagnostic surface.

## Idempotence and recovery

Schema validation and planning tests are repeatable and side-effect free. Test
command sentinels must be local and disposable. If a candidate check mutates a
fixture, restore only that fixture from the same commit before retrying. Do not
run application host entrypoints or provision clusters as part of this task. If
the authorization invariant or fixed execution boundary is unclear, stop before
implementation and record the conflict in `Decision log`.

## Artefacts and notes

Record exact consumer revision IDs, candidate revision, wheel SHA-256, test
commands and case counts, negative-control outcomes, and diagnostic snapshots.
Never record plaintext credentials or unbounded logs.

## Milestones and plateaus

- EP-M1: declaration schema and graph validation; review consumer fixtures and
  contract decoder dependency direction.
- EP-M2: plan authorization and pre-effect refusal; review command-port reach
  and absence of infrastructure effects.
- EP-M3: installed wheel and documentation; review packaged interface and
  exact consumer evidence.

## Revision note

- 2026-12-27: Initial task plan drafted from roadmap 1.5.3 and design §6.3.
  Exact reusable symbols remain subject to confirmation against integrated
  1.5.1.

- 2026-12-27: Review narrowed host trust to exact approval over the reviewed
  application revision, check ID, and declaration/entrypoint. Added a typed
  approved-request positive control and an untouched command sentinel in both
  paths. Removed Cuprum execution from scope and made infrastructure lifecycle
  capabilities invalid in the schema. Approved for implementation within the
  stated tolerances.

## Integrated candidate verification

Integration with `b910a109bf9bcaac402a57558307da61af469b64` exposed a snapshot
lint failure. Ambrleaks classified a JSON Pointer as a filesystem path. The
test now asserts the complete pointer directly and snapshots the ordered field
segments alongside the refusal code. The pinned Ambrleaks scan of `tests`,
Ruff, ty and all 71 focused tests passed, including two snapshots. CodeScene
scored the changed test module 10.00.

Repeat the wheel commands above with `build/check-integrated` as the output
directory. The installed wheel had SHA-256
`00cc52aeb9e036f926fc9a7931ab47e4d648a22d3dcc9d9478f46011638ef2c5`. The
isolated interpreter verified the exact Episodic refusal pointer, then the
approved migration before profile creation, and the Ghillie deterministic
report without host approval.

## Review 8122244652

Run this installed probe at the repository root in a fresh output directory. It
requires only the wheel and the two consumer fixtures.

```sh
uv build --wheel --out-dir build/check-review
sha256sum build/check-review/*.whl
uv venv --python 3.14 build/check-review/.venv
uv pip install --no-deps --python build/check-review/.venv/bin/python build/check-review/*.whl
build/check-review/.venv/bin/python -I - <<'PY'
import sys
from pathlib import Path
from khufu.domain.checks import CheckRefusal
from khufu.application.checks import HostApproval, PlannedChecks, plan_checks
from khufu.cli.checks import failure
from khufu.schemas.contract import decode
from khufu.schemas.envelope import Exit

assert Path(sys.prefix) in Path(plan_checks.__code__.co_filename).parents
fixtures = Path("tests/fixtures/contracts")
ep = decode((fixtures / "episodic.toml").read_bytes())
gh = decode((fixtures / "ghillie.toml").read_bytes())
rev = "93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c"
refusal = plan_checks(ep, rev)
assert isinstance(refusal, CheckRefusal)
refusal = failure(refusal)
assert refusal.exit == Exit.POLICY_REFUSAL
assert refusal.field == "/checks/declarations/alembic-upgrade/entrypoint"
approval = HostApproval(ep.application, rev, ep.checks.ordered[0])
plan = plan_checks(ep, rev, (approval,))
assert isinstance(plan, PlannedChecks) and plan.approvals == (approval,)
assert [c.identifier for c in plan.ordered] == ["alembic-upgrade", "series-profile-create-read"]
report = plan_checks(gh, "bbdfa6177783d620ec905c1f3171669bdb07c6a1")
assert isinstance(report, PlannedChecks) and not report.approvals
assert [c.identifier for c in report.ordered] == ["deterministic-report"]
assert report.ordered[0].secret_refs == ("GHILLIE_DATABASE_URL",)
print("Episodic refusal and approval, Ghillie report passed")
PY
```

Increase the Python allowance from 450 to 550 net lines to cover the component
grammar and generated duplicate, malformed and bounded diagnostic controls. The
revision adds 520 net Python lines against `b910a10`. No dependency or
execution boundary changes.

The original decoder accepted `repo///image` with a digest and produced a
16,990-byte error for 128 referenced IDs and one extra declaration. Both new
properties failed before repair. Validate repository components separately from
the registry and optional tag. An unreferenced check has no static list of
valid alternatives. Keep its exact pointer for bounded IDs and report the
declarations table for malformed IDs. Check the encoded error including its
newline against a 512-byte ceiling.

All 75 focused cases passed with two snapshots. CodeScene scored both changed
Python files 10.00. The installed probe above passed on CPython 3.14.7 with
wheel SHA-256
`961e4893969800d8ba38f9957ee8e6929fd7f88746414538d76108200dcd40a7`.

Integration with `bc8382dac7dacf874b6bdddc606b57628199ff93` exposed a stale
generated baseline. The parent property referenced a report without declaring
it. Extend the file allowance from 12 to 13 to retain the parent's generated
contract test and exercise the stronger schema. The delta is 531 net Python
lines. Supply a complete Job declaration, require `declarations` in the
alternatives for `checks`, and exercise that injection site explicitly.

All 105 focused tests passed with two snapshots. CodeScene scored the updated
property module 10.00. The installed probe above passed again with
`build/check-parent-bc8382d` as the output directory. The wheel SHA-256 was
`ca753ec66d66a45c8767d6256f0d401019140051ce563a7a5243db25e93e6aa5`.

## Review 8122551885

The lead approved 14 files and 650 Python lines for the shared field error path
and regression controls. Against `bc8382d` this uses 14 files and 610 net
Python lines. Seven initial regressions failed. The new generated check
requires complete escaped pointers up to 512 encoded bytes including the
newline. Oversized or non-printable keys fall back to their containing table.
The repository grammar now limits the ASCII path, including any namespace, to
255 bytes before the optional tag and required digest.

The following focused command passed 118 tests with two snapshots. Ruff, ty and
DF12 lint passed. CodeScene scored the three changed Python files 10.00.

```sh
uv run --locked pytest -q tests/test_checks.py tests/test_application_contract.py tests/test_contract_discovery.py
```

### Historical installed probe at `45dbe68`

The following record is reproduced from the ExecPlan at
`45dbe683f86ce0001a180e3988a0608e6b6abd3f`, plan blob
`b3f119740d6fdbd7214e42d49ea798a33b3910ec`. It documents the original `Failure`
API and short-key projection. The original build tree and wheel digest have not
been independently reverified. This probe predates orphan redaction and numeric
approval checks.

The isolated wheel SHA-256 was
`6a96cc90126df07ebcbbafd781d4d0514be3d5135dc479249b3320c3f393fdae`. Run the
following from the task checkout with the pinned local bare repositories.
Overlay only the proposed contract on each fresh archive. Installed discovery,
trust and generated canary checks exited zero. Escaped and oversized keys
yielded 367 and 360 bytes for Episodic and 361 and 354 bytes for Ghillie. These
are service checks with real checkout paths. Neither consumer has adopted this
candidate.

```sh
set -euo pipefail
out=build/check-68
uv build --wheel --out-dir "$out"
sha256sum "$out"/*.whl
uv venv --python 3.14 "$out/.venv"
uv pip install --no-deps --python "$out/.venv/bin/python" "$out"/*.whl
"$out/.venv/bin/python" -I - <<'PY'
import os, secrets, subprocess, sys, tarfile, tempfile
from pathlib import Path
from khufu.adapters.contract import Checkout
from khufu.application.checks import HostApproval, PlannedChecks, plan_checks
from khufu.application.contract import discover
from khufu.schemas.contract import ContractError
from khufu.schemas.envelope import Exit, Failure, encode

assert Path(sys.prefix) in Path(discover.__code__.co_filename).parents
pins = {
    "episodic": "93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c",
    "ghillie": "bbdfa6177783d620ec905c1f3171669bdb07c6a1",
}
for name, revision in pins.items():
    repo = Path.home() / ".lody/repos" / f"github---leynos---{name}/bare.git"
    with tempfile.TemporaryDirectory(dir="build") as directory:
        root = Path(directory)
        with tempfile.TemporaryFile(dir="build") as source:
            subprocess.run(["/usr/bin/git", "-C", repo, "archive", revision], stdout=source, check=True)
            source.seek(0)
            with tarfile.open(fileobj=source) as archive:
                archive.extractall(root, filter="data")
        path = root / ".khufu.toml"
        assert not path.exists() and not path.is_symlink()
        data = Path(f"tests/fixtures/contracts/{name}.toml").read_bytes()
        path.write_bytes(data)
        checkout = Checkout(root)
        model = discover(checkout)
        assert model.application == name
        plan = plan_checks(model, revision)
        if name == "episodic":
            assert isinstance(plan, Failure) and plan.exit == Exit.POLICY_REFUSAL
            assert plan.field == "/checks/declarations/alembic-upgrade/entrypoint"
            approval = HostApproval(name, revision, model.checks.ordered[0])
            plan = plan_checks(model, revision, (approval,))
            assert isinstance(plan, PlannedChecks) and plan.approvals == (approval,)
            assert [c.identifier for c in plan.ordered] == ["alembic-upgrade", "series-profile-create-read"]
        else:
            assert isinstance(plan, PlannedChecks) and not plan.approvals
            assert [c.identifier for c in plan.ordered] == ["deterministic-report"]
            assert plan.ordered[0].secret_refs == ("GHILLIE_DATABASE_URL",)
        parent = "/checks/declarations/" + model.checks.ordered[-1].identifier
        canary = secrets.token_hex(24)
        for key, expected in (("x~/y", parent + "/x~0~1y"), ("~/界" * 1000, parent)):
            path.write_bytes(data + f"'{key}' = '{canary}'".encode())
            try:
                discover(checkout)
            except ContractError as error:
                assert error.failure.field == expected
                wire = encode(error.failure, command="", request_id="") + "\n"
                assert canary not in wire and len(wire.encode()) <= 512
                print(name, len(wire.encode()))
            else:
                raise AssertionError("Invalid field accepted")
PY
```

## Review 8122885952

Integrated parent `bfc55112d3455d09bbabcbd814f96d6c0cee7fac`. Resolve the
shared table conflict in favour of the parent. Unknown keys now always report
the containing table, even when short and printable. This supersedes the
earlier conditional field projection. The revised check expects the parent
pointer for both key lengths.

The lead approved 760 net Python lines for executor and collection bounds. This
candidate uses 719 against that parent across 14 non-plan files. Keep the
limits local to check decoding in `khufu.schemas.check_limits`. Reuse the
existing array reader after checking the count. The 128-entry limit matches the
existing generated maximum per category and also caps each list of
prerequisites, expected artefacts and Secret references. Three categories
therefore retain at most 384 declarations. All IDs, including referenced
environment names, have a 128-character limit.

Use DNS presentation limits of 63 bytes per label and 253 per hostname, with a
decimal port of one to five digits in the range 1 to 65535. The maximum
complete ASCII reference is 716 bytes. This includes 253 for the host, six for
the port and colon, one separator, 255 for the path, 129 for the tag and colon,
and 72 for the digest including its prefix. Require the exact maximum to decode
successfully as well as rejecting overflows.

Twelve negative controls failed before the repair. All 136 focused tests passed
afterwards with two snapshots. Ruff, ty and DF12 lint passed. CodeScene scored
both schema modules and the test module 10.00. The revised probe passed using
wheel SHA-256
`dde279ff734a5832bd9a193fcf77046b7e150c7071f9b26db5e62e255930228f`. Both key
lengths produced 360-byte Episodic and 354-byte Ghillie errors without the
generated canary.

## Review 8123103208

Merged parent `ac96599dd84c57256b1692a40040e804f63b9721`. Its forbidden field
constants keep their exact locations in referenced declaration tables. The lead
approved 15 files to include the corrected design. This candidate uses 751 net
Python lines relative to that parent.

A generated lowercase hexadecimal key exposed the previous orphan pointer. Only
referenced IDs can identify a declaration in diagnostics. All other declaration
keys now fail at the table without alternatives. This supersedes the initial
exact pointer for ID-shaped orphan keys. All eight fixed infrastructure fields
retained their specific locations beside generated unknown keys in a referenced
declaration.

The focused command above passed 155 tests and two snapshots. Ruff, ty and Nose
passed. CodeScene scored the three changed Python files 10.00. The installed
probe for this revision included the orphan canary in `build/check-68-orphans`.
Wheel SHA-256 was
`903813751a35fb836e36b98edf52b629a78578690def188396dff19c8c7cb60b`. Both pinned
consumer archives returned 217-byte orphan diagnostics without the generated
key. Their unknown field errors remained 360 and 354 bytes.

## Review 8123613004

The first integrated test run at `04733b7` recorded 567 passes and one failure
in `test_seeded_lint_boundary`. Its nested `test_generated_package_trees`
example took 271.06 ms against a 200 ms Hypothesis deadline, then 6.27 ms on
replay. The isolated full rerun with one pytest worker kept the 200 ms deadline
and passed all 568 tests in 32.40 seconds. Formatting, format checks, type
checking, lint, workflow contracts, audit, Markdown and Mermaid validation
passed on the same candidate.

The hosted
[Act Validation](https://github.com/leynos/khufu/actions/runs/52127449609) and
[CI](https://github.com/leynos/khufu/actions/runs/52127449533) runs passed on
that revision. Assessment 8123613004 reported no remaining implementation
defect in the inspected scope. Formal review remains separate.

The staged repair on `27aa28f+e1f246c` passed all nine local gates, including
587 tests. Hosted checks and review remain separate.

## Review 8125126974

The lead approved 25 non-plan files, 1,500 net Python lines and 200 net
documentation lines before repairs. Against `7d97453`, `3cd5d72` already
changed 20 non-plan files and added 1,183 net Python lines. The additional
budget covers shared domain rules, CLI refusal translation and graph controls.
CodeScene identified complexity of 13 in `_valid_declaration`, 10 in
`plan_checks` and 6.80 on average in the planning module. Separate validation
from approval matching and verify the staged delta against the predecessor.

The integrated candidate `3cd5d728d545708e85948c39d3a15d058ced7a4c` passed 592
local tests. The hosted
[Act Validation](https://github.com/leynos/khufu/actions/runs/52137718828) and
[CI](https://github.com/leynos/khufu/actions/runs/52137718719) runs succeeded
on that exact head. These results precede this repair.

Six regressions failed before the repair. They covered decoder name parity,
stable priority and four 129-entry lists. The schema now chooses the earliest
ready category reference after every selection. Typed validation uses shared
domain rules. The planner returns a domain refusal and the CLI assigns its
exit, pointer and diagnostic. The behaviour test checks the refusal and the
snapshot pairs its reason with the independently asserted adapter mapping.

Run the following focused tests and negative control. The first command passed
155 tests and two snapshots. The second exited 1 with both properties failing
when insertion order replaced sorting and cycle detection.

```sh
.venv/bin/python -m pytest -q tests/test_checks.py tests/test_check_constraints.py \
    tests/test_application_contract.py tests/test_contract_paths.py tests/test_contract_redaction.py
.venv/bin/python - <<'PY'
import importlib, pytest
module = importlib.import_module("khufu.schemas.checks")
module._order = lambda table, items: tuple(items.values())
raise SystemExit(pytest.main([
    "-q", "--tb=short",
    "tests/test_checks.py::test_dependency_graph_orders_every_prerequisite_first",
    "tests/test_checks.py::test_cycle_reports_a_participating_edge",
]))
PY
```

The staged candidate changes 23 non-plan files and adds 1,443 net Python lines
against `7d97453`. All eight revised Python modules scored 10.00.
`cs delta --staged origin/roadmap-1.5.1 --error-on-warnings` passed. The
isolated probe below in `build/check-68-domain-final` passed on CPython 3.14.7
with wheel SHA-256
`8cf228223a54fbd37cb1343ac324e29e18337e569467c447422f5cf52f5a6179`. Episodic
and Ghillie emitted bounded diagnostics of 360 and 354 bytes respectively and
217 bytes for orphan declarations. This proves installed discovery and inert
planning only. Full gates and fresh review remain open.

### Installed probe for the revised domain model

The following procedure uses the later refusal API, parent pointers for both
key lengths and the orphan canary. Its output directory matches the domain
repair above. For the numeric repair, apply the additional checks in review
8127048451 below. The intermediate wheel results are historical reports. The
exact invocation for each intermediate build has not been reverified.

```sh
set -euo pipefail
out=build/check-68-domain-final
uv build --wheel --out-dir "$out"
sha256sum "$out"/*.whl
uv venv --python 3.14 "$out/.venv"
uv pip install --no-deps --python "$out/.venv/bin/python" "$out"/*.whl
"$out/.venv/bin/python" -I - <<'PY'
import os, secrets, subprocess, sys, tarfile, tempfile
from pathlib import Path
from khufu.adapters.contract import Checkout
from khufu.domain.checks import CheckRefusal
from khufu.application.checks import HostApproval, PlannedChecks, plan_checks
from khufu.cli.checks import failure
from khufu.application.contract import discover
from khufu.schemas.contract import ContractError
from khufu.schemas.envelope import Exit, encode

assert Path(sys.prefix) in Path(discover.__code__.co_filename).parents
pins = {
    "episodic": "93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c",
    "ghillie": "bbdfa6177783d620ec905c1f3171669bdb07c6a1",
}
for name, revision in pins.items():
    repo = Path.home() / ".lody/repos" / f"github---leynos---{name}/bare.git"
    with tempfile.TemporaryDirectory(dir="build") as directory:
        root = Path(directory)
        with tempfile.TemporaryFile(dir="build") as source:
            subprocess.run(["/usr/bin/git", "-C", repo, "archive", revision], stdout=source, check=True)
            source.seek(0)
            with tarfile.open(fileobj=source) as archive:
                archive.extractall(root, filter="data")
        path = root / ".khufu.toml"
        assert not path.exists() and not path.is_symlink()
        data = Path(f"tests/fixtures/contracts/{name}.toml").read_bytes()
        path.write_bytes(data)
        checkout = Checkout(root)
        model = discover(checkout)
        assert model.application == name
        plan = plan_checks(model, revision)
        if name == "episodic":
            assert isinstance(plan, CheckRefusal) and failure(plan).exit == Exit.POLICY_REFUSAL
            assert failure(plan).field == "/checks/declarations/alembic-upgrade/entrypoint"
            approval = HostApproval(name, revision, model.checks.ordered[0])
            plan = plan_checks(model, revision, (approval,))
            assert isinstance(plan, PlannedChecks) and plan.approvals == (approval,)
            assert [c.identifier for c in plan.ordered] == ["alembic-upgrade", "series-profile-create-read"]
        else:
            assert isinstance(plan, PlannedChecks) and not plan.approvals
            assert [c.identifier for c in plan.ordered] == ["deterministic-report"]
            assert plan.ordered[0].secret_refs == ("GHILLIE_DATABASE_URL",)
        parent = "/checks/declarations/" + model.checks.ordered[-1].identifier
        canary = secrets.token_hex(24)
        for key, expected in (("x~/y", parent), ("~/界" * 1000, parent)):
            path.write_bytes(data + f"'{key}' = '{canary}'".encode())
            try:
                discover(checkout)
            except ContractError as error:
                assert error.failure.field == expected
                wire = encode(error.failure, command="", request_id="") + "\n"
                assert canary not in wire and len(wire.encode()) <= 512
                print(name, len(wire.encode()))
            else:
                raise AssertionError("Invalid field accepted")
        path.write_bytes(data + f"[checks.declarations.{canary}]".encode())
        try:
            discover(checkout)
        except ContractError as error:
            assert error.failure.field == "/checks/declarations" and not error.failure.allowed
            wire = encode(error.failure, command="", request_id="") + "\n"
            assert canary not in wire and len(wire.encode()) <= 512
            print(name, "orphan", len(wire.encode()))
        else:
            raise AssertionError("Orphan accepted")
PY
```

## Integration with 4158b7b

Merged `4158b7bc4b0f8dd5a26db8b6ce1246753493404b` into `3cd5d72` before
reapplying the review repair. The relocated byte property requires both a
structured outcome for arbitrary bytes and rejection at the document root after
adding an invalid UTF-8 suffix. The merge passed `weave check` before
reapplying the saved repair. The integrated comparison changes 23 non-plan
files and adds 1,453 net Python lines. CodeScene reported no issues with
`cs delta --staged 4158b7b`.

Add `tests/test_contract_discovery.py` and `tests/test_contract_refusals.py` to
the focused command above. The first run passed 199 tests and failed
`test_link_chain` on timing (323.31 ms, then 43.74 ms on replay). The isolated
test and all 200 focused tests, including two snapshots, passed on rerun with
the original 200 ms deadline. Repeat the installed probe with
`out=build/check-68-4158b7b`. Both archives passed with the same diagnostic
sizes on CPython 3.14.7 and wheel SHA-256
`e0a4a554b5ef5f08f123e32ad9250d79f01b348a49d43d5314a2e232e3e20cc1`.

The integration of `4158b7b` with `3cd5d72` passed all nine local gates on tree
`fc7aa931`. The instrumented run passed 617 tests and covered 97.68% of the
project lines. The snapshot now records the pointer segments. A separate
assertion still checks the exact JSON Pointer.

## Integration with 0a35070

Reconciled `b0a9b4f` with `0a35070`. Keep the predecessor's validated
constructors and field diagnostics. Pass the decoded environment to the typed
check decoder. Share the pure priority calculation across decoding,
construction and planning. Before repair, direct construction accepted a
dependency inversion and then, after checking dependencies alone, a priority
inversion between independent checks. Both controls now reject the invalid
order. A separate bypass still exercises the planning boundary.

Reviewed both `weave check` findings. Each repeated false return rejects a
distinct invalid input. The refusal tests import `EXAMPLE` from the shared
fixture module following its relocation. Focused Ruff, ty, DF12 and Pylint
checks passed. The contract, check and import boundary suites passed 313 tests
including two snapshots. Full gates remain pending.

Repeated the installed probe above in a fresh directory under `build` with
CPython 3.14.7 and wheel SHA-256
`75511eca0807943558beaf16f4f0d2c0b2bcab43d359fcfac47512f996f0e710`. The same
pinned Episodic and Ghillie archives passed planning with 360 and 354 byte
diagnostics respectively. Both orphan responses measured 217 bytes. This
verifies installed planning only.

## CodeScene follow-up to 90ef014

Check all four tuple shapes before traversing the groups. Keep dependency
validation in a single predicate and guard the contract type alongside its
application inputs. These changes preserve the constructor and planner
refusals. The comparison with `0a35070` adds 1,497 net Python lines.

Focused Ruff, ty, DF12 and Pylint checks passed, as did 313 tests including two
snapshots. Both changed domain modules scored 10.00 with `cs check`. Run the
following command against the staged tree to verify the whole increment. All 16
eligible files were checked without findings.

```sh
cs delta --staged 0a35070 --error-on-warnings --output-format json --include-metadata
```

### Integration with direct reconstruction

Hosted run 52145601526 checked the merge with `ec82f7a`. The branch alone had
393 lines in the contract module. The combined module had 405, exceeding the
400-line limit. Move the declaration and its order check alongside
prioritization in the domain checks module. Preserve the existing import from
the contract module for callers and remove the type-only reverse import.

## Review 8126576195 and integration with 51bd036

The lead approved 1,600 net Python lines for direct predicate and complete
approval controls. The integration uses 1,546 relative to `51bd036`. Keep the
typed constructor's `consistent()` guard. It checks tuple shape, requires a
string matching the bounded identifier grammar before any hash lookup and
rejects duplicates across all categories. These checks cover the parent's
primitive guards and retain the stronger reference and order rules. Keep the
parent's exact-error tests for non-string, unhashable and absent values.

The focused suite above, including the import boundaries, passed 375 tests and
two snapshots. Ruff, ty, DF12, Pylint and Nose passed. The direct cases bypass
frozen construction only on fresh fixtures. Isolate the invalid variable
grammar from dangling references by omitting the optional reference. A matching
approval cannot legitimize an invalid host declaration.

Run the leased controls from the worktree with
`.venv/bin/python -m pytest -q -s "$lease/mutate68-fields.py"`. Each mutation
changes one predicate in memory, invokes the parameterized test bodies, checks
the failures and restores the original function. All eleven variants of
`_authorize` ignoring a single declaration field admitted the stale approval
for that field alone. Removing the identifier check from `ordered_checks`
raised a type error on an unhashable ID instead of returning the required
refusal. Sixteen validation variants admitted invalid inputs. These covered
both name grammars, the deadline type and both endpoints, required status,
result schema, executor, host image and Secret fields, Job entrypoint, Secret
membership, tuple shape and uniqueness, and artefact syntax and uniqueness.

One of 29 targeted mutations was equivalent at the public planning boundary.
Removing `valid_id(item.identifier)` from `_valid_limits` cannot change the
result because `Checks.consistent()` already applies that same predicate via
`ordered_checks` before declaration validation. All unmodified controls passed
again. This experiment is limited to the named mutations.

Repeat the isolated wheel procedure above with
`out=build/check-68-51bd036-XGZzbU` in a fresh directory. Package tree
`0dd6d66ba3e27a1bc5cb79ed2bc402ad44e8789a` produced wheel SHA-256
`f73b1504371ea60801d2d900be1a0eff27e211f5480e7f3f2aec086f4de46d7a`. On CPython
3.14.7 both pinned archives passed discovery. Episodic refused the unapproved
migration and accepted the exact review in dependency order. Ghillie selected
the deterministic report with its database Secret reference. Invalid keys
yielded 360 and 354 bytes respectively. Both orphan responses were 217 bytes.
This evidence covers installed planning only.

## Review 8127048451

At `cb4c029`, both cases in the following command failed. Each constructed an
approval equal to the genuine Episodic declaration under Python's numeric
equality. The planner incorrectly consumed `required=1` and
`deadline_seconds=180.0`.

```sh
uv run --locked pytest -q tests/test_checks.py::test_equal_numeric_approval --tb=short
```

Check the typed assertion and its nested declaration before matching. Reuse the
domain limits for exact Boolean and integer validation. Malformed assertions
return `INVALID_APPROVAL`. A well-typed stale approval still requires a new
review. The previous equivalence observation about identifier validation
applies to the direct contract path only. The reviewed assertion now shares
that validation without passing through the contract constructor.

Both controls passed after repair. The focused run passed 377 tests and two
snapshots. The targeted mutation harness repeated the earlier results. Focused
Ruff, ty, DF12, Pylint and Nose passed. The integrated comparison against
`51bd036` adds 1,597 net Python lines.

For the numeric repair only, repeat the isolated probe above with
`out=build/check-68-types-JRPTTT` in a fresh directory. In the Episodic branch,
replace the single `approval = HostApproval(...)` assignment with the following
block at the same indentation. Keep the subsequent exact approval and Ghillie
assertions. The earlier wheel did not enforce these numeric checks.

```python
from dataclasses import replace
host = model.checks.ordered[0]
approval = HostApproval(name, revision, host)
for changed in (replace(host, required=1), replace(host, deadline_seconds=180.0)):
    assert changed == host
    malformed = replace(approval, declaration=changed)
    refused = plan_checks(model, revision, (malformed,))
    assert isinstance(refused, CheckRefusal) and failure(refused).code == "INVALID_APPROVAL"
print("episodic numeric approval aliases refused")
```

Package tree `3a980ecb62bec257a532a8dcfcc8746b20170378` produced wheel SHA-256
`81075d633ad63b582acd0e473fb62634112fffecd0a6dc294431ae60b2f9c46b`. On CPython
3.14.7 installed discovery rejected both numeric substitutions and accepted the
exact Episodic approval. Ghillie retained its deterministic report and database
Secret reference. Diagnostics measured 360 and 354 bytes respectively and both
orphan responses measured 217 bytes. The earlier 708-test full result applies
only to the preceding revision.

### Numeric approval gate results

PR #68 head `8da3c6f1e7b0f962d41e180f0e9f108df14b8153` has local gate tree
`c38ca7ce79feeab79195fdb9462f7cbaac957d64`. Each Make target exited zero in
sequence. Logs are `/tmp/<target>-khufu-roadmap-1.5.3-c38ca7ce.out` for `fmt`,
`check-fmt`, `typecheck`, `lint`, `test`, `test-workflow-contracts`, `audit`,
`markdownlint` and `nixie`. With one worker, pytest passed 710 tests and six
snapshots in 38.03 seconds. The audit excluded the unpublished local package
`khufu-cli` 0.1.0.

[CI](https://github.com/leynos/khufu/actions/runs/52150964045) passed 84
workflow cases and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52150964077)
passed 710 tests. Both checked out `945f87f33e76d7aac48dc56ac27e2a03cf1e56a7`,
a merge into `0d875fd7f3a547b6c03edda46225a6ac2db03eee`. The assessed base
`51bd036df8ae960def75a2450b64f9941491a7a7` differs from that hosted base only
in the 1.5.1 ExecPlan. Refresh checks and review for any new revision.

### Hosted verification of the evidence update

The plan-only revision `739e6e2d65672d39d29f19cb04dc11d01cf788c1` retained the
numeric repair package tree. GitHub tested merge
`419c811350be9d7d6950990627dc45cfa5481f2a` into
`0d875fd7f3a547b6c03edda46225a6ac2db03eee`.
[CI](https://github.com/leynos/khufu/actions/runs/52152593616) passed 710 tests
with six snapshots, one warning and 97.77% coverage.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52152593798)
passed 710 tests and six snapshots. The local 710-test receipt belongs to
`8da3c6f`. Formal review and landing checks remain open.

### Integrate discovery and refusal changes

Merge #66 at `31ca66e` into `1dd1aa5`. The combined implementation retains the
original 1,597 net Python lines against the integrated base and 52 lines of
fixtures, scenarios and snapshots. Recheck the schema and direct model
constructors together, including both consumer declarations. Run all nine local
gates. Keep the roadmap open until 1.5.1 lands and the exact combined candidate
passes final qualification. If a disagreement appears, preserve the existing
check trust requirements and the stricter application contract.

Local gates began on staged tree `3379725a`. The formatter updated this plan.
All nine gates passed, including 946 tests. The published tree is
`2047e9d14d0c9b4046046b0e27f07827b2358cc5`.
[CI](https://github.com/leynos/khufu/actions/runs/52520452324) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52520452490)
passed at `364ae00`. Earlier installed evidence remains scoped to its wheel.

### Repeat installed planning after integration

CPython 3.14.7 loaded the installed wheel built at
`91cd4535830fbcd5b0ed86af30185ddb6542a1eb`. Its SHA-256 digest was
`63b50ce8b5252a315f0a341fbf765f5d7226dc9b259c4b2214ad9a6a76450c07`. The
isolated procedure above passed with these source archives:

- Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` preserved the refusal
  pointer and approved order. The numeric aliases `required=1` and
  `deadline_seconds=180.0` each raised `INVALID_APPROVAL`.
- Ghillie `bbdfa6177783d620ec905c1f3171669bdb07c6a1` preserved the
  deterministic report declaration and the `GHILLIE_DATABASE_URL` reference.

Both rejected malformed fields and orphan declarations. The responses contained
no canaries and measured 360 and 217 bytes for Episodic and 354 and 217 bytes
for Ghillie. Command execution and rootless kind remain outside this planning
check. Repeat qualification after #66 lands.

### Exercise the published check declaration

Review 5089875379 identified a missing example marker. The lead approves an
additional 130 test lines, five feature lines and 20 guide lines for this
repair. CodeGraph found no shared fenced example loader on this branch. Add a
test-only loader for the user guide and share it between the contract test and
a behavioural scenario. Require adjacent unique markers, the expected language
and non-empty closed fences. Identify all current guide examples. Only the
Ghillie check declaration enters the planner here. Other planned commands still
require their respective integrations.

Use the Ghillie fixture up to its checks table and append the marked example.
Require the exact report job, required status and Secret reference. Independent
review requested negative cases for malformed fences and a broken declaration.
Retain existing host refusal checks. Run the new tests before and after marking
the guide, then run all nine gates above. Revert the test and guide together if
extraction fails. No runtime or release change is involved.

The unmarked guide failed both the schema and behavioural cases. After adding
the markers, 42 tests and one snapshot passed across the guide and existing
planning selections. The loader checks structure for the other seven blocks.

Lint required test assertions to live in a test module and explicit return and
exception documentation. Keep both consumers and the shared loader in one test
module. The lead revises the test allowance to 155 lines to cover those
requirements without relaxing the malformed fence cases.

After merging exact command names from the parent, CodeScene reported two
nested blocks in the guide loader. Reading a block's body is now a separate
function. All ten malformed-guide cases are unchanged and pass.
