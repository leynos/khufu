# 1.5.4. List and inspect applications through the shared console

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: Implementation and candidate evidence are recorded, but 1.5.4 remains
open. Final adoption depends on restacking onto the landed prerequisite
revisions, then repeating integrated gates and installed qualification. The
roadmap item remains unchecked until that evidence is complete.

Branch: `roadmap-1.5.4`

Roadmap item: `1.5.4` in `docs/roadmap.md`

## Purpose / big picture

Users and automation need a read-only way to see which applications are
configured and inspect one application's validated contract. `khufu app list`
returns bounded public application metadata. `khufu app get ID` returns one
validated application contract or a stable classified error. Discovery reads
explicit workspace mappings and consumer contracts. It never imports
application Python modules or runs hooks.

The commands use the descriptor registry and console dispatcher already
introduced by 1.4.4. Their validated application inventory is shared with the
`agent-context` projection so both surfaces agree on known IDs and metadata.
This task must not create another parser, command registry, dispatcher, or
inventory validation path.

## Conformance basis

- Roadmap 1.5.4 requires 1.5.1 and 1.4.3. Integrate their actual reviewed
  revisions before qualification. Also integrate 1.4.4's console work so these
  commands use the shared console path.
- `docs/khufu-design.md` §§4.2, 5, 6.1–6.2, 9, and 10.1–10.5 define the
  application contract, workspace mapping, read-only discovery, command
  effects, bounded responses, and machine diagnostics.
- The 1.5.2 implementation at `be2ae5a` supplies the model comparison and
  the diagnostic mapping used by the console.
- Accepted ADR 0002 fixes the substrate. ADR 0003 requires one shared engine
  for supervision. Design §5 defines dependency direction.
- The 1.4.3 plan establishes complete-response bounds, pagination, and
  continuation rules. Reuse these rules for list output. The 1.4.4 plan
  establishes the installed console composition and shared dispatch path.
- Roadmap 1.5.1 establishes `.khufu.toml` parsing and path containment. The
  1.5.2 workspace service verifies the independent identity before discovery.
  Keep identifier filtering after that check and before checkout access.

## Constraints

- Use one generated command descriptor registry and the 1.4.4 console
  dispatcher. Add descriptors and application-service wiring there.
- Discovery is read-only. Read only the explicit workspace and mapped
  application checkout roots. Do not search arbitrary directories, import
  consumer Python, run hooks, invoke subprocesses, render charts, resolve
  credentials, or write files.
- Validate the exact Khufu toolchain pin before opening, statting, or otherwise
  reading any mapped application checkout.
- Accept valid absolute mappings and valid sibling-checkout mappings as defined
  by `khufu.workspace.toml`. Resolve application-relative contract paths from
  each checkout root, then enforce containment within that checkout. Reject
  invalid mappings using shared diagnostics.
- An absent workspace means an empty inventory. A present but malformed or
  unsupported workspace is an input error, not an empty inventory.
- `app list` reports configured public IDs and bounded metadata only. If any
  configured sibling is malformed, return a deterministic classified failure
  without leaking checkout contents.
- `app get` returns the validated contract for one known ID and must not read
  any unrelated checkout. Do not expose secret values, credential paths, raw
  rejected inputs, or unrelated checkout contents.
- Keep application domain behaviour separate. Listing infrastructure does not
  replace consumer-specific tests or smoke operations.
- Reuse 1.4.3 pagination and complete-response byte limits. Do not implement
  separate truncation, cursor, or envelope handling.
- Preserve the fixed Linux, rootless Podman, kind, kubectl, and Helm substrate.
  No new dependency is expected.
- Do not change accepted ADRs. If the integrated workspace contract or console
  API conflicts with these requirements, record the exact conflict and stop
  before implementation.

## Tolerances

Compare against the verified integrated predecessor. Count non-ExecPlan files
with `git diff --name-only BASE...HEAD`; use `git diff --numstat BASE...HEAD`
and classify changes by purpose. Python production and test files count as
code. Declarative configuration counts as configuration. Prose outside this
ExecPlan counts as documentation. Exclude all ExecPlan files from every budget.

The 1.4.4 plan allowed 350 implementation, 450 test, and 150 guide lines for a
broader introspection surface. The reviewed 1.5.2 plan at `6479aa5` specifies
workspace pin and mapping semantics. This task is narrower and should reuse its
composition work and the 1.4.3 wire bounds.

- Files: stop above 22 changed non-ExecPlan files.
- Code: allow 500 production and 990 test lines after the review below.
- Configuration: stop above 80 net lines.
- Documentation: stop above 160 net lines, excluding ExecPlans.
- Interface: stop if a second dispatcher or public execution API is needed.
- Dependencies: stop if a new dependency is required.
- Architecture: stop if discovery needs imports, hooks, arbitrary directory
  scanning, or side effects.
- Iterations: stop after three focused repair rounds per milestone.
- Ambiguity: stop if the workspace/application contract precedence requires a
  change to accepted design.

## Risks

- Risk: a list result can exceed the response cap. Severity: medium.
  Likelihood: medium. Mitigation: reuse 1.4.3 bounded pagination at the shared
  writer and exercise exact wire limits.
- Risk: workspace integration is not yet merged. Severity: medium.
  Likelihood: high. Mitigation: integrate the reviewed prerequisite branch in
  this worktree for cross-branch qualification, record exact bases and heads,
  and do not claim merge or release completion.
- Risk: application contract parsing can accidentally execute consumer code.
  Severity: high. Likelihood: low. Mitigation: use a trapped module fixture,
  assert it is never imported, and compare filesystem state before and after.

## Progress

- [x] Read roadmap 1.5.4 and design sections relevant to application discovery,
  contracts, bounds, and CLI surfaces.
- [x] Read 1.4.3 bounds plan and 1.4.4 console plan.
- [x] Review this plan for exact integration order and consumer impact.
- [x] Integrate actual 1.5.1, 1.4.3, and 1.4.4 revisions into the candidate
  stack and record their exact identities.
- [x] Implement bounded list and get operations with red/green tests.
- [x] Qualify the integrated installed wheel and trapped-module fixture.
- [ ] Repeat integrated gates and review after any prerequisite advances.

## Surprises & discoveries

The planning checkpoint `cd70ff6` rests on 1.5.1 at `b910a10`. The initial
temporary integration used the console at `fae73df` and workspace modules from
`94b4e13`. The integrated base below supersedes those inputs.

The workspace service requires a caller-selected `Toolchain` with independent
wheel and release lock digests. The generated list and get descriptors provide
no selection source and the shared console has no cached selection adapter.
Design §4.3 requires explicit local selection. ADR 0001 requires verification
against the estate for releases. Copying the workspace's claimed hashes into
the selected identity would accept any mismatch. The selection decision below
resolves the transport. Filtering before checkout access keeps unrelated
siblings outside a single application request.

- CodeGraph search did not surface a usable application-list/get service in
  its initial results. The console now routes list and get requests through
  `inspect_workspace` and projects results through `khufu.cli.discovery`.
