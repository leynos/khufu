# 1.2.3. Record source hazards as named regression cases

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: All nine local gates and both hosted workflows passed for the
integrated deterministic reversals at `55478b6`. Refresh the plan check and
formal review, then verify the landing candidate after PR #59 merges.

Branch: `roadmap-1.2.3`

Roadmap item: `1.2.3` in `docs/roadmap.md`

## Purpose / big picture

The design records concrete mismatches found in the consumer repositories. This
task makes each §3.2 hazard traceable to a stable case ID, source revision,
observable contract, and later closure evidence. It does not repair consumer
behaviour or claim that a source finding has already failed at runtime. A
reviewer can inspect the register and see which later task must close each
hazard.

## Conformance basis

- Roadmap 1.2.3 requires 1.2.1 and 1.2.2.
- `docs/khufu-design.md` §3.2 contains seven actionable hazard statements:
  Valkey resource identity, Ghillie health-only false confidence, Ghillie
  runtime variable and packaged driver, Kubernetes compatibility, credential
  URI schemes, image short-name resolution, and empty ingress hosts. Group
  closely related Ghillie runtime and packaging mismatches into distinct case
  IDs so each can be closed by its responsible later task.
- `docs/terms-of-reference.md` §§2, 4, and 5 retain consumer-specific
  behaviour, safe credentials, and full Ghillie domain acceptance.
- `docs/context.md` identifies the four consumers and keeps application
  semantics distinct.
- The planned prerequisite 1.2.2 worktree is based on Corbusier hosting record
  candidate `158423f355691028c1f29a9dad1466dc8ce9c8c0`. This task worktree is
  based on `94e4bc7228022a4b99dd9786edd25da575908592`. Verify both branch
  relationships before implementation and do not claim either candidate merged
  or released.
- The design source inventory identifies Ghillie snapshot `494d7c8e` (full
  inspected revision `494d7c8ed4d36cc21a217fc42d71ba30e526c901`). Use that
  pinned revision for source evidence unless the accepted baseline record
  establishes a later comparable snapshot. Mark any changed evidence against
  its own revision.

## Constraints

- The register is a test and evidence index. It must not silently fix hazards
  or redefine accepted contracts.
- Keep source observations distinct from reproduced runtime failures. In
  particular, the design says Ghillie's `DATABASE_URL` versus
  `GHILLIE_DATABASE_URL` and development-only `asyncpg` are source findings
  that require packaged-image testing and an application change.
- Preserve application-specific semantics. Ghillie health alone never closes
  full-domain smoke acceptance. Corbusier's Redis URI evidence is not a
  substitute for Ghillie's Valkey client contract.
- Record no credentials, rendered secrets, secret-bearing URLs, or raw
  environment values. Use scheme and binding assertions with generated canaries
  only in test memory.
- Do not add product or infrastructure scope, new dependencies, or consumer
  implementation changes in this Khufu register task.
- Keep the discrepancy in design §3.2 visible until its owning later task
  supplies closure evidence. Do not edit accepted ADRs.

## Hazard register contract

Add one structured, reviewer-readable record under the baseline fixture tree
and named regression tests. The five §3.2 design paragraphs are independently
identified as `HZ-P1` through `HZ-P5`. Each case stores `case_id`,
`paragraph_id`, and `evidence_class` as independent fields. Never derive one
field from another or infer evidence class from its ID. Each case also has a
hazard title, an array of full source references, expected contract, exact
closure task numbers, and status (`pending` initially). A status can move to
`closed` only with a link to a later test or acceptance result that exercises
the required behaviour. No case closes merely because a source was edited.

The five paragraph IDs map to the prose paragraphs in order. Paragraph IDs are
test data and must be checked against the exact Khufu design blob at the
verified 1.2.2 predecessor. Each test independently checks the paragraph ID,
case ID, and evidence class fields. Use these case IDs unless repository
conventions already reserve an equivalent stable ID:

