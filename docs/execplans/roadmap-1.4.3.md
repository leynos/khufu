# 1.4.3. Bound complete responses and resume ordered results

Status: The repaired implementation `cfc12d1` and receipt `da5271a` passed
local and hosted checks. Formal review and integration after PR #64 lands
remain open.

## Purpose and conformance basis

An automation client must be able to read a large listing or job log without
losing records or receiving malformed JSON. Request a page, consume complete
records and supply its cursor to retrieve the next page. Measure the actual
machine document, including its terminating newline. Roadmap 1.4.3 requires
1.4.2. Follow Khufu design sections 5.1–5.3 and 10.1–10.4, especially table 3
principle 5, and retain ADR 0002's substrate.

## Context and orientation

Start on roadmap-1.4.3 at parent roadmap-1.4.2,
`53ff379448f69494047a4cf6f2db5cba75598e47`. Read AGENTS.md, docs/contents.md,
docs/repository-layout.md, docs/developers-guide.md, docs/users-guide.md and
the 1.4.2 ExecPlan. In khufu/cli/descriptors.py the shared page parameters are
limit and cursor. The registry produces a Request. In khufu/cli/protocol.py
invoke selects the channel and appends a newline after rendering. In
khufu/schemas/envelope.py encode serializes public data and Success already
carries truncated and next_cursor. No storage service is needed to exercise
these boundaries.

## Constraints and non-goals

Keep the registry and encoder authoritative. Do not invent a second client,
persist cursor state, add credentials or introduce a service-specific parser.
No cluster, new runtime dependency, public command, job execution, file
delivery or imaginary artefact reference. Keep consumers' domain checks
separate. Only already authorized and sanitized records may reach paging.
Cursors are positioning hints and must never establish access or ownership.

## Model and verification plan

Assume a finite, immutable, ordered sequence of complete records and a
non-sensitive source revision supplied by the operation. Bind each cursor to
its version, canonical query, source revision and next offset. Exclude the
cursor itself from the query. Use a deterministic digest of the binding and
offset to detect accidental mismatches, without storing inputs in the token.
Bind the canonical command, resource identity, normalized filters and effective
limit, treating omitted and explicit defaults identically. Bind metadata to the
source revision. Require fixed-width request IDs and stable encoded metadata
lengths within a revision. Reject terminal offsets equal to the source size as
well as offsets beyond it. Recompute the digest for an invalid offset in a test
to prove the range check runs independently of the digest. A recomputed
in-range offset is only a request to reposition within the same authorized
source. Never treat it as proof of ownership or prior page access. Validate a
bounded canonical representation before conversion. Reject unknown versions,
wrong queries, changed revisions, malformed or out-of-range offsets and
non-canonical representations before slicing. No unkeyed digest can
authenticate a caller. Recheck authorization on every request.

Let n be the source size and i the starting offset. A successful page returns
exactly the contiguous slice from i up to an exclusive end j. For non-empty
remaining data require i < j <= n. A non-final page sets truncated and carries
a cursor for j. A final page has no cursor and clears truncated. Empty input
returns an empty final page. These conditions prove progress and lossless
concatenation by induction on n minus i for individually fitting records.
Replaying the same cursor returns the same records under the same query and
revision. Request IDs need not be stable. A record too large to fit must fail
explicitly without looping, skipping or silently changing the record.

The byte predicate is the UTF-8 length of the actual encoded envelope plus one
newline, at most 65,536. Measure after JSON escaping, including metadata,
request ID and any continuation. Verify the last page independently because
removing a cursor can make a larger final page fit. Check the terminal
candidate separately. Use a byte-bounded scan of individual encoded lengths,
counting separators and empty records, then size the complete candidate. Avoid
repeatedly encoding growing prefixes. Bound the candidate count by the minimum
encoded item cost even for enormous explicit log limits. Do not copy the full
source to page it. Check all emitted machine successes and errors just before
writing. A fixed small error must itself pass the bound. Combine exact boundary
examples with Hypothesis sequences and malformed tokens. These finite checks
and the progress argument suffice without a solver or packaging change.

## EP-M1. Implement and qualify one bounded output path

Write focused red tests first. Introduce a pure reusable page selection helper
in khufu/schemas alongside the encoder and a typed page result for operations
that supply ordered records. Keep policy independent of streams. Coordinate the
typed operation return with khufu/cli/protocol.py. Generate the actual request
ID once and use it for candidate sizing and final encoding. Reuse the existing
limit and cursor values from parsed list and log requests. Reject zero,
negative, Boolean and non-integer limits. Lists default to 20 and reject limits
above 200. Logs default to 100 lines. Count complete logical lines, including
empty lines. Apply the requested positive line limit plus an aggregate UTF-8
byte budget. Use the existing 64 KiB response cap for this budget, including
separators. This 65,536-byte log budget is an implementation choice because
design table 3 does not assign a second numeric byte cap. Also apply the
stricter complete wire check after escaping. Do not add a byte flag or an
arbitrary line ceiling.

For summaries, let producers designate an ordered collection for paging.
Preserve all other envelope fields. If an indivisible summary or first record
cannot fit, emit a small classified failure with a stable code and no source
text. Never report successful delivery, manufacture continuation or byte-cut a
string. Preserve the non-zero exit and stable bounded error code for oversized
service errors while replacing bulky detail. Test an exit other than 2, require
unchanged classification and code, and require empty stdout. Map invalid input
to exit 2 and a stale source to conflict exit 5. Document the reusable API,
cursor trust boundary, limits and failure behaviour in both guides. Preserve
existing small responses and human output.

