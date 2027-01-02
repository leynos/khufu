# 1.3.3. Redact diagnostic events before handler dispatch

Status: IMPLEMENTED and qualified locally and by hosted checks on the landed
parent, PR #60. The pull request records the formal review.

## Purpose and conformance basis

A failed preview must remain a failure even if its diagnostic handler breaks.
The first handler to see an event must receive a safe message. Follow Khufu
design sections 5.1, 5.3 and 13.3, roadmap 1.3.3 and ADR 0001. Stack this work
on PR #60 at `e6cdd6f67c829579798d66077e3a071ad3d06bb0` for the package
boundaries. Retain the CPython 3.14 and femtologging wheel pins from #58.

## Context and orientation

The new application and adapter packages contain only initializers. There is no
ledger or application command yet. The logging boundary must be reusable by
later application services without binding them to a handler. The existing
pytest suite includes Hypothesis, pytest-bdd and a 30-second timeout. The
adjacent import fitness change used under 300 lines for a rule and tests. A
serializer, adapter and actual asynchronous lifecycle need additional cases.

## Constraints and risks

Do not change command results, configure a process-global logger, emit raw
fallback diagnostics, or put raw events on a worker queue. No new dependency,
telemetry, persistence or delivery surface. Only use generated test
credentials. User-defined handlers are test doubles, never a production plug-in
API. Keep the adapter opt-in so unstructured logs cannot contaminate machine
output. The serializer cannot infer arbitrary secrets from untrusted prose.

## Tolerances

Measure staged net lines against `d2ac7a2` with
`git diff --cached --numstat d2ac7a2`. Allow 1100 code lines including tests
and features, 70 documentation lines excluding this plan, no configuration
changes. Reassess before expanding scope or budget. Keep each file below 400
lines.

## Verification plan

Model a diagnostic as an application-owned event with text and structured JSON
fields. Before serialization discard sensitive subtrees including Secret data
and stringData, token and kubeconfig credentials. Remove credential URLs and
scrub known literals, percent encodings and base64 forms from text, including
keys. Never serialize unsupported objects through repr. Refuse malformed input
without interpolating it. Test non-mutation, nested canaries and ordinary
values. A property over generated canaries checks containment, with explicit
examples for Episodic and Ghillie database bindings. Match the parsed structure
and actual handler input. No solver proof of arbitrary free-form text redaction
is justified.

The adapter owns a private FemtoLogger and stream handler. The open state
accepts safe events. Explicit shutdown flushes queued work before detaching and
closing the owned handler. Repeated shutdown is harmless and later emits are
refused. Report delivery failures separately from application results. A real
worker and failing handler must both be exercised under pytest timeout. Do not
infer durable delivery from enqueue success. No concurrent shutdown guarantee
is required by this synchronous owner.

## EP-M1. Implement and verify the diagnostic boundary

Set `UV_PYTHON=3.14` and run `uv sync --locked`. First write
`tests/test_diagnostics.py` and run
`uv run --locked pytest -q tests/test_diagnostics.py`. Confirm the missing
implementation fails collection. Define the event and safe serialization in
`khufu/application/diagnostics.py`. Add the narrow logging adapter in
`khufu/adapters/diagnostics.py`. Use the wheel's `flush_handlers()` result and
explicit handler close. Test initialization, dispatch and shutdown failure,
handler isolation, non-empty flush, repeated close, and both successful and
unsuccessful application outcomes. Add behavioural scenarios under
`tests/features`. Require a visible safe marker as well as absence of all
generated canary forms from handlers and captured streams.

Temporarily bypass redaction in an isolated test run. Require a specific canary
assertion failure, restore the implementation and repeat the focused suite.
Never retain the raw message. Document the reuse contract in the developer
guide. Check off the task only after the actual evidence passes. Run `make fmt`,
`make check-fmt`, `make typecheck`, `make lint`, `make test`,
`make test-workflow-contracts`, `make audit`, `make markdownlint`, `make nixie`
and `git diff --check` sequentially. Require zero exits.