| Case ID                | Paragraph | Hazard and required contract                                                                         | Evidence class           | Full source references                                                                                                                                                                                                                                                                                                               | Closure tasks              |
| ---------------------- | --------- | ---------------------------------------------------------------------------------------------------- | ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------- |
| `KH-HZ-VALKEY-GVK`     | `HZ-P1`   | Qualified Hyperspike API group/version/kind and explicit topology; `replicas = 1` does not prove HA. | `source observation`     | Corbusier `613f23b309366302c1a04e9201fc5189c05dad4e` `scripts/local_k8s/valkey.py`; Ghillie `494d7c8ed4d36cc21a217fc42d71ba30e526c901` `scripts/local_k8s/valkey.py`; Hyperspike `valkey.yaml` blob `d7b941e3749144750bbf1047d7eeaca1d2cc06ab`; Hyperspike `api/v1/valkey_types.go` blob `351d70f5b8a0fe70d2082a572dc480fe9a66e501`. | 3.2.2, 3.3.4, 4.3.2        |
| `KH-HZ-GHILLIE-HEALTH` | `HZ-P2`   | Health alone cannot satisfy Ghillie's deterministic report-domain smoke.                             | `acceptance requirement` | Ghillie `494d7c8ed4d36cc21a217fc42d71ba30e526c901` `ghillie/runtime.py`; Khufu docs revision `94e4bc7228022a4b99dd9786edd25da575908592`: `docs/terms-of-reference.md` Ghillie acceptance requirement and `docs/khufu-design.md` §§12.2–13.                                                                                           | 4.2.3, 4.3.2, 4.3.3        |
| `KH-HZ-GHILLIE-ENV`    | `HZ-P2`   | Secret binding must supply the runtime's `GHILLIE_DATABASE_URL`.                                     | `source observation`     | Ghillie `494d7c8ed4d36cc21a217fc42d71ba30e526c901` `scripts/local_k8s/deployment.py`; `charts/ghillie/templates/deployment.yaml`; `ghillie/runtime.py`.                                                                                                                                                                              | 4.2.1, 4.2.3, 4.3.2        |
| `KH-HZ-GHILLIE-DRIVER` | `HZ-P2`   | Built runtime image must contain the asynchronous PostgreSQL driver.                                 | `source observation`     | Ghillie `494d7c8ed4d36cc21a217fc42d71ba30e526c901` `pyproject.toml`; `Dockerfile`; `ghillie/runtime.py`.                                                                                                                                                                                                                             | 4.2.2, 4.2.3, 4.3.2        |
| `KH-HZ-KUBE-RANGE`     | `HZ-P3`   | Resolve chart constraints against the locked node version and fail on an empty intersection.         | `source observation`     | Wildside snapshot `9f4baf0b192c67f6e08eda4ced686a0fbd65a002` `docs/local-k8s-preview-design.md`; Khufu docs revision `94e4bc7228022a4b99dd9786edd25da575908592` `docs/khufu-design.md` §7.1; roadmap 3.1.1 and 4.1.3.                                                                                                                | 3.1.1, 4.1.3, 4.3.3        |
| `KH-HZ-URI-SCHEME`     | `HZ-P4`   | URI scheme and password encoding must match each distinct application client.                        | `source observation`     | Corbusier `613f23b309366302c1a04e9201fc5189c05dad4e` `scripts/local_k8s/config.py` and `scripts/local_k8s/valkey.py`; Ghillie `494d7c8ed4d36cc21a217fc42d71ba30e526c901` `scripts/local_k8s/valkey.py`, `scripts/local_k8s/deployment.py`, and `ghillie/runtime.py`.                                                                 | 3.2.3, 3.3.3, 4.2.1, 4.2.3 |
| `KH-HZ-IMAGE-NAME`     | `HZ-P4`   | Podman tagging and Kubernetes image resolution must agree without short-name ambiguity.              | `source observation`     | Wildside snapshot `9f4baf0b192c67f6e08eda4ced686a0fbd65a002` `docs/local-k8s-preview-design.md`; Khufu docs revision `94e4bc7228022a4b99dd9786edd25da575908592` `docs/khufu-design.md` §8.4.                                                                                                                                         | 2.3.2, 4.1.1, 4.1.2, 4.3.3 |
| `KH-HZ-INGRESS-HOST`   | `HZ-P5`   | Empty Ghillie host must yield a distinct generated host/class or a deterministic ambiguity error.    | `source observation`     | Ghillie `494d7c8ed4d36cc21a217fc42d71ba30e526c901` `tests/helm/fixtures/values_local.yaml`; Khufu docs revision `94e4bc7228022a4b99dd9786edd25da575908592` `docs/khufu-design.md` §8.5.                                                                                                                                              | 4.3.1, 4.3.2, 4.3.3        |