- 1.4.4's plan describes initial inventory as empty until profile and
  discovery providers exist. This task supplies the application discovery
  provider. Do not hard-code consumer examples as available applications.

## Decision log

- Use the 1.4.4 console registry and dispatcher as the sole command path.
- Keep `app list` and `app get` as read-only projections over the 1.5.1
  contract service and the workspace mapping contract from 1.5.2.
- Select a local candidate with `KHUFU_CANDIDATE_WHEEL` and
  `KHUFU_CANDIDATE_RELEASE_LOCK`; verify the installed distribution before
  checkout reads and reject partial or inconsistent selection with
  `INVALID_CANDIDATE`. This local check is not release authority; see design
  §6.1. No accepted ADR is changed.

## Outcomes & retrospective

See the candidate evidence below. Temporary integration does not establish that
the prerequisites have landed.

## Verification plan

Model the workspace inventory as a finite mapping from unique application IDs
to canonical checkout roots. Validate the exact Khufu toolchain pin before
reading any mapped checkout. Accept valid absolute and sibling paths, resolve
each application contract beneath its own checkout root, and reject escapes. An
absent workspace produces an empty inventory; a present invalid workspace
produces a stable error. Each root resolves to at most one validated
application contract. `list` returns a deterministic ordered projection of
known public IDs and metadata. `get(id)` returns only the contract mapped to
that ID. For an unknown ID or invalid mapping, return a stable bounded error.
The same workspace input must produce the same semantic result independent of
caller working directory. Listing fails deterministically if any configured
sibling cannot be validated. Getting one ID reads only that mapped checkout.

Verify these obligations:

1. List ordering, metadata, pagination, and complete machine-response size are
   deterministic. Concatenating pages yields every known application exactly
   once.
2. `get` returns only the selected mapped contract. Unknown IDs and malformed
   mappings produce stable field diagnostics without rejected values.
3. Valid absolute and sibling mappings resolve correctly. Application paths
   with parent traversal, sibling-prefix confusion, or symlinks outside their
   own checkout are refused. A contained regular contract file can be read.
4. An absent workspace returns the defined empty inventory; malformed or
   unsupported present workspaces fail as invalid input. A malformed mapped
   sibling causes deterministic list failure. `get` does not open unrelated
   checkouts.
5. A consumer checkout containing a trapped importable Python module does not
   import it. A hook sentinel remains absent. Connect and DNS sentinels remain
   untouched. No external process runs. Compare file contents and directory
   entries before and after, while ignoring atime.
6. Requests route through the 1.4.4 shared console and generated registry.
   Non-TTY JSON has no ANSI or prompt text and uses the existing response
   taxonomy and byte cap from 1.4.3.
7. Use the actual pinned Episodic revision
   `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` and Ghillie revision
   `bbdfa6177783d620ec905c1f3171669bdb07c6a1` as consumer inputs. From outside
   each checkout, exercise installed `app list` and `app get` and assert
   distinct safe public projections. Do not equate infrastructure availability
   with application behaviour.

Use pytest and pytest-bdd for behaviour, Hypothesis for path, ID, ordering, and
pagination properties, and focused syrupy snapshots for stable list and error
documents. Add a negative control that deliberately imports the trapped module
and prove the sentinel test fails. Add a second control that bypasses
containment and prove the path-escape test fails. Keep each control temporary
and restore the production code before gates.

## Interfaces and dependencies

Reuse the 1.5.1 contract decoder and read-only discovery service, the 1.4.3
bounded protocol writer, and the 1.4.4 descriptor registry and console
composition. Candidate selection lives in `khufu.adapters.candidate.selection`;
workspace resolution uses `WorkspaceFile.locate`; `khufu.cli.discovery.listing`
and `khufu.cli.discovery.detail` project validated application contracts; and
`khufu.cli.context_page` builds the shared paged context representation.
Application listing belongs in the application service layer. Filesystem access
remains in the adapter behind its existing port. The descriptor layer translates
`app list` and `app get` into typed requests and must not read checkouts
directly.

No new dependency is planned. Do not add a separate parser or console entry
point.

## Plan of work

### EP-M1. Integrate prerequisite surfaces

Record exact branch heads and merge-base relationships for 1.5.1, 1.4.3, and
1.4.4. Integrate the immediate prerequisite branches in dependency order and
preserve the stacked PR bases. Resolve any shared registry or protocol
conflicts while retaining the 1.4.3 response boundary and 1.4.4 dispatcher. Run
the relevant existing focused tests. No 1.5.4 implementation may start against
a simulated or stale prerequisite.

### EP-M2. Implement application list and get

Write tests first for empty inventory, multiple mapped applications, unknown
ID, malformed contract, path escapes, a malformed sibling, and a trapped
consumer module. Cover absent versus invalid workspace, valid absolute and
sibling mappings, and containment inside each checkout. Assert import, hook,
connect, and DNS sentinels remain untouched. Compare file contents and
directory entries before and after, ignoring atime. Then add typed service
requests and descriptors through the existing registry and console composition.
Reuse 1.4.3 pagination for `list` and its complete output bounds. Verify `get`
returns only the selected contract and never expands unrelated files.

### EP-M3. Qualify integrated candidate

Run all repository gates on the combined candidate. Build the wheel and install
it into an isolated runtime-only environment with `PYTHONPATH` cleared and the
working directory outside the checkout. Exercise both commands through the
installed console using temporary fixture workspaces. Confirm trapped modules
remain unimported and network sentinels remain untouched. Verify path escapes
fail, `get` leaves unrelated checkouts unread, and output stays bounded. Run
installed commands outside the pinned Episodic and Ghillie checkouts and assert
their distinct safe public projections. Confirm machine streams remain
undecorated. Record exact dependency and candidate revisions, wheel SHA-256,
commands, assertions, results, and remaining limitations.

## Concrete steps

Working directory: the `roadmap-1.5.4` worktree. Before integration, verify
each exact source head and the immediate target branch. At each implementation
milestone, run focused red tests before the corresponding change, then run
these repository gates sequentially:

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

Capture exit codes and separate logs. A missing required check is blocked, not
passed. Run installed-wheel tests against the built candidate artefact, not an
import from the source checkout. Keep real rootless-kind acceptance separate;
this task is read-only discovery and does not provision a cluster.

## Validation and acceptance

- `khufu app list` uses the shared console registry and returns bounded,
  deterministic pages of only configured application IDs and public metadata.
- `khufu app get ID` returns the validated contract for that mapped ID and a
  stable classified error for unknown or invalid input.
- The trapped module, hook, connect, and DNS sentinels remain untouched. No
  consumer Python import, hook, subprocess, network access, or filesystem
  mutation occurs. Ignore atime when comparing before/after filesystem state.
- Path containment, diagnostics, pagination, and complete-response limits
  retain their 1.5.1 and 1.4.3 semantics.
- The installed wheel passes the same behaviours from outside the checkout and
  against the pinned Episodic and Ghillie inputs, with distinct safe public
  projections.
- All local and applicable hosted gates pass on the final integrated head.

## Idempotence and recovery

