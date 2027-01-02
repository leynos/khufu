# 2.2.3. Submit jobs with scope-qualified idempotency

Status: Integrated the open transition branch. Qualification after #74 lands
remains pending.

This task makes a submission retry return the one durable job for that request,
including when two processes submit at once. Success is observable when
identical scoped submissions converge on one job, a changed plan conflicts with
exit code 5, and unrelated scopes remain independent.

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
- A two-process race test uses a Cuprum-controlled barrier to hold both
  processes before either process reserves SQLite's writer. Each bounded round
  confirms both processes are ready before release and waits for both to
  finish. Repeated matching-digest races produce exactly one key row and one
  job, and both callers return the same job ID. In different-digest races
  either digest may win. The other caller receives conflict `5` without an
  extra job.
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

### M1 reconciliation on 27 December 2026

At predecessor `9e1870a` the version 2 storage port exposes transactions,
lookup by composite primary key and typed inserts. Its idempotency relation
already references the job in the same environment. No schema change is needed.
The requested scope uses the descriptor's canonical command path. The
application compares trusted manager evidence to the expected user and
environment before the first port call. Systemd discovery and dispatch are
separate work under 2.2.4.

| Input after manager check                        | Pure decision | Transaction            | Exit |
| ------------------------------------------------ | ------------- | ---------------------- | ---- |
| New scoped key and registered frozen plan        | Create        | Insert job and mapping | 0    |
| Existing scoped key and matching referenced plan | Replay        | Read key, job and plan | 0    |
| Existing scoped key and different digest         | Conflict      | Read key, job and plan | 5    |

The outcome is an internal receipt with a typed job identity or a bounded
failure. Serialize the receipt as an accepted acknowledgement. A replay says
nothing about completion. The writer reserves SQLite before lookup. Decode
unique collisions separately and re-read once after rollback. Return a storage
error if no winner exists. Busy and other failures never count as a successful
replay.

### M2 and M3 evidence on 27 December 2026

The state machine compares the persisted map and recovered states after every
rule. It runs up to 15 examples of eight steps. The initial separate state
coverage test was superseded by the generated histories below. The independent
database reader observed no extra job after a failed mapping insert. Reopening
after losing a receipt preserved the job and complete history. The behaviour
scenario repeats this through a fresh connection. Each run of the race suite
used three matching rounds, three different-plan rounds and one
independent-operation round. Both interpreters signalled readiness in every
round. All seven rounds converged.

An initial control patched a different module from the one pytest collected.
Calling the test functions directly with fresh directories and in-memory
patches then demonstrated all three failures at the intended assertions.
Forcing requests into one environment triggered `Distinct identities merged`.
Forcing replay on any existing plan triggered `Changed digest was accepted`.
Inserting a new environment on conflict triggered
`Replay or conflict mutated history`. No patch persisted.

The following focused run passed 149 tests with one SlipCover assertion rewrite
warning. The only missed statements in the two submission modules were imports
guarded by `TYPE_CHECKING`.

```sh
CI=true PYTEST_XDIST_AUTO_NUM_WORKERS=2 uv run --locked --with slipcover==1.1.0 --with coverage \
  python -m slipcover --branch --xml --out build/submission-coverage.xml -m pytest -v -n auto \
  tests/test_submission*.py tests/test_ledger*.py tests/test_import_boundaries*.py
```

### M4 installed evidence on 27 December 2026

The candidate was the implementation over `439f08f`, before its first commit.
The runtime source checksum below was
`cf11d2f1c353e5e4b9ebdce07271a6ab814df804592d5c7ab2a57efcc836717d`. The
installed `khufu-cli` 0.1.0 wheel on CPython 3.14.7 had SHA-256
`80732456b671ce7122203103bdb7e6892e7f53d24748cf3adbda4eefe7dd39d5`. Set `ep` and
`ghillie` to the clean archives of Episodic
`93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` and Ghillie
`bbdfa6177783d620ec905c1f3171669bdb07c6a1` respectively.