## Recovery

On a timeout inspect the bounded test report and worker lifecycle before
retrying. Never replace a failing handler with a skip. Revert the
implementation commit to withdraw the adapter without changing stored
application results.

## Progress

- [x] 27 December 2026. Checked the locked wheel API in the parent worktree.
- [x] EP-M1. Verify the initial redaction and handler lifecycle.
- [x] At `834bc97`, pass 287 tests and hosted runs 52117665583 and 52117665555.
- [x] Verify review regressions on a real worker.
- [x] Worker repair passed all local gates, including 287 tests with one
      pytest worker and unchanged deadlines.
- [x] Include the test reporting helper at `1328b23`. All 314 tests and
      hosted runs 52126803308 and 52126803381 passed.
- [x] Verify the nested mutation repair at `1a75852` with 314 tests and
      hosted runs 52128339743 and 52128339778.
- [x] Verify four multiple-registration cases with the real worker and safe
      failure controls. All 67 focused tests passed.
- [x] Renew integrated gates for the registration coverage at `195d624`.
      All 318 tests, Act Validation 52130335246 and CI 52130335248 passed.
- [x] Verify the documentation revision. The pull request records the formal
      review.

## Surprises & discoveries

The pinned logger flush returned true after a real stream emission. Its
documented deadline covers flush stages. Closing the handler is separate.

## Decision log

Serialize first and dispatch only safe strings. Keep correctness-critical
results independent of the diagnostic queue.

## Outcomes & retrospective

The registration candidate `195d624784999495ee282d7f41508f01aa7db373` passed 67
focused cases and all local gates, including 318 tests, workflow contracts,
audit, Markdown and Mermaid validation. The audit excluded the unpublished
local project. Both hosted workflows passed. Assessment 8123893871 found no
production defect and requested this evidence update. Design section 5.2 now
lists the serializer and publication service alongside the port and adapter.

## Revision note

Initial draft follows the Wyvern findings and the actual wheel probe.

Peer review requires an inward-facing diagnostic port. The application
publishes an observation through that port and returns the original outcome.
Use a failing handler which records the safe marker before raising. Exercise
the actual application call on both outcomes. Keep raw values out of pytest
failure rendering. Check stdout and stderr independently.

The caller serializes access. The logger dispatches asynchronously. Flush
before detaching and always attempt close, including after a false flush or
exception. Report observable setup, dispatch, flush and close failures through
a boolean health signal without exception text. A true enqueue result cannot
guarantee delivery. Verify closing one adapter leaves another operational.
Cover literal, percent-quoted and standard base64 credentials in free text.

The parent advanced to fc777a5. Measure only this task against that parent.
Allow 660 lines after reviewing the additional logger failure and malformed
input tests and the field validation helper. Scope and dependencies remain
unchanged.

A real Python callback exception printed a traceback even when the logger
reported a successful flush. Contain stream failures within the callback and
retain failure through close. Disabling key detection defeated all three
binding tests. An unavailable port and a nested non-string key initially failed
two tests. Both now preserve the outcome and reject unsafe delivery. The
original 19 focused tests passed before the callback regression test was added.

Integrate the explicit process checks from #60 at da41a19 and verify the
complete candidate against that parent before publication.

## Review of the published candidate

PR #63 at `24fc2197f4f4a7d25ea1dda5cbae2ce8c17f68d0` integrated the parent
`da41a19d5d7619cd03774ed24555c91de430c4fa`. All 259 local tests and the other
repository gates passed. Hosted runs 52112562034 and 52112562052 passed for
that revision. Recheck both the parent and the candidate after these
corrections.

Review 8121032165 identified sensitive field suffixes, mixed-case percent
escapes and ordinary worker exceptions. Allow up to 130 additional code and
test lines for these corrections, including real handler and stream witnesses.
Fourteen focused cases failed before repair. Require the exact command outcome
on a throwing port, retained worker failure on close, and propagation of
interrupts. Generate the credential inside the test and inspect every spelling
at the handler and both output streams. Never log the canary.