Test default and explicit limits around 20, 100 and 200, empty and final pages,
repeated values, cursor growth across decimal widths, mismatched and forged
tokens, changed source, exact replay and a single giant record. Generate
quotes, control characters, multibyte and non-BMP strings and mixed-size
records. Exercise huge limits with empty lines and check the number of records
inspected. Verify complete lines and all framing overhead. Include a case where
the final candidate fits only because its cursor disappears. Verify full
ordered recovery through multiple requests and one nonempty assertion per
continuation. Check a wire size of 65,535, 65,536 and 65,537 bytes, excessive
metadata and an oversized error. Decode each entire stream and require the
opposite stream empty. Include pytest-bdd for a resumed listing and focused
syrupy snapshots of stable metadata. Use the registry's real app list and logs
get requests through invoke. Exercise the documented Episodic and Ghillie
parser bindings in the installed wheel alongside paging. This verifies the
interface only.

Temporarily ignore the newline in the actual size guard and require the
one-byte overflow test to fail. Separately advance a cursor by one extra record
and require the reconstruction property to fail. Restore only those edits and
record red and green results.

## Concrete steps and acceptance

Use the managed environment, clean Git environment and CPython 3.14. Run the
focused tests before and after each change. The designated gate runner logs
each command separately with pipefail and tee. Run sequentially from the
worktree root.

```sh
export UV_PYTHON=3.14
uv run --locked pytest -q tests/test_bounds*.py tests/test_page_identity.py tests/test_protocol*.py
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
uv build --wheel --out-dir build/bounds-wheel
sha256sum build/bounds-wheel/*.whl
uv venv --python 3.14 build/bounds-wheel/.venv
UV_PROJECT_ENVIRONMENT=build/bounds-wheel/.venv uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python build/bounds-wheel/.venv/bin/python build/bounds-wheel/*.whl
timeout 15 build/bounds-wheel/.venv/bin/python -I tests/protocol_wheel.py </dev/null
```

Extend the existing isolated wheel probe to check real page continuation after
reading docs/scripting-standards.md. Require both consumer observations, input
rejection and reconstruction before exit zero. Record the exact base,
candidate, digest, gates, negative controls and unresolved limitations. Tick
the roadmap only after required checks pass. Publish the plan and
implementation together against roadmap-1.4.2.

## Tolerances, risks and recovery

Measure with `git diff --numstat origin/roadmap-1.4.2` after staging. Following
the adjacent protocol increment allow 900 net code and test lines including
fixtures, 90 guide and roadmap lines, no configuration changes and no file over
400 code lines. Exclude this plan. Reassess before expanding. Avoid work
proportional to an untrusted limit when a shorter source or byte cap suffices.
If a boundary fails, reduce to one counterexample and retain a regression. Use
fresh owned wheel output for retries. Integrate parent changes without
rewriting published history and repeat the gates. Revert this increment in
dependency order if needed. No persistent state requires rollback.

## Progress

- [x] 27 December 2026. Reconciled the registry, encoder and Wyvern findings.
- [x] Review and revise the plan under the marathon mandate.
- [x] Commit the approved planning checkpoint at 0a68c4a.
- [x] Implement EP-M1 and verify the installed candidate.
- [x] Verify the integrated protocol with 84 focused tests, four snapshots
      and a fresh installed wheel on parent `fd8dc48`.
- [x] Integrated repository gates passed with 390 tests at
      `e8ad3f0a0565c299b8fe3fdffba77c3b1ca90921` on parent `fd8dc48`.
      Hosted Actions 52118406828 and 52118406813 passed on that head.
- [x] Local gates passed with 397 tests after review 8121989170, before
      integration with the revised protocol parent.
- [x] Verified the installed wheel and 99 focused tests against `53ff379`.
- [x] Local gates passed after integration with `53ff379`, including 405 tests
      and five snapshots. Track hosted results on the PR.
- [x] Integrated `d109357` at `061195b`. All local gates passed with 407 tests.
      Hosted runs 52122645122 and 52122644991 passed. See the candidate and
      package digests below.
- [x] Verify review 8122727841 through the generated parser and an installed
      wheel, including report reconstruction.
- [x] Verify `a03bd1b` against `8e02c93` with 448 tests, five snapshots and
      both hosted workflows.
- [x] Integrate `68cfecc` and enforce a stable encoded replay budget.
- [x] Local gates at `4269b5d2174a6c2e10936d5a2f31e6be7f0a4639` passed with
      470 tests and five snapshots. Hosted Act Validation 52126609272 passed
      on attempt one and
      CI 52126609310 passed on attempt two after a dictionary bootstrap issue.
- [x] Verify `58d8854` against `4f0f1c6` and record the fresh wheel receipt.
- [x] Integrate #64 at `6a604f4` and renew review on `b6677b9`. The roadmap
      stays open pending verification after the predecessor lands.
- [x] Recheck assessments through 8125644274 and separate private observation
      from rendering. Repeat focused and installed checks.
- [x] Verify the invocation observer on the integrated candidate and record
      its nine gate results and two hosted runs below.