Discovery and tests are repeatable and side-effect free. Use only disposable
temporary fixture workspaces. If a test leaves a generated fixture behind,
remove only the path created by that test. Treat access-time changes as
expected and exclude atime from mutation assertions. If integration conflicts
alter the shared registry, protocol bounds, workspace precedence, or console
dispatcher, stop and document the conflict before choosing a new design.

## Artefacts and notes

Record exact prerequisite heads and target bases, consumer fixture revisions,
wheel digest, test case counts, negative-control results, and output-bound
observations. Do not include credentials, full checkout contents, or unbounded
logs.

## Milestones and plateaus

- EP-M1: prerequisite stack integration; verify registry, dispatcher, and
  response-bound compatibility.
- EP-M2: read-only list/get operations; verify path safety, no imports, and
  deterministic bounded results.
- EP-M3: installed wheel qualification; verify the combined console and exact
  source/candidate identities.

## Revision note

- 2026-12-27: Initial plan drafted from roadmap 1.5.4, design §§6.1–6.2 and
  the 1.4.3 bounds and 1.4.4 console plans. Exact integration revisions and
  reusable symbols remain to be confirmed on the candidate stack.

- 2026-12-27: Review added the explicit 1.5.2 candidate, pin-before-checkout
  validation, valid absolute and sibling mappings, per-checkout containment,
  absent-versus-invalid workspace behaviour, deterministic malformed-sibling
  list failure, and get isolation from unrelated checkouts. The plan now
  requires inventory sharing with `agent-context`, connection and DNS
  sentinels, atime-insensitive filesystem checks, and installed tests against
  pinned Episodic and Ghillie inputs from outside their checkouts. Approved.

## Selection decision

Use `KHUFU_WORKSPACE` or the current directory's `khufu.workspace.toml`.
Explicit local candidates supply `KHUFU_CANDIDATE_WHEEL` and
`KHUFU_CANDIDATE_RELEASE_LOCK`. Compare installed package bytes with the wheel
before reading consumer checkouts. Incomplete selection or a package mismatch
returns `INVALID_CANDIDATE`. Compare the wheel and lock digests with the
workspace pins. A mismatched lock returns `TOOLCHAIN_PIN_MISMATCH`. Installed
dependencies are outside this check. Release decisions require independently
verified estate metadata (design §6.1). The independent measurement and
installed refusal cases use the approved allowance of 350 production lines and
300 test lines within the existing file limit.

## Candidate evidence

The initial empty inventory test returned `COMMAND_UNAVAILABLE`. The repaired
candidate passed 65 focused tests and two snapshots with the following command.

```sh
uv run --locked pytest -q tests/test_app_discovery.py tests/test_console_context.py tests/test_contract_discovery.py
```

Ruff and ty passed. All five Python files scored 10.00 in CodeScene.

In separate processes, replacing the workspace inspector with a wrapper
importing the trapped Episodic module or performing a DNS lookup made the
discovery scenario fail. Bypassing `Checkout.require` made the escaping
Dockerfile case fail. Each mutated pytest run exited one.

```sh
run=$(mktemp -d "$HOME/.cache/khufu-apps.XXXXXXXX")
uv build --wheel --out-dir build/apps
uv venv --python 3.14 "$run/apps-env"
uv pip install --python "$run/apps-env/bin/python" build/apps/*.whl
```

The installed wheel had SHA-256
`b10340f4be91467459854e3064f44f6f794ff089e50cc7c68ab8d5ec29914840`. The local
candidate lock was `uv.lock` with SHA-256
`b02b1f76eb9ba933200156b77814f4e80a8339ef92a281811a671da253581f88`. Copy both
pinned sources in the verification plan into separate temporary checkouts.
Overlay each matching `tests/fixtures/contracts/<id>.toml` as `.khufu.toml`.
Map both checkouts in the workspace with the measured hashes and candidate
version 0.1.0. Export the three selection paths above.

```sh
exe="$run/apps-env/bin/khufu"
unset PYTHONPATH
cd /
"$exe" app list </dev/null
"$exe" app get episodic </dev/null
"$exe" app get ghillie </dev/null
```

All three exited zero. The list returned Episodic before Ghillie. Episodic
exposed `existingSecretName`, `DATABASE_URL` and `series-profile-create-read`.
Ghillie exposed `secrets.existingSecretName`, `GHILLIE_DATABASE_URL` and
`deterministic-report`. Adding a line to the installed workflow file caused
exit two with `INVALID_CANDIDATE`. The original bytes were restored. These
probes did not execute either consumer.

## Provisional integration against the corrected parents

The integration uses workspace revision
`526ed580dce93c4202514ee4c1820aedf05c4d37` with console verification inputs from
`d5ce1804d02dbb8aaf267851a91b78f54346197d`. The latter include the package,
tests and console entry point. This is a temporary overlay. Verify the final
parent identities and repeat qualification after restacking.

The first focused run exposed two stale test assumptions. Inventory now appears
across pages and the selector requires a fixed-width request ID. The scenario
follows the emitted cursors with a finite record bound. The property now uses
the protocol's request ID width. The updated command below passed 211 tests and
four snapshots. Ruff, ty, focused DF12 Pylint and the Nose duplication check
passed.

```sh
uv run --locked pytest -q tests/test_app_discovery.py tests/test_console_context.py \
  tests/test_contract_discovery.py tests/test_agent_context.py tests/test_context_pages.py tests/test_workspace*.py
```

The staged package tree was `f26d468ebe1e8673ca5b5af86076c39589cc3480`. The
project metadata blob was `a6c717f144017ece0bea8a185755665e090d673a`. The local
wheel SHA-256 was
`88c226684eaeb6097a0490970eadf1da58d7099c6d371c7a642383926372f8a3`. The
candidate lock digest stayed unchanged. Repeat the two pinned source overlays
above in leased scratch and use the locked installation below.

```sh
uv build --wheel --out-dir "$run/wheel"
uv venv --python 3.14 "$run/apps-env"
UV_PROJECT_ENVIRONMENT="$run/apps-env" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$run/apps-env/bin/python" "$run"/wheel/*.whl
```

From the filesystem root with closed stdin and no PYTHONPATH, list and both get
calls returned the same IDs, chart bindings and check names as before. The
default first page of agent context contained commands, so the installed probe
used `agent-context --application ghillie --limit 60` to include the selected
application. Modifying the installed workflow file again returned
`INVALID_CANDIDATE` and exit two. The original bytes were restored.

## Qualification on the combined base

The integrated base for this task is
`09fed6c5950b51083e0a4dd07fb271e3eac481db`. Its console parent is
`94dc4c9dfad1b6d9f348f16171b2b1bd02f8cc98` with pagination at
`58d885470cb1a1112582325ebe9d3d7a70253355`. The workspace parent is
`be2ae5ada48220fb974e0c093ac1c04bd54a6ee5` with contract discovery at
`7d974539fd423b98d3b5478ea466c4e762e37334`. Use the combined base directly
without copying package or spelling configuration. The task adds 250 net
production lines, 274 test lines, 37 fixture and snapshot lines and 36 guide
lines across 11 files excluding the plan.