```sh
sha256sum khufu/{adapters/ledger,application/submission,domain/{ledger,submission}}.py | sha256sum
set -eo pipefail; b=build/submission-wheel
uv build --wheel --out-dir "$b"
sha256sum "$b"/*.whl
uv venv --clear --python 3.14 "$b/.venv"
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$b/.venv/bin/python" "$b"/*.whl
build/submission-wheel/.venv/bin/python -I - "$ep" "$ghillie" <<'PY'
import dataclasses, json, shutil, sys, tempfile
from pathlib import Path
from khufu.cli.descriptors import COMMANDS
from khufu.adapters.contract import Checkout
from khufu.application.contract import discover
from khufu.adapters.ledger import ledger, read_ledger
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.application.submission import submit
from khufu.cli.submission import acknowledgement, failure
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Plan
from khufu.domain.submission import Manager, Receipt, Refusal, Request
from khufu.schemas.envelope import Exit, Failure, encode

assert Path(sys.prefix) in Path(submit.__code__.co_filename).parents
jobs = set()
with tempfile.TemporaryDirectory() as td:
    state = Path(td)/"state"
    for src, app, secret, name, check in (
        (sys.argv[1],"episodic","existingSecretName","DATABASE_URL","series-profile-create-read"),
        (sys.argv[2],"ghillie","secrets.existingSecretName","GHILLIE_DATABASE_URL","deterministic-report"),
    ):
        root = shutil.copytree(src,Path(td)/app,symlinks=True)
        raw = Path(f"tests/fixtures/contracts/{app}.toml").read_bytes()
        (root/".khufu.toml").write_bytes(raw)
        model = discover(Checkout(root))
        assert model.application == app and model.chart.bindings.application_secret == secret
        assert model.environment[0].name == name and model.checks.functional == (check,)
        env = Digest.of(model.chart.path.encode())
        owner = Manager(env,1000)
        paths = {item.path for item in COMMANDS if item.submits}
        assert model.chart.values and model.chart.bindings.application_secret
        frozen = Plan(Digest.of(raw),env)
        with ledger(state) as store:
            append(store,Environment(env),frozen)
        for operation in (("environment","create"),("run","create")):
            assert operation in paths
            command = ".".join(operation)
            req = Request(frozen,operation,Digest.of(b"smoke"))
            assert req.scope == Digest.of(command.encode())
            with ledger(state) as store:
                receipt = submit(store,req,owner,owner)
                assert isinstance(receipt,Receipt) and receipt.created
                jobs.add(receipt.job.job)
            with ledger(state) as reader:
                replay = submit(reader,req,owner,owner)
                assert replay == Receipt(receipt.job,created=False)
                assert recover(reader,replay.job.job).state is State.QUEUED
                changed = dataclasses.replace(req,plan=Plan(Digest.of(b"changed"),env))
                reason = submit(reader,changed,owner,owner)
                assert reason is Refusal.IDEMPOTENCY_CONFLICT
                refusal = failure(reason)
                assert isinstance(refusal,Failure) and refusal.exit is Exit.CONFLICT
                assert refusal.code == "IDEMPOTENCY_CONFLICT"
                for value in (acknowledgement(receipt),acknowledgement(replay),refusal):
                    doc = encode(value,command=command,request_id="probe")
                    assert len(doc) <= 65536
                    print(app,command,len(doc),json.loads(doc)["status"])
    assert len(jobs)==4
    with read_ledger(state) as observer:
        assert all(recover(observer,job).state is State.QUEUED for job in jobs)
assert not Path(td).exists()
PY
```

For the initial `run.create` probe, both consumers returned accepted envelopes
of 348 and 349 bytes for creation and replay respectively, followed by a
214-byte conflict envelope. The private copies and database were removed. The
contract bytes stand in for frozen plan inputs and chart paths distinguish test
environments. Manager evidence was supplied directly. No application operation
ran, and no image, cluster, platform lock, publication or pinned adoption was
qualified here.

The same installed wheel passed all 32 focused tests with development
dependencies added. A first run attempted to write pytest's cache under `/dev`
because its configuration file was `/dev/null`. The following local
configuration kept the cache in the build directory and passed cleanly.

```sh
(
set -eo pipefail
b=build/submission-wheel
UV_PROJECT_ENVIRONMENT="$b/.venv" uv sync --locked --no-build --no-install-project --inexact
mkdir -p "$b/tests/fixtures"
touch "$b/tests/__init__.py"
cp tests/*submission*.py tests/submission.feature "$b/tests/"
mkdir -p "$b/tests/__snapshots__"
cp tests/__snapshots__/test_submission_consumers.ambr "$b/tests/__snapshots__/"
cp -r tests/fixtures/contracts "$b/tests/fixtures/"
cd "$b"
unset PYTHONPATH
printf '[pytest]\n' > pytest.ini
.venv/bin/python -c 'import khufu,sys; assert khufu.__file__.startswith(sys.prefix)'
.venv/bin/python -m pytest -c pytest.ini -q tests
)
```

### M5 handoff

The design and developer guide describe the reservation boundary. Focused Ruff,
ty, Pylint, DF12, interrogate, Skylos, Vulture and Nose checks passed.
CodeScene reported 10.00 on each changed Python file. Repeat installed
qualification after any predecessor change that alters the candidate.

