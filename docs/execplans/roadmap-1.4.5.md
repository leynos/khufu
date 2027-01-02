# 1.4.5. Persist host profiles and explain effective settings

PR #70 integrated #67 at `9f32ede`. Local and hosted verification passed at
`b84d594`. Formal review and qualification after landing remain open.

## Purpose and conformance basis

An operator can create a named host profile, override one setting for a run and
explain which source won without exposing credentials. Implement
[roadmap 1.4.5](../roadmap.md) on 1.4.2 at
`57c37172ac2863cc6b0b0fd280b766ed1e9dcfa2`. Follow [design](../khufu-design.md)
sections 5.1, 6.1, 8, 9, 10, 11 and 13.2–13.3, the terms of reference and
accepted ADRs 0001 and 0002. Reconcile the actual parent and sibling changes
before publication. EP-M1 can proceed on 1.4.2. EP-M2 integration requires
1.4.3 pagination and 1.4.4 composition. Record their exact integrated revisions
and repeat all gates on the resulting stack. Require the predecessors to land
before merging.

## Context and orientation

Read AGENTS.md and the developer and user guides. The registry already declares
five profile commands in `khufu/cli/descriptors.py`. Create, update and delete
take a positional identifier. Get accepts an optional identifier. List takes
limit and cursor. The registry binds a Request whose values are strings,
booleans or integers. `khufu.cli.protocol.invoke` accepts an operation and owns
the one-document response. Use its Success, Failure and Exit types. There is no
installed executable at this parent. Coordinate the shared entry point with
1.4.4 using context pack `pk_6savbxql`. Its projection needs only sorted
validated profile names.

The 1.4.2 plan allowed 900 code and test lines including installed probes. The
1.3.1 plan increased from 100 to 250 lines for omitted failure coverage. There
is no comparable profile persistence history. Budget for filesystem failure
controls and installed command tests from the start.

## Constraints and non-goals

Keep domain resolution pure, application services dependent on a storage port
and concrete wiring outside the CLI and adapters. Maintain one registry and one
machine response writer. Never store or echo secret material, unknown values,
rejected input, file contents or untrusted paths in errors. Do not accept
backend selection, arbitrary keys, credential fields, references as values or
platform version overrides. No new dependencies, terminal prompts, cluster
activity, application discovery or release claims.

## Tolerances (exception triggers)

Measure staged additions minus deletions with
`git diff --cached --numstat 57c3717`, excluding ExecPlans and adjusting the
comparison for integrated predecessors. Allow 2500 code lines for domain and
services (290), storage (410), CLI and composition (400), tests and installed
probes (1355) and 45 contingency. Allow 60 configuration lines for packaging,
lock metadata and fixtures, including 15 contingency, and 200 documentation
lines for both guides, design and roadmap, including 20 contingency. Keep each
module within 400 lines. Reassess before expanding a category.

## Verification plan

Model each layer as a partial map from a closed setting vocabulary to typed
values. Validate each supplied layer even if shadowed. For each key, choose the
first present value in flags, environment, selected profile, workspace,
application contract, packaged defaults. Return its value and winning layer
together. Absence differs from a supplied zero or false. A lower layer cannot
replace a higher winner. Selection never writes back overrides. The platform
lock is a separate compatibility constraint and cannot be changed by any layer.
Enforce this by excluding its fields from the profile vocabulary. Leave lock
qualification to its owning task.

Use Hypothesis to vary sparse layers and conflicts. Compare with an independent
reverse-overlay oracle and force each of the six layers to win. Test a
conflicting lower layer, equal values from distinct sources and disjoint keys.
No solver is needed for this finite priority rule. For storage model names as a
map of complete records. Successful updates preserve unrelated keys and other
names. Refusal leaves bytes unchanged. Assume Linux local storage and
cooperating writers. Check concurrent creation, failed replacement, interrupted
writes, malformed records and reloading from a fresh process. Verify permission
bits, no-follow handling and output with real temporary XDG directories. Never
exercise the user's actual config.

## EP-M1. Resolve and persist closed profile records

Start with failing tests in `tests/test_profiles.py`. Implement
`khufu/domain/profiles.py`, `khufu/ports/profiles.py`,
`khufu/application/profiles.py` and `khufu/adapters/profiles.py`. Use a
versioned, closed JSON record. Propose positive integer limits `cpu`,
`memory_mib`, `disk_mib` and `deadline_seconds`, and an enumerated delivery
preference for standard output or local file delivery. A preference does not
authorize writing a file. Use explicit units, documented finite integer bounds
and no arbitrary free text. Confirm spellings against the shared vocabulary
before implementation. Keep unset limits absent. Use the packaged
standard-output preference as a concrete default. Accept workspace and contract
settings through typed service inputs only. Their future readers own parsing
and discovery. Do not invent consumer file keys in this task.

Use a validated short lower-case profile identifier and reject traversal,
flags, URI syntax and recognizable credential forms. Resolve XDG_CONFIG_HOME
with the standard home fallback. Keep a private Khufu directory and a single
bounded profiles document. Reject symlinks, special files, foreign ownership,
unsafe modes, unknown versions, duplicate keys and oversized reads. Read-only
get and list must not initialize storage. Use descriptor-relative no-follow
operations and serialize writers with an exclusive directory lock. Re-read
under lock. Encode the entire candidate in UTF-8 before writing. Use the same
byte limit for reads and writes. Refuse an oversized candidate before creating
a temporary file or attempting replacement. Exercise the exact limit and one
byte over with a controlled limit against valid encoded documents. Verify the
accepted bytes reload and every rejected write preserves previous bytes
exactly. Bound reads to the limit plus one byte.

Create a same-directory exclusive temporary file with mode 0600, flush and sync
the file, atomically replace, then sync the directory. Track ownership only
after successful exclusive creation. Never unlink a colliding name or a
replacement belonging to another writer. Inject collisions and write and
replace failures, checking the old document and unrelated sentinel survive.
After successful replacement relinquish temporary ownership. Inject a directory
sync failure, report indeterminate durability (exit 10), and reopen the visible
record to reconcile before any retry. Verify the new contents are visible
without claiming crash durability or attempting rollback. Test two creators
racing for the same name and independent updates. Seed a symlink pointing to a
sentinel and verify unchanged bytes.

## EP-M2. Exercise installed commands and provenance

Extend the existing profile descriptors. Use typed flags matching the fields
above and corresponding allowlisted `KHUFU_` environment names. Create and
update persist only supplied profile fields. Require at least one change on
update. A positional name on `profile get` inspects that profile, even when
KHUFU_PROFILE names another one. This never changes the selection for later
commands. Without a name, explain the selected environment profile if set. With
a clean environment and no selection, `profile get --json` explains packaged
defaults without choosing an arbitrary stored name or creating storage. Unknown
requested names fail. Return only bounded names from list using the integrated
1.4.3 limit and cursor implementation. Test two pages, invalid cursors and a
limit beyond the supported bound. Keep create conflicts at exit 5, missing
resources at 4, invalid input at 2 and unsafe storage at 6. Use fixed safe
messages and JSON Pointer field locations. Never print raw exception strings or
trust ambient credentials.

