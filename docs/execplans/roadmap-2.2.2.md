# 2.2.2. Implement pure job and step state machines

Status: APPROVED. This task defines which job and step transitions are legal
and how each external step is recorded across interruption. Success is
observable when generated event sequences cannot produce an illegal state, and
an independent reader can always find a durable intent for any effect that may
have started.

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
  persistence. In each case, a newly opened ledger connection observes the
  intent and a state requiring reconciliation where the result is uncertain.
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