### Integrated predecessor qualification

After integrating `e4dab8efceac3b82c6cceb0fc730908219c2ebf7` into the staged
candidate, the `khufu` Git tree was `e0349860358c0263ade44a8cd27654f593bc53d9`.
The four-file checksum was
`0d2abda4e4bda40350b39c4f4313ee7da6cd68696b4170795381b0bc8bae845b`. Rebuilding
with the M4 commands and adding `--clear` to `uv venv` for the dedicated
environment produced wheel SHA-256
`09ecf41c32b37381b75c49ee03cea68bd2f914b4bde2bf1d56a5d0137b64ca87`. Both pinned
archive probes retained the same envelope lengths, identities on replay and
conflict behaviour. Temporary copies and ledger were removed. All 32 installed
tests passed. No change to the submission code was needed for the integrated
storage revisions.

The focused run below passed 208 tests with one SlipCover rewrite warning. The
three M2 mutations failed at the same assertions when repeated from a pytest
hook after scenario registration. Importing the behaviour module outside pytest
had failed because no feature configuration was active.

```sh
CI=true PYTEST_XDIST_AUTO_NUM_WORKERS=2 uv run --locked --with slipcover==1.1.0 --with coverage \
  python -m slipcover --branch --xml --out build/submission-coverage.xml -m pytest -v -n auto \
  tests/test_submission*.py tests/test_ledger*.py tests/test_job_state_machine*.py tests/test_step_intents.py \
  tests/test_import_boundaries*.py
```

### Historical local acceptance for `a5b1ffd`

All nine commands in the validation section exited 0 on staged tree
`a5b1ffd93976c1df4c36151466dae03cd8880262` before this evidence note. Logs use
`/tmp/*-khufu-roadmap-2.2.3.out`. Ordinary and instrumented runs each passed
610 tests with five snapshots. SlipCover counted 5,614 of 5,770 repository
lines (97.30%) outside the virtual environment. The instrumented run emitted
one assertion rewriting warning. Audit excluded the unpublished local project.
No worker was started.

### PR 75 review follow-up

Assessment `8123661331` identified two gaps on `2dc4a7e`. Every generated
history now initializes with a Hypothesis permutation of all nine states. After
the replay and changed-plan checks for each state, an independent recovery of
every persisted job must yield the entire state set. Arbitrary interleavings
continue against these jobs. Omitting `TIMED_OUT` in a control triggered
`Generated history missed a job state`.

The M4 commands above now reproduce the expanded probe. Both consumer fixtures
supply chart values and a Secret binding for `environment.create` and a
functional check for `run.create`. The requests share one caller key and the
same frozen inputs within each environment. Their descriptor paths alone
distinguish the operations. Removing the environment descriptor in a control
triggered `Wrong scopes`. Contract and chart digests remain test inputs. These
assertions establish reservation semantics only.

Rebuilding the unchanged runtime tree
`e0349860358c0263ade44a8cd27654f593bc53d9` reproduced the integrated wheel
digest `09ecf41c32b37381b75c49ee03cea68bd2f914b4bde2bf1d56a5d0137b64ca87`. With
the same pinned archives, the isolated probe observed four distinct queued
jobs. Each operation replayed its original identity after reopening. For both
consumers the creation and replay envelopes measured 356 and 357 bytes for
`environment.create`, and 348 and 349 bytes for `run.create`. All four changed
plans yielded 214-byte conflicts with exit 5. Temporary copies and the ledger
were removed. All 23 installed tests passed. Replacing nine separate state
examples with mandatory coverage inside every generated history accounts for
the change in test count.

### Qualification after integrating `ab19a22`

The transaction adapter preserves version-specific migration diagnostics
alongside separate busy and unique exception types. The integrated `khufu` tree
was `7dc8df0256b530525345bd1e4802dfc9ddc20eb7`. Its four-file checksum was
`6f63c9018ec7759ae16aeec2c8a7fe286f44b03424de0f016db73e8e4ff0bede`. Repeating
M4 produced wheel SHA-256
`de5cd47ab4836ea478f6fa9decdc75d90dcd0bdf2c0a30aa7ddab7fd4f122458`. Both pinned
consumer archives reproduced all four creation, replay and conflict results
above with identical envelope sizes. The temporary ledger and copies were
removed. All 23 installed tests passed. Adding `tests/test_job_migration.py` to
the integrated predecessor SlipCover command gave 204 passing tests with the
same assertion rewrite warning.

### PR 75 submission boundary review