The register must preserve the evidence class vocabulary `source observation`,
`reproduced failure`, and `acceptance requirement`. Do not promote a source
observation to reproduced failure without test evidence. Require at least two
full source references per case, including file path and full repository commit
or upstream blob identity. Verify both baseline candidates, 1.2.2 and this
1.2.3 branch, before implementation. After PR #72 repairs, re-read its actual
head and base and reconcile the register against those revisions before
finalizing evidence.

## Tolerances

Compare against the verified #72 parent. Check #59 separately. Count files with
`git diff --name-only BASE...HEAD` and net lines with `git diff --numstat`.
Classify fixture TOML as configuration, executable tests as code, and docs
outside ExecPlans as documentation. Exclude all ExecPlan files from every
budget.

The 1.2.2 plan used a single hosting fixture and focused test plus small
roadmap/provenance updates. This task adds only the hazard register and
regression indexing, so use a tighter budget.

- Files: stop above 5 changed non-ExecPlan files.
- Code: stop above 260 net lines.
- Configuration: stop above 180 net lines.
- Documentation: stop above 100 net lines, excluding ExecPlans.
- Dependencies: stop if a new dependency is required.
- Architecture: stop if the register requires changing a consumer or accepted
  design contract.
- Iterations: stop after three focused repair rounds.
- Ambiguity: stop if a hazard cannot be expressed as a falsifiable case with a
  responsible later closure witness.

## Risks

- Risk: a historical observation is mistaken for current behaviour. Severity:
  medium. Likelihood: high. Mitigation: pin full source revisions and label
  each case's evidence class.
- Risk: a health-only test falsely closes Ghillie's hazard. Severity: high.
  Likelihood: medium. Mitigation: require deterministic report-domain behaviour
  for the full acceptance case.
- Risk: credentials leak through fixture examples. Severity: high.
  Likelihood: low. Mitigation: store only schemes, variable names, reference
  keys, and generated in-memory canaries.

## Progress

- [x] Read task 1.2.3 and all five hazard paragraphs in design §3.2.
- [x] Read the planned 1.2.2 Corbusier baseline plan and Ghillie-related terms
  of reference.
- [x] Review case IDs, evidence labels, and downstream closure assignments.
- [x] Add the machine-readable hazard register and named pending tests.
- [x] Verify the five paragraph IDs map to exactly eight case IDs.
- [x] Integrated #72 at `24d4f0f` in candidate `6102e4e`. All nine local
      gates passed with 159 tests. Both hosted checks passed.
- [x] Reconciled the updated #72 head `80fde81` and Corbusier #59 at
      `158423f` against the same design blob. Neither changes the eight cases.
- [x] Replaced free-form source statements with checked facts and added three
      independent reversal controls after review 8123112595.

- [x] Reconcile the pricing checks at `ffe3e1f` (293 tests), then integrate
      the identical baseline squash at `0c54bb6`.
- [x] Combine both records at `17945c3` (298 tests). The updated comparison
      targets the remaining prerequisite, PR #59.

## Surprises & discoveries

- The Ghillie environment-variable and packaged-driver findings are explicitly
  source-level observations in design §3.2, not reproduced runtime failures.
- `KH-HZ-GHILLIE-HEALTH` is a distinct acceptance hazard even though its
  evidence is a design constraint rather than a source mismatch.

## Decision log

- Split the combined Ghillie runtime paragraph into `GHILLIE-ENV` and
  `GHILLIE-DRIVER`, because they have different responsible fixes and distinct
  acceptance tests.
- Give the health-only false-confidence statement its own case ID so a
  shallow HTTP check cannot close the application acceptance requirement.
- No accepted design decision or consumer implementation changes are included.

## Outcomes & retrospective

The eight pending cases live in
`tests/fixtures/baseline/hazards/register.toml`. The independent expectations in
`tests/test_source_hazards.py` cover the five normalized design paragraphs and
retain the exact source identities in the table above. No closure or runtime
reproduction is claimed. PR #72 landed as `bf4d5c3`. The assessed base was
`8aacad2`. Acceptance still depends on PR #59, the Corbusier baseline.