Add the shared `--profile` selector to the plan and run descriptors. Resolve
explicit selection before KHUFU_PROFILE, then no selection. Preserve the
registry's sparse Request.values mapping. Never insert an absent option as a
false, empty or zero override. Resolve each supplied setting independently
through section 6.1 and report its source. Use parsed
`plan create --app episodic --suite smoke --profile local` and
`run create --plan plan_7e4c --profile local` requests as inputs to the
resolver in tests. Check explicit selection wins over a conflicting
environment, omission falls back correctly, and inherited keys preserve
provenance. Do not execute a job, synthesize a successful plan, or allow
configuration to alter frozen plan identity.

Wire operations through the integrated 1.4.4 composition root and its one
`[project.scripts]` entry. Preserve unsupported operations as explicit
failures. Expose only validated public names to the context projection. Do not
duplicate its implementation. Update registry metadata tests and focused syrupy
snapshots. Exercise both consumer names as illustrative profile IDs,
independently of discovery.

Add pytest-bdd cases in `tests/features/profiles.feature` bound in
`tests/test_profiles_bdd.py`. Create an episodic profile, shadow its budget
from the environment, override it by flag, then remove the override and recover
its stored value. Create a ghillie profile, update one key, list both, delete
one and verify the other survives. Reject a generated credential canary before
persistence and assert absence from both streams and all temporary files.
Verify a malformed record cannot leak the canary on read. Mutate precedence in
a temporary copy and require the source assertion to fail. Remove the
credential guard in an isolated copy and require the rejection case to fail.
Restore both and rerun.

Build and install an independent wheel in `tests/test_profiles_wheel.py`. Run
the executable outside the checkout with PYTHONPATH cleared, isolated HOME and
XDG paths and a finite process timeout. Check all five commands, non-TTY JSON,
exact channels and exits, no ANSI or prompts, fresh-process persistence and the
documented examples. Include these invocations.

```sh
khufu profile create episodic --cpu 2 --json
KHUFU_CPU=3 khufu profile get episodic --cpu 4 --json
khufu profile update episodic --cpu 5 --json
khufu profile get episodic --json
khufu profile list --json
khufu profile delete episodic --json
khufu profile get --json
```

Expect 4 from flags then 5 from the profile and a final default-only result in
an otherwise empty environment. Repeat unnamed get before creating any profile
and while a named profile exists. Clear all KHUFU_ variables and require
identical effective values and source layers in both cases. Document units,
selection, precedence, storage and failure recovery in both guides. Update the
design with the reuse boundary and the roadmap only after installed evidence
passes.

## Concrete steps and acceptance

Run in the dedicated worktree. Record the expected missing API or failing
behaviour before each change. Require zero restored exits. Run the full
sequence after each milestone, with the installed probe included in EP-M2.

```sh
export UV_PYTHON=3.14
uv sync --locked
uv run --locked pytest -q tests/test_profiles.py
uv run --locked pytest -q tests/test_profiles_bdd.py tests/test_profiles_wheel.py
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
```

## Risks, recovery and rollback

Never retry an uncertain post-replacement failure blindly. Read the selected
record again before deciding whether a retry is safe. Refuse compromised
storage without modifying it. Remove only owned test artefacts. Revert the
implementation commits to withdraw support, preserving existing user data. If
the shared entry point or bounds are unavailable, continue the independent
domain and storage work and record the precise integration dependency.

## Progress

- [x] 27 December 2026. Inspected parent metadata, protocol and design.
- [x] EP-M1. Implement the resolver and storage boundary. Pass focused tests.
- [x] EP-M1. The checkpoint at `282972b` passed 361 local tests.
- [x] EP-M2. Integrate and verify installed commands and examples.
- [x] EP-M2. All local gates passed with 520 tests on the integration with
      `fae73df`. Runs 52121187910 and 52121187890 passed at `7ab48c1`.