- [ ] Renew integrated gates and complete PR verification after the
      predecessor lands.

## Surprises & discoveries

The design gives an aggregate log byte requirement without a second numeric
limit. The existing encoder escapes Unicode and the CLI adds the newline.

## Decision log

Reuse the 64 KiB cap for aggregate log bytes and check the final wire form
independently. Record this choice in both guides for consumer authors.

## Outcomes & retrospective

The repaired invocation boundary passed 233 focused cases and four snapshots.
The isolated wheel with SHA-256
`5720d0d9466ad03ac8e2ecafe53caee5350fa131648a95ccfd9cbab20bf3d5c5` verified
both consumer bindings, page reconstruction, wire framing and generated help.
The integrated suite passed 761 cases and five snapshots. The final gate
receipt below identifies both workflows. No application was deployed. Keep the
roadmap open pending the landed parent.

### Earlier library evidence above 0a68c4a

The initial listing test failed on the missing bounds module. Temporarily
omitting the newline defeated the 65,537-byte case. Advancing a cursor by one
extra record defeated the reconstruction property. Both controls returned exit
status 1. The restored candidate passed 67 focused tests and four snapshots.

The CPython 3.14.7 working tree above 0a68c4a produced wheel SHA-256
`57b9945bd9135b67ff5a64d9ace9d14a0a39626eb8f8437a8efef8791af6b712`. The
installed isolated probe exited zero after both consumer smoke parser bindings,
two-page reconstruction and invalid input rejection. This evidence covers the
library interface only.

## Revision note

Initial draft incorporates Wyvern findings on cursor binding, replay,
structural continuation, aggregate bytes and non-progress.

Expert review tightened binding and replay assumptions, terminal offset
rejection, independent range checks, bounded search for empty log lines, final
cursor removal and preservation of oversized error classifications.

Skylos reported the cursor method as unused despite its call from the selector.
Extract cursor validation as a pure function. The pinned Skylos and duplication
checks passed, as did 40 bounds tests and the snapshot. Rebuilding under
`build/bounds-wheel-sky` and reinstalling with
`uv pip install --reinstall --no-deps` preserved the isolated probe results.
The revised wheel SHA-256 was
`82ae64883f63523adcd2d7b1e4ed3b0ac89fc92e5bbd3c150ba40a37ce9b266c`.

Combining `9ded87349695a79dd86750eee44e3239dbd72827` with `fd8dc48` preserved
classification and bounds. Ruff and ty passed. CodeScene scored all five
changed Python files 10.00. The wheel in `build/bounds-integration-fd8dc48` had
SHA-256 `00575658a33e421e58b1f680d85eebbc1a5d51234a5d601265fdf4c66e0d5af1`. The
isolated probe verified both smoke bindings, reconstructed the two pages in
order and rejected invalid input with closed stdin.

A second isolated probe measured a 185-byte empty-string response for `doctor`.
Padding the result to 65,536 bytes including the newline succeeded. One more
byte returned a 205-byte `RESPONSE_TOO_LARGE` error with exit 70. A
70,000-character conflict diagnostic retained exit 5 and code `CONFLICT` in 195
bytes. An integer truncation flag and an operation assertion each returned a
198-byte `INTERNAL_ERROR` with exit 70. All opposite streams remained empty.
This evidence qualifies the installed library only.

Review 8121989170 demonstrated a gap between measured and delivered bytes. All
six new wrapper cases failed before repair. The machine writer now uses the
binary buffer when available to preserve UTF-8 and a single LF. Text-only sinks
retain the framed string contract. The mixed-size property alternates large
escaped Unicode records with short strings. Each input fits the record count
limit but needs several pages by byte size. It checks every encoded page,
replay, forward progress, ordered recovery and final cursor removal.

After repair 91 focused tests and four snapshots passed. Ruff, ty, the pinned
DF12 checks and duplication passed. CodeScene scored both files 10.00. The
wheel in `build/bounds-wrapper-e8ad3f0` had SHA-256
`f5842c527a0db071fb588d42712f6f6c3f7577c879d32b28aa0a432a590509af`. The
isolated harness passed both consumer bindings, continuation and invalid input
rejection. With CRLF translation and either UTF-8 or UTF-16 configured, the
underlying byte buffers received exactly 65,535 and 65,536 bytes on success. A
65,537-byte response instead produced a 205-byte error with exit 70. The
opposite stream remained empty in all six runs.

Integration with `53ff379` combines the two-page listing and real child pipe
checks. Both smoke bindings and listing pages now reuse a single successful
response decoder. The harness rejected a combined three-condition guard at lint
time. Splitting the checks and sharing the decoder restored the focused Ruff,
ty and duplication checks and CodeScene 10.00. The integrated bounds and
protocol tests passed 99 cases and four snapshots.

The wheel in `build/bounds-merged-53ff379` had SHA-256
`842152dd060a9b6f3f3155f7501ef79aaac7fc06da32ee8b682b383a1b9fbce7`. The
isolated harness passed both smoke bindings, paged reconstruction, generated
help and safe malformed input rejection with closed stdin. The six physical
buffer cases repeated the exact byte counts recorded above.

## Review 8122727841 and acceptance record