On 27 December 2026 both PRs targeted
`568e19d79cd89776ad07c6241718c335a3df4f5e`. PR #72 advanced to
`80fde8110a4ddd8855c7e62ccc4e0c78fc21d7e2`. Its Episodic preview uses
`93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` and records an explicit host
migration. PR #59 remained at `158423f355691028c1f29a9dad1466dc8ce9c8c0`. Its
hosting record retains the historical Corbusier revision above and marks the
rendered comparison separately at `063a499f1702e4cdcfc9f6a2bc4286df3e76d30c`.
Both design blobs were `d88b5e9b1694709dc2168628e8289190a3fa3c6e`. The register
follows #72 with #59 as an explicit sibling prerequisite. Neither PR was merged
at inspection.

Run `uv run --locked pytest -q tests/test_source_hazards.py`. All nine cases
failed before the register existed (exit 1). Removing the last case from a
temporary copy failed the inventory assertion. Eleven isolated mutations were
detected, including both health-only and status-only evidence, a premature
closure, a skipped status, a credential assignment in memory, and drift in
evidence class, sources, task or paragraph. The complete register passed all
nine tests (exit 0). Ruff, ty and CodeScene passed, with a score of 10.00. The
initial register used 116 TOML lines and the tests used 164 Python lines.

### Integrated evidence and review 8123112595

The register, its source pins and the initial negative-control evidence were
committed at `238fc88`. Task 1.2.3 can be checked because its deliverable is a
regression index. The checkbox does not close any hazard, qualify a runtime or
waive either predecessor review. Keep all eight cases pending.