On 27 December 2026 the review of `169b801` exposed two untested environment
checks and an implicit source of random job identities. Keep the four-argument
submission API. Inject identity allocation through the existing ledger port and
let the adapter verify mapping integrity and persist reservations. The
application returns a domain receipt or refusal. The shared CLI maps these to
the original public codes and messages. The M4 probe now uses that translation.
Downstream supervision must match domain refusals before any attempt to start a
worker.

The initial fixed-identity test failed on the missing `new_job_id` method.
After the changes the focused submission, ledger and import tests passed 152
cases. An in-memory mutation removing the manager-to-plan comparison reached
the forbidden transaction. Removing the stored job environment check replayed a
foreign job. Both failed the intended tests. Removing the UID type check
accepted a boolean and raised the wrong exception for a string. Both cases
failed under the mutation.

Revision note: repeat wheel qualification and the full gates on the repaired
candidate. The published results above cover their recorded trees only.

### Qualification after integrating `7bdadc4`

On 27 December 2026 the staged integration of `169b801`, the submission
boundary repairs and `7bdadc442ff30f84236fe939441001c30784c002` had tree
`fa8a50379634466c9aa57dd2bc56349c4b98ab93` before this note. Its `khufu` tree
remained `5b719a961f99429c2e3e254d9bb790e125dcc0a9` throughout the probe. The
four-file checksum was
`35d0ca443c0f620656280cfb8f1ab9de01f105464a9a90c40e586b2a8a9bbc11`. The newly
built `khufu-cli` 0.1.0 wheel had SHA-256
`a42d5312bf92e38c2a2174a9d83e70c0d7088f9db31bf853d12ef2e24d5e6a96`.

Repeated M4 with a fresh private directory outside the checkout for `b`. Copied
the contract fixtures there, exported both pinned revisions with `git archive`
and saved the M4 Python block as `probe.py`. With `PYTHONPATH` unset, ran the
following before adding development packages.

```sh
(cd "$b" && .venv/bin/python -I probe.py "$b/episodic" "$b/ghillie")
```

CPython 3.14.7 loaded the installed wheel and the probe exited zero. The
Episodic and Ghillie contracts produced four distinct queued jobs. Each replay
recovered the same identity. Creation and replay measured 356 and 357 bytes for
`environment.create` and 348 and 349 bytes for `run.create`. All changed plans
returned 214-byte conflicts with exit 5. The probe removed its temporary copies
and ledger. After the M4 development sync, all 30 installed submission tests
passed from the separate directory. This evidence covers reservation and
transport only. Full repository gates remain separate.

The staged integration of `169b801` and `7bdadc4`, committed as `712f43d`,
passed all nine local gates with 637 tests and five snapshots. The installed
replay and conflict probes satisfy 2.2.3. Hosted checks and review remain
separate.

### Qualification after integrating `a9e5b4a`

The staged integration of `dec4989b236bb0a472dc0e05d85d54fad26073cf` and
`a9e5b4af1886d112d432e98bdfb0d93064eb1518` had runtime tree
`78dd8e65ed1fe1695f5904480dde8e57fed36a14` and four-file checksum
`44f465efca579c16a6ddd0c250bb65c39a80dab4c33bad3e5bd7e3bb1ef2bbcc`. The merged
adapter exceeded 400 lines. Its shared query implementation now lives in
`ledger_reader`. Readers verify the version 2 history extension. Writers retain
typed busy and unique failures and the migration identifier. Job ID allocation
initially used an instance method, superseded below.

M4 ran in a new private scratch directory outside the checkout with the same
two consumer archives and `PYTHONPATH` unset. The installed wheel had SHA-256
`7eca716677f5179017c9279f41feb7cb07051109b65d64e7d9b056633d3567c4`. The probe
confirmed the four distinct job identities and the same envelope sizes as
above. Each changed plan produced the domain conflict refusal before CLI
translation to exit 5. A separate read-only observer recovered all four jobs as
queued. The probe removed its disposable ledger and private archive copies. All
30 installed submission tests passed. The following focused run passed 234
tests (exit 0).

```sh
uv run --locked pytest -q tests/*submission*.py tests/test_job*.py tests/test_step_intents.py \
  tests/test_ledger*.py tests/test_import_boundaries*.py --tb=short
```

This qualification covers only the named predecessor. Repeat after any further
storage changes. Full gates and hosted checks remain pending.

### Job identity allocator signature

The allocator uses no instance state. Changing the adapter alone to a static
method failed ty with `invalid-method-override`. Declaring the same
zero-argument static method on the ledger protocol restored type compatibility.
The service still calls the supplied port. The fixed-identity test verifies one
allocation across a submission and its replay.