After repair, `uv run --locked pytest tests/test_diagnostics.py -q --tb=no`
passed all 29 cases. Focused Ruff and ty checks passed. CodeScene scored each
changed Python file 10.00. The review delta adds 104 net Python lines.

At 6de1164 against 529931e, 280 tests and hosted runs 52114431634 and
52114431639 passed. Review 8121335434 identified two more forms. The handler
test failed on a kubeconfig environment binding, then failed again after that
fix on a partially escaped credential. Mask the complete residual text when a
decoded view contains a registered credential. All 30 focused tests passed.
Measure against 529931e. The 770 net lines fit the revised 790-line allowance.

At `e1ec775`, hosted runs 52116123405 and 52116123370 passed after a Rust setup
HTTP 503 retry. Review 8121681953 identified unregistered secret keys. Six port
cases failed for direct fields and named bindings with exact, prefixed and
data-suffixed key names. Recognize normalized `secretkey` and `secretkeydata`
suffixes before dispatch. All 36 focused tests passed with a retained safe
field and exactly one mock port call. Ruff and ty passed. CodeScene scored both
files 10.00.

At `834bc97` against `529931e`, all 287 local tests and hosted runs 52117665583
and 52117665555 passed.

Review 8121881872 corrected the line accounting before further edits. The 788
Python lines plus five feature lines total 793, three over the previous
790-line allowance. Reassess to 850 lines including features to record the real
worker callback, inspect both captured streams, and move the behavioural
scenario to a dedicated test module under the per-file limit. Exercise both
named bindings, partially quoted values and direct secret keys through the live
handler. Preserve the existing checks for safe content and exact call count. No
production changes or additional dependencies are needed.

The repaired tests wrap the worker callback and forward to the real stderr
handler. Each case checks one callback, a retained safe field, the original
failure outcome and the same message on stderr. The callback and each captured
stream are checked for every generated spelling. Disabling sensitive-key
detection in memory failed all seven cases. Disabling decoded-view detection
separately failed the partially quoted case. Both negative controls exited 1.
After restoration, the following command passed all 36 tests.

```sh
uv run --locked pytest tests/test_diagnostics*.py -q --tb=no
```

Ruff and ty passed. CodeScene scored both test modules 10.00. Against
`529931e`, the net change is 391 production lines, 373 diagnostic test lines,
53 behavioural test lines and five feature lines, totalling 822 of 850.

## Generated coverage after assessment 8122067680

At `baf7dbb`, 287 tests passed on one worker with unchanged deadlines. Hosted
runs 52118892649 and 52118892713 passed. Assessment 8122067680 preceded the
additional property checks requested at pre-merge review.

Reassess before implementation. The existing nested property varies the
credential bytes while keeping field names and lifecycle fixed. The real worker
checks sample specific encodings. Retain them and allow up to 128 additional
test lines for an independent suffix inventory, mixed escapes in arbitrary
surrounding text and keys, and generated worker operations. This raises the
total from 850 to 950 against `529931e`, including all five feature lines. No
production, configuration or dependency changes are planned.

The new module exercises all 22 suffixes with generated prefixes, separators
and casing in direct fields and named bindings. Mixed percent escapes appear in
keys, messages and values. The worker model counts attempted logger writes,
checks sticky drop failure, and requires one drain across repeated closes and
refusal after close. Existing real worker examples remain unchanged.

Five mutations failed their targeted properties. They removed the Valkey URL
suffix, bypassed text masking, reset health on emit, accepted writes after
close and repeated the drain. After restoration,
`uv run --locked pytest -q tests/test_diagnostics*.py --tb=short` passed 60
tests. Ruff and ty passed and CodeScene scored the new module 10.00. The 109
additional lines bring the total including features to 931 of 950.