The reviewed candidate `061195b20e3f96fcb40ade6b15ffb4ff2b1d9796` integrated
`d109357cc5276208fb5fbd7a07edb10b16a77881`. The latter changed the independent
error oracle in tests/test_protocol.py. Python equality had treated JSON false
and numeric zero as equal. Test `test_schema_controls` now corrupts retryable
with zero and `test_populated_error` checks every optional error field. All 407
local tests passed, as did formatting, type checking, lint, workflow contracts,
audit excluding the unpublished project, Markdown and Mermaid validation.
CodeScene delta was clear. GitHub reported success for
[Act Validation](https://github.com/leynos/khufu/actions/runs/52122645122) and
[CI](https://github.com/leynos/khufu/actions/runs/52122644991) at that exact
revision.

The package tree at that commit is `a85783914524abbeb87a048a62a9fac44d5ec864`.
The integration changed only tests relative to `3c41e4b`. The prior wheel digest
`842152dd060a9b6f3f3155f7501ef79aaac7fc06da32ee8b682b383a1b9fbce7` was
rechecked. All 17 packaged Khufu files matched the reviewed Git blobs byte for
byte. This verifies reuse of the earlier wheel for the same package contents,
without asserting a new build at the reviewed commit.

The new report test first reproduced exit 2 on a valid second-page request. A
second control reproduced exit 0 with an unusable cursor on a command without
pagination. Reuse the registry's limit and cursor options on report get. The
command adapter `khufu.cli.paging.resolve_response` now resolves an already
computed operation exactly once and checks continuation capability before
returning a selected page. It delegates to the existing pure selector for the
entire byte budget, query binding, progress and terminal-page policy. A client
can reconstruct all 21 checks while keeping report identity, suite and warnings
stable. Changing the identifier rejects the cursor. The query tests also cover
malformed producer data and preservation of caller-owned records and metadata.

The following run passed 162 tests and five snapshots.

```sh
uv run --locked pytest -q tests/test_bounds*.py tests/test_protocol*.py \
  tests/test_command_registry.py tests/test_registry_validation.py --tb=short
```

The fresh wheel under `build/bounds-summary.UrYEKv` had SHA-256
`9d9fffa65104f3b3fa54e60971c79e507d86c949065be584501a21a547293831`. The
isolated installed probe with closed stdin exited zero after verifying both
smoke bindings, list and report continuations, terminal cursor removal, input
rejection and generated help. This is library protocol evidence. Console
dispatch and report production remain separately owned. Ruff, ty, DF12 Pylint,
Skylos and Nose passed. CodeScene scored all six changed Python modules 10.00.
The working change against `d109357` uses 811 net code and test lines including
fixtures, within the 900-line allowance.

## Integrating the revised protocol parent

Reconciled the review repair with `8e02c9378c5056256c3977bcc4efb94be4abce2d`.
Keep the parent's generated parser, request identifier factory and private
error observer. After operation dispatch, select and render the page using a
single supplied identifier. Report producer faults at the render stage. The
command adapter receives the parsed request and the same canonical command used
for the envelope.

That revision used a short injected identifier and a terminal report page of
exactly 65,536 bytes. Substituting a longer identifier only during selection
caused the expected failure with exit 70. After restoration the focused bounds,
protocol and registry run above passed 197 tests and five snapshots. Ruff, ty,
DF12 Pylint, Nose and Skylos passed and all six changed Python modules scored
10.00 in CodeScene.

The installed wheel in `build/bounds-parent.EgtMOv` had SHA-256
`e9276d80e833291246ce26389cf53339c02e4ef5795a016ac16456b50898b802`. The
isolated probe verified both smoke bindings, list and report continuation, help
and invalid input rejection. Against this parent the staged task uses 832 net
code and fixture lines and 65 guide and roadmap lines.

At `a03bd1b8ab83c28e9f542864fa329c8c8ffdd6be`, local formatting, type, lint,
test, workflow, audit, Markdown and Mermaid gates passed, including 448 tests
and five snapshots. Hosted Act Validation 52125041764 and CI 52125041697 passed
on that head.

## Review 8123099352 and replay identity

Merged `68cfecc731beb00a10df0f8c0b91c11ac6ac066b` with the parent's assigned
flag handling intact. Fresh identifiers must preserve the default JSON cost of
22 bytes for pageable results. Otherwise a cursor can return a different prefix
or fail at the wire ceiling. Reject a producer mismatch before output.

Before the fix, three replay cases failed in
`uv run --locked pytest tests/test_page_identity.py -q`. A short identifier, a
long one and a 20-character identifier containing an escaped character all
violated the contract. The tests reuse the cursor after rejection and require a
fresh valid identifier to recover the same 65,536-byte page.

The focused bounds, identity, protocol and registry run passed 219 tests and
five snapshots. Ruff, ty, DF12 Pylint, Nose and Skylos passed. CodeScene scored
all four checked modules 10.00. The installed isolated wheel under
`build/bounds-id.jJirv2` had SHA-256
`58ed893ce83aca3c2c3ef3511ca52286dcd474b7cf9781d023b6fa9384db4625`. The probe
verified both smoke bindings, continued listings and reports, help and invalid
input handling. The integration uses 890 net code and fixture lines and 72
guide and roadmap lines. See the completed entry for `4269b5d` above.

## Review 8123497605 and pre-merge findings

Integrate `d0d87c9e60b5dd8016550b0f3c481e9f5ec28997`. The selector and CLI
regressions for an embedded carriage return both failed before repair. The
focused command with the replay suite then passed 157 tests and four snapshots.

Reassess to 1130 net code and fixture lines and 120 guide and roadmap lines
before adding automated wheel installation and child-process coverage, the
revision mismatch control and private observer checks. Keep configuration and
dependencies unchanged. The installed protocol is this increment's executable
boundary. [PR #67](https://github.com/leynos/khufu/pull/67) owns the console
entry point. Preserve the version 1.0 error record, which omits command and
request ID. Retain the canonical command on the private observer instead.

The revision mismatch assertion and all three private observer assertions
failed before repair. With an unchanged revision the selector accepted the
producer's changed records. A mismatched revision returned `STALE_PAGE` and
exit 5. The observer received each fixed paging fault even when it raised,
without changing either public stream.

The automated wheel test failed against the earlier probe. It now builds and
installs the candidate, then exercises listing and report continuations across
child processes with real pipes, closed input and isolated imports. A
65,536-byte success passed. One extra byte yielded a bounded error. A large
conflict retained exit 5. The same probe verified the Episodic and Ghillie
parser bindings. No consumer workloads ran.

The revised focused command passed 161 tests and four snapshots. Ruff, ty, DF12
Pylint, Nose and Skylos passed. CodeScene scored all five checked modules
10.00. The separate installed probe under `build/bounds-premerge.36FCS0` passed
with wheel SHA-256
`fa3951d14c2778cde32d9946ef9fd246d432e4f6acd6d9c54cb557fb94e778a1`. Against
`d0d87c9` the task uses 1068 net code and fixture lines and 93 guide and
roadmap lines. Renew repository gates, hosted checks and pre-merge review
before landing.

## Continuation reservation and terminal review

All nine local gates passed on the integration of `4f0f1c6`, with 479 tests.
The audit excluded the unpublished local project. Reassess the 1130-line
ceiling before adding exact reservation, page recovery and human output checks.
Allow 1180 net Python and fixture lines against `4f0f1c6`. The starting 1067
lines leave 113 lines for these checks and clarification of the wire contract.
Keep the 120-line guide and roadmap allowance.

Design section 10.1 defines response caps, list limits and log defaults as CLI
protocol rules. Page describes a wire projection for that boundary. It does not
participate in domain transitions. Command descriptors declare options and
examples. The wire selector owns the effective limits and measures the actual
envelope including its identity and cursor. Retain one source of byte
accounting and keep domain objects independent of it. Producers authorize reads
and supply revisions. The selector checks continuity only.

Two identical log records of 65,197 ASCII characters require a continuation
after the first. Its envelope fills 65,536 bytes including LF. One character
less leaves one spare byte. One character more fits only as a terminal line, so
the selector must refuse the pair before the overflow fallback can mask a bad
reservation. A short leading item provides an earlier continuation point for
the separate recovery check. Accounting for its three bytes shifts the
threshold to 65,194. At 65,195 the first page contains one fewer item, and
replay still recovers all three in order.

Vary the measured initial token length in memory by one byte while keeping the
emitted token unchanged. Both directions failed two targeted assertions. The
restored candidate passed 14 focused checks, including the terminal summary and
the failure message for a command without continuation support. The existing
machine test checks the corresponding stable error code. Ruff, ty, Pylint, DF12
lint and Nose passed. CodeScene scored the four modules 10.00. The total
including fixtures is 1147 of 1180 lines.

On the integration of `4f0f1c6` into `3721f17`, all nine local gates passed
with 487 tests and five snapshots, including the cursor reservation controls.

## Installed probe coverage on 0269781

Hosted run 52132163621 passed the installed protocol scenario but measured
95.93% against 97.99% with a one-point tolerance. Run SlipCover 1.1.0 with
branch XML and two pytest workers on the wheel test. The parent imports
`tests/protocol_wheel.py` for capture, but the isolated installed interpreter
executes the probe. The report shows only 35 of 138 lines reached there and all
38 reached in the calling test.

Reassess before implementation. At 1147 lines the 1180 ceiling leaves 33. Allow
1260 net code and fixture lines against `4f0f1c6` for direct binding and pipe
validation tests and deliberate fault injection. Retain the actual wheel build,
isolated installation and child checks. Leave measurement, thresholds and
production code unchanged.

Test the probe itself using the real protocol with controlled in-process
streams. Require both consumer markers and correct complete replay before
introducing faults. Reject changed bindings, failed invocation, lost records,
first and final page diagnostics, one extra byte, swapped channels, changed
classification, echoed input, redirected help and terminal decoration.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml \
  --out build/sc43.xml -m pytest -n 2 -q tests/test_protocol_wheel.py --tb=short
```

All eleven cases passed, including the independent installed-wheel test.
SlipCover reported 109 of 138 probe lines reached, up by 74, and 98 of 98 in
the calling test. This focused measurement does not establish the hosted
repository percentage. Ruff, ty, Pylint, DF12 lint and Nose passed. CodeScene
scored the test 10.00. The change totals 1241 of 1260 lines with fixtures.

Project-only SlipCover measured 3737 of 3816 lines, 97.93% against the 97.99%
baseline, within the one-point tolerance. The separate documentation gate
reported 99.5%. Focused interrogate identified the two nested fault injectors.
After documenting both, all ten definitions in the module passed. The final
code and fixture total is 1254 of 1260 lines after configuring mocks at
construction.

## Candidate receipt after assessment 8124659761

The assessed PR #65 candidate was `58d885470cb1a1112582325ebe9d3d7a70253355`
against `4f0f1c61f16b3247a51009c5a0765bf5c2116097`. All nine local targets
passed in order. These were `fmt`, `check-fmt`, `typecheck`, `lint`, `test`,
`test-workflow-contracts`, `audit`, `markdownlint` and `nixie`. The suite
passed 497 tests and five snapshots. The audit skipped the unpublished project
itself. Hosted
[Act validation](https://github.com/leynos/khufu/actions/runs/52134904800) and
[lint-test](https://github.com/leynos/khufu/actions/runs/52134904802) passed on
this candidate.

Repeat the wheel commands above from that clean head, replacing the output
directory throughout with the fresh `build/bounds-58d8854.9sNjE9`. The
`khufu_cli-0.1.0-py3-none-any.whl` SHA-256 was
`1a767c456819024c304a743f013407bbd7d97d6eafaf006112a6d728d2e39a6c`. The
isolated, runtime-only installation exited zero with closed input. It verified
Episodic and Ghillie smoke argument bindings, listing and report continuations,
a 65,536-byte response, a one-byte overflow, a bounded conflict, invalid input
rejection and generated help. No consumer workloads, publication or adoption
are claimed.

The candidate retained both one-byte cursor reservation controls and the probe
tests rejecting lost records, mixed streams, malformed framing, incorrect error
classification and terminal decoration. The separate installed check exercised
actual child processes. PR #64 has since advanced to
`6a604f4062bf5f247351287ee67557d83f4c2508`. Recheck the integrated head and its
review before landing, then verify the actual base and head again after the
predecessor lands. This receipt covers only the assessed pair.

## Separate rendering from observation

[CI](https://github.com/leynos/khufu/actions/runs/52140602776) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52140602784)
passed at `2314a3651bba4e7adbeba7359c6af06baf3df202` against `6a604f4`.
Assessment 8125644274 found no remaining pagination defect. The separate unit
architecture review identified a dependency on the caller's observer inside the
serializer.

The renderer now returns the final exit, message and failure code. Only the
invocation boundary reports private faults. An in-memory mutation reporting
every render failed all three checks for a successful final page and the two
oversized conflict variants. The shared response check requires zero calls for
ordinary outcomes. Existing observer tests still require a single notification
for internal overflow or unavailable continuation, even when the observer
raises. Public error and channel assertions remain intact.

The focused command above passed 182 tests and four snapshots. Ruff, ty,
Pylint, DF12, Nose and CodeScene passed. The comparison with `6a604f4` totals
1258 of 1260 code and fixture lines. From an archive of staged tree
`d3bd8e82a260aac76ea7befedcb8f4eff24cea01`, the locked runtime installation
produced wheel SHA-256
`5d3453557ed162e83ea2c66ad128c8850cc3c4fb325d3aeb011a814cb8f7f994`. The
isolated probe exited zero outside the checkout with closed stdin. It verified
both smoke bindings, continuation and wire limits, invalid input and generated
help. No consumer workloads ran. Keep the roadmap open until verification after
PR #64 lands.

### Local verification on the updated stack

The nine local gates ran against staged tree
`6aa19e11b3de4c381355ba26a0839c8411f43a9b` with the rendering repair. Commit
`2314a36` was the checkout parent. Its tree was `fb58d92` and did not contain
the repaired protocol or tests. The repaired tree passed 497 tests. The audit
excluded the unpublished local package.

The following comparison reports only this ExecPlan. It establishes that the
published source and tests match the full gate run.

```sh
git diff --stat 6aa19e11b3de4c381355ba26a0839c8411f43a9b 097867c
```

Each local gate exited zero. The test target used one pytest worker. The logs
follow in execution order.

- `make fmt` — `/tmp/fmt-khufu-pr76-roadmap-1.4.3-6aa19e1.out`
- `make check-fmt` — `/tmp/check-fmt-khufu-pr76-roadmap-1.4.3-6aa19e1.out`
- `make typecheck` — `/tmp/typecheck-khufu-pr76-roadmap-1.4.3-6aa19e1.out`
- `make lint` — `/tmp/lint-khufu-pr76-roadmap-1.4.3-6aa19e1.out`
- `make test` — `/tmp/test-khufu-pr76-roadmap-1.4.3-6aa19e1.out`
- `make test-workflow-contracts` —
  `/tmp/test-workflow-contracts-khufu-pr76-roadmap-1.4.3-6aa19e1.out`
- `make audit` — `/tmp/audit-khufu-pr76-roadmap-1.4.3-6aa19e1.out`
- `make markdownlint` — `/tmp/markdownlint-khufu-pr76-roadmap-1.4.3-6aa19e1.out`
- `make nixie` — `/tmp/nixie-khufu-pr76-roadmap-1.4.3-6aa19e1.out`

The later documentation checks used
`/tmp/<target>-khufu-roadmap-1.4.3-evidence.out`.

### Developer documentation review on PR #65

At head `6ad1a2f7cd13da51b5b234561f46c5f3cda2f39f` against `roadmap-1.4.2`,
hosted CI run 52145302884 (`lint-test`) and Act Validation run 52145302913
passed. CodeRabbit's first issue comment, ID 8121913559, was updated at
`2026-12-27T17:39:33Z`. Its Developer Documentation row remains the sole
warning. The design text still called exit 70 only an internal defect, omitted
the pagination and cursor contract, and did not state the machine stream
framing rule or the shared log and response byte budget.

This documentation repair records the existing protocol in §10.2–10.4 and
clarifies that the complete UTF-8 JSON document, including its LF, is measured
against the same 65,536-byte budget used for aggregate log records. The
developer and user guides must retain matching classifications. Reconcile this
warning against the updated design before changing readiness; the hosted checks
above cover the pre-repair head and must be refreshed after the documentation
changes.

### Hosted verification at `097867c`

The assessed head was `097867c832981bb1881d7b39e820d3faff96e773` against
`6a604f4062bf5f247351287ee67557d83f4c2508`. The local suite passed 497 tests.
Hosted
[Act Validation](https://github.com/leynos/khufu/actions/runs/52143733464) and
[CI](https://github.com/leynos/khufu/actions/runs/52143733383) passed on that
head. PR #64 has since advanced. Require its merge first, then verify the
landed base, integrated head, local gates, required hosted checks and formal
review before merging this increment.

Keep the roadmap item unchecked until that verification passes. Refresh the
saved Unit Architecture pre-merge result before deciding readiness.

### Integrate PR #64 at f4fe5fa

Merge `origin/roadmap-1.4.2` at `f4fe5fa0460a599618f0d446cf7076a70ce7b8e1` into
`5ccd971695d7bc5494a7057cfd7cf7aefd9fd07f` with
`git merge --no-ff --no-commit origin/roadmap-1.4.2`. Preserve the registry
help argument validator alongside pagination and bounded rendering. Keep the
parent wheel checks for help after an Episodic operand and a Ghillie option,
plus the existing list, report, byte-limit and replay probes. Keep the channel
tests within 400 lines by avoiding redundant local variables.

The following selection passed 259 tests and five snapshots.

```sh
uv run --locked pytest -q tests/test_bounds*.py tests/test_page_identity.py \
  tests/test_protocol*.py tests/test_command_registry.py tests/test_registry_validation.py --tb=short
cs delta --staged --error-on-warnings f4fe5fa
```

The staged delta reported no new CodeScene findings. The code and fixture delta
against the new parent is 1,258 net lines within the 1,260 allowance. The
isolated build and locked installation above from exported index tree
`2b0cc779fbbe9fbe2f7b9f1819d6054dc9098026` yielded wheel SHA-256
`7ec5c0f800d82eec2d6835dd450a65f8b724584ed7bee8773224a04902e0ab4f`. Running the
installed interpreter with `-I` and closed stdin from outside the checkout
exited zero. Both consumer smoke bindings, paging, wire boundaries, invalid
input and generated help passed. No live application was exercised.

### Integrated gate results at `67ba117`

PR #65 head `67ba1171e385c014e21b6f6d1606c47e2b88c99a` has local gate tree
`325b348e27b078a31e46c027805997bd1d6bf6d7`. All nine Make targets exited zero
in sequence. Logs are `/tmp/<target>-khufu-pr76-roadmap-1.4.3-f4fe5fa.out` for
`fmt`, `check-fmt`, `typecheck`, `lint`, `test`, `test-workflow-contracts`,
`audit`, `markdownlint` and `nixie`. With one worker, pytest passed 652 tests
and five snapshots in 56.69 seconds. The audit excluded the unpublished local
package `khufu-cli` 0.1.0.

[CI](https://github.com/leynos/khufu/actions/runs/52151308366) passed 84
workflow cases and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52151308408)
passed 652 tests. Both checked out `1f806ecb9cecbc1a663cbfb975cda2c563856514`,
a merge into `f4fe5fa0460a599618f0d446cf7076a70ce7b8e1`. Refresh the user and
developer documentation warnings. Keep 1.4.3 unchecked until PR #64 lands and
the integrated candidate passes fresh gates and PR verification.

### Registry integration at `2da68da`

The merge with #64 at `01ab148` retains one child-process capture helper for
both uv and installed-wheel probes. All 16 focused cases passed. The nine local
gates passed with 728 tests and five snapshots.
[CI](https://github.com/leynos/khufu/actions/runs/52512352803) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52512352768)
passed. The predecessor still needs to land before final qualification.

### Scope reconciliation against `01ab148`

The lead missed a five-line overrun when integrating the shared child capture
helper. Running `git diff --shortstat 01ab148 386bbf4 -- khufu tests` gives
1,313 insertions and 48 deletions, including 26 fixture lines. Compared with
the 1,258-line increment against `f4fe5fa`, the shared child module adds 16 net
lines, the wheel probe saves ten and its test adds one. Production counts are
unchanged. Retain the shared capture path for both probes and revise the code
and fixture ceiling to exactly 1,265 net lines against `01ab148`. The two
guides account for 97 net lines. Recount against the landed parent before
closing the task.

### Integrate the parser and observer amendment

The current parent `a94d5fa` now validates a per-invocation request ID before
dispatch. Merge that parent into `516a057` without rewriting history. Keep the
generated parser for help and the shared bounded response selector. Reuse the
validated ID for page sizing, terminal and machine rendering, and the private
observer on operation, rendering or overflow faults. Keep the existing public
error shape and suppress observer failures. A rejected factory result must
reach neither the operation nor the observer.

Allow 80 additional net code and fixture lines and 15 guide lines over the
previous ceiling to reconcile the callback and test the combined behaviour. Run
`uv run --locked pytest -q tests/test_bounds.py tests/test_protocol*.py`.
Exercise a non-default valid identifier through both overflow paths. Restore
the three-argument call in an isolated export and require the observer
assertion to fail. Check the installed probe, both fixed bindings, mixed-case
help, all nine gates and hosted checks. On failure retain the original branch
as the recovery point. Do not remove the byte ceiling or relax a deadline.

#### Integration evidence for the observer amendment

Merge `a94d5fa` into the planning checkpoint `9fbad53`. Keep the parent factory
validation before parsing. The renderer reports the final classified overflow
with the same identity used by the selector. A factory result with invalid
characters fails before dispatch, even if its width fits the page. A valid
identifier of the wrong encoded width for pagination still fails at selection.
The public error contains neither identifier nor private details.

The three overflow assertions failed with the earlier observer signature. After
integration the following focused suite passed 232 cases and four snapshots,
including replay, exact 65,536-byte framing with the final LF, generated help
and observer failure.

```sh
uv run --locked pytest -q tests/test_bounds*.py tests/test_page_identity.py tests/test_protocol*.py
```

In isolated exports restoring the three-argument call failed all three observer
assertions. Accepting a space in an otherwise fitting ID caused the operation
trap to fail. Substituting a fixed ID during sizing failed two replay cases.
Scoped Ruff, ty, DF12, Vulture, duplication and the CodeScene comparison passed.

The developer guide wheel probe ran against an index export of tree
`120a73b2cf93a07ac277bca47e5ce91aa742e302` with package tree
`26cafe52502c3e5603f67b230d4bbf0524f0a60b`. CPython 3.14.7 loaded the installed
wheel with SHA-256
`6370b067f3896aa9d75b250a0f98728afff8d449c627848d7f27af48a337450e`. The probe
verified both Episodic and Ghillie smoke bindings, paging, wire bounds, invalid
input and help. Additional isolated children with closed standard input
returned canonical help for `ApP GET episodic`, `PLAN Create --app GhIllie` and
`DOCTOR`, without dispatch or diagnostics. These checks do not run the consumer
workloads.

Against `a94d5fa`, the integrated increment uses 1,292 net code and fixture
lines and 97 net guide lines. Full and hosted gates remain pending.

At `9d928419`, Pylint rejected the merged channel tests at 402 lines. Naming
the private sink directly and reading each stream once keeps the module at 400
lines with all assertions intact. The 57 channel tests and scoped Pylint, Ruff
and ty passed. This leaves 1,290 net code and fixture lines against `a94d5fa`.
Repeat the full gates.

#### Restore the invocation boundary after review 8191974015

The nine local gates passed on tree `b575aeb784877b24cb69beae3edcff5bad9528d1`
with 760 tests and five snapshots.
[CI](https://github.com/leynos/khufu/actions/runs/52561076946) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52561076998)
passed on `faf82ee83201eee1131019bf818ecb18423c9519` against `a94d5fa`. These
results cover the integrated candidate before the following repair.

The merge had moved private observation back into the renderer. The new
regression caught one call to `_observe` during direct overflow rendering.
Restore the renderer from `516a057`. It returns the final exit, message and
code. Only `_response` selects which failures to observe, retaining the
validated identifier through parsing, execution, page selection and encoding.

Comparison with `516a057` found the no-call controls, wire length, final LF,
conflict classification, cursor and installed probe checks intact. Reporting
every render in an isolated export failed the final page and both oversized
conflict cases. Removing the observer ID failed all three internal overflow and
continuation cases. Calling the observer helper inside the renderer failed the
new regression even with the public result unchanged.

The focused suite above passed 233 tests and four snapshots. Scoped Ruff, ty,
Pylint, DF12, duplication and CodeScene passed. From the index export of tree
`9041742ffef02fabb4c9ed4fe5f4631cf3cc3658` with package tree
`112036e366d44af3043ee84ff0e4171e83c0ad12`, the installed wheel had SHA-256
`5720d0d9466ad03ac8e2ecafe53caee5350fa131648a95ccfd9cbab20bf3d5c5`. The
developer guide probe on CPython 3.14.7 verified both smoke bindings, paging,
wire boundaries, invalid input and generated help. The three mixed-case help
checks above also passed. No consumer workload ran.

The repair leaves 1,297 net code and fixture lines against `a94d5fa`. Repeat
local and hosted gates on the repaired candidate. Once #64 lands, verify the
actual base and head, recount scope and repeat qualification before landing.

### Integrated candidate verification

The following sequential commands each exited 0 on the candidate with index tree
`2973d0a1b2481f022a15a607e715c3b2ca77193e`. The test suite passed 761 cases
and five snapshots with one worker.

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
`732023661174aaf3cb5d5bdc91367bf33ec11e79` at
`cfc12d1cb10bcbb13cc5e8c700947dd76ce5b8f4`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52563408334) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52563408122)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.