Ruff, ty, Pylint and DF12 checks passed. All 30 submission tests passed both
from the checkout and from the installed wheel. Repeating M4 on runtime tree
`d65c01fb24468c09cc305c8fcd412cf137bd14e2` gave four-file checksum
`7478192841223be76acfca2f49b144dc2ceae4768b83d680fc922f2b0db9be92` and wheel
SHA-256 `00a2d867e2b420d37b5baea338f2e91b3035bd5889d1ab759725c0235f1f92aa`.
Both pinned consumer archives reproduced all four creation, replay, conflict
and observer results. Temporary copies, database and installation were removed.

### Reconciliation with the reviewed ledger parent

The integration of `dec4989b236bb0a472dc0e05d85d54fad26073cf` and
`e4a9dff0eaddb7e98bdea670bdbf786c9a136b99` retained the parent's shared reader,
validated digest restoration, foreign keys on both connections, read-only WAL
checks and rollback of caller exceptions. The adapter classifies busy and
unique errors inside the parent's write boundary. Extended busy codes still use
the SQLite primary code. The allocator and protocol retain the zero-argument
static method verified above.

Runtime tree `adbf55603cfd841b1bdb95005c5f915df87e3454` produced four-file
checksum `f633509f3189afd649e94b5718ab9dbb14b6777ccd3c0bd14980c3421d924020` and
wheel SHA-256
`d45d6fd30c870dc8280eb98fddd0c624ed51ee10631c2e6478606022ac585aff`. The focused
command above using `.venv/bin/python -m pytest` passed 246 tests. Ruff, ty,
interrogate, Pylint, DF12 and duplication checks passed. CodeScene scored all
three changed ledger modules 10.00.

M4 used `build/submission-wheel-e4a9dff` with `PYTHONPATH` unset. The ledger
refused inherited setgid permissions on two attempts, including one after
`chmod 0700` preserved that bit. The successful probe used the following
private child of the lease as the temporary directory for the installed
interpreter only. No permissions on the lease or archives changed.

```sh
private=$(mktemp -d "$root/submission-e4a9dff-XXXXXXXX")
chmod 00700 "$private"
trap 'rmdir "$private"' EXIT
```

With `TMPDIR="$private"` the two pinned archives yielded four distinct jobs.
Each environment creation and replay returned 356 and 357 bytes respectively.
Run creation and replay returned 348 and 349 bytes. Each conflict yielded 214
bytes and exit 5. The read-only observer recovered all four queued jobs. The
private copies and ledger were removed. All 30 installed submission tests
passed. Full gates and review remain separate.

### Submission barrier and refusal coverage

CI run `52137597257` measured 96.96% against 96.99%. The focused SlipCover
report showed that the child process exercised the race participant outside the
measuring interpreter. Keep the two-process races. Also exercise the same
participant directly with a controlled clock and a real private ledger. An
unreleased barrier must time out without output or writes. A released
participant must distinguish an unknown plan, committed creation, replay and
conflict. Check the acknowledged identity against a reopened database and
compare complete logical snapshots across refusals. Using the registered
environment operation in place of an unknown plan produced a fresh receipt and
failed the refusal assertion as expected.

```sh
uv run --locked --with slipcover python -m slipcover --branch --json --out /tmp/223-cov-final.json \
  -m pytest -q tests/*submission*.py
```

All 32 tests passed. SlipCover reported the existing pytest import rewrite
warning. The participant increased from 13 to 30 covered lines out of 32 and
from one to eight covered branches out of ten. Hosted coverage for the
integrated candidate appears below. No threshold or runtime code changed.

### M4 and M5 completion on 27 December 2026

Assessment `8126164917` requested evidence for the complete integrated
candidate. PR #75 head `0eba30d1c0925fa80e5a592a784a5636ebc9fd8f` combines
`ff682d2c3099b933ae177bf1cea48654603bb065` with the PR #74 base
`6de764001bab4eab0bd629568cc38ee25dd6d4e5`. Its Git tree was
`6bc42abda03523c1b2a59063382aad3c304e5d01` and its complete `khufu` tree was
`48eaa56f94ce9a587f1cd723a2ee6a51a810ffe8`. The lockfile `uv.lock` had SHA-256
`b02b1f76eb9ba933200156b77814f4e80a8339ef92a281811a671da253581f88`.

M4 ran from a fresh archive of the exact head. The four-file checksum matched
the previous run, but contract discovery changed, so the complete wheel was
rebuilt. The following setup preceded the M4 build and installation commands.
Here `root` is the active scratch lease.