## Failure reporting after review 8122416943

At `791835d`, 311 tests passed. Hosted runs 52121010703 and 52121010771 passed.
The review identified a separate disclosure risk in pytest operand rendering.
An in-memory mutation bypassing text masking reproduced it in a child process
with assertion rewriting and local variable reporting enabled.

Generate the canary inside a helper and let Hypothesis vary its length,
surrounding strings and escape style. Only the Boolean result and safe inputs
reach the assertion. The same mutation exited 1 in an isolated child with
`--tb=long --showlocals --hypothesis-verbosity=verbose` and the Hypothesis
example database disabled. The captured report included the expected failure
and Hypothesis failing test case, with neither the injected suffix nor the
credential. The parent inspected both streams in memory without saving them.

All 60 focused diagnostics cases passed after restoration. Ruff formatting,
Ruff checks and ty passed. CodeScene scored the module 10.00. The additional 16
lines bring the total including features to 947 of 950.

## Publication boundary and normalization review

At `34cedc0`, hosted Act validation 52122210126 and lint-test 52122210128
passed. Two pre-merge findings against the earlier head remain applicable. The
publication call discards the sink result. Decoding can also mask a whole
string when escape normalization is broken, losing safe context.

Reassess before implementation. At 947 net lines including features only three
lines remain. Allow up to 1000 total against `529931e` for moving the single
publication function, documenting its outcome and acceptance pair, adapting all
callers and adding two independent regression checks. Retain the documentation
allowance of 70 lines. Keep the port and adapter unchanged.

Both sink acceptance cases failed against the old API because it returned the
outcome alone. Replacing escape normalization with identity in memory failed
the new context check. The decoded fallback still hid the credential but lost
the surrounding message, field name and value.

Replace the old entry point with a single
`khufu.application.publication.publish_diagnostic` function. It reports the
original object and the sink's acceptance independently. Ordinary exceptions or
invalid events report false. A real worker can accept a message and later fail
to flush it. The adapter's close result continues to expose that failure. The
application serializer remains free of I/O.

After repair, all 63 focused cases passed. Ruff, ty and whitespace checks
passed. CodeScene scored all five changed Python files 10.00. Against
`529931e`, 400 production lines, 581 Python test lines and five feature lines
total 986 of 1000. Developer documentation adds 20 lines.

## Local variable rendering after assessment 8122911102

At `a46b07b`, 314 tests and hosted runs 52123836843 and 52123836902 passed.
With sensitive-name detection disabled in a child, pytest exposed a generated
canary through local variables. Suppress the traceback for this explicit
failure so that neither the helper nor its callers render their arguments. Keep
the fixed reason visible. Check stdout and stderr independently for invalid
events to distinguish channel failures during CLI integration.

The negative control ran one serializer case and six real worker cases under
`--tb=long --showlocals`. Both runs exited 1 with all seven failures. After
repair, the captured report retained seven failure reasons without the canary
or its base64 form. Inspect both streams in memory and discard the report.

All 63 focused cases passed after restoring detection. Ruff, ty and the Nose
duplication check passed. CodeScene scored the changed module 10.00. The two
additional lines bring the total including features to 988 of 1000.

## Whole-suite failure audit after assessment 8123089536

At `13b6f87`, 314 tests and hosted runs 52125117869 and 52125117968 passed.
Disabling sensitive-name detection exposed the canary in a failing behavioural
report. Forcing close to return false after the real drain exposed the canary
and an encoded form in worker-status failure reports.

Reassess before implementation. At 988 net lines only 12 remain. Allow up to
1060 lines including features against `529931e` to share a test-only reporting
guard, move worker assertions after capture and separate behavioural status
from raw streams. Preserve the existing production API and all assertions.

The shared test guard reports a fixed reason outside the exception handler,
without showing private operands or chained errors. Apply it only to
canary-bearing cases. Keep generated credential material out of Hypothesis
arguments. Inspect both streams after draining the workers, before any status
assertions. The behavioural step passes only the outcome and Boolean checks to
the final assertions.