- [x] Verify the four review repairs with focused and installed checks.
- [x] All local gates passed with 600 tests at
      `436f023155753aa7636484c4cbdf00daf4b620cc`.
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52124407147)
      and [CI](https://github.com/leynos/khufu/actions/runs/52124407146)
      passed on the same head.
- [x] Local gates passed with 646 tests at
      `6cf4f82f020a3e3cfb319c4d3005a9ff09f9cf03`.
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52127027545)
      and [CI](https://github.com/leynos/khufu/actions/runs/52127027527)
      passed at that revision.
- [x] Integrated local gates passed with 674 tests at
      `17068fd391851c3f9e23cc93057d3b5feecea169`.
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52128339324)
      and [CI](https://github.com/leynos/khufu/actions/runs/52128339428)
      passed on the same head.
- [x] `5f5d696` integrated the parent and passed 707 tests.
- [x] `a373a8d` added failure controls through installed profile commands.
- [x] `54da877c902cd76b3bb206e1f3f39c5c124d6307` reduced the descriptor module
      to 398 lines. All nine gates passed, including 713 tests on one worker
      after a Hypothesis deadline failure.
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52146118333)
      and [CI](https://github.com/leynos/khufu/actions/runs/52146118265)
      passed. Both isolated installations reproduced SHA-256
      `c913a99a0d244709146f69f65902c49dff702b5287b6eb6a753feac03d6875c7`.
- [x] All nine local gates passed with 724 tests on
      `acf4e7b082873a7f9e75b8670310574c1502925c`.
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52149473164)
      and [CI](https://github.com/leynos/khufu/actions/runs/52149473335)
      passed on that head.
- [x] Verify staging cleanup at `147cda6`. Nine local gates passed with 731
      tests.
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52151523443)
      passed. [CI](https://github.com/leynos/khufu/actions/runs/52151523477)
      failed type checking. Both installs reported wheel SHA-256
      `3e71d0c2997bdbe20a4bb7e93cfcdc04f7f47479721aa271c3f4f080e3a8ad6d`.
- [x] Verify the local dispatch repair for `7e6da34`. Nine local gates passed
      with 732 tests. The
      [commit checks](https://github.com/leynos/khufu/commit/7e6da34/checks)
      have no recorded hosted result. Both installs reported wheel SHA-256
      `2cd49efb9510ec3f93de298e1325c6df19d5292440c52324224630553d363a2a`.
- [x] Repeat all gates after review 8127054124 on `d748543`. Nine local gates
      passed with 733 tests.
      [Act Validation](https://github.com/leynos/khufu/actions/runs/52153692424)
      and [CI](https://github.com/leynos/khufu/actions/runs/52153692462)
      passed on the test merge. Both installs reported wheel SHA-256
      `8c6b7a994c8a6789c85b53ba5bfee1a23aa62717b4e9e6240228dac33cec629a`.
- [x] Verify the storage repair in the integrated suite and reconcile hosted
      checkouts for `62a1611` (see the integration evidence below).
- [ ] Confirm the landed predecessors and renew the pre-merge assessment.

## Surprises & discoveries

The registry includes the five verbs but the current get example has no
identifier. Preserve that read as a useful default-only explanation.

## Decision log

Keep the platform lock outside the resolver. A closed schema with no free-form
settings reduces both persistence risk and diagnostic exposure. Provide
lower-layer inputs without taking over future application discovery.

## Outcomes & retrospective

At the EP-M1 checkpoint on 1c3eb50, the initial focused test exited 2 on the
missing module. The restored suite passed 51 tests. Ruff 0.17.8 and ty 0.0.56
passed on all six new modules. CodeScene reported 9.38 for the storage adapter
due to overall complexity and 10 for each other module. No individual method
was flagged. Subsequent repairs and verification follow below.

Two isolated Python processes compiled mutated copies of the resolver in memory
and ran the corresponding tests with pytest. Overwriting the first winner
failed test_provenance on the explicit choice. Removing the credential prefix
check failed the sk-canary case of test_name_refusal. Both exited 1. The
on-disk implementation was unchanged.

EP-M1 uses 965 lines. The 262 domain, service and port lines and 325 storage
lines used 97 lines of the original contingency. Separating JSON validation
into profile_codec.py keeps duplicate detection and shape checks independent of
descriptor handling. The 378 test lines include concurrent writes, injected
write, sync and replacement failures, interrupted publication and lost
temporary ownership. The original 1250-line budget left only 285 lines for
EP-M2. The revised allowance of 1600 covers those measured storage costs, CLI
composition, parsed-request checks, behavioural tests and installed probes.

## Revision note

Initial draft from Wyvern findings and the actual parent command descriptors.

Peer review separated inspection from selection and made pagination and
composition prerequisites explicit. Added exact byte boundaries, ownership
controls and recovery checks for a failed directory sync.

The first lint run flagged a constant comparison chain in failure injection.
Replaced it with a match and extracted repeated test operations after the
duplication detector identified four families. Focused DF12 Pylint, Nose
0.20.0, Ruff and all 51 tests passed after repair.

Skylos could not trace the concrete storage operations through the port. A
direct adapter test now changes a record transactionally, mutates a detached
snapshot and reopens the store through the environment to verify isolation. All
52 focused tests, Skylos 4.33.2, Vulture 2.16, Nose 0.20.0, Ruff and ty passed
without suppressions.

Separated snapshot opening from bounded reading and kept regular-file and
link-count checks beside the read. The common permission check compares the
owner and mode together. CodeScene now reports 10 for the adapter. All 52
focused tests passed. Reallocated five lines from services to storage within
the revised total.

## EP-M2 evidence

The integrated predecessor is 1.4.4 at
`fae73dfe6941dd7946386d9d2a3771fe09649b0d`, including 1.4.3 at
`e8ad3f0a0565c299b8fe3fdffba77c3b1ca90921`. The initial default-only get failed
on the unimplemented operation. The console now routes profile commands through
the same parser, page selector and writer as agent context. Create and update
share a typed example. Selection on parsed plan and run requests consults only
explicit inputs and allowlisted environment variables. No application operation
or deployment is claimed.

The earlier profile, context, registry and import checks passed 264 tests and
three snapshots. After extracting a shared directory sync fault and environment
fixture, the following command passed 63 tests and one snapshot.

```sh
uv run --locked pytest tests/test_profiles.py tests/test_profiles_bdd.py tests/test_profiles_wheel.py -s -q
```

The independent installed wheel had SHA-256
`0c9626d512a6330ca0575b681d5ac5e86bd8d418809b2c8d0dbaa20383d5a02b`. Fresh
processes with isolated HOME and XDG roots ran outside the checkout with
PYTHONPATH cleared. Episodic retained CPU 5 after update. The earlier override
reported 4 from flags over 3 from the environment and 2 from storage. Ghillie
remained after Episodic deletion. The installed agent context returned only the
two public names before deletion. Both illustrative smoke requests and the run
selector were exercised through the parser. These are configuration witnesses
only. The temporary wheel installation was removed after testing.

Ruff and ty passed. CodeScene scored all eight changed Python modules 10.00.
Nose 0.20.0 passed after extracting shared test operations. Against the
integrated predecessor the task uses 765 production lines and 707 test lines,
including the feature and snapshot, totalling 1472 of 1600. Reallocated 60
lines from CLI to installed and behavioural tests to cover isolation, page
continuation, indeterminate writes and malformed storage without new scope.

## Review 8122436038

Reassess the original 1472 lines to permit up to 1800 before editing. The
increase covers four concrete gaps. Preserve the full agent context metadata
when paging profile names from a valid 2,000-record store using the shared
cursor path. Verify human output after page selection. Provide fixed JSON
Pointers for invalid settings without echoing input. Exercise installed
failures at exits 2, 4, 5 and 6 with one undecorated diagnostic and no stdout.
Repeat the integrated checks after reconciling predecessors.

All eight new regression cases failed at `7ab48c1`. The repaired console keeps
the whole command projection as metadata while the shared page selector bounds
public names. Both the ordinary and detailed queries traversed the first two
pages of a 76,026-byte store with 2,000 names and stayed within 65,536 bytes
per envelope. A Linux pseudo-terminal displayed the empty list, the first name
with a continuation and the final name. Invalid settings use allowlisted
pointers at parser, environment and domain validation boundaries.

The following focused run passed 265 tests and seven snapshots.

```sh
uv run --locked pytest tests/test_profiles*.py tests/test_console_context.py tests/test_agent_context.py \
  tests/test_protocol.py tests/test_protocol_channels.py tests/test_command_registry.py tests/test_bounds.py -s -q
```

Installed SHA-256
`97d1607a69f017eb3a383001b10f66c24bb7f22464059022e34c4b7a86ded26c` passed all
success operations plus invalid input, missing profile, duplicate name and
unsafe file mode. Each failure had the expected exit and error code, empty
stdout and one undecorated JSON diagnostic on stderr. All seven changed Python
files scored 10.00 in CodeScene. Ruff, ty, DF12 Pylint, Skylos and Nose passed.
Against `fae73df`, 804 production and 805 test lines total 1609 of 1800,
including the feature and snapshot. The updated 1.4.4 projection adds response
metadata. Renew these checks with its actual integrated head.

## Reconcile the 1.4.4 review revision

Integrated `97410e713904330bc966ffcfcc15e8f0a9d511b3`. Preserve the option
delimiter handling and narrow NoOperationError classification alongside the
allowlisted setting pointers. Compact the two typed plan examples with their
independent command strings and expected application names. The combined
descriptor module now has 399 lines.

The first run passed 345 tests and failed the expanded plan snapshot because
the parent now publishes request schemas. The snapshot change adds only the
optional string selector `--profile`. The installed wheel checks the plan and
run selectors, budget and delivery metadata, both pagination controls and the
response schema via the detailed index. The following run passed 346 tests and
seven snapshots.

```sh
uv run --locked pytest tests/test_profiles*.py tests/test_console_context.py tests/test_agent_context.py \
  tests/test_protocol.py tests/test_protocol_channels.py tests/test_command_registry.py \
  tests/test_registry_validation.py tests/test_bounds.py -s -q --tb=short
```

The installed wheel SHA-256 was
`de63e0936f806e12acd99daee6cbb3ce449514aa7408504cf0a6e2215193d263`. CodeScene
scored the descriptor, protocol and installed probe 10.00. Ruff, ty, DF12
Pylint, Nose and Skylos passed. The integrated comparison includes 797
production lines and 830 test lines, totalling 1627 of 1800. Renew candidate
gates before publication.

## Predecessor reconciliation

Candidate `4d18103` passed 598 tests and hosted validation. Its installed probe
checks failure exits and context metadata. Separate tests exercise
pseudo-terminal listing, 2,000-profile pagination and field pointers.
Integrating `9d35e6f` brings in pagination revision `061195b`. Both
predecessors still require review and landing before this branch can merge.

## Review of the integrated inventory

Rebuilding the immutable `436f023` archive with `uv build --wheel` produced
SHA-256 `de63e0936f806e12acd99daee6cbb3ce449514aa7408504cf0a6e2215193d263`.
Integrate `44bfc8bfe6a0295849e9de6e8d0cb28e5b5bf9ac`, which includes
`a03bd1b8ab83c28e9f542864fa329c8c8ffdd6be`. The updated context selector uses
one cursor across commands and both public ID collections. Two large store
tests and the installed probe initially assumed profiles would appear on the
first default page. Follow all pages across the 2,000-profile store in both
views. The installed probe requests an explicit 200-record page to check the
combined command schemas and both consumer names.

The saved Unit Architecture check on comment 8122360241 applies to the older
head. Move profile list summaries into the selected page and retain the
inherited agent context summary. The protocol is independent of profile
settings and command names. Resolve the configuration root in the console.
Document propagated storage and policy exceptions on the port and service. Keep
the transaction callback because uniqueness checks and publication must operate
on the same locked snapshot. A new domain regression initially failed because
invalid settings carried a wire pointer. Retain the closed setting identifier
and format its pointer only at the CLI boundary.

No release step is assigned by this change. The project has no published
release to migrate from. The users' guide records the commands, profile
variables, storage location, errors and paging behaviour. Revisit migration
guidance when the release boundary exists.

The focused integration run passed 473 tests and seven snapshots. A prior run
hit the Hypothesis deadline in the package-tree property. The final candidate
passed it without changing the property or its deadline. The installed profile
wheel had SHA-256
`ff0a250ecd89d504ba47e2b50eb449c7871c2e7d1fb24b511d9d9a2cdc655aa7`. The scoped
comparison totals 832 production and 846 test lines, below the 1,800-line
allowance. Reproduce the integration witness with:

```sh
uv run --locked pytest tests/test_profiles*.py tests/test_console_context.py tests/test_context_pages.py \
  tests/test_agent_context.py tests/test_protocol.py tests/test_protocol_channels.py tests/test_command_registry.py \
  tests/test_registry_validation.py tests/test_bounds.py tests/test_import_boundaries.py -s -q --tb=short
```

## Reuse the installed interpreter after d5ce180

Integrate `d5ce1804d02dbb8aaf267851a91b78f54346197d`. The console supplies
validated names to the same context selector used by the index. The final
profile page uses the actual emitted strings for budgeting. The profile and
context witnesses now share the `installed_python` context manager but still
build and install independently. Each produced SHA-256
`5074bc09678e7f2df708f3ce3d494b6b923394e4bff40ba455aacc972c5d5a5b`. The focused
run used bounds and page identity checks in place of the earlier registry and
import checks. It passed 260 tests and three snapshots, reconstructing both
2,000-profile inventories and exact page boundaries. The scoped comparison
totals 832 production and 837 test lines.

```sh
uv run --locked pytest tests/test_profiles*.py tests/test_{console_context,context_pages,installed_context}.py \
  tests/test_{agent_context,bounds,page_identity}.py -s -q --tb=short
```

## Review repairs after 17068fd

The initial controls reproduced two unwanted directory creations on missing
edits and a profile diagnostic on invalid context inventory. The store now
separates acquisition of a locked directory from snapshot encoding. Existing
edits require an existing directory. Inspection has its own read-only path and
diagnostic. A lock test probes actual contention with a non-blocking request
before releasing the held directory. The timeout bounds a missing signal.
In-memory mutations replaced update with creation, ignored deletion and omitted
the lock. All three corresponding controls failed as expected.

The focused command above then passed 266 tests and three snapshots. Both
installed witnesses reported wheel SHA-256
`82504107a179f996f0d0c431185964dc6726d3862068bfe14c9ec4f76d2b292b`. CodeScene
reported no findings for the adapter, console or lock test against `d5ce180`.
The revised 1900-line allowance covers the writer policy, separate handlers and
deterministic checks. Staged Python and snapshot changes against that parent
total 902 production and 906 test lines (1808 overall).

Review 8123805925 identified newer predecessor revisions of PRs #65 and #67.
Reconcile the landed changes, including pagination and error handling, before
the final integrated run. Renew the testing and unit architecture assessment
against that candidate.

## Integrated review repairs with 2307dd0

Both predecessor revisions named in assessment 8123805925 are ancestors of
`2307dd0d3963889e083e804f70a467010540fdee`. PR #65 subsequently advanced to
`58d8854`. Reconcile its landed changes before final verification. The two
pre-merge errors on the previous head concern testing and unit architecture.
The missing edit, lock contention and invalid inventory controls above exercise
the separate profile and inventory paths. Renew that assessment after pushing.

Nose detected duplicate diagnostic assertions after integration. The profile
and inventory tests now share one machine assertion for stream selection, exit
status, canary exclusion and encoded byte bounds. Documenting storage recovery
in the adapters uses five contingency lines for the storage budget. The
comparison with `2307dd0` totals 910 production and 907 test lines.

Pinned Nose 0.20.0, Ruff, ty and Pylint passed. Adding `tests/test_protocol.py`
to the focused command above passed 325 tests and six snapshots. Both installed
probes reported wheel SHA-256
`0bb2d3efdbc575739d5c016fdb7b96d106615bc458f6db4e4f56a3f07e9b7fb4`.

## Coverage repair on the integrated parent

The parent at `f3d287a4d06e30c8430eeb3de55fcd93444117fe` brought a
tracked-project SlipCover result of 5,289 of 5,455 lines (96.96%). The lead
approved 1,960 net Python lines for additional failure controls, including a
possible installed-probe extension. The parent team is supplying the shared
probe controls in 1.4.4. Keep them there and remeasure coverage after merging.
That interim comparison added 1,897 net Python lines. The three affected test
modules contain 386, 48 and 44 lines.

The split preserves the disappearing-directory test for profile creation and
checks the distinct missing-profile result on edit. The CLI controls verify
numeric environment provenance and refusal of a forged operation after a
successful create. The first run failed because the read-only assertion
expected pytest's own temporary directory to be absent. Require the directory
to remain empty. Run `.venv/bin/python -m pytest -q tests/test_profiles*.py`
for the profile suite. All 84 tests and one snapshot passed. The staged
CodeScene delta was clean. The 713-test run above supersedes this result.

## Review of 54da877

Assessment 8126588754 and pre-merge report 8122360241 require a clearer
composition boundary, injected temporary identities, existing-file read
controls, generated storage invariants and closed observer classifications. The
lead approved 2,350 net Python lines and 200 documentation lines against
`6b0625a` before editing. The assessed head used 1,896 Python lines. Keep
profile reads free of writes and introduce no additional diagnostic sink.
GitHub has no published release, and there is no previous release boundary for
a migration guide. Document initial adoption in the users' guide and reassess
migration at release qualification.

Four new tests failed against the assessed head. The injected home lost to the
ambient home and none of the three storage fault categories reached the private
observer. Reading a saved profile already preserved its bytes and modification
time. The regression test now verifies the inode and exact public names across
get, list and context too.

The repair separates profile composition and diagnostic mapping from console
routing. The file adapter accepts an injected byte source for staging names.
The CLI separates reads and edits. The existing invocation observer receives a
closed storage category, canonical command and fixed stage, even when its
callback then fails. Tests cover generated codec round trips, name grammar,
budget and environment boundaries, and sequences of successful and refused
edits checked against a dictionary after every reopen.

```sh
.venv/bin/python -m pytest -q -s tests/test_profile*.py tests/test_installed_context.py \
    tests/test_console_context.py tests/test_protocol*.py \
    tests/test_import_boundaries.py::test_production_dependencies --tb=short
cs delta --staged 6b0625a
```

The focused command passed 291 tests and four snapshots without a deadline
change. The independent profile and context installations both reported wheel
SHA-256 `ab473554bc0b66eced33c812079823c607a4c490786599eac5ea207fecde5b67`. The
staged CodeScene comparison found no issues and all eight revised Python
modules scored 10.00. The comparison includes 1,002 production and 1,225 test
lines, totalling 2,227. The subsequent gate results appear under Progress.
Reconciliation against landed predecessors remains pending.

## Review 8127054124

The lead approved 2,500 net Python lines for explicit dispatch dependencies,
account fallback at composition, and descriptor cleanup controls covering
staging setup and loss of ownership. The assessed head used 2,227. Preserve the
private observer as an optional dependency. No additional sink is approved, so
the installed entry point retains no private diagnostic data.

Five failing controls demonstrated a missing account fallback, an ambient
dispatch dependency, a leaked staging descriptor and an owned file left behind
during setup. The console now binds the environment in `main`. Only the process
composition path supplies a missing home from the account. Explicit mappings
remain isolated. The BDD and console tests pass their own mappings without
clearing process variables.

The staged file remains pinned until publication or cleanup. A failed initial
metadata read triggers a check of the open descriptor via Linux
`/proc/self/fd`. Cleanup requires the same device and inode. Loss of that
identity prevents unlinking, including when both metadata sources fail. The
setup tests replace the directory entry independently during `fdopen` and
`fstat` failures, assert that the descriptor closed and verify that the
existing published bytes and any foreign entry survive.

Repeating the focused command for `54da877` above passed 298 tests and four
snapshots. Both isolated installations produced wheel SHA-256
`3e71d0c2997bdbe20a4bb7e93cfcdc04f7f47479721aa271c3f4f080e3a8ad6d`. The staged
CodeScene comparison against `6b0625a` found no issues. All six revised Python
files scored 10.00. The comparison adds 1,040 production and 1,363 test lines
(2,403 total), using eight contingency lines for tests. Repeat local and hosted
gates and reassess the landed parent before merge.

## Hosted typecheck repair on the updated protocol

Hosted run `52151523477` failed for `147cda6`. The branch alone passed
`uvx ty@0.0.56 check tests/test_console_context.py --output-format concise`.
Merging `origin/roadmap-1.4.4` at `545e660` with `--no-ff --no-commit`
reproduced the missing keyword-only environment at line 174.

The observer test initially passed because a dispatch argument error and the
intended private filesystem fault both yield exit 70. Resetting the fault mock
before the observed invocation and requiring exactly one call exposed zero
calls. Binding an explicit empty environment to dispatch fixed the type error
and reached the intended fault. The observer saw exactly one bounded event and
the public error remained identical with and without observation.

Repeating the focused command for `54da877` passed 299 tests and four
snapshots. Both isolated installs from package tree
`3b37712f039700b874ab23106e6596b31d602147` produced wheel SHA-256
`2cd49efb9510ec3f93de298e1325c6df19d5292440c52324224630553d363a2a`. The
comparison against `545e660` adds 1,040 production and 1,367 test lines (2,407
total). The local run passed 732 tests. Hosted verification followed on the
integrated candidate below.

## Integrating the real skill lookup fault

Merged parent `9e7658d` into `7e6da34` with `--no-ff --no-commit`. The console
test verifies a real symbolic link loop raises `ELOOP`. A wrapping spy calls
the actual lookup once during public dispatch and once more during observed
dispatch with an explicit empty environment. The two diagnostics must match.
This catches a missing dispatch argument even when it also produces exit 70.

Weave verified all 28 files. Focused Ruff, ty and the staged CodeScene delta
against `9e7658d` passed. The Python delta totals 2,409 net lines. The focused
command for `54da877` first passed 299 tests with one failure. The explicit
history example took 483.66 ms against its 200 ms deadline. It passed alone and
the unchanged command then passed 300 tests and four snapshots with the
original deadline. Both isolated installs from staged tree
`70c7c4924182802f4e6b62a5e10e43e50414d6d2` reported wheel SHA-256
`8c6b7a994c8a6789c85b53ba5bfee1a23aa62717b4e9e6240228dac33cec629a`. The
corresponding logs are `/tmp/r70-merge-focused.out`,
`/tmp/r70-merge-history.out` and `/tmp/r70-merge-repeat.out`.

## Verification after review 8127054124

Each local sequence ran the Make targets `fmt`, `check-fmt`, `typecheck`,
`lint`, `test`, `test-workflow-contracts`, `audit`, `markdownlint` and `nixie`.
All nine exited zero on each candidate. The earlier logs are
`/tmp/<target>-khufu-roadmap-1.4.5-87b753ad.out` for `147cda6` and
`/tmp/<target>-khufu145-256f64cf.out` for the dispatch repair. Its local tree
`256f64cfe5aabbcdc9acf7475e126e67f3d6be78` differs from `7e6da34` only in
paragraph wrapping in this plan.

Head `d7485437177525e6f8d270e5e1d68de2c46fe4a8` has local gate tree
`d11ae23c8a6e36cdb04ec81f8a871ea2835bf54f`. Logs are
`/tmp/<target>-khufu145-d11ae23c.out`. Pytest passed 733 tests and seven
snapshots in 94.12 seconds with one worker. The audit excluded the unpublished
local package `khufu-cli` 0.1.0.

Both hosted workflows for this head checked out
`fa826e13e808ea6f50fa55124e0b47da1d4fde8c`, a merge into
`5ab3ce142409e43203a726c57c430572a458ba79`. That base differs from the
integrated parent `9e7658d` only in the 1.4.4 ExecPlan. Both passed 733 tests
and seven snapshots. CI reported one warning, 97.54% coverage and 84 passing
workflow cases. Repeat the integration gates and pre-merge assessment against
the landed predecessors.

## Integration with the injected skill locator

Assessment 8128037123 found no further correctness defect at `313ee86` against
`9e7658d`. It left final integration verification open. Merged `fe3212a` with
`--no-ff --no-commit`. The console binds the locator and environment together.
Both observed and ordinary dispatch reach the lookup spy. The original effect
guard rejected a read-only directory open during profile discovery. Inspect
open flags to reject writes, creation, truncation and append while permitting
directory traversal in an isolated profile root.

Weave verified 29 files. Focused Ruff, ty and the staged CodeScene comparison
passed. The Python delta totals 2,410 net lines. Repeating the focused command
for `54da877` on staged tree `56a7d12d454b12181a3d47b8c4c9265244bf80e8` passed
302 tests and four snapshots with one failure. Both isolated installs reported
wheel SHA-256
`151cf62b123cfae056af5832c9218f056772e69008d48b76a42b7d0ee2bfbb85`. The history
property exceeded its 200 ms deadline at 304.50 ms. The module alone reproduced
the failure at 311.68 ms and with temporary storage on `/dev/shm` at 285.05 ms.
The deadline remained unchanged. This attempt was incomplete. See
`/tmp/r70-fe-focused.out`, `/tmp/r70-fe-property.out` and
`/tmp/r70-fe-tmpfs.out`.

### History deadline diagnosis

The previous `--basetemp` trial moved pytest fixtures only. The history test
uses `tempfile.TemporaryDirectory` independently. Profiling five seven-step
histories measured 837 ms total, including 489 ms in directory creation, 159 ms
in directory removal and 34 ms in file synchronization. This supports
filesystem contention as the main contributor in that sample. Do not remove
durability checks or relax the deadline.

A separate trial under the scratch lease failed 46 tests. Its directories
inherit the set-group-ID bit, and the profile adapter correctly refused the
resulting mode. Use a short private ext4 temporary directory without inherited
special bits. The following run passed all five property tests unchanged in
12.06 seconds (`/tmp/r70-private-ext4.out`). This result covers the property
module only. The integrated results follow below.

```sh
export TMPDIR="$(mktemp -d /tmp/kh70.XXXXXXXX)"
export HYPOTHESIS_STORAGE_DIRECTORY="$TMPDIR/hypothesis"
.venv/bin/python -m pytest -q tests/test_profile_properties.py --tb=short
```

### Avoid redundant profile directory creation

The integrated run on tree `9b49142e` passed 735 tests but failed
`test_profile_history` under contention (424.36 ms against 200 ms). See
`/tmp/test-khufu-pr76-roadmap-1.4.5-9b49142e.out`. Each creation traversal
previously attempted `mkdir` on every existing component. Open first using the
same pinned parent and no-follow flags. Only absence permits creation. After a
competing creation, reopen with the original flags and retain all ownership,
mode and durability checks.

The lead reallocated five production lines to tests for the real directory,
competing creator and symlink controls. With contingency the test ceiling is
1,405 lines. Against the integrated predecessor the candidate uses 1,042
production lines (376 storage) and 1,402 test lines, totalling 2,444 of 2,500.
All three controls initially failed on the redundant parent creation. Using the
private temporary directory settings above, the following command passed 72
tests in 7.15 seconds without changing deadlines, examples or history depth.

```sh
.venv/bin/python -m pytest -q tests/test_profiles_storage_failures.py \
  tests/test_profile_properties.py tests/test_profiles.py --tb=short
```

See `/tmp/r70-first-red.out`, `/tmp/r70-first-final.out` and
`/tmp/r70-first-lint.out`. The focused result cannot establish behaviour under
the full suite’s contention. The integrated run below tested that boundary.

### Integration evidence for assessment 8174719542

All nine local gates passed for the storage repair. The logs under
`/tmp/<target>-khufu-roadmap-1.4.5-16e2f10f.out` cover `fmt`, `check-fmt`,
`typecheck`, `lint`, `test-workflow-contracts`, `test`, `audit`, `markdownlint`
and `nixie`. The test gate passed 739 tests and seven snapshots in 159.06
seconds. Comparing the input tree `16e2f10fd22a869cb17361401a16f9472ae03649`
with `62a161112b7299cf4671cdcb01430cf3b66e812d` shows only formatting of this
plan. The property deadline, depth and examples remained unchanged.

[Act validation](https://github.com/leynos/khufu/actions/runs/52451339964) and
[CI](https://github.com/leynos/khufu/actions/runs/52451339955) passed for head
`62a1611`. Both job logs record checkout of test merge
`04a94d854cdc0b6b6edfd490ce588322f0bcd759` with parent
`502f750f1c26c1db5ef2f3422e460f42b2845038`. Only the 1.4.4 ExecPlan differed
between that parent and comparison base `fe3212a`. PRs #65 and #67 were open at
review. Reconcile their landed revisions and repeat qualification after
landing. These results precede the module documentation changes.

The saved module check required relationships and failure semantics for three
production and seven test modules. The lead approved reallocating the test
ceiling to 1,430 lines within the existing aggregate. Including docstrings, the
delta from `fe3212a` totals 1,060 production and 1,430 test lines (2,490). The
ten modules retained identical syntax trees after removing their module
docstrings. Focused Ruff and ty checks passed and 18 CLI failure, lock and
storage tests passed. See `/tmp/r70-docs-lint.out` and
`/tmp/r70-docs-tests.out`.

Profiles remain part of initial adoption. There is no published 0.1.0 to 0.2.0
transition to document. Retain the users' guide procedure. Defer a private sink
to integration with task 1.3.3 to preserve the single machine response.
Maintainers rely on the public storage codes alone. For `PROFILE_STORAGE` (exit
6), verify the absolute configuration root, ownership, directory mode 0700 and
file mode 0600 before retrying. For `PROFILE_UNCERTAIN` (exit 10), replacement
succeeded but directory sync failed. Run `khufu profile get NAME --json` or
`khufu profile list --json` after deletion. Compare with the intended state
before deciding whether another edit is needed.

### Integrating the revised skill and agent context design

The local test gate for tree `286191b2d68ae156731c21f0aadae9bad6fd38eb` passed
739 tests and seven snapshots in 134.90 seconds. See
`/tmp/test-khufu-roadmap-1.4.5-286191b2.out`. Only this plan differed in commit
`9313b654b63107b13106d3fc0658b30fc317976e`. Hosted pull request CI could not
run for that revision. GitHub reported a merge conflict and zero checks.

Integrated predecessor `37158433daeb3225b35f57d70830227ebdb23a4e`. Resolved the
conflict in design §10.5 by retaining the validated inventory boundary, skill
error handling and capability limits together with profile pagination. The
merge changed documentation alone. The following focused run passed 167 tests
and two snapshots in 28.14 seconds. See `/tmp/r70-3715843-focused.out`. The
subsequent revision `33109b0` documented the module responsibilities and passed
the integrated gates and hosted checks recorded above.

```sh
.venv/bin/python -m pytest -q tests/test_agent_context.py \
  tests/test_console_context.py tests/test_context_pages.py \
  tests/test_profiles_bdd.py tests/test_profiles_cli_failures.py --tb=short
```

Review reply 8175965022 confirmed the module and plan corrections and the
absence of a release migration. The user guide now covers capacity, inodes,
ownership, private permissions and the limits of a successful read. The three
cases of `test_private_storage_diagnostics` passed again, including the
operating system failure. They check the public code, exit, clean stdout,
private classification and absence of the generated fault value on stderr.
Installed private diagnostic delivery remains dependent on task 1.3.3.

### Integrate the shared command registry at `90e6b98`

Merge the current #67 head into `e394b4f`. Preserve the shared descriptor
validation and help grammar alongside the existing profile argument pointer.
Exercise the parser, profiles, installed console and context projections
together. Recount against the integrated predecessor before the full gates.

The staged comparison against `90e6b98` uses 1,062 production Python lines and
1,430 test Python lines. The test count is unchanged from the previous parent.
Reallocate 75 unused production lines to the existing test cases. The resulting
total is 2,492 of 2,500 Python lines. Fixtures use 31 lines and the guides,
design and roadmap use 156. The descriptor module has 400 lines.

```sh
uv run --locked pytest -q tests/test_profiles*.py tests/test_profile_properties.py \
  tests/test_command_registry.py tests/test_registry_validation.py tests/test_agent_context.py \
  tests/test_console_context.py tests/test_context_pages.py tests/test_installed_context.py \
  tests/test_protocol_channels.py --tb=short
export TMPDIR=$(mktemp -d /tmp/k70.XXXXXXXX)
export HYPOTHESIS_STORAGE_DIRECTORY=$TMPDIR/hyp
uv run --locked pytest -q tests/test_profile_properties.py --tb=short
```

The first command passed 366 cases including the installed probes. The profile
history property exceeded its 200 ms deadline at 845.86 ms. All five property
cases passed with private temporary storage and the original deadline. Scoped
Ruff and ty checks passed. Use fresh private temporary storage during the
sequential full gates.

### Integrated gate evidence

All nine targets passed for the integration at `e07ab41`. The first test run
inherited a pytest base directory that caused the nested lint control to reject
its working directory. Discard that result. Repeating the test with one worker,
a private temporary directory and private Hypothesis storage, without a base
directory override, passed 970 cases. Logs for the first four targets use
`/tmp/<gate>-khufu-roadmap-1.4.5-80f2af01.out`. The test and later targets use
`/tmp/<gate>-khufu-roadmap-1.4.5-80f2af01-r2.out`.
[CI](https://github.com/leynos/khufu/actions/runs/52520861294) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52520861316)
passed. Requalify after the predecessors land.

### Profile link refusal control

Review 8185781868 identified that invalid JSON could mask a followed file link.
Removing only `O_NOFOLLOW` in `_open_snapshot` from an isolated export of
`cdee948` still passed `test_unsafe_storage[file]`. The revised control uses a
valid Episodic profile with mode `0600` and verifies unchanged bytes. The
hard-link and public-mode cases also use valid input.

In an isolated export of the revised index, the same mutation failed
`test_unsafe_storage[file]` because the write no longer raised
`UnsafeStorageError`. The unmodified adapter passed all 58 cases with
`uv run --locked pytest -q tests/test_profiles.py --tb=short`. Scoped Ruff
formatting, lint and ty passed. This adds one net test line. Repeat integrated
qualification after #65 and #67 land.

The repaired test at `1275e7a` passed all nine gates with 970 tests, both
hosted workflows and CodeScene. The earlier focused run covered 58 profile
cases. The missing open flag was detected only by the revised control. Repeat
qualification after the open predecessors land.

### Review 5082517535. Durable first publication

At `ab5317d`, a snapshot can outlive the only reference to its containing
directory. Before the snapshot is published, sync the pinned parents of the
configuration path and private directory on initialization. A retry or a
competing initializer can see a directory before the creator has synced its
parent. Cover existing entries too, without adding any effect to reads. Keep
the lock, replacement, final directory sync and no-follow checks intact.

Allow 2,690 net Python lines against `90e6b98` for the traversal and failure
tests. Retain the other limits. Run
`uv run --locked pytest -q tests/test_profile_durability.py` before and after.
Use real nested paths and record descriptor identities. Fail individual parent
syncs, require no success or published snapshot, retry on the existing path and
prove persistence by reopening. Remove parent sync in an export to prove the
controls fail. Exercise reads and replacement independently. Repeat the nine
gates above and hosted checks. On failure retain existing data, report storage
failure and withhold the repair. No power-loss simulation is claimed.

At `f8a0573`, three nested parent failure cases did not raise. Creation now
registers each child for cleanup before syncing its pinned parent, even on a
retry. The existing final sync fixture assumed the private directory already
existed, causing a premature exit 6 in the command test. It now waits for the
matching directory identity. The command still requires exit 10 and a visible
record after replacement.

The snapshot check compares the pair of file type and link count with a singly
linked regular file, following the owner and mode check. This keeps both
conditions and restores the adapter CodeScene score from 9.38 to 10.

Scoped Ruff formatting, lint and ty passed. Running the following command
passed 85 tests and one snapshot.

```sh
uv run --locked pytest -q tests/test_profile_durability.py tests/test_profiles.py tests/test_profiles_bdd.py --tb=short
```

In separate runs against an isolated index export, removing the parent sync
failed all three injected parent faults. Removing the final sync failed the
three retry sequences and the indeterminate outcome assertion. The change
brings the net Python count against `90e6b98` to 2,571 lines. Full gates and
hosted qualification remain pending.

### Isolate directory refusal from snapshot refusal

At `9ecdf9b7b71876d501b5f3d38315fdfb7c65112e` the nine gates passed with 974
tests and seven snapshots. Hosted runs `52549890636` and `52549890562` passed.
Assessment 8190223342 identified a remaining ambiguity. A foreign snapshot
owner can mask a missing directory check.

Within the existing 2,690-line limit, extend the storage tests. Start with a
valid readable snapshot. Change only the private directory to mode 0755.
Independently substitute a foreign owner only for the pinned directory in the
metadata observation. Leave the file owner and permissions intact. For each
defect require reads and writes to raise the storage refusal, verify identical
snapshot bytes and restore the baseline. Verify the control edit would
otherwise change the file. Run
`uv run --locked pytest -q tests/test_profiles_storage_failures.py` and repeat
in an isolated export with only the directory check removed. Require every new
refusal case to fail. Restore the check and run all nine gates and hosted
checks. If the mutant survives, withhold publication and revise the witness.

At `9b378d8` the original nine cases passed. In an isolated index export,
removing only `_check(os.fstat(fd), _PRIVATE_DIR)` left all nine passing and
failed each new case because neither read nor write raised `UnsafeStorageError`
for mode 0755 or the substituted directory owner. With the check present, all
13 cases passed using the command above. Each case reopened the original
Episodic record after restoration, then successfully added Ghillie and observed
different snapshot bytes.

Scoped Ruff formatting and lint, ty and CodeScene passed. This adds 56 test
lines, bringing the net Python count against `90e6b98` to 2,627 lines.

On `4ccec69af1f2c64d0aff8e3e8213ca7234dd1279` against `90e6b98` the nine gates
above passed with 978 tests and seven snapshots. Hosted runs `52552281878` and
`52552281672` passed. CodeScene found no issues. The four directory-specific
controls cover the gap identified at review. Formal review and requalification
on the landed stack remain open.

### Integrate the request observer after #65 and #67

Merge the qualified #67 candidate containing #65 at `cfc12d1` into `24c7131`.
Reconcile the profile-specific observer call with the single validated request
ID and the invocation-level reporter. Keep rendering free of observer effects.
Allow up to 45 additional net Python lines for this caller adaptation. Keep the
existing status, output and canary checks. Inject a known valid ID in both the
corrupt inventory and failed mutation tests and require that exact fourth
argument even when the observer raises. Reject malformed identities before
invoking storage. Preserve the absence of private fault classifications in
public errors.

Run the following focused tests before repeating the installed probes and the
nine gates above. In an isolated export, omit the fourth argument and then
substitute a different valid identity. Require both controls to fail the new
observer assertions. On failure preserve the original published branch and
withhold the merge. Repeat qualification on the actual landed parent.

```sh
uv run --locked pytest -q tests/test_profiles*.py tests/test_protocol_identity.py
```

Use the shared four-argument callback type, helper and fault sites from the
predecessor unchanged. Preserve the storage fault type guard. Count factory
calls, exercise a raising observer in both cases and prove failed storage
leaves the original bytes intact. Trap storage and observer calls when the ID
is malformed.

#### Integration evidence for the private storage observer

The predecessor `9f32ede` includes `cfc12d1`. Its callback, validation,
observer helper and renderer remain unchanged. The invocation matches both
`StorageFailure` and its typed `StorageFault` before reporting a storage
failure with the same validated identity. The skill check retains its injected
environment. No private diagnostic sink is bound by default.

All four old assertions failed on the added argument. Both revised tests count
factory calls and use throwing observers. The inventory and failed mutation
cases preserve their original snapshots. The uncertain write retains its
existing public code and exit 10. Separate mutations in an isolated index
export omitted the fourth argument or substituted a different valid ID. Each
failed all four observer checks. Allowing a space in an ID failed the trap
against premature operation dispatch.

The focused command above with `-s` passed 116 tests and one snapshot. The
following command passed 100 more cases.

```sh
uv run --locked pytest -q -s tests/test_console_context.py tests/test_installed_context.py \
  tests/test_page_identity.py tests/test_bounds.py::test_observe_render_fault --tb=short
```

On tree `176ba0fdf948046d7dce0f9848a75d4e6db32f5d` with package tree
`f85248f019b0ab6b4af8fecbd76342b8278a20f1`, both the profile and context
installations reported wheel SHA-256
`fdd81c36fc4a7ca074a3a0126446910b3aa36e3ba128d8680651bd390993caad`. Scoped
Ruff, ty, Pylint, DF12, Vulture, duplication and CodeScene passed. Against
`9f32ede`, the net Python count is 2,669, an increase of 42 lines. Repeat the
full and hosted gates and qualify against the landed parent.

### Integrated candidate verification

The following sequential commands each exited 0 on the candidate with index tree
`843deb942efc8e1c6426c1259d74ed5e22de577f`. The test suite passed 1,012 cases
and seven snapshots with one worker.

```sh
make fmt
make check-fmt
make typecheck
make lint
PYTEST_XDIST_WORKERS=1 make test
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

Formatting affected only documentation. The published tree was
`f4ce022bf35289c0d1d42bd1ca1a968989d65292` at
`b84d594adb55b93b7f80ced4caacc6b46fcd1da0`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52566508129) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52566508128)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.

### Review 6581715593 and the updated parent

`os.open` applies the process umask to the requested mode. An update under umask
`0200` therefore published a `0400` snapshot that the next read refused.
`_replace` now sets `0600` on the staging descriptor before writing. The update
test covers umasks `0077`, `0200` and `0777`; the last two failed before the
change. Directory creation under such a umask still fails closed with exit 6,
because no profile has been stored at that point.

The users' guide now tells operators to clear the overriding variables and
flags before inspecting a write that ended with exit 10, and lists the request
ID among the observer's arguments. The profile example carries a tested-example
marker. PR #68 supplies the loader that reads these markers, so the guide says
that no test reads them yet. Register both markers when the branches meet.

The parent now refuses folded command names and marks task 1.4.3 complete. All
108 profile tests and one snapshot pass.

### Split the global control reader from the protocol

PR #64 now checks help arguments after a leading global control. Together with
this branch's observer, that brought `khufu/cli/protocol.py` to 414 lines,
beyond the 400-line limit. The functions that read global switches and resolve
a help path moved unchanged to `khufu/cli/controls.py`. The protocol keeps
output routing, dispatch and rendering, and now has 306 lines.

No test changed, because the protocol suites exercise these functions through
`invoke`.
