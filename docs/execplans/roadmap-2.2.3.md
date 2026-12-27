# 2.2.3. Submit jobs with scope-qualified idempotency

Status: APPROVED. This task makes a submission retry return the one durable job
for that request, including when two processes submit at once. Success is
observable when identical scoped submissions converge on one job, a changed
plan conflicts with exit code 5, and unrelated scopes remain independent.

## Scope and design traceability

Roadmap task 2.2.3 depends on 2.2.2. It requires scope-qualified idempotency.
Repeating a key with the same plan hash returns the same job. Reusing the key
with a different plan hash returns a conflict with exit code `5`.

Follow [Khufu design §11.2](../khufu-design.md#112-submission-and-idempotency)
and the durable ledger contract in §11.1. The developer guide's local ledger
contract states that a key is unique per environment and operation scope, and
must point to a job in that environment. Preserve that identity exactly:
`(environment_id, operation_scope, idempotency_key)`. Do not add plan hash to
the unique key. Read the frozen plan digest through the key's referenced job
and plan records on repeat submission.

Build on the domain state and ledger port from 2.2.1 and 2.2.2. The canonical
operation scope is an internal Khufu operation identity independent of consumer
name. Episodic and Ghillie may provide different actual inputs, but resolve to
the same canonical operation when they request the same operation. The pure
domain model decides whether a request matches an existing submission or
conflicts. It compares the digest already referenced by the job and plan
record. Do not copy a second plan digest into the idempotency record. The
application service verifies the manager precondition and environment identity
before any persistence call, then coordinates lookup, comparison, and
transactional creation. SQLite enforces the unique scoped identity. This task
adds internal persistence only. There is no public submission command or
external application entry point until 2.2.4 provides dispatch.

## Contract and invariants

- The idempotency identity is the tuple
  `(environment_id, operation_scope, idempotency_key)`.
- When no tuple exists and the verified manager precondition holds, the
  internal application operation creates one queued job and key association in
  one transaction. The digest is read through the job's referenced plan.
- When the tuple exists and its referenced plan digest matches, the internal
  operation returns the existing job identity and does not append another job
  or key record.
- When the tuple exists and its referenced plan digest differs, the internal
  operation returns the stable conflict error and exit code `5`, without
  changing ledger history.
- Two processes racing to create the same tuple converge on the row selected
  by the unique constraint. A losing insert rereads and applies the same digest
  comparison. Either digest may win when contenders differ, and the loser
  receives conflict `5`. A test-owned IPC barrier holds both processes before
  either reserves SQLite's writer. It verifies both are ready, releases both,
  and waits for both bounded results. Each round has a finite timeout and
  process cleanup.
- Identical key strings in different environments or operation scopes do not
  conflict and resolve to distinct jobs.
- The job and key mapping commit atomically. No worker starts from this task.
- The manager precondition is checked before persistence. A missing or
  mismatched manager causes no job/key writes.
- Busy timeout and uniqueness conflict map to distinct stable errors. A raw
  SQLite exception never becomes the public result.

The abstract model is a finite map from the scoped tuple to
`(job_id, plan_digest)`. Submission is a pure transition over this map. The
representation relation maps each entry to the ledger idempotency record and
its job reference. Prove by case analysis that an absent key adds exactly one
entry, a matching digest preserves the map and returns the mapped job, and a
mismatched digest preserves the map and returns conflict. Database uniqueness
establishes at most one row per tuple. A Hypothesis state machine tests these
cases and their sequences. Two-process SQLite tests exercise the representation
under concurrent creation. No formal solver is warranted for this finite map
and transactional adapter.

## Acceptance criteria

- Tests establish the exact three-part scope identity and verify same-key
  independence across different environments and operation scopes.
- Repeating a tuple with the same plan digest returns the same job ID and
  leaves job, key, and event counts unchanged.
- Repeating a tuple with a different digest returns the documented conflict
  code and exit code `5`, and leaves the complete ledger history unchanged.
- A two-process race test uses a Cuprum-controlled barrier so both processes
  owned IPC barrier before either process reserves SQLite's writer. Each
  bounded round confirms both processes are ready before release and waits for
  both to finish. Repeated matching-digest races produce exactly one key row
  and one job, and both callers return the same job ID. In different-digest
  races either digest may win. The other caller receives conflict `5` without
  an extra job.
- Tests inject a failure between job and key inserts and verify rollback from
  a reopened connection. They simulate a committed transaction with a lost
  reply, then repeat the same request and verify it returns the queued job
  without adding history.
- The application checks the manager precondition before any write. Negative
  tests prove absent or mismatched manager identity leaves the entire ledger
  history unchanged. Busy timeout and uniqueness conflict have distinct
  assertions and stable error codes.
- Hypothesis stateful tests generate submit, repeat, changed-digest, and
  cross-scope operations. After each rule, the abstract map equals the ledger
  records, and conflict cases preserve a before/after history snapshot.
  Coverage assertions require generated reachability of every job state class
  from 2.2.2, including all terminal states, without invoking worker dispatch.
- Episodic and Ghillie fixtures demonstrate distinct operation scopes using
  actual request inputs derived from their contracts. Their consumer-specific
  inputs map to the same canonical Khufu operation scope for equivalent
  operations. Evidence records exact consumer revisions and the Khufu
  candidate. An installed Khufu wheel, not an import from the source checkout,
  exercises the internal application operation and returns bounded
  contract-valid results. No public submission command exists before 2.2.4, and
  no application behaviour is routed through Khufu-specific orchestration.
- Reopening by job ID recovers the committed queued job after a lost reply.
  Hypothesis coverage assertions reach every job state class, including queued,
  running, interrupted, reconciling, and every terminal state, while preserving
  this task's no-dispatch boundary.
- No worker unit is created, spawned, or dispatched. That boundary belongs
  to 2.2.4.

## Non-goals

This task does not start or supervise workers, wait for a job, execute a plan,
run external effects, implement cancellation or recovery, or expose observer
commands. It does not change the ledger's scope identity or plan digest
representation. It does not implement a separate consumer adapter for Episodic
or Ghillie.

## Milestones

### M1. Map submission to the real ledger and pure state model

Confirm that the 2.2.1 ledger and 2.2.2 state model are present on this branch.
Inspect their actual types and port methods. Map environment identity,
operation scope, key, plan digest, and job ID onto the existing records. If the
predecessor lacks one of these fields or cannot atomically create the job/key
relationship, record the exact incompatibility and make a separately reviewable
predecessor correction. Do not invent a second storage mechanism. Specify the
pure submission result values for new job, existing job, and conflict before
changing implementation.

Acceptance: a table records each input, domain result, ledger read/write, and
observable exit code for the three cases, with no worker call.

### M2. Add sequential and stateful tests

Write tests first for first submission, exact replay, digest mismatch, scope
separation, and unchanged history after conflict. Add a Hypothesis state
machine whose model is the scoped tuple map and referenced job state. Use
generated environment and scope identities, keys, and plan digests. Assert
model/ledger equality after every action, count records to reject duplicate
writes, and use coverage assertions for every state class and terminal state
defined by 2.2.2.

Acceptance: negative controls prove the tests detect a key identity missing
environment scope, a changed digest incorrectly returning the prior job, and a
conflict that appends a row.

### M3. Add the Cuprum-controlled two-process race

Use a test-owned IPC barrier to coordinate two independent processes against
the same SQLite ledger before either reserves the writer. Require both ready
signals, release both, and wait with a bounded timeout for both completion
results. Check matching-digest convergence, either-winner different-digest
conflict, the unique constraint, rollback between job and key inserts, complete
history, replay after a simulated lost reply, and distinct busy versus
integrity errors. Repeat with independent scopes to show their identities do
not conflict.

Acceptance: every race round has exactly one durable winner per tuple and
returns deterministic results to both callers. If digests differ, either
process may win, but the loser always gets conflict `5` and no extra row.

### M4. Integrate real consumer identities and installed artefact

Derive actual request inputs from each Episodic and Ghillie contract fixture.
Verify equivalent operations resolve to the canonical Khufu operation scope
independent of consumer, while distinct environment identities remain separate.
Preserve each consumer's own contract tests. Build and install the candidate
wheel into an isolated CPython 3.14 environment, run the submission tests
there, and record wheel digest, consumer revisions, commands, results, and
teardown. Keep worker dispatch absent.

Acceptance: the installed artefact passes both consumer fixture witnesses,
returns stable conflict behaviour, and cannot start a job worker. Reopening
from the returned job ID recovers the committed queued state.

### M5. Run repository gates and document the contract

Update developer documentation for the internal idempotency persistence
contract, conflict result, and the fact that submission only commits a job. Do
not document a public submission command in this task. Run the complete
repository gates in sequence.

Acceptance: docs match the descriptor/schema surface and all gates pass.

## Exact validation commands

Run from the Khufu root in the locked CPython 3.14 environment. Capture each
command's output under `/tmp` and retain exit status.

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

Run the focused tests added during M2 and M3. These example paths can be
combined with existing ledger tests if that is the established layout.

```sh
uv run --locked pytest -q tests/test_submission_idempotency.py
uv run --locked pytest -q tests/test_submission_idempotency_hypothesis.py
uv run --locked pytest -q tests/test_submission_idempotency_race.py
```

For M4, use the exact wheel build and install commands established by the
repository packaging workflow. Record the wheel SHA-256, installed package
version, interpreter version, Episodic and Ghillie revision IDs, and test
assertions. A source checkout import does not satisfy this milestone.

## Failure handling and rollback

If the predecessor ledger port cannot represent the exact scoped tuple or
atomically associate it with the job, stop and document that concrete
dependency. Do not broaden the key scope or omit the plan digest comparison. If
a race yields a busy timeout, retry only within the configured bounded policy.
If the outcome remains unresolved, return the declared stable storage error and
preserve evidence for a later caller; never create a second job by guessing
that the first insert failed.

If a database uniqueness conflict occurs, reread the existing scoped row in a
new transaction and compare the plan digest. Treat only a matching digest as
successful replay. A different digest must return conflict `5`.

Rollback of this code change must preserve existing ledger rows and schema. Do
not delete jobs, keys, or events to recover a failed submission. Any schema
adjustment must be a reviewed forward migration with process-reopen evidence.

## Completion record

During implementation, update this plan with predecessor and candidate SHAs,
two-process race counts, Hypothesis coverage, conflict and unchanged-history
evidence, exact installed wheel digest, consumer revisions, gate results, and
remaining limitations. Keep credentials and unbounded logs out of the plan.