Repeat the isolated children with `--tb=long --showlocals`. The disabled
redaction control failed the behavioural scenario. The forced close failure
failed both the behavioural and worker isolation scenarios. The original
serializer and six worker leakage controls still failed. Neither the canary nor
its encoded form appeared in the captured reports. No child log was saved. With
mutations removed all 63 focused tests passed. Ruff, ty, DF12 lint and Nose
passed. CodeScene scored all four test modules 10.00. The change totals 1045
lines against `529931e`, including all five feature lines.

## Deep snapshot after assessment 8123410649

At `cb2531c`, the shared test helper remained untracked. Hosted runs
52126370701 and 52126370709 failed. The corrected head `1328b23` includes
`tests/diagnostic_reports.py` and passed 314 tests and hosted runs 52126803308
and 52126803381.

Four isolated controls mutated the caller's fields after serialization while
returning the original rendered message. They appended to a nested list,
changed a nested mapping, cleared the credential spellings and removed the
outer manifest. All four passed with the shallow snapshot. Deep-copy the entire
field mapping before serialization and compare it afterwards.

The first deep comparison caught all four mutations but pytest exposed a canary
while explaining a changed list. Use a conditional with a fixed failure reason
and no traceback. All four controls then exited 1 with that reason under
`--tb=long --showlocals`. Neither the raw canary nor its base64 form appeared
in the captured reports. The parent inspected both streams in memory and
discarded them. With controls removed, all 63 focused cases passed. Ruff and ty
passed and CodeScene scored the changed module 10.00. The total including
features is 1047 of 1060 lines against `529931e`.

## Multiple credential registrations

Reassess before expanding. With 13 lines left, raise the net code and fixture
allowance to 1100 lines for overlapping, empty and duplicate registrations at
the serializer and real worker, plus generated delivery history checks. Keep
the existing 70-line documentation allowance and the same public interfaces.

Exercise the long value with a registered prefix, an empty registration, a
repeated registration and a base64 spelling shared by two registrations.
Require exactly one mask in the message, preserved adjacent text in the note,
the same result as a single registration, matching callback and stderr output
and empty stdout. Compare generated delivery histories by message sequence.
Retain the drain and close counts to detect repeated cleanup.

Run the registration cases in fresh Python processes with
`--tb=long --showlocals`. Replace descending order with ascending order for the
overlap case, then bypass the empty guard for the empty case. Separately
forward a canary to the real handler and force a failed close after draining.
Each mutation exited 1 with a fixed reason. The parent checked both streams in
memory for the canary, its prefix and its base64 spelling and found none.
Discard all child output. Without mutations,
`uv run --locked pytest tests/test_diagnostics*.py -q --tb=no` passed 67 tests.
Ruff, ty, DF12 Pylint, Nose and Skylos passed. CodeScene scored each changed
Python module 10.00. The change against `529931e` uses 1077 net code and
fixture lines and 29 documentation lines outside this plan.

### Local verification on the updated stack

The candidate at `fbf3daa` with predecessor `d2ac7a2` passed all nine local
Make gates, including 460 tests. The audit excluded the unpublished local
package.

### Hosted verification at `f5581cb`

The assessed head was `f5581cbdab17c2c12a55c8680efaf98e690ef0bd` against
`d2ac7a214064dac583ff5890de0b99d4f6a4581c`. The local suite passed 460 tests.
Hosted Act Validation[^1] and CI[^2] passed on that head. PR #60 has since
advanced. Require its merge first, then verify the landed base, integrated
head, local gates, required hosted checks and formal review before merging this
increment.

### Requalification against the revised package boundary