```sh
umask 077
candidate=0eba30d1c0925fa80e5a592a784a5636ebc9fd8f
private=$(mktemp -d "$root/pr75-0eba30d-XXXXXXXX")
chmod 00700 "$private"
mkdir "$private/source" "$private/tmp" "$private/installed"
export TMPDIR="$private/tmp"
b="$private/installed"
git archive "$candidate" | tar -x -C "$private/source"
cd "$private/source"
```

With `PYTHONPATH` unset, the isolated interpreter ran the M4 probe from `$b`
using the copied fixtures. CPython 3.14.7 loaded the installed `khufu-cli`
0.1.0 wheel with SHA-256
`d90a8edd9ac137889be165b716365472e0d2f46291172c9781f13fe5192d8835`. The two
consumer archives were Episodic `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` and
Ghillie `bbdfa6177783d620ec905c1f3171669bdb07c6a1`. Discovery verified the
distinct chart Secret bindings, database variable names and functional checks.
Both `environment.create` and `run.create` succeeded for each consumer. These
four probes yielded four distinct jobs. Each replay preserved its original job.
Creation and replay envelopes measured 356 and 357 bytes for environments, and
348 and 349 bytes for runs. All four changed plans produced 214-byte conflicts
with exit 5. A read-only observer recovered all four jobs as queued. All 32
installed submission tests passed (exit 0). The private source, installation,
consumer copies and temporary ledger were removed.