At `6102e4e29fd8e3f62e058bf878c22462d80b66fe` with parent
`24d4f0fdbc2c5e24a829e1c9911a2eb5d10e983b`, each of the nine sequential Make
commands under Concrete steps exited 0. Local logs for this candidate follow
`/tmp/<target>-khufu123-integrated.out`, where `<target>` is the literal Make
target. The test log recorded 159 passes. Audit excluded the unpublished local
project. Local actionlint disabled its ShellCheck integration. Hosted runs
[lint-test](https://github.com/leynos/khufu/actions/runs/52125144817) and
[act-validation](https://github.com/leynos/khufu/actions/runs/52125144831)
succeeded. The next parent update to `80fde81` changed only the Episodic plan.

The earlier description check accepted swapped Valkey API groups in memory.
Separate the historical `observed` table from the `expected` assertions in each
case, and check its role names and values independently. Increase the test
allowance to 235 lines for the eight source records, title checks and three
repeatable negative controls. The revised tests use 229 lines and the register
uses 124. No new dependencies or consumer changes are required.

The focused command above initially failed eight cases without observations
(exit 1, `/tmp/khufu-123-facts-red.out`). It passed all 12 after repair (exit 0,
`/tmp/khufu-123-facts-final.out`). The controls reverse the helpers and
upstream API versions, the helper and runtime database keys, and the two cache
clients. Ruff, ty, DF12 lint, Vulture and CodeScene passed. These focused
results are separate from the preceding candidate's full gate results.

## Verification plan

The register is a finite mapping from unique case IDs to a hazard,
independently assigned paragraph ID and evidence class, expected invariant, and
closure task. Verify that every §3.2 statement maps to a case, IDs are unique,
paragraph and evidence fields are independently checked, all initial statuses
are pending, and every case has a closure witness. A later closed case requires
evidence that matches its expected contract. This is finite schema and mapping
logic, so pytest is sufficient; no solver proof is warranted.

Test that:

1. The five design paragraphs map to eight cases through explicit, independent
   `paragraph_id` and `case_id` fields. IDs and evidence classes are each
   unique where required and cannot be inferred from each other.
2. Case IDs are stable and unique; every case has at least two complete source
   references, an independently declared evidence class, expected contract, and
   exact closure task numbers. Missing values fail validation.
3. Ghillie's environment and driver cases remain distinct and source-level
   until an installed-image regression reproduces the failure.
4. The health case cannot close with a health-only response or a status-only
   assertion; it requires a deterministic report-domain operation.
5. Credential assertions use only generated canaries and never serialize
   plaintext URIs or secret values.
6. Every case has explicit `status = pending` initially. Reject `skip`,
   `skipped`, implicit absence, and any non-pending state without later closure
   evidence. Every downstream task and status is discoverable without reading
   implementation code or inferring status from prose.

Use focused pytest tests with semantic assertions and syrupy only if the
register has a stable multivariant public representation. Add a negative
control that removes a case mapping and demonstrates the completeness test
fails. Restore the mapping before gates. Do not create mock runtime fixes or
claim cross-consumer parity from synthetic examples.

## Interfaces and dependencies

Keep the register as test fixture data under `tests/fixtures/baseline/hazards/`
and validation in a top-level test module. Use the existing TOML and pytest
toolchain. The test should assert stable IDs and closure references without
embedding application implementation details or secret values.

No new dependency is planned.

## Plan of work

### EP-M1. Encode the hazard register

Add a test that enumerates every §3.2 hazard and fails if a case is absent,
duplicated, already marked closed without evidence, or missing a later owner.
Add a fixture with the stable case IDs, source revisions, evidence classes,
expected invariants, closure tasks, and pending status. Test the design
paragraph-to-case mapping and use the exact Ghillie snapshot for source
evidence. Record the Corbusier hosting baseline prerequisite from 1.2.2 and the
exact candidate revision used.

### EP-M2. Exercise Ghillie evidence boundaries

Use source and package metadata evidence to verify that the variable mismatch,
driver packaging, empty ingress host, and full-domain requirement are distinct
cases. Do not execute a consumer runtime or claim failure reproduction in this
task. For secret binding and URI schemes, assert only expected names, scheme,
encoding policy, and key references. An actual image-based test belongs to its
later closure task.

### EP-M3. Confirm complete hazard coverage

Run the focused hazard test and verify every §3.2 hazard is represented.
Temporarily remove one case in an isolated edit and require the completeness
assertion to fail. Restore the fixture and run the repository gate sequence.
Update the roadmap checkbox only when the register, source references, and
negative-control evidence are committed in the task PR.

## Concrete steps

Working directory: the `roadmap-1.2.3` worktree. Confirm the #72 parent and the
separate #59 prerequisite against their remote heads. Run the focused red test
before adding the fixture, then repeat green. Run repository gates sequentially:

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

Capture command, exit status, and bounded log path. A missing required check is
blocked, not passed. Keep any later consumer runtime proof separate from this
source-hazard register.

## Validation and acceptance

- Every §3.2 hazard has a stable case ID, revision-pinned evidence class,
  expected contract, responsible later task, and initial pending status.
- Ghillie variable naming and driver packaging remain separate cases and are
  not mislabelled as runtime failures.
- The Ghillie health hazard requires deterministic report-domain behaviour.
- The register has no credentials, plaintext URIs, or claims of unrun runtime
  qualification.
- A deliberate missing-case negative control fails the completeness test.
- Repository gates pass on the final candidate.

## Idempotence and recovery

Register validation is deterministic and side-effect free. If source evidence
differs from the pinned revision, preserve the original observation and add a
new revision-specific entry rather than silently replacing history. If a
closure owner or contract is unclear, leave the case pending and record the
ambiguity.

## Artefacts and notes

Record fixture and test paths, exact source revision IDs, negative-control
failure, case count, and gate results. Never record plaintext credentials or
unbounded logs.

## Milestones and plateaus

- EP-M1: complete named register and test mappings.
- EP-M2: Ghillie evidence classification and distinct acceptance cases.
- EP-M3: completeness negative control and final gate evidence.

## Revision note

- 2026-12-27: Initial plan drafted from roadmap 1.2.3, design §3.2, the
  planned 1.2.2 Corbusier baseline, and pinned Ghillie source evidence. No
  source hazard is represented as a reproduced failure without runtime proof.

- 2026-12-27: Review aligned the eight cases to five explicit design paragraph
  IDs and made paragraph ID, case ID, and evidence class independent fields.
  Every case now requires multiple full source references and exact closure
  task numbers, including both Hyperspike upstream blobs and distinct Corbusier
  and Ghillie URI sources. Added negative controls against health-only or
  status-only closure, pending-only initial data, verification of both baseline
  candidates, and reconciliation after PR #72 repairs. Approved.

## Replica qualification and gate reconciliation

Review 8123314385 identified the missing replica caveat. Reading the upstream
`api/v1/valkey_types.go` blob `351d70f5b8a0fe70d2082a572dc480fe9a66e501` via
the GitHub Git blobs API confirmed that the pinned implementation creates extra
primaries for the replica field. Record this separately from the design
conclusion that `replicas = 1` cannot establish high availability.
Qualification of the actual locked topology remains pending in the named
closure tasks.

At `50b5ebee73e788d3ef7e17f07e734d77e0681d70` against `80fde81`, all nine
commands listed under Concrete steps exited 0 in sequence. The logs are
`/tmp/<target>-khufu123-polarity.out`, using each literal Make target. The
local test log records 162 passes, including 12 hazard tests and 12 Episodic
tests. Hosted runs 52126398495 and 52126398545 passed. The earlier assessment
request's count of 156 was incorrect. There was no selection difference to
explain. Nine hazard tests was the count before the three reversal controls.

At `70c686072fb81a74923e97307e2ecabeb5189c08` after integrating PR #72 at
`d41bd847c92f446e286b2b04b80b8eb6db71c5ce`, the same nine commands each exited
0. Logs are `/tmp/<target>-khufu123-pr72-integrated.out`. The test log records
230 passes. The Episodic module grew from 12 to 80 tests. All 12 hazard tests
still ran. Both audits excluded the unpublished local project.

After those runs, the focused hazard command failed twice against the old
fixture (exit 1, `/tmp/khufu-123-replicas-red.out`). The updated record passed
13 tests (exit 0, `/tmp/khufu-123-replicas-green.out`), including a new
reversal of the nodes and replicas roles. Independently claiming that replicas
create secondaries or that one establishes high availability failed the
observation check (`/tmp/khufu-123-replicas-mutations.out`). The 232 Python
lines and 129 TOML lines fit the current allowances. Ruff, ty and CodeScene
passed. The two full gate records above predate this change.

### Replica correction qualification

At `4a107ea6bb4cbab38b9a8227b0443ee50550bbf5`, all nine commands under Concrete
steps exited 0 in sequence. Logs are
`/tmp/<target>-khufu123-replica-caveat.out`. The suite passed 231 tests,
including 13 hazard cases. Hosted runs 52127987703 and 52127987666 passed. The
earlier assessment request reused an obsolete 156-test count. The PR
description now gives the verified result.

The comparison from `d41bd84` to `87771db` on #72 changes the replay plan and
test documentation only. The hazard sources, mappings and upstream blob
identities are unchanged. Recheck the predecessor at landing.

### Module documentation and integrated preview

Review 8123870412 confirmed the indexing scope. The eight pending cases cover
five design paragraphs. Four reversal controls now run, including the replica
case. The assessment request counted only the three original controls. The
module documentation identifies the register and the design and roadmap checks.
Naming the normalized paragraphs and case inventories keeps the same assertions
within 235 Python lines.

Hosted runs 52129408782 and 52129408849 passed at
`8beb4aaeb2d7b673769a12411904065ba67ebc4f`. The API lists the original PR base
`d41bd84` and the review identified `87771db` in the merge logs. Neither run
qualifies the integration of `ad5efa716f181ea377304b87f849b2b75ac6fb8a`.

After integrating that predecessor and correcting the module documentation, the
following command passed 111 tests (exit 0, `/tmp/khufu-123-ad5efa7-docs.out`).
Ruff, ty, DF12 lint and Vulture passed. CodeScene scored the hazard module
10.00. All eight cases still require downstream behavioural evidence.

```sh
uv run --locked pytest -q tests/test_source_hazards.py tests/test_episodic_baseline.py tests/test_episodic_creation.py
```

For candidate `c04bec5490044d6bd824264c58fc97cac156fe6c` on `ad5efa7`, all nine
integration gates exited zero. The sequence was `make fmt`, `make check-fmt`,
`make typecheck`, `make lint`, `make test` (249 passed),
`make test-workflow-contracts`, `make audit`, `make markdownlint` and
`make nixie`. Hosted runs 52131059851 and 52131059862 both passed. This
qualifies the register against that baseline revision. It leaves all eight
behavioural cases pending.

The bounded logs for `c04bec5` are listed in gate order below. Audit excluded
the unpublished local project. Local actionlint left ShellCheck to CI.

```text
/tmp/fmt-khufu123-ad5efa7.out
/tmp/check-fmt-khufu123-ad5efa7.out
/tmp/typecheck-khufu123-ad5efa7.out
/tmp/lint-khufu123-ad5efa7.out
/tmp/test-khufu123-ad5efa7.out
/tmp/test-workflow-contracts-khufu123-ad5efa7.out
/tmp/audit-khufu123-ad5efa7.out
/tmp/markdownlint-khufu123-ad5efa7.out
/tmp/nixie-khufu123-ad5efa7.out
```

### Predecessor reconciliation after review 8124142762

The merge with `45b1943423d86744595ddae926bb76363d65092e` retains both the
temporary file close check and the hazard guidance. The design blob remains
`d88b5e9b1694709dc2168628e8289190a3fa3c6e`. The final merge used
`ee7b06a9b941b4be9742e609c8dbfbbe3a26fcad`. All nine gates above exited zero,
including 286 tests. Each literal Make target has a corresponding log at
`/tmp/<target>-khufu123-ee7b06a.out`. Earlier hosted runs covered the previous
baseline only.

The focused command above passed 148 tests on this integration (exit 0,
`/tmp/khufu-123-45b1943-focused.out`).

The subsequent integration of `51b88aa` with `e7a9558` also passed all nine
gates with 286 tests. Logs are at `/tmp/<target>-khufu123-e7a9558.out`. The
latter predecessor carries the instrumented-loader correction.

The pricing evidence correction in `f6a83ae` merged with `942fe73` as
`ffe3e1f`. It changes the baseline checks and leaves all eight hazards open.
The Make targets `fmt`, `check-fmt`, `typecheck`, `lint`, `test`,
`test-workflow-contracts`, `audit`, `markdownlint` and `nixie` each passed. The
suite passed 293 tests. The audit excluded the unpublished local package. The
local logs are at `/tmp/<target>-khufu123-merged-f6a83ae.out`.

### Both baseline records together

After #72 landed, #59 integrated the same squash. The comparison then targeted
the Corbusier baseline PR at `105fe28`, the remaining open prerequisite. The
combined candidate `0c54bb6` plus `105fe28` passed the nine Make targets above,
including 298 tests. The logs are at `/tmp/<target>-khufu123-105fe28.out`. No
hazard changes state because of this integration.

### Local verification on the updated stack

The nine local gates tested the integration of
`17945c3c96689b68700e35cf7fb1efbadcd30259` with
`8aacad2eb62c28ba3363d529c51903cf0791706b`. The suite passed 303 tests. The
audit excluded the unpublished local package. Reconstructing the clean merge
from the two parents gives tree `885f66b3357601c30c3ce3d75979cab61bb34ee2`. The
gate logs omit the tree ID. The published tree
`f7dd4b9898a4572a35dd5037f1dab4662925addc` differs only in this ExecPlan.

```sh
git merge-tree --write-tree 17945c3 8aacad2
git diff --stat 885f66b3357601c30c3ce3d75979cab61bb34ee2 2e15d3c
```

Each local gate exited zero. The test target used one pytest worker. The logs
follow in execution order.

- `make fmt` — `/tmp/fmt-khufu-roadmap-1.2.3-integrated.out`
- `make check-fmt` — `/tmp/check-fmt-khufu-roadmap-1.2.3-integrated.out`
- `make typecheck` — `/tmp/typecheck-khufu-roadmap-1.2.3-integrated.out`
- `make lint` — `/tmp/lint-khufu-roadmap-1.2.3-integrated.out`
- `make test` — `/tmp/test-khufu-roadmap-1.2.3-integrated.out`
- `make test-workflow-contracts` —
  `/tmp/test-workflow-contracts-khufu-roadmap-1.2.3-integrated.out`
- `make audit` — `/tmp/audit-khufu-roadmap-1.2.3-integrated.out`
- `make markdownlint` — `/tmp/markdownlint-khufu-roadmap-1.2.3-integrated.out`
- `make nixie` — `/tmp/nixie-khufu-roadmap-1.2.3-integrated.out`

The later documentation checks used
`/tmp/<target>-khufu-roadmap-1.2.3-evidence.out`.

### Hosted verification at `2e15d3c`

The assessed head was `2e15d3c9ad0c8664e0fcadc866828c3f557d183c` against
`8aacad2eb62c28ba3363d529c51903cf0791706b`. The local suite passed 303 tests.
Hosted
[Act Validation](https://github.com/leynos/khufu/actions/runs/52143769053) and
[CI](https://github.com/leynos/khufu/actions/runs/52143769118) passed on that
head. PR #59 has since advanced. Require its merge first, then verify the
landed base, integrated head, local gates, required hosted checks and formal
review before merging this increment.

The eight hazards remain pending with their assigned owners. The manual Helm
render check remains separate from this indexing receipt.

### Reversed observation coverage

Hosted Act validation 52145320240 and CI 52145320108 passed at
`b5559b2eee768826781819d61653660aaf953b88`. The property review correctly
identified that four explicit reversals covered only four of 26 distinct role
pairs. The current module consumes all 235 lines. Allow 250 lines for one
focused repair using the existing Hypothesis dependency. Preserve the four
named examples and draw from all unequal role pairs in each case. Check
exhaustion of the finite domain and weaken the comparison in an isolated copy
to verify a previously uncovered reversal fails.

The register independently yielded the same 26 unordered pairs across eight
cases as the strategy. The focused run used
`uv run --offline --locked pytest -q tests/test_source_hazards.py --hypothesis-show-statistics`.
All ten tests passed. Hypothesis exhausted the domain with 26 passing examples
and no invalid inputs. Bypassing the comparison for `KH-HZ-GHILLIE-DRIVER`
alone in the disposable copy produced one failure and nine passes. The reported
counterexample swapped `driver` and `group`. Logs are `/tmp/73-property.out` and
`/tmp/73-driver-mutation.out`. Ruff, ty and Pylint passed. The revised module
uses 243 lines.

### Predecessor integration and deterministic reversal coverage

At `2add85fdeaf3b1e3a89fc608f7e57f6809b60a90`, the local gates passed in order.
The logs are `/tmp/<target>-khufu123-pr73.out` for `fmt`, `check-fmt`,
`typecheck`, `lint`, `test` (300 passed), `test-workflow-contracts`, `audit`,
`markdownlint` and `nixie`. Hosted Act validation 52148595539 and CI
52148595492 passed. Assessment 8127058891 reports the hosted checkout merged
that head into `510c2ac`, whereas the assessment comparison used `8aacad2`.

Integrated `510c2ac9a614b676b1f554e8489b016a52bf47da` from PR #59 without
rewriting either branch. The previous 243 lines leave seven of 250. Allow 260
lines to share one rejection check between the four explicit examples, the
generated cases and deterministic enumeration. Sampling can exhaust the finite
input space but cannot guarantee that every pair runs every time.

The integrated focused run passed 46 tests across hazards and Corbusier. All 26
named pairs ran, and Hypothesis generated 26 passing examples. In a disposable
copy, bypassing only the Ghillie driver case failed exactly its three
deterministic pairs. The other 23 passed. See `/tmp/73-all-pairs.out` and
`/tmp/73-all-driver-red.out`. Ruff, ty, Nose and Pylint passed. The module uses
253 lines.

### Integrated gate evidence for PR #73

Candidate `55478b69c8c26441d60eb58e8f733d677409ff11` has tree
`5b401b552a78353a5fdc330d1ecf91cbf16ec198`. Each command under
[Concrete steps](#concrete-steps) exited zero in order. The logs are
`/tmp/<target>-khufu123-510c2ac.out` for `fmt`, `check-fmt`, `typecheck`,
`lint`, `test`, `test-workflow-contracts`, `audit`, `markdownlint` and `nixie`.
Pytest ran with one worker and passed 326 tests in 5.55 seconds. Local
actionlint disabled its ShellCheck integration. The audit excluded the
unpublished local package `khufu-cli` 0.1.0.

[CI](https://github.com/leynos/khufu/actions/runs/52150741784) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52150741800)
passed on GitHub merge `8abc0563858d688855cb7e9b3acdf4d5f41072af` of that
candidate into `510c2ac9a614b676b1f554e8489b016a52bf47da`. The hosted test
count also reached 326. This verifies the register and its assignments. All
eight hazards remain pending until their owners supply behavioural evidence.