On parent `0675b299f879a721eaedbc3262102650b0702e4c`, head
`8d60882357ac71e34344a9b40c1dfe5f4a4aedc4` preserved both the domain import
restrictions and the complete diagnostic publication guide. All nine gates
passed on tree `0cdd56eb8f2a9c220351fb496afd11861c5bef92`, including 527 tests
and 145 boundary checks. The audit excluded the unpublished local package. Both
hosted tests[^3] and workflow validation[^4] passed. CodeScene found no issues
against this parent. Requalify after #60 lands and obtain current formal review.

### Formal review of diagnostic fidelity

At `453de91` review 6546709593 identified a lossy normalization and a
dictionary overwrite. Preserve safe neighbours byte for byte and emit one value
for each non-sensitive input field. Match on a length-preserving copy and
splice original ranges. Reserve all sanitized keys before assigning stable
numbered aliases to collisions in encounter order. Never serialize the original
key as a disambiguator. Omit sensitive subtrees first. Retain URL masking,
literal case sensitivity and the conservative decoded fallback.

The existing 1,077 lines against `0675b29` leave 23 for both fixes. Allow 1,240
net code and fixture lines for the two helpers and independent real handler
controls. Retain the guide allowance and public event shape. Before repair run
`uv run --locked pytest -q tests/test_diagnostic_fidelity.py` and require
failures on changed safe escapes and missing values. Repeat with both input
orders, nested fields, an occupied alias, repeated matches and a sensitive
sibling. Revert each fix separately in an export and require the corresponding
failure. Run the nine gates above and both hosted checks. If handler output
leaks a registered spelling or drops an unrelated field, withhold publication
and revert the repair as a unit.

### Fidelity controls after the review amendment

Against the planning checkpoint `de4df89`, all three original handler
regressions failed before repair. The serializer now uses the normalized view
only for finding offsets. It splices the untouched input around those ranges.
Each mapping omits sensitive fields first, reserves every sanitized name and
assigns numbered aliases in encounter order. An existing literal key wins even
when it occurs later. The real worker tests check the complete ordered JSON,
including nested collisions, an occupied alias, a later sanitized key and an
unsupported object beneath a sensitive field.

In an isolated export, restoring the former text and mapping implementations
independently failed the escape case and both key orders respectively. Removing
all reservations, reserving only literal names and visiting sensitive children
each failed both key orders. Coercing scalars to strings failed six cases.
Allowing non-finite numbers failed three. Dropping every named mapping failed
the public binding check. Restoring the candidate passed all eight new cases.
The lease retains the bounded results in `dr133.9vvg27ah/mutations.log`.

`uv run --locked pytest tests/test_diagnostic*.py -q --tb=no` passed 75 tests.
Ruff, ty, both Pylint passes and the pinned duplication check passed. CodeScene
scored both edited Python modules 10.00. The delta against `0675b29` uses 1,225
net code and fixture lines and 38 documentation lines outside this plan. Renew
repository gates and hosted checks on the integrated revision.

### Follow-up 5087456795. Protect generated aliases

At `79bc00d` all nine gates passed with 535 tests. Both hosted checks passed. A
generated suffix can nevertheless reproduce a registered spelling. Check the
complete proposed key before publishing it, including normalized percent
escapes, ordinary decoding and plus decoding. Skip reserved names separately
from unsafe candidates. Keep the per-name counter monotonic. Limit unsafe
attempts to 64 per collision. On exhaustion use a constant serialization error
before calling any handler. Preserve the primary outcome. Keep safe literal
keys and existing field values unchanged.

Allow 1,370 net code and fixture lines against `0675b29` for the extra guard
and real handler coverage. Retain the other limits. Run
`uv run --locked pytest -q tests/test_diagnostic_fidelity.py` before and after.
Use a registered suffix, an occupied next key, a spelling spanning the join,
mixed escapes and a prefix that rules out every suffix. Require both values on
success and no handler calls on exhaustion. Remove the guard and then check the
suffix alone in independent exports. Require failures and repeat the nine gates
and hosted checks. On failure withhold publication, never resume with an
unverified alias.

### Alias verification after `60ac3c0`