M5 recorded exit 0 for all nine local commands listed above. The local suite
passed 704 tests and five snapshots. The local SlipCover run counted 6,642 of
6,841 project lines (97.09%), excluding the virtual environment. Audit excluded
the unpublished project. Both hosted workflows succeeded on `0eba30d`.
[Act validation](https://github.com/leynos/khufu/actions/runs/52144142592)
passed, and [CI](https://github.com/leynos/khufu/actions/runs/52144142608)
reported 704 passing tests, five snapshots, one warning and 97.09% coverage
using the following command.

```sh
.venv-coverage/bin/python -m slipcover --branch --xml --out coverage.xml -m pytest -v -n auto
```

This qualifies internal persistence and transport. Manager discovery and worker
dispatch belong to 2.2.4. No live deployment, platform lock, image, publication
or pinned adoption was exercised. Review remains pending.

### Review controls on 687aa49

The developer guide now shows the pure decision types, the application call and
absent manager evidence. A broken submission reference now has a typed ledger
error and a dedicated non-retryable `LEDGER_BROKEN_REFERENCE` refusal (exit 7).
The operator diagnostic is a private read-only ledger query following the
scoped mapping to its job and frozen plan. Keep the records private. The 1.3.3
adapter can supply supplementary diagnostics when integrated. This change adds
no logging dependency, public command or dispatch.

Before the change, missing job, missing plan and foreign environment controls
all returned `LEDGER_FAILURE` (three failures, exit 1). The independent write
fault retained its generic failure as expected. The revised tests check the
three broken references and unchanged ledger history. Two Syrupy snapshots
cover every refusal and one accepted receipt, checking the actual job and
environment identities before replacing them with placeholders.

```sh
uv run --locked pytest -q tests/test_submission*.py tests/test_ledger*.py tests/test_import_boundaries*.py --tb=short
```

All 182 tests and two snapshots passed. Ruff, ty, Pylint, Interrogate, DF12,
Vulture and Nose passed. CodeScene scored all eight changed Python files 10.00.
The M4 commands above now copy the snapshots alongside the tests. The first
installed attempt inherited mode 2700 on the private directory, which correctly
triggered the ledger permission refusal. Repeating the setup with the documented
`chmod 00700` removed the inherited set-group-ID bit.

The staged archive before this evidence update was
`8b4073070128d70105164eaac42e47ac4189ebc8`, with package subtree
`dcafa6b3d37a99442665c708dd69fc75287cfc76` and unchanged source lock. Wheel
SHA-256 `797141e346e6b06fa7b5fea996df1b844361579b5b452ba92e9f89bfc7a82a01`
passed all four M4 reservations against the two pinned consumers, replay,
changed-plan conflict and read-only recovery with the previous byte counts. All
33 installed tests and two snapshots passed. In separate installed interpreter
processes, appending text to the new diagnostic and changing a creation receipt
to replay each failed its intended snapshot (exit 1). The invalid status
control failed before serialization. Logs use
`/tmp/khufu-223-broken-<case>.out` for `red`, `focused`, `unsafe`, `wheel`,
`message`, `created` and `status`.

### M5 completion after assessment 8127048820

All nine local targets passed on `a7a2c0143c7fdd7ce7f58ad16b1640c8c266bb77`,
tree `804e24af5bb95bf972c32841a85d2dd3c0acc969`. The suite passed 705 tests and
seven snapshots. Logs use
`/tmp/<target>-khufu-pr75-roadmap-2.2.3-broken-ref.out`. Its package subtree
`dcafa6b3d37a99442665c708dd69fc75287cfc76` matches the M4 wheel above, which
passed 33 installed tests, two snapshots and four consumer reservations. Hosted
[CI](https://github.com/leynos/khufu/actions/runs/52148321366)
and [Act validation](https://github.com/leynos/khufu/actions/runs/52148321288)
both passed on that head.

### Integration with the indexed ledger predecessor

Merged `1902b71b3b2338d5dc040275bbb46b165bd8b6a8` into `a7a2c01` without
committing. The staged tree before updating this evidence was
`3aa61f39da90ea7584ff2bb577135eaa0ebbbfbb` with package subtree
`f487ef6487c18fffe36554c219db1abbfe407f51`. The schema verifier, history
queries and migration and artefact tests match the predecessor. The merged
adapter creates the artefact index only on bootstrap and retains the typed
submission reference refusal. Removing `db.execute(ARTEFACT_INDEX)` from
`_migrate` in an isolated interpreter failed all four artefact tests (exit 1).
The following command passed 257 tests and two snapshots on the restored
implementation.

```sh
uv run --locked pytest -q tests/test_submission*.py tests/test_job*.py tests/test_step_intents.py \
  tests/test_ledger*.py tests/test_import_boundaries*.py --tb=short
```

Repeated M4 on a private archive of that tree with the unchanged lock. Wheel
SHA-256 `e98c4768127e5cea5cae52c0a0e0a87c5effbf6e057836f713e7c112022367d2`
passed 33 installed tests, two snapshots and both operations for each pinned
consumer. Receipt, replay and conflict sizes matched the previous run. A
read-only observer found all four jobs queued.

Repeated the leased `upgrade74.py` control in separate isolated interpreters.
Version 1 from `d7d31c9146ec04a9878c907ead0fecd7c44f16e4` created the private
ledger. The installed wheel migrated it to version 2. Both processes verified
the job, two separate event references to one digest and the exact
`artefacts_by_event(event,digest)` index order. Both exited zero. Removed the
private installation, source and ledger. Logs use
`/tmp/khufu-223-1902b71-<case>.out` for `index-red`, `focused`, `wheel` and
`upgrade`. The following record covers the integrated merge.

### Coverage diagnosis on 1a60ef1

All nine local targets passed on `1a60ef119d729f8aecdc2a8e16db661764cb7f18`,
including 741 tests and seven snapshots. See
`/tmp/<target>-khufu-pr76-roadmap-2.2.3-1902b71.out`.
[Hosted CI](https://github.com/leynos/khufu/actions/runs/52151324786) passed
741 tests but failed the coverage comparison at 96.92% against a 97.99%
baseline. The run exposed zero downloadable artefacts. A local reproduction
with CPython 3.14.7 and SlipCover 1.1.0 measured 6,950 of 7,172 project lines
outside the virtual environment. Both runs reported the pytest import rewrite
warning. The local report identified a contender operation exercised only in a
child process and several multiline assertion continuations in the submission
suite.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml --out build/coverage.xml -m pytest -v -n 1
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml --out build/coverage-223-focus.xml \
  -m pytest -q -n 1 tests/test_submission*.py --tb=short
```

The revised controls require one fresh scoped read after a unique collision and
cover both a matching and a different frozen plan. They check the pending job
identity before rollback, compare every generated job's environment and plan
with the model, and verify the winning key in SQLite. An environment submission
now contends with a live writer after the run operation commits. It must refuse
while busy, create an independent job after release and replay without further
writes. The two-process checks remain in place.

Two isolated mutations each exited 1. Substituting the original plan on the
reread failed the changed-plan assertion. Substituting the run scope for the
environment retry returned a replay instead of a new job. On the unchanged
implementation, the focused command passed 35 tests and two snapshots. For the
four submission test modules plus `tests/submission_contender.py`, the original
report measured 534 of 556 lines and the focused report measured 579 of 583. No
threshold, instrumentation or production code changed. Ruff, ty, Pylint,
Interrogate, DF12, Vulture and Nose passed. CodeScene scored the four changed
modules 10.00.

M4 repeated on staged tree `2346a3496072a4185329475b13e17ff4e90a317b` with the
same package subtree and wheel digest as the predecessor integration. All four
consumer operations, replay and refusal controls, read-only recovery and 35
installed tests with two snapshots passed. Removed the private build. Logs use
`/tmp/khufu-223-coverage-<case>.out` for `collision`, `environment`, `focused`
and `wheel`. The integrated results follow.

### Integrated coverage repair results

PR #75 head `8d7e155b567b67969503099689dba7f3156bb3aa` has local gate tree
`4d913e709526baba0eca5b292ea7cdbc1ff2fa4a`. All nine Make targets exited zero
in sequence. Logs use `/tmp/<target>-khufu-roadmap-2.2.3-coverage-repair.out`
for `fmt`, `check-fmt`, `typecheck`, `lint`, `test`, `test-workflow-contracts`,
`audit`, `markdownlint` and `nixie`. Pytest passed 743 tests and seven
snapshots in 51.92 seconds with one worker. The audit excluded the unpublished
package `khufu-cli` 0.1.0.

The full SlipCover command above passed 743 tests with one warning. See
`/tmp/slipcover-khufu-roadmap-2.2.3-coverage-repair.out`. Counting lines outside
`.venv` in `build/coverage.xml` gives 6,997 of 7,199 project lines. The totals
are 5,134 of 5,289 in `tests`, 1,798 of 1,844 in `khufu` and 65 of 66 in
`scripts`.

GitHub tested merge `cf824d1c82dd1d1e4e2603ec46382d2cde6e49ad` into
`11f39d223c49a4fa734d5de91efe4755a626a594`. This base differs from the assessed
`1902b71` only in the 2.2.2 ExecPlan.
[CI](https://github.com/leynos/khufu/actions/runs/52152988362) passed 743 tests
with seven snapshots, one warning and 97.18% coverage. Its separate workflow
suite passed 84 cases.
[Act Validation](https://github.com/leynos/khufu/actions/runs/52152988309)
passed 743 tests and seven snapshots. Refresh the developer documentation check
and formal review before merging.

### Integrate the current transition history

Merge #74 at `cdecc34` into `6e809e8`. The zero-context patch for `khufu` and
`tests` retained stable ID `96ce67ff4aed16b5c96c44721d5a0ffd3b3c6ca0` across
the merge. Repeat the nine gates, including the two-process contention tests.
Keep the task open while its predecessor awaits qualification. If integration
fails, retain the previous published revision while repairing the candidate.

The integration published as `325abd4` passed all nine local gates with 1,011
tests and seven snapshots. Both hosted workflows and CodeScene passed. The
installed result for the earlier wheel does not cover this merge. Repeat the
installed submission suite and both consumer probes after #74 lands.

### Integrate the reviewed first-open behaviour

Repeat the nine gates and contention cases on #74 at `9563e3a` with the
generated histories and the first-open correction in #71. Check both the busy
diagnostic and the subsequent scoped submission. The initial merge tree is
`3c40f563`. Keep the prior published branch intact on any failure and repeat
installed qualification after landing.

### Integrated candidate verification

The following sequential commands each exited 0 on the candidate with index tree
`1ae7e6f9323e1235904299683596cf58cb0dfd8e`. The test suite passed 1,021 cases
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
`aa509aaadd53d77a4a9cedc58a26756931952816` at
`71b4a3ae5e65d9d624095ef1409d986bf01437c5`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52565751357) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52565751484)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.

### Integrate schema snapshot verification

The merge of parent revision `6a8da8a` into `9dc0b26` produced `25f0c5a7`. The
schema verifier matches the parent exactly. Exercise both migration
interleavings, borrowed transactions and competing transitions alongside the
scoped submission and retry tests. Repeat the nine gates above. Retain the
previous branch on any regression and repeat qualification after landing.

### Schema snapshot integration checks

The following sequential commands each exited 0 on the candidate with index tree
`199f268971930684b500b894c39886de7dfeb0e6`. The test suite passed 1,027 cases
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
`f7d899ba2dba08d3ada45b374c005f481472af63` at
`fbf1a877e6fa0fa726755b904b884b915dffcc50`. Both
[CI](https://github.com/leynos/khufu/actions/runs/52579181444) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52579181394)
passed on that commit. The audit excludes the unpublished project itself.
Repeat qualification on the landed stack.

### Retry a busy race participant on 2 January 2027

`test_writers[frozen]` failed once on a loaded host. The losing writer returned
`LEDGER_BUSY`, because the winner held its lock past the 500 ms busy timeout in
the design. That refusal is part of the contract and callers must retry it, but
the test expected convergence on the first attempt.

`_race` now lets a refused participant submit once more, outside contention,
and the assertions still require convergence. With the busy timeout set to zero
in a temporary edit, the old test failed in each of three runs and the new one
passed in each. `test_released_after_contention` still covers the refusal
itself.