The earlier dispatch returned exit 70 for a pin mismatch on this base. The
console now translates all four discovery failures with `inspection_failure`.
The mismatch returns exit 5 at `/toolchain/version`. Missing identity and
application mismatch controls also passed. The focused command above passed 226
tests and four snapshots. Ruff, ty, Pylint and Nose passed. CodeScene found no
issues in the changed service, console or discovery test.

The installed probe used a Git archive of staged tree
`605f714cbcf220fb6baea6769034bf1c9aca6eac` with package subtree
`a8bfe41b31f39407454c5e7092b6e4c7b5a046dd` before the test helper extraction
and this evidence update. The wheel SHA-256 was
`1dd5fe3ce5f5b36f5bc504b450c767e7e1d7d09ef040b295994af3214a2c1dbc`. The source
lock and project metadata were unchanged. The locked install and commands above
verified both pinned consumer projections, ordered listing and Ghillie context
from the filesystem root. Modifying the installed workflow file gave exit 2 with
`INVALID_CANDIDATE` and empty stdout. Restoring it recovered the original
listing. No live application was started.

The 1.4.3 and 1.4.4 branches subsequently advanced to `b6677b9` and `f3d287a`.
Reconcile their landed revisions before final acceptance.

## Candidate verification coverage

On the combined base, the 803-test coverage run measured 96.67% across the
tracked project. The installed child runs outside the measuring interpreter.
Reuse its isolated installation after the child exits. The source adapter must
reject a different package origin, then accept the independently hashed wheel
and lock when the test supplies the matching installed module path. Replacing a
private package member must restore `INVALID_CANDIDATE`. The test unlinks the
installed member before writing to avoid modifying a shared cache through a
hard link. This controlled adapter test complements the existing independent
installed command witness. It uses the project lock as fixture bytes and
provides no publication receipt.

```sh
uv run --locked --with slipcover python -m slipcover --branch --json --out /tmp/154-coverage-final.json \
  -m pytest -q tests/test_app_discovery.py tests/test_installed_context.py
```

All nine focused tests and two snapshots passed. SlipCover reported the pytest
import rewrite warning. The candidate adapter reached 60 of 62 lines and 13 of
14 branches. Ruff, ty and DF12 passed. The revised task adds 295 net test lines
and changes 12 files excluding this plan. Repeat full coverage on the
integrated candidate.

### Verification on the prerequisite merge

The combined candidate on `09fed6c` passed 803 tests and ten snapshots.
Instrumentation before extracting the shared refusal assertion covered 5,917 of
6,089 project lines. Nose reported the repeated refusal check. After extraction
all nine Make gates passed on tree `68f35571`. The two invalid inputs still
exercise separate calls and the shared assertion checks the exact diagnostic.
Neither consumer has adopted a published package.

## Review repair on b0b647c

The lead approved 18 files, 450 production lines and 500 test lines for the
disclosure, dependency injection and installed verification gaps identified by
assessment `8125838786` and the pre-merge checks. The previous 12 files and 300
test lines left no file slots and only two test lines for these controls. Keep
the existing documentation and configuration limits.

Test exact public details for both consumers, an unknown ID, a cache and a
persistent workload. Share the public projection with selected and detailed
agent context, keeping the default ID index and existing cursor bounds. Inject
explicit environment values at the composition boundary. Validate the installed
console with import, hook, network and sibling-read traps, a path escape and
complete byte counts. Repeat qualification after restacking the revised
parents. Keep the roadmap open until that evidence is complete.

### Review repair evidence

Both exact consumer assertions and the cache requirement assertion failed on
the previous projection. Each of the 15 public fields was removed in turn from
the repaired projection in a separate process. All 15 pytest runs failed the
exact contract comparison. Substituting an incorrect missing ID code failed its
independent assertion. The detailed context test follows every page and rejects
a cursor after only the persistence requirement changes. The query receives a
path and environment mapping at the composition boundary. The selection test
supplies an empty mapping with an invalid ambient selection.

Built the wheel from staged tree `ebcce915d0e4b723f8d4d298f2e8f5268448d3ab`,
package subtree `49bc1ef8abf8ca7b27dc14ed47b5bac89dea91ff`. Subsequent test and
documentation edits do not affect that package. Wheel SHA-256 was
`63aa2ab6a5a94d8c89b9ca6c4c94c062c20b14300e5edc00af3f48ba19228ed7`. The lock
digest was `b02b1f76eb9ba933200156b77814f4e80a8339ef92a281811a671da253581f88`.
Installed into a new CPython 3.14 environment using the locked runtime only.
The isolated probe used private copies of the pinned Episodic and Ghillie
archives named above, with the corresponding contract fixtures, trapped modules
and executable hooks. Run from their parent directory outside the source tree
with `PYTHONPATH` unset and the candidate inputs set as above.

```sh
"$python" -IB "$probe" app list </dev/null
for app in episodic ghillie; do
  "$python" -IB "$probe" app get "$app" </dev/null
  "$python" -IB "$probe" agent-context --application "$app" --limit 60 </dev/null
done
```

Here `probe` is the absolute path to `tests/discovery_state.py`. The probe
checks installed origin and traps process creation, DNS, connections and opens
under the unrelated checkout during each get. The ordered list was 341 bytes.
Episodic detail and context were 649 and 2,207 bytes. Ghillie detail and
context were 637 and 2,194 bytes. Each exited zero with one undecorated record
and an empty error stream. Both consumers retained their distinct binding,
variable, functional check and readiness path. Replacing the private Ghillie
Dockerfile with a symlink to the Episodic file gave exit 2, empty stdout and a
214-byte error at `/image/dockerfile` for the list. The Episodic query still
succeeded in 649 bytes. Restored the original file. These checks cover
installed discovery only.

The lead subsequently approved 550 test lines to exercise the installed
metadata and smoke-binding probe from the measuring interpreter. This keeps the
real executable on closed pipes and verifies that a missing application is
rejected by the success-only reader. No coverage threshold changed. Against
`09fed6c`, the repair totals 347 production and 525 test lines, 37 fixture
lines and 56 guide lines across 14 files excluding this plan.

Ruff format and lint, ty, Pylint and DF12 passed for the changed Python files.
The focused run below passed 291 tests and four snapshots. SlipCover reported a
pytest import rewrite warning. Full integrated coverage, hosted review and
qualification against the restacked parents remain pending.

```sh
uv run --locked --with slipcover python -m slipcover --branch --json --out /tmp/79cov2.json -m pytest -q \
  tests/test_installed_context.py tests/test_app_discovery.py tests/test_console_context.py \
  tests/test_agent_context.py tests/test_context_pages.py tests/test_workspace*.py tests/test_import_boundaries*.py
```

### Requalification after extracting shared discovery logic

Nose rejected the overlapping service projection and repeated workspace
selection reset in `/tmp/lint-khufu-pr79-roadmap-1.5.4-b0b647c.out`. The public
projection now selects service presence once and returns early for a list. Both
tests use the same isolated working directory and environment setup. Against
`09fed6c`, production and test totals are 340 and 539 net lines. Nose passed
without suppressions. The same focused selection above under
`uv run --locked pytest -q` passed 291 tests and four snapshots (exit 0,
`/tmp/khufu-154-nose-focused.out`). Ruff, ty, Pylint, Interrogate, DF12 and
Vulture passed. CodeScene scored the four changed files 10.00.