The initial handler run failed all ten new cases, including assessment
8190091859's route collision. With only `#2` registered, the two masked route
keys now retain both values using the base and `#3`. Check the worker input and
both streams. The next control exposed a literal match starting in the last
lowercase digit of an escape. Compare raw views as well as normalized ones. An
additional case separates ordinary decoding from plus decoding.

The first exhaustion test missed a 65-attempt mutation because a shorter
registration also blocked the next number. Reserve 2 through 65 and block 66
through 129 instead. Candidate 130 would succeed if reached. With only 63
unsafe candidates the last permissible attempt succeeds. With 64 or a prefix
blocking all suffixes, the sink receives no call and the original outcome
survives.

In isolated exports, removing the guard failed twelve cases. Checking the
suffix alone failed nine. Removing literal, normalized, ordinary decoded or
plus decoded checks individually failed their respective controls. Changing the
limit to 63 or 65 failed the corresponding boundary test. Restoration passed
all 20 fidelity tests. See `dr133.9vvg27ah/alias-mutants.log`.

The focused command `uv run --locked pytest tests/test_diagnostic*.py -q`
passed 87 tests with tracebacks disabled. Ruff, ty, both Pylint passes and
pinned duplication passed. CodeScene scored both Python modules 10.00. Against
`0675b29` the delta uses 1,353 net code and fixture lines and 43 documentation
lines. Repeat full gates and hosted checks before publication.

### Follow-up 8190419147. Validate the completed record

At `112a699` all nine gates passed with 547 tests and both hosted checks
passed. Review confirmed all three inline repairs. A registered spelling can
also coincide with the fixed mask or straddle its boundary. Validate the
completed message, keys and string values with the same predicate as aliases.
Use an empty string for a still-unsafe value without joining neighbouring
fragments. Preserve literal empty keys during collision handling. Check the
serialized record before dispatch too. JSON escapes and fixed schema text can
themselves reproduce a registered spelling. Refuse an unsafe record with a
constant error and preserve the primary outcome.

Allow 1,525 net code and fixture lines against `0675b29` for these guards and
handler controls. Retain the other limits. Run
`uv run --locked pytest -q tests/test_diagnostic_fidelity.py` before and after.
Exercise a whole mask, a substring, both joins, nested fields, empty-key
collision, escaped characters and fixed schema text. Require one safe record on
success and no handler or stream writes on rejection. Remove each guard
separately in an export and require discriminating failures. Repeat all nine
gates and hosted checks. On failure withhold the repair. Never fall back to
sending the unverified record.

### Completed record verification after `eaf341b`

The initial fidelity run reproduced all thirteen new failures. The shared
predicate now checks completed strings, aliases and serialized JSON. A string
that remains unsafe becomes empty. Collisions still preserve the literal empty
key. Unsafe JSON raises a constant error before sink delivery. The worker tests
check the primary object's identity, exact callback input and both streams. No
short registration conflicted with the existing diagnostics tests.

In isolated exports, removing the completed string check failed eight cases.
Removing the JSON check failed nine. Checking only raw JSON missed three cases.
Omitting ordinary or plus decoding independently failed the respective
cross-field cases. See `dr133.9vvg27ah/mask-mutants.log`. Restoration passed
all 37 fidelity cases. The focused run below passed 104 tests.

```sh
uv run --locked pytest tests/test_diagnostic*.py -q --tb=no
```

Ruff, ty and both Pylint passes passed. The pinned duplication check passed
after extracting shared worker cleanup and outcome checks. CodeScene scored
both modules 10.00. Against `0675b29` the change uses 1,443 net code and
fixture lines and 52 documentation lines outside this plan. Requalify all nine
gates and both hosted checks on the integrated revision.

### Integrated mask qualification

At `2dc7dadab77bc3496cf78a9e5c13893f3546e63f` against `0675b29`, all nine local
gates passed with 564 tests. Hosted runs `52553897699` and `52553897683`
passed. CodeScene found no issues. The 104 focused cases and five mutation
controls above cover the completed text and serialized record. Formal review
and requalification on the landed parent remain outstanding.

