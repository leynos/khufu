# 2.3.1. Freeze build inputs and qualify image identity

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: APPROVED (review corrections incorporated; implementation not started)

Branch: `roadmap-2.3.1`

Roadmap item: `2.3.1` in `docs/roadmap.md`

## Purpose / big picture

An asynchronous build must use the exact source content reviewed when its plan
was created. A Git commit alone is insufficient because tracked files may be
modified and untracked files may be build inputs. Khufu stages and fingerprints
the complete permitted build context, Dockerfile, build parameters, and
platform. Before executing the build it verifies that the staged content and
plan still match. Podman builds a fully qualified image name with a unique tag,
and Khufu records the image ID or OCI digest separately from the content
fingerprint.

This task builds and identifies images. It does not export archives or import
images into kind. Archive transport and cleanup belong to 2.3.2.

## Conformance basis

- Roadmap 2.3.1 requires 2.2.2. This candidate starts at
  `9e1870a73a09bdc25eb525ed2fceb40e45d6948e` (PR #74); verify exact base/head
  and integrate its predecessor branch before implementation.
- `docs/khufu-design.md` §§4.1, 5, 8.4, 10.1–10.5, 11, and 13 define frozen
  plans, command effects, image identity, bounded outcomes, and provenance.
- `docs/terms-of-reference.md` and `docs/context.md` constrain the fixed
  rootless Linux substrate and identify consumer-specific validation.
- Accepted ADR 0002 fixes rootless Podman and kind. ADR 0003 constrains
  supervised asynchronous jobs. Do not change either decision.
- Planned consumer witnesses are Episodic revision
  `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` and Ghillie revision
  `bbdfa6177783d620ec905c1f3171669bdb07c6a1`. Verify the exact revisions and
  their build inputs before qualification. These are source witnesses; an image
  build result does not prove application runtime parity.

## Constraints

- Freeze uncommitted and untracked inputs as well as tracked files. The staged
  context is immutable for the build lifetime and is content-addressed.
- Encode the fingerprint canonically using sorted normalized relative paths
  and length-framed fields for path, entry type, mode, link target, and file
  bytes, plus Dockerfile bytes, build arguments, platform, and effective ignore
  rules. Reject paths escaping the declared root and links resolving outside
  it. Document the exact framing and version it as part of the fingerprint
  contract.
- Determine the effective Podman ignore semantics for `.containerignore`,
  `.dockerignore`, Dockerfile-specific ignore files, and nested ignore files
  from the installed Podman/Buildah version. Do not assume Docker behaviour or
  silently stage a file that the builder excludes, or exclude one it includes.
- Recheck both the original source tree and the frozen stage after plan
  creation and immediately before build invocation. A mismatch in either fails
  before Podman is called. Never silently restage or update the plan hash.
- Persist durable build intent before invoking Podman and record the outcome
  and image identity after completion using the 2.2.2 job/step intent and
  outcome boundary. Recovery must distinguish not-started, running, failed, and
  successful outcomes without guessing from a mutable tag.
- Use rootless Podman only, through the private 1.3.4 Cuprum catalogue and
  typed builders. Do not add Docker, k3d, rootful fallback, or a public command
  injection surface.
- Use a fully qualified image name and unique build tag. Record source content
  fingerprint, plan/build parameters, image name, and resulting image ID or OCI
  digest as separate typed fields.
- Parallel jobs have disjoint staging paths, unique image tags, and distinct
  future export-path reservations. Do not create or transport image archives in
  2.3.1; archive export and kind import are 2.3.2.
- Keep consumer-domain behaviour separate. Episodic and Ghillie builds are
  actual application inputs, not synthetic substitutes. Their image build
  success does not close their database, Secret, migration, or report-domain
  acceptance.
- No new dependency is expected. Do not change accepted ADRs or consumer
  repositories in this Khufu task.

## Tolerances

Compare to the verified 2.2.2 predecessor. Count changed non-ExecPlan files with
`git diff --name-only BASE...HEAD`; use `git diff --numstat` and classify
hunks by purpose. Python production/tests are code; declarative settings are
configuration; prose outside ExecPlans is documentation. Exclude all ExecPlan
files from every budget.

Prior plans establish the private command catalogue and durable job boundary.
This task adds staging, fingerprint verification, unique build identity, and
build qualification. Reuse those boundaries and keep archive handling out of
scope.

- Files: stop above 14 changed non-ExecPlan files.
- Code: stop above 550 net lines.
- Configuration: stop above 100 net lines.
- Documentation: stop above 140 net lines, excluding ExecPlans.
- Interface: stop if a second build engine or production extension point is
  required.
- Dependencies: stop if a new dependency is required.
- Architecture: stop if archive transport, kind import, rootful Podman, or
  Docker compatibility is needed to qualify 2.3.1.
- Iterations: stop after three focused repair rounds per milestone.
- Ambiguity: stop if the exact content covered by the frozen fingerprint
  cannot be determined from the accepted design.

## Risks

- Risk: a working-tree change races with staging. Severity: high. Likelihood:
  medium. Mitigation: stage from a stable snapshot and verify the source
  fingerprint immediately before execution; fail on mismatch.
- Risk: a symlink or ignore rule omits a build input. Severity: high.
  Likelihood: medium. Mitigation: test tracked, untracked, ignored, nested,
  symlinked, and Dockerfile-specific inputs and document exact inclusion rules.
- Risk: parallel builds overwrite one another's stage or image tag. Severity:
  high. Likelihood: medium. Mitigation: use unique job-scoped paths/tags and
  prove pairwise disjointness with concurrent controlled builds.
- Risk: an image name resolves to a short or stale identity. Severity: high.
  Likelihood: medium. Mitigation: require fully qualified name, capture the
  actual Podman image ID/digest, and verify it independently from the content
  fingerprint.

## Progress

- [x] Read roadmap 2.3.1 and design §8.4.
- [x] Establish boundaries for dirty inputs, qualified image identity, parallel
  jobs, and archive transport.
- [ ] Review the fingerprint coverage and failure controls.
- [ ] Implement immutable staging and pre-build drift detection.
- [ ] Build actual Episodic and Ghillie images with rootless Podman and capture
  qualified identities.
- [ ] Verify concurrent isolation and recoverability.

## Surprises & discoveries

- The roadmap's parallel-build criterion mentions archive paths, while 2.3.2
  owns archive export. For 2.3.1, reserve disjoint future export-path
  identifiers in job metadata and prove no collisions without creating or
  transporting archives.
- A successful image build establishes buildability and image identity only.
  It does not prove the Ghillie image contains `asyncpg` or that either
  application passes domain smoke tests.

## Decision log

- Freeze content before the asynchronous execution boundary. Execution checks
  the frozen fingerprint and never silently replaces it with newer source.
- Treat image identity and source fingerprint as different evidence: record
  both and never derive one from the other.
- Keep image archive export and kind import in 2.3.2.

## Outcomes & retrospective

Not started. Record staging rules, fingerprint components, image IDs/digests,
consumer revisions, concurrency results, and remaining limitations here.

## Verification plan

Model the staged context as a finite map of normalized relative paths to
length-framed records containing path, entry type, mode, symlink target, and
file bytes. Include Dockerfile, effective ignore rules, explicit build
parameters, and platform in the versioned canonical encoding. The staging
operation is deterministic for the same source snapshot and parameters. Any
relevant input change after plan creation causes pre-build refusal. A
successful build records one qualified image name/tag and one independent image
ID or OCI digest.

Verify these obligations:

1. Canonical encoding is deterministic and unambiguous. Independent mutations
   to path, type, mode, symlink target, bytes, Dockerfile, effective ignore
   rules, build args, or platform alter the fingerprint. Include tracked and
   untracked inputs, additions, deletions, and renames.
2. Paths outside the declared root and symlinks escaping it are rejected.
   Test `.containerignore` versus `.dockerignore` precedence,
   Dockerfile-specific ignore files, ignored nested sentinels, nested contexts,
   and `.git`. Confirm the staged file set matches the effective Podman build
   context for the exact installed version.
3. Mutating either the original source or only the frozen stage after plan
   creation makes the build fail before the Podman command sentinel is invoked.
   Include separate stage-only tamper controls. No implicit refresh occurs.
4. Two parallel builds receive non-overlapping immutable staging locations,
   unique qualified tags, and disjoint future archive-path reservations. No
   archive is created or transported by this milestone.
5. Rootless Podman reports a real built image identity. The content fingerprint
   and image ID/digest are asserted as separate values. Record each base image
   reference, resolved digest, and whether it came from the local store or the
   configured registry. A failed base acquisition does not fall back to an old
   application image. No short-name lookup or application image pull is used.
6. Episodic and Ghillie builds use their pinned Dockerfiles and contexts. Their
   image names are fully qualified, and image identity is read from Podman.
   Record failures, resource constraints, and teardown of only task-owned
   staging/build objects.
7. Durable intent is recorded before build effects and outcome after completion.
   Interruption and retry preserve staging ownership, do not delete another
   job's path, and either reproduce the same planned content or refuse when
   that content is gone or changed.

Use pytest and Hypothesis for path/content variations and state transitions.
For the actual pinned Episodic and Ghillie revisions, build and install the
Khufu wheel into isolated runtime environments outside each checkout. Verify
that the builder receives the actual Dockerfile/context paths and that a
context sentinel present in each pinned source is fingerprinted and visible in
the frozen stage if and only if the installed Podman ignore semantics include
it. Record qualified image and base-image identities. Ghillie revision
`bbdfa6177783d620ec905c1f3171669bdb07c6a1` previously failed its final pip
install because Git was unavailable in the image build. Capture that failure
without exposing credentials, clean only task-owned staging and image objects,
and make no Ghillie runtime-parity claim until the consumer correction and
image acceptance task prove it.

Use CmdMox for exact build argv, environment, stdin/stdout/stderr,
cancellation, and pre-build refusal. Add separate negative controls that omit
an untracked input from hashing, fail to recheck drift, reuse a tag, and
allocate a shared stage path. Each control must fail its intended substantive
assertion and be reverted before the green run. Avoid a mutation suite that
executes two real container builds concurrently merely to prove a fake path
invariant.

## Interfaces and dependencies

Reuse the durable job/step intent and outcome types from 2.2.2 and the typed
Podman builder from `khufu/adapters/commands` introduced in 1.3.4. Reuse its
locked private catalogue and preserve its argument validation. Confirm exact
integrated names before implementation. Staging and fingerprint calculation
belong behind the existing filesystem/build ports; pure fingerprint inputs and
drift decisions belong in domain/application code. Do not place mutable stage
paths or build credentials in public plan fields.

No new dependency is planned.

## Plan of work

### EP-M1. Freeze and fingerprint staged content

Write tests first for dirty tracked files, untracked files, nested files,
Dockerfile and argument changes, symlink escapes, and path normalization.
Specify the canonical length-framed encoding for normalized paths, type, mode,
link target, bytes, Dockerfile, build parameters, platform, and effective
ignore rules. Reproduce the exact ignore semantics of the installed Podman
version, including `.containerignore`, `.dockerignore`, Dockerfile-specific
files, and an ignored nested sentinel. Define the permitted input inclusion
rules and implement a job-owned immutable stage. Prove a working-tree mutation
after plan creation is detected before the builder is called. Add bounded
recovery for partial staging and interruption.

### EP-M2. Build with qualified, unique identity

Through the existing locked typed Cuprum builder, persist intent and build from
the frozen stage with rootless Podman, a fully qualified name, and unique
job-scoped tag. Recheck source and stage before invocation. Capture the image
ID or OCI digest from Podman and record it separately. Verify all argv is typed
and no archive export, kind import, image pull, or short-name fallback occurs.

### EP-M3. Parallel and consumer qualification

Run controlled parallel builds from two staged snapshots and verify disjoint
stage paths, tags, and future archive reservations. Build the actual pinned
Episodic and Ghillie inputs from an installed Khufu wheel outside each consumer
checkout on the managed rootless Podman host. Assert the actual context
sentinel and builder invocation. Record exact consumer revision, Khufu
candidate, base-image acquisition and digest, image name, image ID/digest,
content fingerprint, commands, exit status, and owned-resource cleanup. Capture
Ghillie's known final pip install failure and do not claim parity until fixed
and separately proven. Do not claim runtime parity or perform archive transport
in this task.

## Concrete steps

Working directory: the `roadmap-2.3.1` worktree. Confirm the direct predecessor
and exact candidate branches before integration. Begin with focused red tests,
then run all repository gates sequentially:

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

Capture command, exit status, revision, and bounded log path. Run host-only
rootless Podman qualification separately from ordinary gates. Build consumers
sequentially unless the specific concurrency milestone is running controlled
parallelism. Do not overlap uncontrolled compiler or container builds.

## Validation and acceptance

- A frozen build context includes dirty and untracked inputs and all declared
  build parameters and platform fields.
- Stale content is refused before Podman invocation.
- Qualified image names/tags are unique and the image ID or OCI digest is
  recorded independently from the content fingerprint.
- Concurrent jobs do not share staging or future archive reservations.
- Pinned Episodic and Ghillie images build using rootless Podman and their real
  application contexts.
- This task performs no image archive export, archive transport, kind import,
  or deployment. Those are 2.3.2 and later.
- Repository gates pass, and host-only build evidence is recorded separately.

## Idempotence and recovery

Staging and fingerprint calculation are repeatable for unchanged inputs. A
changed or missing frozen stage causes explicit refusal rather than silent
reconstruction from a dirty working tree. Cleanup may remove only the job-owned
stage and image tag after confirming their recorded ownership. On interruption,
preserve enough metadata to decide whether to resume the exact stage or safely
refuse and start a newly planned job. Never delete unrelated images or paths
based only on a shared prefix.

## Artefacts and notes

Record exact consumer and candidate revisions, input fingerprint, qualified
image name/tag, image ID or OCI digest, base image references/digests and local
versus registry acquisition, Podman version, build parameters, commands, exit
status, concurrency evidence, and cleanup result. Do not store credentials,
full build logs, or plaintext secret values in the plan.

## Milestones and plateaus

- EP-M1: immutable stage and drift detection; verify all relevant inputs and
  pre-build refusal.
- EP-M2: qualified Podman build and independent image identity.
- EP-M3: concurrent isolation and actual Episodic/Ghillie image builds.

## Revision note

- 2026-12-27: Initial plan drafted from roadmap 2.3.1 and design §8.4 on
  candidate `9e1870a73a09bdc25eb525ed2fceb40e45d6948e`. Archive export and kind
  import remain in 2.3.2; parallel archive-path safety is covered with disjoint
  reservations only.
- 2026-12-27: Review specified canonical length-framed fingerprint fields,
  effective ignore-rule qualification, independent source and stage rechecks,
  stage-only tampering, durable intent/outcome, base-image acquisition
  identity, installed-wheel consumer-context sentinels, and Ghillie's known
  Git-dependent final pip failure. Approved for implementation; no parity claim
  is allowed for the failing Ghillie build.