Repeated the installed probe above in a new CPython 3.14 environment from
staged tree `89f6b92556b158a2ed633e8fde1561f1f4eefbc1`, package subtree
`6988e42100a87e0c68c9612f25a7a7301e82e012`. The new wheel SHA-256 was
`44046395246e41d41364b780bf388dcc6d219ca7be2ca71cc7adc09817e44e16`. The lock
digest was unchanged. Private copies of the previous pinned consumer fixtures
passed the binding, variable, functional check, readiness and context
comparisons. All five successful calls reproduced the byte counts above. The
escaped Dockerfile still gave exit 2 with the same 214-byte diagnostic and
field. The independent Episodic get still passed. Restored the original file in
cleanup (exit 0, `/tmp/khufu-154-nose-wheel.out`). Full gates remain due.

### Combined qualification on e3dcec3

The projection extraction on `ee8a3fa` produced
`e3dcec30319e8af3059b2fb684da63cbad95cc44`. Its Git tree was
`516651feda33e5d8bb471068afaeea1b35996ef4`, with package subtree
`8f56b7d89471a4a451dbfb00fe349be5be68c689`. The nine local targets passed,
including 810 cases and ten snapshots. See
`/tmp/<target>-khufu-roadmap-1.5.4-staged-ee8a3fa.out`. Hosted checks
[52146627604](https://github.com/leynos/khufu/actions/runs/52146627604) and
[52146627503](https://github.com/leynos/khufu/actions/runs/52146627503) passed.

Using the same locked installation procedure and isolated commands above, wheel
SHA-256 `506eed6648e9df553f5f4c4501b3c4304a6c3e1c418cdd457e21f90f70fff8ec`
reproduced the five successful byte counts, both distinct consumer contracts,
the escaped Dockerfile refusal and the independent Episodic get (exit 0,
`/tmp/khufu-154-projection-wheel.out`). The earlier 16 controlled mutations
were recorded during the repair on staged tree
`5f9007622c3228769819efc3f97168077a87a05f`, package
`49bc1ef8abf8ca7b27dc14ed47b5bac89dea91ff`. Each field removal failed
`test_public_contract[episodic]` and the substituted missing code failed
`test_absent` (exit 1, `/tmp/79-mut-<field>.log`). Those receipts predate the
extraction. The expanded run below covers the current projection.

### Review repair after assessment 8126587036

The lead approved 20 files, 450 production lines, 900 test lines and 160
documentation lines to cover the remaining fields, installed integrity checks,
generated pagination and migration guidance. Against `09fed6c`, this repair
uses 18 files, 386 production lines, 900 test lines, 37 fixture and snapshot
lines and 116 documentation lines excluding this plan.

Report chart image and ingress bindings plus PostgreSQL database and owner
identifiers. The declared variable source contributes only its service family.
Both exact fixture comparisons and a third case changing the bindings and
database identifiers failed before repair (exit 1,
`/tmp/khufu-154-review-red.out`). All three then passed. The installed probe
also compares each consumer against these independently enumerated facts.

Generated cases exercise recorded package inventory differences, duplicate
package and unrelated members, service and persistence variants, detail page
bounds, profile separation and stale cursors. The installed test changes
package bytes, METADATA and WHEEL independently, restoring each before the next
trial. Injecting an unrelated checkout read into an installed get yields exit
70, empty stdout and a bounded internal error without the sibling path. The
earlier check that only invoked the test guard has been retired.

Reproduce each omission in a separate process from the worktree using the
following command with `field` set to each key of the expected record in
`tests/discovery_state.py`. For the final control set it to
`APPLICATION_NOT_FOUND`. All 19 processes exited 1 at the intended assertion
(`/tmp/79-fresh-mut-<field>.log`, summary `/tmp/khufu-154-review-mut.out`).

```sh
.venv/bin/python - "$field" <<'PY'
import sys, pytest
from pathlib import Path
from khufu.cli import discovery
field = sys.argv[1]
test = "test_public_contract[episodic]"
if field == "APPLICATION_NOT_FOUND":
    text = Path(discovery.__file__).read_text()
    exec(compile(text.replace(field, "WRONG_CODE"), discovery.__file__, "exec"), discovery.__dict__)
    test = "test_invalid_sibling"
else:
    original = discovery.public_contract
    def omit(contract, **kwargs):
        result = original(contract, **kwargs)
        if not kwargs.get("summary_only"):
            result.pop(field)
        return result
    discovery.public_contract = omit
raise SystemExit(pytest.main(["-q", "tests/test_app_discovery.py::" + test, "--tb=short"]))
PY
```

The staged installation used source tree
`1ea22f40cda1ca64e6864dd0c414a643193f97cd`, package
`6e63a89495e6778072cc5def4d8b08a0d5b29dd7` and unchanged source lock.
Subsequent test helper and plan edits leave the package unchanged. Wheel SHA-256
`b2996d60c342f8a71baa525fac171e3842407c4f041d8ea871b50773c417b03b` passed the
isolated command sequence with the same two pinned archives. List measured 341
bytes. Episodic get and selected context measured 855 and 2,413 bytes. Ghillie
measured 849 and 2,406 bytes. The escape still returned exit 2 and a 214-byte
error at `/image/dockerfile`. Episodic get still passed with 855 bytes. The
Dockerfile was restored (exit 0, `/tmp/khufu-154-review-wheel.out`).

```sh
uv run --locked pytest -q tests/test_installed_context.py tests/test_app_discovery.py tests/test_console_context.py \
  tests/test_agent_context.py tests/test_context_pages.py tests/test_workspace*.py tests/test_import_boundaries*.py \
  tests/test_candidate_verification.py tests/test_contract_pages.py --tb=short
```

All 292 tests and four snapshots passed (exit 0,
`/tmp/khufu-154-review-focused.out`). Ruff, ty, Pylint, Interrogate, DF12,
Vulture and Nose passed. CodeScene scored the eight changed Python files 10.00.
The following receipt records the full gates on this candidate.

### Combined qualification on a436af3

The combined candidate `a436af34e49005bf649c75b63ebe648847016214` had source
tree `ebdffc497679a1f5425c0922889a651e60635331` and package subtree
`6e63a89495e6778072cc5def4d8b08a0d5b29dd7`, matching the installed wheel above.
Each command below exited zero. The suite passed 811 tests and ten snapshots.
Logs use `/tmp/<target>-khufu154-repairs.out`.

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

Hosted [CI](https://github.com/leynos/khufu/actions/runs/52149737184) and
[Act validation](https://github.com/leynos/khufu/actions/runs/52149737261)
passed on this head.

### Container path disclosure after assessment 8127087076

The lead approved projecting the validated container paths and increasing the
test allowance to 920 lines for equal-count replacements and stale
continuations. Against `09fed6c`, this change uses 387 production lines, 918
test lines, 124 documentation lines and 37 fixture and snapshot lines across 19
files excluding this plan. Keep the existing count. Include the ordered
`writable_paths` array only in public details and expanded context. Never
resolve these container paths against the host. Checkout paths, credentials and
raw Secret sources stay private.

Both consumer comparisons and the initial path check failed against the
previous projection (exit 1). The independent `test_mount_change` now changes
only the Episodic container path from `/tmp` to `/var/cache`, compares the
entire detail and checks that the original detail cursor becomes stale.
Replacing every non-empty path array with the constant `("/tmp",)` in both
projections failed the changed-path comparison (exit 1). The focused command
above passed 293 tests and four snapshots. Ruff, ty, Pylint, Interrogate, DF12,
Vulture and Nose passed. CodeScene scored the three changed files 10.00.

Repeated the installed commands above with staged tree
`c2e0a25470e193808c3e55b8375f59ef80a9affb`, package
`c1c755316c6dcfb7d08e53ccece910acb639294b` and unchanged lock. Wheel SHA-256
`96b0d4bd5923385f5f8a35a4aa9674f1776324de9bb374dbf32b6fb47d32746c` passed both
pinned consumers. The first probe incorrectly accessed the result twice.
Correcting the probe and repeating the clean installation produced the same
digest. The list remained 341 bytes. Episodic get and selected context measured
881 and 2,439 bytes. Ghillie measured 869 and 2,426 bytes. Changing only the
private Episodic fixture path gave 887 and 2,445 bytes with the same mount
count. After restoration, the Ghillie Dockerfile escape gave exit 2 and a
214-byte error. Episodic get still passed in 881 bytes. Restored the
Dockerfile. Logs use `/tmp/khufu-154-mount-<case>.out` for `red`, `control`,
`focused`, `probe-error` and `wheel`. The repaired candidate still requires
full gates and qualification after restacking.

### Integrating the refreshed discovery base

The nine local gates passed for `70e12cf` with 812 tests and ten snapshots. See
`/tmp/<target>-khufu-roadmap-1.5.4-writable-path-repair.out` and successful
hosted runs `52151777855` and `52151777794`. Assessment `8127425383` required a
new integration. Merged base `98c75034a079c65c84220a5503ca98773ebf5806` with
both `9e7658d` and `851af6a` confirmed as ancestors. Resolved the console and
installed test conflicts by keeping the installed skill containment, alteration
and restoration controls alongside both consumer probes.

The lead approved 22 files, 500 production lines and 990 test lines for typed
context groups, explicit settings, distribution lookup and boundary controls.
Against this base the change uses 21 files excluding this plan, 443 production
lines, 955 test lines, 37 fixture and snapshot lines and 142 guide lines.
Verified contracts supply their own identifiers. The page writer receives a
separate optional section and uses one group tag for cost and rendering. Only
the entry point reads process settings. The adapter test uses a real temporary
distribution including a recorded bytecode cache.

The focused suite passed 300 tests and four snapshots. This includes the
unconfigured command index, installed skill checks and both consumer probes. In
separate pytest processes, swallowing a real lookup error beneath a regular
file changed exit 2 to 0. Freezing the listing revision preserved the cursor
after a cache declaration changed. Each control failed with exit 1 as intended.
Ruff, ty, Pylint, Interrogate, DF12, Vulture and Nose passed on the repair.
CodeScene scored all nine checked files 10.00.

Repeated the installed procedure above on source tree
`42ffa47ac9c25cd59ff2a915073b0a71d4c3a761`, package
`1560358fac2cfef08c26d9125d8c4aa6b7e1aa54`, with the unchanged lock. Wheel
SHA-256 `e9eed592580f7de140c2cf67a085d72134c21ca37fb9463c48a0ab922b64e8f2`
passed the same pinned Episodic and Ghillie comparisons, changed mount,
Dockerfile escape and restoration with the exact byte counts above. Logs use
`/tmp/khufu-154-restack-<case>.out` for `focused`, `locate`, `listing` and
`wheel`. The integrated candidate still needs full gates and hosted review.
This local wheel remains unpublished.

### Review reconciliation for assessment 8127877794

CodeRabbit assessment `khufu-79-f66980a-m1` inspected head
`f66980a48670fe47eaa8a18ef316a1dbf6f8710b` on base
`98c75034a079c65c84220a5503ca98773ebf5806`. It found no additional correctness
defect in the inspected EP-M2 paths. The combined candidate includes the
recorded 1.5.1 and #69 revisions; the #69 head was an ancestor at inspection.
This assessment is historical for head `f66980a` and is superseded by the
review of `0ada803` below. The then-current #67 head `5ab3ce1` was not an
ancestor, although that later commit changed the 1.4.4 ExecPlan rather than
implementation code. Preserve the stack and restack onto the qualified
predecessor before landing.

The assessment confirmed that the workspace service checks the toolchain pin
before checkout access and filters `app get` before opening a checkout. The
console uses the shared dispatcher and projection. Public details and expanded
context include declared container paths; summaries omit them. The installed
test compares both fixture projections and checks response bounds, unrelated
checkout access, escape refusal, and installed-file restoration. The 812 tests
belong to the earlier writable-path repair at `70e12cf`. The installed
comparison used a later source tree,
`42ffa47ac9c25cd59ff2a915073b0a71d4c3a761`, after integrating the discovery
changes. Its unpublished wheel has SHA-256
`e9eed592580f7de140c2cf67a085d72134c21ca37fb9463c48a0ab922b64e8f2`. Comparing
that tree with `723c1142` shows changes only to the developer guide and this
plan. The 864-test run below therefore exercised the same runtime and tests as
the installed comparison. Neither result qualifies a future restack.

The exact nine-gate local run used source tree
`723c1142221c418310c94ffb3af2d72806757dc6`. Its pytest gate command was

```sh
PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1 python3 scripts/uv_gate.py run -- pytest -v -n 1
```

It passed 864 tests and ten snapshots in 73.75 seconds. The nine logs are
`/tmp/<gate>-khufu-pr76-roadmap-1.5.4-723c1142.out` for `fmt`, `check-fmt`,
`typecheck`, `lint`, `test`, `test-workflow-contracts`, `audit`,
`markdownlint`, and `nixie`, all successful. The audit gate completed with the
noted limitation that unpublished `khufu-cli` 0.1.0 is not available on PyPI.
For assessed head `0ada803`, the diff from that source tree contained only
formatted changes in `docs/developers-guide.md`, this ExecPlan, and
`docs/users-guide.md`; there were no implementation-file changes in that
interval. This evidence is scoped to `0ada803`. Still repeat integrated
qualification after the final restack and record the installed wheel digest.
The earlier 19 mutation controls cover the earlier source projection; they do
not establish mutation coverage for every nested field in the installed wheel.
Application launch and release publication are outside this evidence.

Historical hosted checks on head `f66980a48670fe47eaa8a18ef316a1dbf6f8710b` were
[Act Validation](https://github.com/leynos/khufu/actions/runs/52154452035) and
[CI](https://github.com/leynos/khufu/actions/runs/52154452026). They passed at
that head and do not describe later revisions. The Developer Documentation
warning was emitted against `f66980a`; its candidate-selection requirement is
addressed in the design and decision records below, but the live banner must be
refreshed after these changes before merge.

Revision note: this historical addendum records assessment
`khufu-79-f66980a-m1`, its head, and its checks as evidence for `f66980a` only.
Current status is stated at the top; final restack and integrated qualification
remain open.

### Candidate-selection decision and current assessment

On 2026-12-29, CodeRabbit assessment `khufu-79-0ada803-whole` inspected base
`98c75034a079c65c84220a5503ca98773ebf5806` and head
`0ada803ab614b2f396cf809d2817cc8d6f6d082b`, with plan blob
`7b5fdda070a94e2c35fba2bb88530ca2357695e7`. It found no new correctness defect
in the inspected discovery paths. It confirmed the workspace pin check precedes
checkout access and `app get` filters before opening unrelated checkouts. At
assessment, the predecessor PRs were open and this candidate did not include PR
[67](https://github.com/leynos/khufu/pull/67)
at `502f750`. Final integration and installed qualification remain open.

Design §6.1 and the selection decision distinguish package verification against
the wheel from workspace pin comparison. Neither establishes published release
authority. The response example uses the exact wire key for the artefact list.
No ADR changed.

The implemented interfaces are `khufu.adapters.candidate.selection`,
`WorkspaceFile.locate`, `khufu.cli.discovery.listing`,
`khufu.cli.discovery.detail`, and `khufu.cli.context_page`. The console shares
the validated projection with expanded context. The installed test compares
both consumer fixture projections and checks response framing and bounds,
checkout isolation, escape refusal, and installation restoration.

For assessed head `0ada803`, local pytest on source tree
`723c1142221c418310c94ffb3af2d72806757dc6` passed 864 tests and ten snapshots
in 73.75 seconds. The nine gate logs are
`/tmp/<gate>-khufu-pr76-roadmap-1.5.4-723c1142.out`. The 1.5.4 candidate source
tree `42ffa47ac9c25cd59ff2a915073b0a71d4c3a761` differs from the 864-test tree
only in documentation; neither result qualifies a future restack. On the
synthetic merge of `0ada803` into base `98c7503`, hosted
[Act Validation][act-0ada] and [CI][ci-0ada] passed. CI reported 864 tests, ten
snapshots, and 97.25% coverage. The four documentation gates—`fmt`, `check-fmt`,
`markdownlint`, and `nixie`—also passed on `0ada803`. These results are
historical for that assessed head, not qualification of the final restacked
candidate. The earlier CI checks and status above are historical for `f66980a`.

The Developer Documentation warning in the live banner for `f66980a` requested
the §6.1 candidate-selection record, implemented interface names, a Decision
log entry, and the latest gate record. The changes above address those items.
The banner has not yet been rerun on this staged revision. No check is claimed
cleared by documentation edits alone.

Revision note: this addendum records the current assessment,
candidate-selection trust boundary, implemented interfaces, and local and
hosted evidence with their exact head/tree scope. It explicitly supersedes the
stale `f66980a` status and check references while retaining final restack and
qualification as open work.

[act-0ada]: https://github.com/leynos/khufu/actions/runs/52451443623
[ci-0ada]: https://github.com/leynos/khufu/actions/runs/52451443619

### Assessment 8175495526 and PR #67 integration

The assessment confirmed the corrected design terminology and candidate
verification limits at `3b3a795df4988102f3a27c792b9f62a0198130f0`.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52456125692) and
[CI](https://github.com/leynos/khufu/actions/runs/52456125714) passed for that
head against `98c75034a079c65c84220a5503ca98773ebf5806`. The current PR #69 head
`851af6a4460a7d1191f03145a570a1885361ecf8` was an ancestor.

The worktree merge adds PR #67 at `f4478fe40835a71acf973eaae7fa5c95e9f8e11e`.
Preserve the shared context page record accounting and extend the same page
revision with public application contracts only for expanded verified
inventories. Keep the unconfigured index unchanged. Pass the skill locator
alongside workspace settings at the console boundary. Only the skill command
uses the locator. The direct application detail and expanded inventory still
share the public contract projection.

On staged tree `ee553a283ffb120520e46a60039f2bee80a8885f` the focused command
below passed 303 tests and four snapshots, including installed inspection of
both consumer fixtures. Ruff, ty, Pylint and Nose passed. The focused test log
is `/tmp/pr79-f447-focus.out`. A separate `uv build --wheel` from an archive of
the same tree produced SHA-256
`2b902d07822781dfee9ae45893fb10c814ee972ce825b8f557839253aac2c0ba`.

```sh
uv run --locked pytest -s -q tests/test_installed_context.py tests/test_app_discovery.py tests/test_console_context.py \
  tests/test_agent_context.py tests/test_context_pages.py tests/test_workspace*.py tests/test_import_boundaries*.py \
  tests/test_candidate_verification.py tests/test_contract_pages.py --tb=short
```

Both predecessor PRs remain open. After landing and final restacking, rerun the
nine gates, integrated coverage and installed qualification. Refresh pre-merge
checks including the Developer Documentation warning. The earlier assessment
does not qualify this merge, publication or application launch.

The integrated revision `2cd28c6` passed all nine local gates, including 867
tests and ten snapshots, with one pytest worker. Hosted runs 52458991574 and
52458991563 passed. This result supplements the focused receipt above. Repeat
on the landed parents before final qualification.

### Integrate the refreshed context predecessor

Merge `5187598a678e57560dffcfb9b1ca287fc94936aa` from `roadmap-1.5.4-base` into
`7489b0b`. Keep the discovery workspace and consumer checks. Supply the real
module search path to the installed test double so the isolated protocol helper
can import its sibling. Verify both consumer fixtures and the protocol probe
without changing runtime dispatch.

The shared `use_local_workspace` helper already changes to the private
directory. Keep that single change of directory for both probes. Scoped Ruff
and ty passed on the installed test. On staged tree
`97a0d1401c6d999a412e4a861768aa47a0f17dfb`, the following two tests passed in
19.83 seconds, including the consumer fixtures and tamper checks.

```sh
uv run --locked pytest -s -q tests/test_installed_context.py \
  tests/test_protocol_wheel.py::test_installed_protocol --tb=short
```

The net Python change against `5187598` is 398 production and 954 test lines.
Repeat all nine gates before committing this merge.

At `d3c0f6d` over `5187598`, the integrated candidate passed `make fmt`,
`make check-fmt`, `make typecheck`, `make lint`, `make test` (1,135 passed),
`make test-workflow-contracts`, `make audit`, `make markdownlint` and
`make nixie`. Both hosted workflows and CodeScene passed. The two installed
fixture checks qualify context resolution only. Repeat the pinned-consumer
checks and recount the allowance on the landed predecessors.

### Review amendment for the discovery boundary

At `2bc7825` the console still locates the workspace and invokes the selection
adapter itself. An unconfigured dispatcher can also silently produce an empty
application inventory. The planning and architecture reviews agree that
application queries should receive explicit dependencies.

Use the existing application workspace module to coordinate source lookup and
selection. Bind the real path, environment and distribution lookup at the
composition root. Keep public response classification and projection in CLI
discovery. Do not import adapters or CLI types into the application layer.
Require explicit dependencies for discovery or return a bounded unconfigured
failure. A configured locator finding no workspace still gives the documented
empty inventory. Preserve the context index without a workspace and require
verified discovery for a configured workspace.

First demonstrate the unconfigured fallback. Replace module patches with
injected collaborators. Assert call order and failure behaviour, including pin
refusal before checkout, unavailable inputs and redacted errors. Retain
installed protocol, read-only and sibling-isolation checks. Repeat the focused
discovery commands above, all nine gates and installed checks. Restore the
previous composition if the public contract changes. The internal dependency
correction must preserve the single execution engine.

The earlier comparison left 36 test lines and eight guide lines. Allow up to
1,120 net test lines, 180 guide lines and 24 non-plan files for explicit
configuration and call-order tests. Retain the 500 production-line limit.
Recount against `5187598` and repeat after landing.

### Discovery boundary evidence

On `543d654`, the three new `test_unwired_discovery` cases failed. The index
and listing returned data and detail reported a missing application. Explicit
discovery now distinguishes missing dependencies from a configured lookup
finding no workspace. The application service locates the source, then selects
the independent candidate before reading the declaration. Context and
application queries check the same pin before any checkout. The command layer
maps errors without emitting the operating system message.

The first integrated selection passed 369 cases. The installed sibling-read
mutation still addressed the old console import and exited 1 before the trap.
Move that injection to the application workspace module. The repaired test
requires exit 70 and the expected private-access classification. An unrelated
import failure cannot satisfy it.

```sh
uv run --locked pytest -s -q tests/test_installed_context.py tests/test_app_discovery.py tests/test_console_context.py \
  tests/test_agent_context.py tests/test_context_pages.py tests/test_workspace*.py tests/test_import_boundaries*.py \
  tests/test_candidate_verification.py tests/test_contract_pages.py tests/test_discovery_boundary.py \
  tests/test_protocol_wheel.py::test_installed_protocol --tb=short
```

Staged tree `b4106cad9c66f55b09c611db6c638a4b23926e1e` passed 370 cases and
four snapshots, including both installed probes. Scoped Ruff, ty and CodeScene
delta checks passed. A separate wheel build from the exported tree produced
SHA-256 `c2639fc62c43488f0045549caa7acb98f2630f0814d6405f9064065dcfdfb89d`. The
net comparison against `5187598` covers 22 non-plan files with 412 production
Python lines, 1,057 test Python lines, 37 fixture lines and 163 documentation
lines. Repeat all nine gates and hosted qualification.

The full suite on `53c0dbcc` passed 1,140 tests and ten snapshots. Lint failed
because the mismatched and absent pin checks duplicated the invocation setup.
Bind the console and capture fixture once and keep separate assertions for exit
5 and exit 2. This reduces the net Python test count to 1,046. Scoped Ruff, ty
and the following checks passed. The Nose report no longer identifies the
discovery boundary test. Repeat the full gates.

```sh
.tools/nose/nose query tests --format json
uv run --locked pytest -q tests/test_{discovery_boundary,console_context,app_discovery}.py --tb=short
```

The focused tests passed 105 cases and two snapshots.

After sharing the invocation setup, all nine local gates passed at `4baf8c6e`
with 1,140 tests and ten snapshots. The formatter updated this plan. The
discovery service and CLI classification change still require hosted review and
qualification against the landed parents.

### Review 5082538212. Terminal application listing

At `ebbe34e` the default terminal summary omits the selected applications. Use
the shared page formatter callback after selection. Render only the IDs on the
selected page, a usable continuation when present and an explicit empty result.
Keep discovery, revision binding, JSON and non-terminal behaviour unchanged. No
new command, prompt or terminal dependency is needed.

Against `5187598` allow 60 additional production lines, 160 additional test
lines, two additional files and 190 total guide lines. Run
`uv run --locked pytest -q tests/test_app_terminal.py` before and after.
Exercise a real pseudo-terminal including a first page, its cursor replay, the
final page and no records. Check absence of off-page IDs, then compare machine
output and redirected output. Remove the callback in an export and require
failure on the visible records. Run all nine gates and both hosted checks. If
pagination or machine output changes, revert the callback and withhold the
increment.

At `56e2cba` the real pseudo-terminal printed `app.list succeeded` for both the
first page and an empty inventory. Two tests failed and the machine comparison
passed. The application page now adds a summary to the shared selector's
result. It uses only selected public IDs and the supplied cursor. The user
guide explains replay with an unchanged limit.

All three terminal tests then passed. With a one-record limit the terminal
showed only Episodic, replayed its printed cursor and showed only Ghillie on
the final page. Explicit JSON and redirected output agreed after removing
request IDs. In an isolated export, substituting the base page broke both
human-output tests. Rendering all records or dropping the cursor separately
failed the first-page check. The machine comparison passed in each export.

Scoped Ruff 0.17.8 and ty passed. The following related checks passed 161 cases
and three snapshots. Repeat all nine gates and both hosted checks.

```sh
uv run --locked pytest -q tests/test_{app_discovery,console_context,discovery_boundary,bounds}.py --tb=short
```

At `29bd4692` the DF12 lint gate rejected a large inline assertion (R9108).
Select the four public summary fields from the independent Episodic fixture and
compare the complete single-row page. All three terminal checks, scoped DF12
rules, Ruff and ty passed after this change.

### Terminal qualification at 328bd6a

Against `5187598`, staged tree `f016aec5` passed the following gates in order
and was published as `328bd6a78a9e43ee3c9791580adb5731661170ef`.

```sh
make fmt && make check-fmt && make typecheck && make lint
PYTEST_XDIST_WORKERS=1 make test && make test-workflow-contracts
make audit && make markdownlint && make nixie
```

All nine exited zero, with 1,143 tests and ten snapshots. Hosted runs
`52550406125` and `52550406068` passed. CodeScene found no issues. The
temporary comparison has 23 non-plan paths and 168 net documentation lines.
Recount and repeat integrated coverage, installed consumer qualification and
gates after landing the combined predecessor. Formal review remains open.

### Review 6581799927 and the updated parents

Three findings were valid, and a wider probe found two more cases of the first.

- A candidate wheel with matching names but an unsupported compression method
  raised `NotImplementedError` past the selection boundary. Encrypted members
  and damaged deflate data escaped in the same way. All three now produce
  `INVALID_CANDIDATE`.
- The installed probe's audit hook compared path text, so a relative sibling
  path passed. It now resolves each path before comparing ancestry and ignores
  integer descriptors. A name opened relative to a directory descriptor is
  still not visible to the hook, because Python does not report the directory.
- Code that caught the hook's exception could hide a violation. The probe now
  records each violation and exits with status 97, which the CLI never uses.

Four controls failed before the repair: one per unreadable archive and the
relative read. The installed test also hides the exception and requires status
97. Allow 90 further net test lines for these controls.

The parents now refuse folded command names and mark task 1.4.3 complete. Use
the parent's `inspect-workflow-commands` marker in the users' guide.
