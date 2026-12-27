# 1.5.4. List and inspect applications through the shared console

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: APPROVED (review corrections incorporated; implementation not started)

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
- The 1.5.2 planning checkpoint is `6479aa5`. Require its implementation
  candidate and record the selected exact head before integration.
- Accepted ADR 0002 fixes the substrate. ADR 0003 requires one shared engine
  for supervision. Design §5 defines dependency direction.
- The 1.4.3 plan establishes complete-response bounds, pagination, and
  continuation rules. Reuse these rules for list output. The 1.4.4 plan
  establishes the installed console composition and shared dispatch path.
- Roadmap 1.5.1 establishes `.khufu.toml` parsing and path containment. The
  1.5.2 workspace contract may still be under development. Confirm the
  integration base and keep 1.5.4 compatible with its accepted contract.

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

- Files: stop above 12 changed non-ExecPlan files.
- Code: stop above 350 net lines.
- Configuration: stop above 80 net lines.
- Documentation: stop above 120 net lines, excluding ExecPlans.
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
- [ ] Review this plan for exact integration order and consumer impact.
- [ ] Integrate actual 1.5.1, 1.4.3, and 1.4.4 revisions into the candidate
  stack and record their exact identities.
- [ ] Implement bounded list and get operations with red/green tests.
- [ ] Qualify the integrated installed wheel and trapped-module fixture.

## Surprises & discoveries

- CodeGraph search did not surface a usable application-list/get service in
  its initial results. The 1.4.4 plan says it adds projection and console
  wiring, while 1.5.1 adds contract discovery. Confirm exact symbols and
  composition points on the integrated branch before implementation.
- 1.4.4's plan describes initial inventory as empty until profile and
  discovery providers exist. This task supplies the application discovery
  provider. Do not hard-code consumer examples as available applications.

## Decision log

- Use the 1.4.4 console registry and dispatcher as the sole command path.
- Keep `app list` and `app get` as read-only projections over the 1.5.1
  contract service and the workspace mapping contract from 1.5.2.
- No accepted design decision is changed by this plan.

## Outcomes & retrospective

Not started. Record the final API, integration revisions, wheel digest,
consumer evidence, and any unimplemented limitations here.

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
composition. Confirm the actual names and signatures after integration.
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
