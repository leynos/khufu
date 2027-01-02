# 2.2.2. Implement pure job and step state machines

Status: Integrated with the candidate ledger. Formal review and qualification
after #71 lands remain open.

This task defines which job and step transitions are legal and how each
external step is recorded across interruption. Success is observable when
generated event sequences cannot produce an illegal state, and an independent
reader can always find a durable intent for any effect that may have started.

## Scope and design traceability

Roadmap task 2.2.2 depends on 2.2.1. It requires pure-domain job and step state
machines, durable intent before each effect, observed outcome after the effect,
and explicit retry and recovery classification. Its acceptance test uses
Hypothesis `RuleBasedStateMachine` to explore event sequences and show that no
sequence reaches an illegal transition or loses a recorded intent.

Follow [Khufu design §11.4](../khufu-design.md#114-job-state-machine) for the
job transitions and recovery guarantees. Follow §11.5 for cancellation
semantics and §11.3 for worker interruption context. The overall invariant
table in §15.1 includes property-based state-machine testing and fault
injection at intent, effect, and record boundaries.

Use the typed SQLite ledger and storage port from task 2.2.1. Keep state
values, transition rules, and retry/recovery classification in pure domain
code. The application service coordinates domain transitions with ledger
transactions. The SQLite adapter persists records. This task does not add
external effects, worker supervision, command descriptors, or a parallel
execution path.

## State and invariants

The job states and allowed transitions are the diagram in design §11.4.
Terminal states are `succeeded`, `failed`, `cancelled`, `timed_out`, and
`indeterminate`. `queued` can enter `running`, `cancelled`, or `interrupted`.
`running` can enter the four normal terminal states or `interrupted`.
`interrupted` enters `reconciling`, and `reconciling` enters `running`,
`failed`, or `indeterminate`. No transition leaves a terminal state.

Each executable step has a durable intent record before its effect begins. The
record carries the job and step identity, attempt identity, effect kind,
bounded redacted inputs or references, and the declared retry and recovery
classification. After the effect, the application records the observed outcome.
A persisted intent without an outcome cannot show whether the process stopped
before the effect or after the effect. Both cases require observation before
replay. The observer may find no effect and permit a classified retry, find the
completed effect and record its outcome, or find ambiguous state and resolve
the job as `indeterminate`. The model must never infer failure solely from a
missing client response and must not claim exactly-once execution.

Step attempt transitions are explicit and scoped to one attempt.

| Current step/attempt state | Event                    | Next state             | Rule                                                     |
| -------------------------- | ------------------------ | ---------------------- | -------------------------------------------------------- |
| `pending`                  | `record_intent`          | `intent_recorded`      | Persist intent before invoking effect callback.          |
| `intent_recorded`          | `effect_returned`        | `outcome_recorded`     | Persist observed result for the same attempt.            |
| `intent_recorded`          | `interrupted`            | `needs_reconciliation` | Effect may or may not have happened.                     |
| `outcome_recorded`         | `retry_classified`       | `pending`              | New attempt identity required and policy permits replay. |
| `needs_reconciliation`     | observer confirms absent | `pending`              | Only if declared recovery classification permits retry.  |
| `needs_reconciliation`     | observer confirms effect | `outcome_recorded`     | Persist observed external outcome against the intent.    |
| `needs_reconciliation`     | observer is ambiguous    | `indeterminate`        | Never replay an ambiguous effect automatically.          |
| any terminal attempt state | any event                | unchanged, rejected    | Do not mutate history or attempt identity.               |

State invariants:

- Every event is valid for the prior state and produces exactly one next
  state. Illegal transitions return a stable domain error and do not append an
  event.
- Every effect-capable step has an intent before the effect boundary. Any
  outcome refers to that intent and the same job, step, and attempt.
- Interruption after intent but before effect is indistinguishable in the
  ledger from interruption after effect but before outcome. Recovery observes
  external state in both cases before deciding whether retry is safe.
- Retry is allowed only when the step's explicit classification permits it.
  A non-replayable or unobservable effect can resolve to `indeterminate`.
- Domain transition functions are deterministic, do not access the filesystem
  or database, and do not call command or cluster adapters.
- A ledger transaction records the transition event and associated intent or
  outcome atomically. A process crash cannot make the job state advance while
  losing its corresponding event or required intent.

## Proof sketch

The abstract model is a job state, a finite sequence of step attempts, and an
append-only event sequence. The representation maps the current job state and
attempt records to 2.2.1 ledger rows. For each transition, prove by exhaustive
case analysis over the finite state enumerations that the transition table is
total on declared events and rejects every undeclared pair. Prove by induction
over generated events that each accepted state equals replay of the valid event
prefix, and that each recorded effect has a preceding intent with matching
identities. A persisted intent without outcome represents both pre-effect and
post-effect interruption and cannot distinguish between them. Reconciliation
applies the observer result to the same intent. An absent effect returns to
pending only when policy permits retry, a confirmed effect records the observed
outcome, and an ambiguous observation yields `indeterminate`.

Use Hypothesis `RuleBasedStateMachine` over the pure domain transition
function, with the ledger adapter in the loop as required by design §15.1. Add
crash-point integration cases around the transactional boundaries. These tests
establish the representation relation for the implemented state and storage
model. No formal solver is required for this finite Python state machine. Do
not use trusted assumptions or skip generated transitions to manufacture a
proof.

## Acceptance criteria

- The complete transition table matches Figure 3, including rejection of
  every unlisted transition and stability of terminal states.
- The Hypothesis state machine generates valid and invalid job and step
  events, checks the transition result and ledger state after each rule, and
  demonstrates that no accepted sequence loses an intent or event. For each
  generated illegal transition, compare complete persisted event history before
  and after and assert equality.
- Hypothesis coverage assertions prove execution of every rule category,
  including cancellation, timeout, interruption, each reconciliation result,
  permitted and refused retry, and terminal-state rejection.
- Tests inject interruption before effect, after effect, and before outcome
  persistence. A newly opened connection observes the committed intent. Once
  worker loss is established and interruption is recorded, a further
  independent reader must observe the need for reconciliation. A read alone
  cannot establish that the worker has stopped.
- Retry and recovery classification is required for each executable step.
  Tests show that a forbidden retry is rejected and an unsafe or unobservable
  effect becomes `indeterminate` rather than being replayed automatically.
- Event insertion and state update are atomic. A forced failure between the
  writes followed by process reopen shows the prior state and event history
  remain consistent.
- Domain tests prove transition functions have no adapter dependencies. The
  application service uses the storage port and preserves the 2.2.1 ledger
  schema and transaction contracts.

## Non-goals

This task does not implement job submission or scope-qualified idempotency
(2.2.3), systemd worker supervision (2.2.4), mutation locks or observer
commands (2.2.5), the TUI, Kubernetes reconciliation adapters, or a claim of
exactly-once effects. It defines and persists domain state and the evidence
needed by later recovery code.

## Milestones

### M1. Reconcile the actual ledger and define transition values

Apply the forward schema migration needed for typed job records only, then map
step attempts, intent and outcome observations, and retry/recovery
classification to that schema through the existing 2.2.1 storage port. Do not
add a second persistence path. Add a repository operation that reconstructs the
complete aggregate from a job ID after process restart. Define immutable domain
values, event types, the complete job and step-attempt transition tables, and
the retry/recovery enum values against §§11.3–11.5.

Acceptance: every diagram edge and each uncertain effect boundary has one
domain event and a compatible ledger representation. A reopened connection
reconstructs the same aggregate and event history from its job ID.

### M2. Add state-machine and crash-boundary tests

Write ordinary unit tests for every allowed and rejected transition. Add the
Hypothesis state machine with rules for enqueue, start, intent, outcome,
interrupt, all reconciliation results, cancel, timeout, retry, and terminal
completion. Use coverage assertions to require every rule category to run. For
invalid reachable transitions, assert the whole event history remains
unchanged. Add a test-only effect callback that reads the ledger through a
second connection at callback entry and asserts that the matching intent is
already committed. The callback then writes a durable side-effect marker in its
test fixture. Interrupt before and after that marker, reopen from job ID, and
exercise reconciliation against absent, present, and ambiguous observer results.

Acceptance: tests fail for a removed transition guard, an outcome without an
intent, a mismatched attempt identity, and a transaction that stores state
without its event. Required state-machine rule categories execute as proven by
coverage assertions and cannot be skipped.

### M3. Implement pure transitions and application coordination

Implement immutable domain state and pure transition functions. Add the
application service operations that transactionally store accepted events,
intents, and outcomes using the 2.2.1 port. Ensure rejected transitions have no
persistence effect. Keep production effect execution outside this task. Use the
test-only callback to prove the committed intent is visible at effect entry and
to persist a fixture side-effect marker between intent and outcome.

Acceptance: M2 tests pass, reconstruction by job ID survives process restart,
and the callback assertions prove intent commits before the effect callback can
run.

### M4. Verify integration and document recovery limits

Update the design or developer guide only where implementation reveals a
necessary clarification within the accepted contract. Document retry and
recovery classifications, uncertain boundaries, and the no-exactly-once
guarantee. Run the complete repository gates in sequence.

Acceptance: the state machine can be exercised against the SQLite adapter and
all records survive process reopen with valid event replay.

## Exact validation commands

Run from the Khufu repository root using the locked CPython 3.14 environment.
Capture command output under `/tmp` and retain each exit status.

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

Run the focused tests added by the implementation during M2 and M3. Paths below
name the expected test responsibilities and may be combined into the existing
2.2.1 module if that is the repository's established layout.

```sh
uv run --locked pytest -q tests/test_job_state_machine.py
uv run --locked pytest -q tests/test_step_intents.py
uv run --locked pytest -q tests/test_job_state_machine_hypothesis.py
```

No required property or crash-boundary test may be marked skipped. A test that
cannot access its declared SQLite fixture blocks acceptance.

## Failure handling and rollback

If the predecessor schema is absent or incompatible, record the missing columns
and relationships and stop this implementation until 2.2.1 is corrected. Do not
work around the mismatch with an in-memory production state store. If a
transaction or process interruption leaves an ambiguous external effect,
preserve the intent and classify the job for reconciliation. Never retry based
only on client-side failure or remove the intent to make the job look clean.

Rollback of a code change must preserve the ledger's prior schema and readable
event history. Do not delete persisted jobs or rewrite their states during a
code rollback. If a schema change becomes necessary, route it through a
separate reviewed migration and prove reopen behaviour against the prior schema.

## Completion record

Update this plan during implementation with the predecessor's exact revision,
the transition table and schema mapping, commands and exit statuses, test
counts, crash points exercised, and unresolved limitations. Keep secrets and
unbounded logs out of the plan.

### M1 reconciliation on 27 December 2026

The base at `24c1ce9` exposes ordered events but cannot yet reconstruct a
classification or a job state. CodeGraph found no job or step reducer. Version
2 adds an ordered typed job history. Job rows start queued. The current state
is the fold of its accepted history, so a separate mutable state column cannot
drift. A step event writes the version 1 fingerprint and the version 2 history
in one writer transaction. The new reader refuses unclassified version 1
effects for replay and preserves their original evidence. The additive
migration retains all version 1 tables. Code rollback must keep the version 2
reader because the old reader rejects newer schemas.

A step starts a fresh attempt with explicit effect, observer, retry and
recovery declarations and an immutable input reference. An outcome binds the
step, attempt and evidence. A failed observed effect requires explicit retry
authorization. An absent observation only releases a new attempt when the
policy permits it. Ambiguity ends the job as indeterminate.

### M2–M4 evidence on 27 December 2026

The original diagram test failed at collection because the domain module was
absent. The integrated focused run now passes all 120 cases, including all 81
job-state pairs grouped by source, the generated SQLite state machine,
deterministic coverage of each rule category, the behavioural migration
scenario and the import-boundary suite.

```sh
uv run --locked pytest -q tests/test_job*.py tests/test_step_intents.py \
  tests/test_ledger_schema.py tests/test_import_boundaries*.py
CI=true PYTEST_XDIST_AUTO_NUM_WORKERS=2 \
  uv run --locked --with slipcover==1.1.0 --with coverage \
  python -m slipcover --branch --xml --out build/ledger-coverage.xml \
  -m pytest -v -n auto tests/test_job*.py tests/test_step_intents.py tests/test_ledger_schema.py
```

Both commands exited zero. The instrumented subset passed 36 cases. A
Cuprum-launched interpreter stopped before the effect, after writing its
marker, or after inserting the outcome fingerprint but before writing the
history row. Exit codes 21, 22 and 23 distinguished these points. Each reopened
database contained the preceding intent alone. An independent reader verified
the intent before writing either marker.

Four in-memory mutations produced the expected failures. Adding a terminal
restart edge broke the diagram assertion. Accepting an outcome without an
intent and accepting a stale attempt each defeated a separate required refusal.
Dropping the history write broke all four terminal rule witnesses at their
history equality check. The mutations were discarded.

The migration test verifies rollback to populated version 1 after an invalid
index statement and confirms that the job remains readable after upgrade. Eager
preparation of initial DDL once consumed the fault fixture before it could
execute. Lazy iteration restored the intended mid-transaction failure. Hosted
checks passed on the integration below. Formal review remains open. No worker
or application deployment is claimed by this local storage and state-machine
increment.

### Integrated initializer race and coverage

Integration with `990d3b7eed3af0c6951e3e0decfde53561c8ff92` exposed a stale
one-argument test hook. The isolated test failed with a signature mismatch. The
hook now passes the actual schema extension to the verifier. It still commits
the competing initializer and checks that the delayed opener sees its row. Both
schema and step test modules passed together, 30 tests in all.

The full instrumented baseline covered 4450 of 4590 repository lines. New tests
exercise refusal of unpaired history writes, missing and cross-typed policies,
out-of-order observations, conflicting outcomes and unresolved sibling
attempts. The focused SlipCover command above with output `build/job-race.xml`
passed 49 tests and exercised eleven previously missed production lines.
Replacing the two changed test modules in `build/ledger-coverage-full.xml` and
counting the newly exercised production lines projects 4523 of 4646 lines
(97.35%). This estimate requires a full instrumented rerun for confirmation. No
coverage exclusions changed.

With parent `59f8c60b16742082bc337aee99bcbfb4f2ed28eb`, both the normal and
instrumented suites passed all 546 tests on ext4. The full run measured 4,750
of 4,882 lines (97.30%) excluding the virtual environment. Formatting, type
checks, lint, workflow contracts, audit and Mermaid checks passed. Markdown
lint found a double blank line, corrected in this revision.

### Assessment 8123151166 and independent transition evidence

PR #74 at `9e1870a73a09bdc25eb525ed2fceb40e45d6948e` passed hosted runs
[52125426209](https://github.com/leynos/khufu/actions/runs/52125426209) and
[52125426277](https://github.com/leynos/khufu/actions/runs/52125426277). The
546-test integrated results above precede this review repair.

Four direct port cases initially accepted mismatched evidence (pytest exit 1).
The adapter now validates the event digest, step and expected kind within the
writer transaction, after establishing step ownership. Six cases cover both
actions against another job, a sibling step and a swapped kind. Reopening must
retain unclassified evidence and refuse replay for its original owner.

The single-step oracle in `tests/job_oracle.py` uses the attempt table above
and Figure 3. It reads immutable values without invoking the production
transition, latest-attempt or permission helpers. Twenty groups compare 2,160
step proposals across states, phases, policies, identities and outcomes.
Separate sibling tests retain multi-step coverage. Every Hypothesis example
starts with a generated permutation of terminal and reconciliation paths, using
a generated fresh identity and an independent SQLite ledger per path. The
machine checks the observed categories before exploring arbitrary histories. No
random frequency threshold substitutes for a required category.

A process-local mutation refusing every retry raised an unexpected transition
error. Suppressing cancellation triggered the category assertion. The M2–M4
focused command with `--tb=short` passed 151 tests (exit 0). The two-worker
SlipCover command with `-q` and output `build/job-review.xml` passed 67 tests
(exit 0). The history adapter, transition module and reference model each
covered every measured line and branch.

Reopening a job still cannot establish worker loss. A supervisor must establish
interruption and require observation before any replay.

### Corrected version 1 integration

Merged the version 1 work from `3bddabbfea36f2f28d8f3192e1609b241ced63dd` into
the review repair. The port retains both step and artefact enumeration and
classified history. The first independent declaration check rejected the
version 2 history table (exit 1). Its job, step and event digests are bounded
through foreign keys. A separate declaration allowlist now checks the optional
fields, strict typing, widths and the three referenced tables. The version 1
checks continue to apply unchanged to all eight parent tables.

The following focused run passed 176 tests (exit 0).

```sh
uv run --locked pytest -q tests/test_job*.py tests/test_step_intents.py \
  tests/test_ledger*.py tests/test_import_boundaries*.py --tb=short
```

A separate source compatibility probe ran two isolated CPython interpreters
against one private temporary directory. The clean parent checkout wrote a
version 1 job and two environment-specific references to shared content. The
integrated checkout migrated to version 2, read back each scoped identity and
the job, and confirmed an empty history (exit 0). The temporary directory was
removed. Repeat all integrated gates before publication.

### Assessment 8123621749 and attempt identity

PR #74 at `e4dab8efceac3b82c6cceb0fc730908219c2ebf7` passed 578 local tests.
The hosted
[Act validation](https://github.com/leynos/khufu/actions/runs/52127762304) and
[CI](https://github.com/leynos/khufu/actions/runs/52127762319) both succeeded
on that exact head. The earlier runs 52125426209 and 52125426277 belong to
`9e1870a`. These results precede the attempt identity repair.

After integration with `a56a877d332cb5a30b1766c2915c1ce1dba2cbf8`, two
same-step, same-kind cases reproduced incorrect classification of another
attempt. Both injected migration failures also reported version 1 instead of
version 2. The focused run failed four of ten cases (exit 1). The service and
adapter now use one pure event constructor. An independent assertion pins both
fingerprints to the original byte layout. For unrelated steps and swapped kinds
the tests preserve a valid fingerprint so that the row association check must
still reject the substitution.

The migration transaction now reports the target schema version on both initial
creation and upgrade failure. All ten cases passed (exit 0). Replacing the
fingerprint check with unconditional acceptance in an isolated process failed
both wrong-attempt cases while preserving the other six refusals (pytest exit
1). The corrected version 1 integration command above passed 181 tests (exit
0). All seven edited Python files scored 10.00 in CodeScene. Repeat the
integrated gates and hosted checks before recording completion in the roadmap.

### Integrated candidate and assessment 8123859278

The following local commands each exited 0 for
`ab19a2281014d96c9530e23edc4d9f792b7e5413`, in order.

- `make fmt`
- `make check-fmt`
- `make typecheck`
- `make lint`
- `make test` (601 tests)
- `make test-workflow-contracts`
- `make audit`
- `make markdownlint`
- `make nixie`

Both [Act validation](https://github.com/leynos/khufu/actions/runs/52130031722)
and [CI](https://github.com/leynos/khufu/actions/runs/52130031732) passed on
this revision. The hosted coverage job reported 97.43%. This evidence precedes
the additional tests and documentation requested by review.

Fresh readers now check both sides of recording interruption in all three
process-exit tests. The known process exit justifies recording interruption
explicitly. A first read still observes the running job and durable intent.
After recording interruption a second reader must recover an attempt needing
reconciliation. Future supervision must supply equivalent worker-loss evidence.

Four separate mutations of `Attempt.permits` ignored a replacement effect,
observer, retry policy or recovery policy. All four failed the corresponding
substitution check (pytest exit 1). The independent oracle, pure transition and
durable service now check each refusal, unchanged history and subsequent
acceptance of the fresh identity alone.

The read tests verify unchanged SQLite change counts, no open transaction and
only SELECT statements while replaying and refusing unknown jobs. A mutation
reserving the writer during replay failed the trace check (exit 1). Denying a
real history read through SQLite's authorizer exercises the ledger error
boundary and a successful reopen. The following focused run passed 187 tests
(exit 0).

```sh
uv run --locked pytest -q tests/test_job*.py tests/test_step_intents.py \
  tests/test_ledger*.py tests/test_import_boundaries*.py --tb=short
```

All nine local gates passed on the review repair, including 607 tests and five
snapshots. The state machine and durable history checks satisfy 2.2.2. The
predecessor and this change still require review before landing.

### Integration with the independent ledger reader

Merged the changes from `40de32ff6f52642063349fc7dae58ea21d760fea` into
`7bdadc442ff30f84236fe939441001c30784c002`. The reader verifies both version 2
history declarations and a WAL database without attempting migration. The read
port exposes history and the combined port alone can record a change. Recovery
accepts a read port. Advancing a job still validates and records its change
within the reserved writer transaction. Both migration failure and contention
identify version 2.

The first focused authorizer test exposed a raw SQLite exception (exit 1). The
history query now translates that failure before leaving the reader. The test
requires the bounded diagnosis inside the read-only context. A version 1
database and a version 2 database missing the history index both remained
byte-for-byte unchanged on refused reads. The migration test then used a writer
to upgrade the version 1 graph and recover the original job.

The following focused run passed 204 tests (exit 0). Ruff, ty, DF12, Pylint,
Skylos, Vulture and Nose checks passed during integration. Hosted runs
52131781138 and 52131781226 passed for `7bdadc4`. Integrating `40de32f` then
passed all nine local gates with 624 tests and five snapshots. Logs are in
`/tmp/<target>-khufu-pr60-22-2-sqlite-repair.out`. Hosted checks for that
integration are separate.

```sh
uv run --locked pytest -q tests/test_job*.py tests/test_step_intents.py \
  tests/test_ledger*.py tests/test_import_boundaries*.py --tb=short
```

### Integration with the WAL setup and exception repair

The staged integration of `a9e5b4af1886d112d432e98bdfb0d93064eb1518` and
`e0a6e8ed450536c724e874d1e1f9e3dde4e43679` verifies foreign keys on both
connection types. A blocked WAL switch reports `ledger busy`. A blocked
migration reports `ledger migration v2 busy`. Both preserve journal mode and
version. The version 2 migration and the job history writer now translate only
their own SQLite failures. A caller's SQLite exception retains its identity and
rolls back pending work.

The combined adapter exceeded the file limit. Moving typed queries into
`ledger_reader.SQLiteReader` keeps the writer and connection module at 244
lines and the reader at 176 lines. Both history and record queries use the
adapter's checked reference decoder. No schema or port changes were needed.

A new test writes history for a valid job followed by an absent job. It
requires rollback of the first write, a bounded failure and a successful retry
observed from a fresh reader. Removing the history writer's exception
translation in memory exposed a raw foreign-key failure and failed this test
(pytest exit 1). The focused command above passed 216 tests (exit 0). Ruff, ty,
Pylint, DF12, interrogate, Skylos, Vulture and Nose passed. CodeScene scored
all six checked Python modules 10.00.

The staged repair on `a9e5b4a+e0a6e8e` passed all nine local gates, including
636 tests. Hosted checks and review remain separate.

### Pre-merge documentation and observability review

Assessment `8125019674` identified two warnings on `e4a9dff`. The developer
guide and design §11.4 now name the pure transition relation and version 2
history adapter. The guide includes an independent read-only diagnostic query.

The ledger is the durable observation boundary for this service. A committed
change is observable after the writer transaction. The attempt phase
`needs_reconciliation` is derived during replay. Replaying a historical change
does not establish that it just happened. Emitting a new transition on every
`recover` would duplicate events, including when `advance` replays history
before a write that later rolls back. A refused operation returns a bounded
error to its caller and leaves no transition in the ledger.

This branch lacks the pre-handler redaction and shutdown adapter from 1.3.3.
Keep supplementary diagnostics behind that adapter when integrated. Only a
successful commit can justify a new transition notification. Classify failures
at the calling boundary without raw exceptions, effect inputs or evidence. No
live alert, handler delivery or metrics are claimed here. The ledger query
remains usable without an active worker or a logging handler.

Executed the exact guide example against a private version 2 database after
each of five commits. A running job and a new intent produced no attention
entries. Interruption and reconciliation identified the original step and
attempt with phase `needs_reconciliation`. An ambiguous observation produced
the terminal job and step classification `indeterminate`. Each result matched
the expected state and the exact list of identity and phase tuples. The
following command passed 34 tests.

```sh
uv run --locked pytest -q tests/test_job_queries.py tests/test_step_intents.py
```

### Local verification on the updated stack

The candidate at `141b749` with predecessor `084bfe9` passed all nine local
Make gates, including 672 tests. The audit excluded the unpublished local
package.

### PR 74 inline review 5067633229

At `6de764001bab4eab0bd629568cc38ee25dd6d4e5`, the legacy event check
referenced an outer job column. SQLite reported a correlated scalar subquery.
While replaying a job the check rescanned its evidence for every returned
change, prolonging the writer reservation held by `advance`.

Bind one job identity at both occurrences of `?1`. The legacy check then
depends only on the supplied identity. The ordered history, missing-job check
and legacy refusal still use one statement and one snapshot. SQLite reported a
scalar subquery without correlation. A second job's unclassified event blocked
only that job.

The regression measures SQLite progress callbacks every 100 virtual machine
instructions. It excludes fixture setup, checks every returned change and
requires one traced statement. At 16 and 64 attempts the original query used
167 and 2,448 callbacks. It failed the growth bound (pytest exit 1). The
corrected query used 14 and 55 callbacks. Separate local probes at 256 and
1,000 attempts used 220 and 860 callbacks. These counts describe the local
SQLite build. The test allows less than eightfold growth for four times the
attempts, without relying on elapsed time or exact query-plan text.

```sh
uv run --locked pytest -q tests/test_job_queries.py::test_history_growth --tb=short
uv run --locked pytest -q tests/test_job*.py tests/test_step_intents.py \
  tests/test_ledger*.py tests/test_import_boundaries*.py --tb=short
```

All 218 focused cases passed after repair (exit 0). The integrated results
below include this change.

### Integration with the indexed version 1 predecessor

Integrated `d7d31c9146ec04a9878c907ead0fecd7c44f16e4` into
`1e58e73c2a97887c9b717b51d56e1666cdb930a2`. Both versions 1 and 2 require
`artefacts_by_event(event,digest)`. Only a new database creates that index. A
version 1 upgrade verifies it before adding history. Readers and writers reject
an incomplete predecessor. Version 2 remains the transaction target even when
the version 1 index fails during initial creation.

Omitting bootstrap index creation failed four artefact tests (exit 1).
Restoring it passed all 224 focused tests with the preceding job, ledger, step
intent and import boundary command. Weave flagged the repeated schema refusal
assertion. It separately protects a missing version 1 artefact index and a
missing version 2 history index. Focused Ruff, ty, DF12, Pylint and Nose
passed. CodeScene checked 18 files against `d7d31c9` without findings.

The leased `upgrade74.py` probe used two isolated CPython 3.14.7 processes. The
first attempt correctly refused an inherited setgid directory. Set the new
temporary parent to exactly 0700 with `os.chmod` and repeat in a fresh
directory. The exported predecessor wrote a job and two event references to one
digest. Package tree `a9a44f562d04952d9585208beaf4eb761087af95` upgraded that
same database. Both read-only connections returned the original job and the two
separate references. Raw SQLite checks confirmed versions 1 then 2 and the
exact index column order. Both processes exited zero and the probe directories
were removed. See the integrated results below.

### Integrated gate results on 27 December 2026

PR #74 head `1902b71b3b2338d5dc040275bbb46b165bd8b6a8` integrates
`d7d31c9146ec04a9878c907ead0fecd7c44f16e4`. Its local gate tree is
`b177b93b7525a681071919f3f5678828b5bbb384`. The logs are in
`/tmp/<target>-khufu-pr76-roadmap-2.2.2-b177b93.out`.

All nine commands exited zero in sequence.

```sh
make fmt
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=1
make test-workflow-contracts
make audit
make markdownlint
make nixie
```

Pytest passed 708 tests in 41.08 seconds and five snapshots. The audit excluded
the unpublished local package `khufu-cli` 0.1.0.

[CI](https://github.com/leynos/khufu/actions/runs/52150213799) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52150213724)
passed on merge `09ac61ecd91ce2e4afe2cc00fca8b8077a18cd3f` against that same
predecessor, with 708 tests and 84 workflow cases across both runs. This
completes local M4 validation. Verify the actual landing candidate after formal
review.

### Lifecycle observation at the caller boundary

The developer documentation check accepted the guide at
`11f39d223c49a4fa734d5de91efe4755a626a594`. The observability warning in
[PR #74](https://github.com/leynos/khufu/pull/74#issuecomment-8123041052)
identifies a real limit. Only committed history and read-only queries are
available here. Neither `advance` nor `recover` emits telemetry. Defer
lifecycle reporting to the submission and supervision boundaries described in
[the developer guide](../developers-guide.md#observing-committed-job-changes).

Task 2.2.3 owns the atomic creation of the queued job and scoped association.
Check that a lost reply and matching retry yield one job, while a conflicting
plan leaves history unchanged. Task 2.2.4 owns reconciliation of the committed
attempt with the verified systemd invocation after a lost start reply. Report
only committed transitions. Recovery must never replay notifications. Classify
refusals separately at the caller without exception text or payloads. Test
interruption after commit with no notification by reopening the ledger and
checking the recovered job and attempt phase. These are integration criteria.
This task introduces no notification delivery guarantee or logging adapter.

[CI](https://github.com/leynos/khufu/actions/runs/52151499638) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52151499720)
passed on merge `7d5ce1156e2e7bc4d26445e285badfe9ddf8696e` of that head into
`d7d31c9146ec04a9878c907ead0fecd7c44f16e4`. Both ran 708 tests and five
snapshots. Refresh review and checks for the documentation change.

### Integrate the reviewed ledger

Merge #71 at `a4722ef` into `86f5769`. The zero-context patch for `khufu` and
`tests` kept stable ID `3d65d8e09577fb0721680d807bb4aa46967f60fd` across the
merge. Repeat the nine gates including the generated transitions and
interrupted-step cases. Keep 2.2.2 open until the landed ledger has passed
qualification.

All nine local gates passed for the integration published as `fc477fc`,
including 976 tests and five snapshots. Both hosted workflows passed and
CodeScene reported no issues in the delta. These results cover the open
predecessor at `a4722ef`. Repeat qualification on its landed revision.

The parent advanced to `750e9aa` with generated transaction histories and
directory checks. Merge its two test changes and plan update into `cdecc34`.
The package tree remains unchanged. Repeat all nine gates to check the
generated histories against version 2 as well as their original schema.

The combined tree `8643404d` passed all nine gates with 981 tests and five
snapshots. The parent remains open.

### Concurrent creation integration

Integrate the reviewed first-open repair from #71 at `c2c8ffd`. The automatic
merge produced tree `d621fae6` before this note. Confirm schema version 2
retains the losing writer diagnostic and untouched winner in both collision
windows. Repeat all nine gates. If the schema changes the outcome, withhold
publication until the existing assertions pass.

### Integrated candidate verification

The following sequential commands each exited 0 on the candidate with index tree
`9fc45b1f93a3c4276ed17d99f61d9ed0f980ef3b`. The test suite passed 986 cases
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
`5a846bf7dad62c67b5ee2225067024d9404a206e` at
`9563e3a5810c2d33b10fb4a3f7e8ccf35dec76d3`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52563822434) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52563822469)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.

### Review follow-up on schema and writer races

[Review 6548494491](https://github.com/leynos/khufu/pull/74#pullrequestreview-6548494491)
identified a race between reading the schema version and its declarations.
With autocommit, migration can commit between the two statements. Both writer
preflight and read-only verification need one committed snapshot. Preserve the
recheck inside the existing immediate writer transaction. Acquire and release
only a locally owned read snapshot. Never commit or roll back a caller's
transaction. In rollback journal mode a conflicting commit may return busy.
Document that outcome and preserve the existing diagnostic contract. Do not
change the schema, migration policy or job API.

- [x] Force a second connection to migrate between reads in WAL mode.
  Demonstrate the old erroneous refusal before fixing verification. Exercise
  reader and writer paths, busy handling and transaction cleanup.
- [x] Seed an independent version 1 job with step, event and artefact. Check
  their original references after migration, unavailable job history and the
  queued control. Verify that dropping evidence breaks the test.
- [x] Interleave two writers so the competing transition commits before
  writer reservation. Require fresh validation inside the transaction,
  rejection of the stale transition and exact reopened history. Move recovery
  outside the transaction in an isolated control and require this test to fail.
  Replace the maximum identity assertion on cleared model state with an
  observation of persisted job behaviour.
- [x] Run targeted tests, restore controls and repeat all nine gates above.
  Refresh the PR evidence and request reassessment. Revert this increment if it
  alters migration data or caller transaction ownership.

```sh
uv run --locked pytest -q tests/test_job_migration.py tests/test_job_state_machine_hypothesis.py
uv run --locked pytest -q -k 'ledger or job or migration'
```

Review requires a deterministic schedule, with no sleeps. Prove the competing
migration actually commits during verification. A reader retaining version 1
must report unsupported settings and succeed on a fresh open. A mixed schema
diagnostic is incorrect. Release the local read transaction before changing
journal mode. Check uncommitted sentinel data after both successful and failed
verification inside a borrowed transaction. Distinguish the existing file
creation collision tests from the new two-writer history test in PR evidence.

### Review follow-up evidence

On `dbc8983`, running the migration module with the new controls exited 1. Both
openers reported `unsupported ledger schema` after a competing migration. The
schedule uses a SQLite trace callback before the declarations query. A third
connection verifies that the rival committed version 2 before that query
proceeds. After the repair the reader retains version 1 and reports
`unsupported ledger settings`. The writer rechecks under its existing lock. A
fresh reader sees the preserved version 2 data.

On Python tree `85d25b1b95a02e818b0697366e4fdc90aab55fe5` the two commands
above passed 10 and 139 tests respectively with one worker. Scoped Ruff, ty,
Pylint, DF12, Nose and CodeScene checks passed.

All six controls in a disposable export exited 1. Removing the read snapshot
broke both openers. Rolling back a borrowed transaction lost caller state.
Deleting legacy events or artefacts broke their separate reference checks.
Moving recovery before reservation admitted a repeated running edge.
Substituting identity 254 for 255 broke the reopened retry assertion. The
two-writer test races one job in an initialized ledger. The predecessor's
file-creation collision tests exercise a different boundary.

Tree `629b978e192835940dacf7f72adcf85e90034e65` produced wheel SHA-256
`e22c1307da655dcc3db9d670f16ae854b59338056c5f4d9672408e0af8578ea3`. All 35
package members matched. Eight migration and two state machine cases passed
outside the checkout on installed CPython 3.14.7. Receipt SHA-256
`8b447562445dbb03a62a77670a86cbc7f0513cc448249e2540c1cd3aaf9a5f1b`.

Eight gates passed. The full suite passed 991 cases and failed the ledger order
property. Its first run took 318.03 ms against the 200 ms deadline. Repeat that
property separately and repeat the suite without relaxing deadlines. Keep the
failed attempt in the record.

### Snapshot and writer verification

The following sequential commands each exited 0 on the candidate with index tree
`b512348a702ff477783d0e16f5e4abfe9f0a02c9`. The test suite passed 992 cases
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
`08901dafb1f35da1c9011c666b8e9e4aa68f9d55` at
`bd0f4bac2f5ec98c25e46db744af966a112d586f`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52576666137) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52576666077)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.

An automation wake interrupted lint. Verification resumed at lint and repeated
the first three commands to retain their exit statuses. The index tree remained
unchanged. Both inline review findings were confirmed resolved on the
implementation commit.

[Reassessment of the repair](https://github.com/leynos/khufu/pull/74#issuecomment-8194458841)
found no remaining implementation defect in the inspected paths. The follow-up
checklist now records the completed gates. Formal review and qualification
after the predecessor lands remain open.

### Transition check at the writer port

The formal review of `a882208f096f9bb3cce73331f6cff2fb15c6e582` approved the
change with one warning. `Ledger.record` checked the step and event but not the
transition, although its documentation said that it did. A direct caller could
store an outcome without an intent, after which `recover` failed for that job.

Five new cases in `tests/test_job_write_boundary.py` failed before the repair.
The adapter now replays the stored history and applies the domain relation in
the same transaction before each insert. `recover` and the adapter share
`khufu.domain.job_transitions.replay`. The application service keeps its own
check so that an illegal change never reaches the event insert. Tests that
batch changes in one transaction still call the port, which is now a guarded
write path.