### Qualification on the landed parent

PR #60 landed as `34b4eaa` on 1 January 2027, and this branch merged it at
`3df1b890` (tree `d5e4fd83e9f8f855ba2e8e5c24b5e29cf306314a`). The
implementation and its tests did not change. After `make fmt`, these local
gates passed on that tree: `check-fmt`, `lint`, `typecheck`, `test`,
`test-workflow-contracts`, `audit`, `markdownlint` and `nixie`. The suite
passed 589 tests, and lint passed 171 package boundary cases. CodeScene found
no issues against the landed parent. The audit excludes the unpublished local
package.

At `36e4aa6` the hosted tests[^5] and workflow validation[^6] also passed.

PR #61 then landed as `f4196bb`. Merging it changed no file under `khufu/` or
`tests/` that belongs to this task; only the developers' guide conflicted, and
both new sections are kept. All eight local gates passed on the merged tree
before publication, with the combined suite.

### Make diagnostic failures explicit on 2 January 2027

The saved Unit Architecture check failed on two visibility points and one
documentation point. CodeRabbit quoted its full text[^7] and confirmed that a
public logger factory is not required.

- `Diagnostics.available` exposes a failed setup immediately after
  construction, and later an observed worker failure or closure. Construction
  still does not raise, because a diagnostic failure must not replace a
  command's outcome.
- `publish_diagnostic` returns a `Publication` status in place of a boolean. It
  separates events that cannot be made safe from records that the sink refused.
  Interrupts still reach the caller.
- Redaction and JSON rendering stay together in
  `khufu/application/diagnostics.py`. They share one set of credential forms,
  and alias allocation and the final check of the rendered JSON both decide
  whether text is safe. Separating them would let a caller render a record
  without that final check. The module has 309 lines and one public function.

`tests/test_diagnostic_status.py` covers each failure and status. Callers on
later branches ignore the returned status, so none needs a behaviour change.
Allow 120 further net code and test lines for this amendment.

Revision `ecc757b5`, based on `f4196bb4`, passed all eight local gates with 638
tests. Hosted CI[^8] and Act Validation[^9] passed for the same revision, and
the local CodeScene comparison reported no issues. The change added 120 net
lines.

The review of `8cd0edc2`[^10] found that an interrupt during `close` left the
stream open and let a later `close` report success. `Diagnostics.close` now
closes the stream before the interrupt reaches the caller, and later calls
report the failure. `test_interrupted_close` failed for both interrupted steps
before the change. Allow 50 further net code and test lines for this repair.

Revision `bc49ad52` passed all eight local gates with 640 tests. Hosted CI[^11]
and Act Validation[^12] passed for the same revision, and the local CodeScene
comparison reported no issues. The repair added 40 net lines. The next commit
changes only this record.

[^1]: <https://github.com/leynos/khufu/actions/runs/52143715311>
[^2]: <https://github.com/leynos/khufu/actions/runs/52143715296>
[^3]: <https://github.com/leynos/khufu/actions/runs/52508572070>
[^4]: <https://github.com/leynos/khufu/actions/runs/52508571978>
[^5]: <https://github.com/leynos/khufu/actions/runs/53208025243>
[^6]: <https://github.com/leynos/khufu/actions/runs/53208025251>
[^7]: <https://github.com/leynos/khufu/pull/63#issuecomment-8296325117>
[^8]: <https://github.com/leynos/khufu/actions/runs/53233601618>
[^9]: <https://github.com/leynos/khufu/actions/runs/53233601622>
[^10]: <https://github.com/leynos/khufu/pull/63#pullrequestreview-6588484560>
[^11]: <https://github.com/leynos/khufu/actions/runs/53258461978>
[^12]: <https://github.com/leynos/khufu/actions/runs/53258461815>
