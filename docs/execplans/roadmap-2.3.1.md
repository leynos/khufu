# 2.3.1. Freeze build inputs and qualify image identity

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: IN PROGRESS. The installed supervised adapter reproduced the warm
Episodic build, the pristine Ghillie failure and the repaired Ghillie build.
All nine gates passed on `afc24f5` with 1,916 tests and ten snapshots. Both
hosted workflows passed. The earlier 1,795-test runs qualified the previous
recovery base. At `4214313`,
[hosted lint and tests](https://github.com/leynos/khufu/actions/runs/52516621570)
and
[workflow validation](https://github.com/leynos/khufu/actions/runs/52516621544)
passed. The earlier explicit isolated wheel test built two minimal offline
contexts using the direct freeze path. Separate tests cover supervised staging.
Cold builds and qualification after the predecessor lands remain open.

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
  their build inputs before qualification. Keep that Ghillie revision as the
  failure control. The corrected image witness is PR 271 at
  `fcd348bb52c7dd934aeca7973ce43e4a443657ae`. These source witnesses do not
  establish application runtime parity or adoption.

## Constraints

- Freeze uncommitted and untracked inputs as well as tracked files. Use a
  content-addressed private stage, exclusive worker ownership and preflight and
  completion checks. Refuse observed changes during execution. This does not
  enforce isolation against another process with the same UID.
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
  outcome boundary. Recover a pre-dispatch reservation, uncertain dispatch,
  definite failure or verified success. Never infer process liveness or replay
  from an uncertain dispatch. A mutable tag cannot establish an outcome.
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
- Use `cmd-mox==0.2.0` only in the locked development group for executable
  tests. Do not change accepted ADRs or consumer repositories here.

## Tolerances

Compare to the verified 2.2.5 predecessor. Count changed non-ExecPlan files with
`git diff --name-only BASE...HEAD`; use `git diff --numstat` and classify
hunks by purpose. Python production/tests are code; declarative settings are
configuration; prose outside ExecPlans is documentation. Exclude all ExecPlan
files from every budget.

Prior plans establish the private command catalogue and durable job boundary.
This task adds staging, fingerprint verification, unique build identity, and
build qualification. Reuse those boundaries and keep archive handling out of
scope.

- Files: review the revised scope below before adding unrelated files.
- Code: the cumulative approved ceiling is 5,125 net Python lines, including
  the installed and contention amendment. The delta from `105b004` to `f4525d8`
  is 4,793.
- Configuration: stop above 100 net lines.
- Documentation: the cumulative approved ceiling is 345 net lines outside
  ExecPlans. The same comparison adds 271.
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

- [x] Integrate typed supervision and job controls at `ae6c910`.
- [x] Record the procedure amendment at `cb309e5` and exercise its original
  caller-side controls at `8659692`.
- [x] Implement the reviewed `a3ad3d7` repair and qualify the installed
  supervisor with real process exits.
- [x] Repeat all nine gates and hosted checks on the production repair.
- [x] Reproduce the SlipCover loader failure and verify the four repaired cases
  and the ownership mutation at `2002737`.
- [ ] Requalify after the final predecessor lands.
- [x] Read roadmap 2.3.1 and design §8.4.
- [x] Establish boundaries for dirty inputs, qualified image identity, parallel
  jobs, and archive transport.
- [x] Review the fingerprint coverage and failure controls.
- [x] Implement private staging and pre-build drift detection.
- [x] Build pinned Episodic with rootless Podman and verify its image ID.
- [x] Record the earlier warm Ghillie build on the corrected consumer export.
- [x] Qualify the pinned correction with the integrated Khufu wheel on warm
  layers.
- [x] Verify concurrent isolation and recoverability.
- [x] Integrate the combined catalogue and submission predecessor locally.
- [x] Pass full local and hosted gates on `3c66552`.
- [x] Repeat acceptance after integrating `dc9bd2d` through `1595600`.
- [x] Record the hosted coverage failure after review 8126269112.
- [x] Integrate the version 5 predecessor, exercise receipt migration and
      retention, and requalify the wheel against Ghillie `fcd348b`.
- [x] Record all nine gate results and separate coverage on `da0e6687`.
- [x] Reconcile the schema verifier on `1722f32` and add failure controls.
- [x] Repeat full gates, project coverage and hosted review on `46b9e81`.
- [x] Repair the receipt and builder findings in assessment 8127784989.
- [x] Repeat installed consumer and builder evidence after these repairs.
- [x] Repeat full gates, coverage and hosted assessment at `d90ec59`.
- [x] Repeat warm qualification after the ignore-rule repairs at `2ebc4d9`.

## Surprises & discoveries

- The roadmap's parallel-build criterion mentions archive paths, while 2.3.2
  owns archive export. For 2.3.1, reserve disjoint future export-path
  identifiers in job metadata and prove no collisions without creating or
  transporting archives.
- A successful image build establishes buildability and image identity only.
  It does not prove the Ghillie image contains `asyncpg` or that either
  application passes domain smoke tests.

## Decision log

- Use the locked development-only `cmd-mox==0.2.0` to intercept Podman at
  the executable boundary while keeping the catalogue and its argument
  construction real. The installed runtime has no such dependency.

- Freeze content before the asynchronous execution boundary. Execution checks
  the frozen fingerprint and never silently replaces it with newer source.
- Treat image identity and source fingerprint as different evidence: record
  both and never derive one from the other.
- Keep image archive export and kind import in 2.3.2.

## Outcomes & retrospective

The versioned encoding and integration interface are in the developer guide.
The installed receipts below separate dirty and pristine builds. No application
runtime or archive transport is qualified here. The production recovery adapter
now owns the live process and pinned directories previously held by the test
harness. It does not recover after supervisor loss.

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
4. Two parallel builds receive non-overlapping private staging locations,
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

The only added dependency, `cmd-mox==0.2.0`, is for development tests.

## Plan of work

### EP-M1. Freeze and fingerprint staged content

Write tests first for dirty tracked files, untracked files, nested files,
Dockerfile and argument changes, symlink escapes, and path normalization.
Specify the canonical length-framed encoding for normalized paths, type, mode,
link target, bytes, Dockerfile, build parameters, platform, and effective
ignore rules. Reproduce the exact ignore semantics of the installed Podman
version, including `.containerignore`, `.dockerignore`, Dockerfile-specific
files, and an ignored nested sentinel. Define the permitted input inclusion
rules and implement a job-owned private stage. Prove a working-tree mutation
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
- Build pinned Episodic and corrected Ghillie `fcd348b` using rootless Podman
  and their real application contexts. Preserve pristine Ghillie `bbdfa61` as a
  failure control. Record warm builds separately from cold qualification.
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

- EP-M1: private stage and drift detection; verify all relevant inputs and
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

## Initial integration and scope review

Checkpoint `02606b95789ce7417c0d851c300dacf4ece6e0bd` is based on PR #74 at
`9e1870a`, targeting `59f8c60`. The unmerged PR #61 at
`23f94bdd25834f4be181a4752a64059596d6b3bd` targets `529931e`. Only its command
adapter package initializer is staged temporarily. The leased experiment
`khufu-231-inputs` retains `catalogue.patch` with SHA-256
`2bb32c9c733139aea981d8ae769f262f1ae4842bd5d6235528ec51fcc0d0a3a6`. Reconcile
the genuine predecessor before publishing. The lead approved 950 net
implementation and test lines for durable intent, staging, matching and
qualification, plus the development-only CmdMox 0.2.0 wheel used in 2.1.1.

Four small rootless builds with `FROM scratch`, `COPY . /seen/` and
`--pull=never --no-cache --layers=false --output type=local,dest=...` on Podman
5.8.2 and Buildah 1.43.1 established precedence. With an explicit Dockerfile,
the first applicable file in order was `Dockerfile.dockerignore`,
`Dockerfile.containerignore`, `.containerignore`, then `.dockerignore`. A root
glob matched a root Python bytecode file only. A nested ignore file did not
exclude its sibling. The copied records included the Dockerfile and
`.git/description`. Each uniquely tagged fixture image was removed only after
its inspect identity equalled the builder's ID file.

## Verification evidence

The initial focused test failed on the missing staging adapter. After
implementation and restoration of all four controls the following suite passed
41 tests.

```sh
.venv/bin/python -m pytest -q tests/test_frozen_images.py tests/test_step_intents.py \
    tests/test_import_boundaries.py::test_production_dependencies \
    tests/test_substrate_fitness.py::test_the_package_introduces_no_plugin_surface
```

Omitting an untracked record defeated the mutation assertion. Skipping the
preflight reached the premature-build sentinel on both source and stage
tampering. A constant tag failed the independent name assertion. A shared
directory failed exclusive creation in the parallel test. All four modified
runs exited 1. Two simultaneous intercepted builds independently recovered
their tagged identities. The interrupted attempt retained only the intent and
rejected a second submission. Ruff, ty, Pylint, DF12, Vulture, duplication,
spelling and docstring checks passed. CodeScene scored the six files 10.00.
Relative to the overlay, the patch has 931 Python lines, 25 configuration lines
and 70 guide lines across ten files outside this plan.

## Installed candidate

Built from the working implementation above `02606b9` plus the recorded
catalogue overlay. Wheel SHA-256 was
`86585c69cf146cbc5f966d95922f7878c06d8fdad1bf678480b094eef6867f17`.

```sh
export UV_PYTHON=3.14
d=build/frozen-candidate
uv build --wheel --out-dir "$d"
uv venv --python 3.14 "$d/.venv"
UV_PROJECT_ENVIRONMENT="$d/.venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$d/.venv/bin/python" "$d"/*.whl
sha256sum "$d"/*.whl
root="$(git rev-parse --git-common-dir).scratch/experiments/khufu-231-inputs"
"$d/.venv/bin/python" -I "$root/pristine.py" "$root/episodic-$episodic_revision" </dev/null
"$d/.venv/bin/python" -I "$root/installed.py" "$root/ghillie-$ghillie_revision" </dev/null
```

The two leased scripts require fresh private workspaces. The first ledger setup
rejected a setgid directory inherited from the parent. Setting the newly
allocated workspace itself to mode 0700 before preparing the ledger resolved
that without changing ledger policy. The installed probes confirmed the
imported adapter belonged to the isolated environment. They registered a job
and step, selected Linux amd64, root context and root Dockerfile with no build
arguments, then executed the durable step. They reopened the ledger to verify
both intent inputs and the observed outcome reference.

The generated calls were as follows, with private paths and unique names
substituted at execution. Build streams were discarded.

```sh
podman --remote=false build --pull=never --platform linux/amd64 \
    --file "$stage/Dockerfile" --tag "$name" --iidfile "$owner/iid" "$stage"
podman --remote=false image inspect --format '{{.Id}}' "$name"
```

Local image inspection before and after the probes found unchanged manifest
digests. The frozen recipes retain the consumer spelling of the Python base. No
application image lookup by short name or registry fallback was used.

- Episodic builder `ghcr.io/astral-sh/uv:python3.14-bookworm-slim` resolved to
  `sha256:e1869b1ddae289d6aa3c76649d0b663c11cb3215371146bf7dce95c821935fea`.
- Episodic runtime `docker.io/library/python:3.14-slim` resolved to
  `sha256:8548aabd3961a19911cca28aabb3791b9301a018a99af27e5105b49db1b15b12`.
- Both Ghillie stages used the local `docker.io/library/python:3.14-slim`
  pinned by the recipe to
  `sha256:6a27522252aef8432841f224d9baaa6e9fce07b07584154fa0b9a96603af7456`.

### Dirty context and drift

The shared Episodic checkout contained generated bytecode in addition to the
pinned files. Its stage fingerprint was
`a5eec788101c21af2b6bbeace1e033c48b90aeec8d3dc46c378cd10e1f249cf4`. The build
recorded success for `localhost/khufu/build:d13883c1bca14d9c8a8ee1256f7a0b19`
with ID
`sha256:e2cee7b8140496b5c698ba20999cbee676920966eca8fc556ac33283c93d0fd6`. The
optional post-build check then failed with source drift. Six new cache entries
appeared in the shared source while the private stage retained its original
fingerprint. The harness exited 1. An independent check confirmed the stored
observation and stage. No shared source files were removed. The subsequent
pristine runs used separate source exports from the pinned commits.

### Pristine Episodic

Revision `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` built successfully. The
checked recipe and project metadata matched source bytes. The root ignore file
excluded the tests directory. The harness exited zero. Free space was 48 GiB
before and after this run.

- Fingerprint
  `75d4e75cde3990778bc78f8d0c17027b49d8671a57e171e54a978f085f4809b0`.
- Tag `localhost/khufu/build:32681d96981240d2adddb69e910262ef`.
- ID `sha256:5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83`.
- Manifest
  `sha256:da05fb7c6ffc5bb89c903b3a5ba81a8c935b0d11cdc2a71d101f8c227a3fea37`.

### Pristine Ghillie

Revision `bbdfa6177783d620ec905c1f3171669bdb07c6a1` retained its tests
directory and verified the recipe and project metadata. The fingerprint was
`c5fae0b3194417b66a230b10c67ef862ac45ba1ac472a80e88eae8772b62db6e`. The build
returned non-zero. The reopened ledger recorded failure. The harness mapped
that outcome to exit 7. There was no image ID and `podman image exists`
returned 1 for the reservation
`localhost/khufu/build:fa77724ff7c542c6b2dfe6269e3e4380`. Earlier consumer
evidence identified missing Git at the final pip install. This run discarded
child output and does not establish that diagnosis independently.

### Teardown

Removed the two verified Episodic tags with
`podman image rm --no-prune "$name"` only after comparing their independently
inspected IDs with the pinned receipts. Removed the three job-owned stage
directories after identity and ledger checks. Did not prune shared layers,
change consumer files or export image archives. The leases retain only
temporary probe inputs and evidence, not release receipts.

## Integrated predecessor and receipt verification

After integration with `e4dab8efceac3b82c6cceb0fc730908219c2ebf7` the dead-code
check missed calls through the build port and dataclass initializer. Direct
tests now reject duplicate arguments, refuse a previously used reservation
through the concrete adapter and reject a conflicting image ID on inspection.
No lint allowance was added. Skylos, Ruff, ty, Pylint, DF12, duplication,
CodeScene and 49 focused tests passed. The Python total is now 949 lines within
the revised 950-line budget.

The clean runtime installation in `build/frozen-e4dab8e` used wheel SHA-256
`fc4ef8cb17498b56b6321f3765a1fa0d18d7acbd7e8e91b4ea719cf90338816a`. Both
installed versions reproduced both pristine fingerprints and the tests
directory inclusion checks. The original installed version reopened private
copies of both original ledgers and matched the input and outcome digests. The
new ledger rejected the prior development schema as unsupported. These are
cached build receipts and fresh staging checks, not fresh image builds.

Fresh `refresh.py` probes then used the same installed integrated wheel,
separate empty ledger directories and the same pristine source exports. Both
reopened the new schema, checked intent and outcome references and removed the
owned stage. Episodic reused the local layers, returned zero and reproduced the
exact earlier pristine image ID under the fresh tag
`localhost/khufu/build:5d8b5eca26ba4251b250d4adcf4be0d4`. Independent ID
verification preceded removal of only that tag. Ghillie again returned failure
with harness exit 7 and no ID. Its reserved tag
`localhost/khufu/build:12993e18d02d44fa832d9bcac4cf4090` was absent. Space
stayed at 47 GiB. The prior receipts remain separate.

## Earlier warm build with Ghillie PR 271

[Ghillie PR 271](https://github.com/leynos/ghillie/pull/271) moved the locked
installation to the builder and retained the absolute virtual environment path.
The
[consumer evidence](https://github.com/leynos/ghillie/blob/d87c539cf6be2fc90ef90c223dc119b73de15528/docs/execplans/khufu-2.3.1-runtime-build.md)
identifies a clean export of Ghillie
`99bd6af55e20d3cb0e210d16c5204c845a76aceb` plus the revised Dockerfile, two
guides and focused test before the evidence update. The Dockerfile SHA-256 was
`f3c15145e443ad0d15dd79edfe2ab6506bcfe471661ef86b2769f2c26fa69be9`. The
corrected fingerprint was
`2928675f3f4689921574cff7496abe8992dc3f2bb1913d2c57363fbb51557f9d`.

The earlier installed Khufu development wheel had SHA-256
`fc4ef8cb17498b56b6321f3765a1fa0d18d7acbd7e8e91b4ea719cf90338816a`. It combined
planning revision `02606b95789ce7417c0d851c300dacf4ece6e0bd` with frozen
staging, Podman, intent recording and the `e4dab8e` integration. The runtime
patch over `khufu/`, `pyproject.toml` and `uv.lock` had SHA-256
`1c4a969cb656793c55ca41dac3929c9f6fdaea9598959d55e9171ab84cdad3f5`.

The offline rootless build installed 27 packages using a private warm cache.
The installed probe reused the layers with
`--pull=never --platform linux/amd64` and reopened the ledger. Both builds
exited zero with image ID
`d8e69ff8945b7f3374a0701d238a81c243a08e72423cfdea483e0edfc8c56f8b` and manifest
digest
`sha256:e5295f533a54da4f25de0ef191d2c3ac063e0512c9f24f8d99182a00b05e78ca`.
Ghillie and native FemtoLogging imported as UID 1000. FemtoLogging matched
locked revision `691a73962df8f99308a82348d99c4f707c245e63`. The runtime lacked
build tools and refused a missing broker. With the stub broker enabled,
`/health` returned HTTP 200. The harness removed its container and private
stages. Both tags were removed after identity verification and both absence
checks exited 1. The image lacked `asyncpg`. Cold builds, report behaviour,
release and adoption remain unqualified.

## Combined catalogue and submission integration

The merge of `c41ecb5ab57e00fcc2180dbaefe19c865e47b441` into
`02606b95789ce7417c0d851c300dacf4ece6e0bd` retained both developer guide
sections. The staged package tree was
`e179b726fc1b320191afb7a8b52ea572f67d2d1f`. The following focused command
passed 92 tests. The installed results below use this integration.

```sh
.venv/bin/python -m pytest -q tests/test_frozen_images.py tests/test_step_intents.py \
    tests/test_import_boundaries.py::test_production_dependencies \
    tests/test_substrate_fitness.py::test_the_package_introduces_no_plugin_surface \
    tests/test_command_builders.py tests/test_command_builders_bdd.py tests/test_submission_consumers.py
```

### Installed combined candidate on pristine exports

The package tree above and `pyproject.toml` blob
`390e8ba4d9a44029d3e724e80cac46e368230c07` used source lock SHA-256
`65a4c6911c4999157429f1c8998a3e38ceb38e03061ea5f48eafcc98bea9f059`. The
isolated CPython 3.14.7 installation used wheel SHA-256
`25794ed62852ad0ce34fe996417cc22f1c7db3caaafe2689020d8b3df8c2d0b5`. In the
leased experiment `combined-c41ecb5.lvqH8O1k`, fresh Git archives at the two
pristine revisions above matched the earlier exports byte for byte. The probe
rejected any change in either recorded fingerprint before building.

```sh
uv build --offline --wheel --out-dir "$w/wheel"
uv venv --python 3.14 "$w/.venv"
UV_PROJECT_ENVIRONMENT="$w/.venv" uv sync --offline --locked --no-dev --no-build --no-install-project
uv pip install --offline --no-deps --python "$w/.venv/bin/python" "$w"/wheel/*.whl
cd "$w"
.venv/bin/python -I refresh.py "$w/episodic-$episodic_revision" </dev/null
.venv/bin/python -I refresh.py "$w/ghillie-$ghillie_revision" </dev/null
```

Rootless Podman 5.8.2 used the build and inspect commands above with unchanged
local base digests before and after the probes. Each installed probe checked
recipe and project bytes, test directory inclusion, stage integrity, absence of
an archive and the intent and outcome digests after reopening its fresh ledger.

- Episodic exited zero. The new reservation
  `localhost/khufu/build:41334bccf8af48c197e836e67d8c9fc3` reproduced the
  pristine image ID and manifest above. Independent inspection confirmed the ID
  before `podman image rm --no-prune` removed only this tag.
- Pristine Ghillie recorded failure without an image ID. The harness exited 7.
  Its reservation was `localhost/khufu/build:8a4a38a88ceb4b8d85a88160d951ba5b`.
  Discarded child streams prevent an independent cause diagnosis here.
- Both private stages were removed. Both `podman image exists` checks exited
  1. No platform lock, cluster, publication or corrected Ghillie image was
  exercised by these two probes.

The staged integration of `02606b9` and `c41ecb5` passed all nine local gates
with 694 tests and five snapshots. Logs are at
`/tmp/<target>-roadmap231-02606b9.out`. Corrected Ghillie qualification remains
distinct from the pristine failure above.

### Restored Ghillie build on the combined candidate

Khufu merge `f43bfcfcc2db42bf772028da1b096c16eaea0c79` has the package, project
and lock identities above. All 41 packaged files matched the wheel, installed
environment and checkout byte for byte. The installed wheel was
`25794ed62852ad0ce34fe996417cc22f1c7db3caaafe2689020d8b3df8c2d0b5` by SHA-256.
The private probe directory was `ghillie-c86cfe5.7YkDxIVq` in the combined
experiment above.

The input was a Git archive of the staged Ghillie PR 271 repair tree
`c86cfe5ad8d17584bdbbef6f8cc87795f334ca43` above
`d87c539cf6be2fc90ef90c223dc119b73de15528`. Recheck the fingerprint if
subsequent commits change this tree. The Dockerfile and source lock SHA-256
values were respectively
`d66f06a0189c392e6ff28050b736ff39cc48c4d649e12fc18c383776a8e7fa29` and
`c3cfc465d903f7b59053ccaedf31267dbe088c0ba613be5cd2dee291330aec46`. The recipe
retained its pinned Python base and used the local Rust tools image
`docker.io/library/rust:1.93.1-slim-trixie` at
`sha256:c0a38f5662afdb298898da1d70b909af4bda4e0acff2dc52aea6360a9b9c6956`. The
frozen fingerprint, including the tests directory, was
`adf790ab9e7d1f8a76030a00ce1d7b4d4b47ae934cc2cb3216fcac190d0ab72e`.

Use the leased directory as `r`, the isolated installation as `w`, and the
export as `src`. The two direct rootless builds ran against a separate frozen
stage. The first mounted a disposable copy of the managed wheel cache with no
Maturin backend and an offline uv configuration. The second omitted both
mounts. Both exited zero and reported cache hits for all four RUN steps,
including the locked sync. The installed probe ran with new private stages, a
fresh ledger and internet sockets disabled. Creating an IPv4 socket under the
same restriction failed with errno 97.

```sh
podman --remote=false build --pull=never --network=none --platform linux/amd64 \
    --volume "$r/uv:/root/.cache/uv:Z" --volume "$r/offline.toml:/etc/uv/uv.toml:ro,Z" \
    --file "$stage/Dockerfile" --tag "$warm_tag" --iidfile "$r/warm.iid" "$stage"
podman --remote=false build --pull=never --network=none --platform linux/amd64 \
    --file "$stage/Dockerfile" --tag "$replay_tag" --iidfile "$r/replay.iid" "$stage"
systemd-run --user --pipe --wait --collect --working-directory="$r" --setenv=RUSTC_WRAPPER \
    --setenv=RUSTDOC -p 'RestrictAddressFamilies=AF_UNIX AF_NETLINK' -- \
    "$w/.venv/bin/python" -I "$r/restored.py" "$src" </dev/null
```

The installed probe exited zero and verified the stored intent and outcome
after reopening the ledger. Its reservation was
`localhost/khufu/build:4f1e9ad801774c618d6f3f0d1bc3e8ab`. All three builds
returned image ID
`d2bebbe4a5e263fa2ed54383c0474bce1616106cad2b8b844f6f09d68af22cad`. Independent
inspection returned manifest digest
`sha256:61db88962216f6c9da4cd3183045cfadf0ac4c59991a0b35d26a9ecf7fcbcdd0`.

An isolated runtime probe imported Ghillie 1.0.0 and FemtoLogging as UID 1000
under `/app/.venv`. The locked Git revision matched the earlier receipt. The
native extension SHA-256 matched the admitted wheel exactly at
`a5f996cd235d3a08ab60edbe627c90a30d568027ec1c0e2b2e9dd59b42f2c9cd`. No Git,
Cargo, Rust, C compiler or uv executable was on PATH. The default command
served HTTP 200 on loopback with `GHILLIE_ALLOW_STUB_BROKER=1` and
`--network=none`. The runtime still lacked `asyncpg`. This warm result
qualifies neither cold compilation nor a deterministic report operation.

The test stopped the owned container with a 25-second allowance and removed it.
Both stage directories were removed. All three tags were inspected by image ID
before removal with `--no-prune`. The container and all three tag absence
checks returned 1. No shared layer or consumer cache was pruned.

### Formatted Ghillie repair tree

Formatting changed the staged consumer tree to
`18dd9fbe1f0a005764eec40b13abaae2e8ab14d4`. Its Git archive retained the same
recipe and lock digests but produced a distinct frozen fingerprint,
`e46c53002fbbf0fccaf928082c548d6f2582ad377f82504c128306c520df9f47`. Repeat all
three commands above in `ghillie-18dd9fb` with that export. The two direct
builds reported cache hits at all four RUN steps. The isolated Khufu wheel
again reopened the fresh ledger and verified the successful outcome for
`localhost/khufu/build:21e8598c0cf44709aad91174bfed0d11`. All three exited zero
with ID `7e661d7320381251a065b05fd824f6b7a6638fad3e1d1b133247b648e519858b`.
Independent inspection returned manifest digest
`sha256:8c6d145f3cfb3a189090ffecb196d38e780e55fc3a4f6af7c3dd4c4b8baa4268`.

The isolated runtime repeated the UID, import, native digest, build-tool
absence and HTTP 200 assertions. The driver remained absent. Teardown verified
both stage removals, the stopped container's removal and all three tag removals
by inspected identity. The same warm-cache limitations apply.

The published [Ghillie PR #271](https://github.com/leynos/ghillie/pull/271) head
`2a11d890b2d257edf3108777a4333a5e214ae3ea` has exactly the tested tree
`18dd9fbe1f0a005764eec40b13abaae2e8ab14d4`. GitHub's commit API confirmed that
identity. The warm build evidence applies to this consumer revision.

### Image input and command refusal checks

Hosted coverage of 96.94% fell below the 96.99% threshold. The lead approved
1,020 net Python lines for testing previously unexercised failure paths. The PR
now uses 1,019 lines, including 385 in the test module. The 70 added test lines
exercise malformed paths, platforms, arguments and reservations. They also
verify refusal of linked inputs, unsafe ignore rules and a workspace alias into
the source. Failed staging must leave no reservation. Both Podman command
builders reject inherited remote connection settings.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --json \
  --out /tmp/khufu-231-final.json --source khufu -m pytest -q tests/test_frozen_images.py --tb=short
```

The focused SlipCover run passed 22 tests before and 36 after the change,
covering 19 additional executable lines and ten additional branches across the
domain, staging and command modules. Both runs exited zero. Reports and logs
are under `/tmp/khufu-231-{before,final}.{json,out}`. The ordinary focused run
passed 36 tests. Ruff, ty, DF12 lint, Vulture and duplication checks passed.
CodeScene scored the test module 10.00. The full instrumented run then passed
708 cases at 97.24% local coverage. All nine local gates passed with five
snapshots. At `3c66552`,
[CI](https://github.com/leynos/khufu/actions/runs/52136909829) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52136909893) both
succeeded.

## Review repair on the combined lifecycle base

Assessment 8125015726 and pre-merge review 8124605310 identified omitted
descendant exceptions, incomplete restart evidence and gaps around the actual
build call. Integrate `dc9bd2d` before the next migration. The lead approved
2,200 net Python lines for the split input adapters, typed recovery records,
migration and substantive controls. Before lint repairs the 19 Python files
totalled 2,035 net lines against `dc9bd2d`.

Verify literal descendant exceptions against rootless Podman and assert
last-match behaviour on generated rules. Exercise reservation transitions, late
drift, interrupted commands and invalid image IDs at the real command boundary.
Recover typed ownership and outcome records through a reopened ledger. Rebuild
the isolated wheel and repeat the two consumer probes after these changes. Keep
the previous receipts tied to their original package.

Cuprum's controlled command runner exposes no stdin file descriptor for a
sealed tar stream. Preserve private worker ownership, verify the stage before
and after the command and refuse changed results. This does not enforce
isolation from another process running as the same user. Do not rely on the
design §11.6 lock exemption for immutable snapshots here.

### Review controls and architecture

The parent integration with `dc9bd2d8a51b1904b8e15a45f85b046c18bfb36f` includes
lifecycle schema 4. Version 5 adds image receipts. The reservation and intent
commit together. The dispatch marker commits before invoking Podman. Completion
and the typed observation commit together. Recover with
`store.image_receipt(job, step, attempt)`. A dispatch marker is uncertain,
including the interval after that transaction and before launch. Never infer
liveness from this marker or replay an indeterminate build. Back up the
database before migration. Previous rows remain valid without an image receipt.
Older software cannot read the upgraded schema.

The receipt records the public plan, an argument digest, the reservation nonce
and the verified ID or failure status. The nonce and fingerprint identify the
private stage under the worker's workspace. The ledger supplies the operator's
bounded diagnostic for a definite failure. The query stays read-only and
reports drift separately from invalid configuration and I/O errors. Do not
retain raw stderr or create a second logging path. The existing build port and
CmdMox isolate external effects. Keep nonce generation private to prevent
callers from choosing existing reservations.

Ten rootless fixture builds used the scratch recipe and local output procedure
above. With `cache/` excluded, `!cache/keep.txt` restored one child,
`!cache/*.txt` restored both matching files, and `!cache/sub/keep` restored the
nested file and its parents. A wildcard parent alone did not reopen the
excluded directory. A later exclusion removed a restored input. Each inspected
fixture tag was removed with `--no-prune`. Three descendant cases and both
during-command mutation cases failed before correction.

The split adapters cover ignore rules, traversal, reservation and command
identity. Generated rules check ordered overrides. A state machine exercises
reserve, verify, changed input, changed nonce, existing ID file and attempted
dispatch. The before/after Linux change-time comparison detects a write
followed by restoration of the original bytes. This check is supplementary to
the content fingerprint. It does not create an immutable filesystem.

Six independent in-memory mutations each exited 1. Removing the second
verification reached the forbidden Podman call. Removing ID syntax or
inspection status validation failed the corresponding identity case. Removing
the UID check admitted root. Removing the remote guard admitted both connection
overrides. Omitting the change-time comparison accepted a transient edit. The
restored command below passed 140 tests.

```sh
.venv/bin/python -m pytest -q tests/test_frozen_images.py tests/test_image_boundaries.py \
    tests/test_image_receipts.py tests/test_step_intents.py \
    tests/test_import_boundaries.py::test_production_dependencies \
    tests/test_substrate_fitness.py::test_the_package_introduces_no_plugin_surface tests/test_command_builders.py \
    tests/test_command_builders_bdd.py tests/test_submission_consumers.py
```

### Installed receipt verification after review

The staged `khufu/` tree was `72baf8cda4a34ddce950d0de852f7054162e288f`. The
project and lock blobs matched the earlier combined candidate. Repeating the
offline wheel commands in `verify-3c665.HDeRO9a` produced SHA-256
`9de5da8ccd94a5e952dfe2ecfbbc1e7102eec56396d02a772d963f9983fbc77e`. All 57
package files matched the isolated installation and working tree. The repeated
`refresh.py` and `restored.py` probes now also reopen each receipt and compare
its nonce, attempt, fingerprint, tag, platform, recipe, phase, ID and exit
status with the actual operation. Local bases matched the previously recorded
digests. Both pristine fingerprints were unchanged.

- Episodic exited zero and reproduced the pristine ID and manifest under
  `localhost/khufu/build:74f5e7841af04cba97b993c209524f27`.
- Pristine Ghillie recorded Podman exit 1 and no image under
  `localhost/khufu/build:456076333aae4721b8dc634578e8145c`. The harness exited
  7. This remains a failure control.
- The repaired Ghillie archive at the exact PR 271 commit above produced
  the same fingerprint as `18dd9fb`. Both offline controls in `ghillie-2a11d89`
  hit all four RUN layers. The installed probe ran under the same restricted
  address families and exited zero using
  `localhost/khufu/build:e688a98ff2584ca883768fb2409e19ce`. All three IDs were
  `47c4f6ce219f98c31e6bd5da46f6b32ed0721781f84f4db3184934cdfa1bfcdc`. The
  inspected manifest was
  `sha256:5acd16bd5fdb804ae494a10c2deda8bd500c6d6dbf92f5bceff05a5e362c2260`.

The isolated runtime repeated UID 1000, imports, exact admitted native
extension digest, absence of build tools and HTTP 200 on loopback with the stub
broker. The driver remained absent. These are warm image checks only. The
harness removed its containers, stages and private cache copy. Verified tag
removals used `--no-prune`. All five tag absence checks returned 1. No registry
publication, cluster, platform lock or report operation was involved.

### Receipt validation after lint

Skylos missed the inherited writer and the two checks invoked during dataclass
construction. Exercise the concrete writer's transaction refusal and check
valid exit endpoints, invalid process statuses and mutually exclusive success
and failure evidence. All 20 receipt tests passed. Skylos, Nose, both Pylint
checks, Ruff and ty passed without suppressions. The production package tree
and installed receipts remain unchanged.

### Additional coverage controls

The integrated run passed 815 tests. Its XML reported 8,789 covered project
lines out of 9,092 across Khufu, tests and scripts (96.67%). Five additional
cases exercise a same-content foreign reservation, a FIFO, failed directory
enumeration and two unconfirmed process statuses. All 24 boundary tests passed
under SlipCover. The focused report covers seven previously unexecuted lines in
the image adapters and domain. At `1595600`, after integrating the 2.2.5
controls, all nine local gates passed with 837 tests. Hosted run `52144556216`
job `161241005599` passed 837 tests and reported 97.03% project coverage. Act
run `52144556107` passed. These results precede the next repair.

### Review 8126269112

The lead approved 2,300 net Python lines for the worker and audit controls. The
staged change uses 2,246 against `2605339`. Under the implementation authority
for §8.4, retain the public build inputs in the reviewed plan. Store their
canonical argument digest in the receipt. Reopening verifies a candidate with
`matches_arguments`, which compares sorted names and values. This supports
audit against a supplied plan without reconstructing values from the ledger.
Secrets remain forbidden as arguments. Neither the digest nor a mutable tag
authorizes replay.

A committed reservation proves dispatch has not begun. Once the dispatch
transaction commits, the observer cannot distinguish pre-launch interruption, a
running process and a lost outcome. Preserve that uncertainty until
authoritative evidence arrives. Never claim that a process is running from a
dispatch marker. This clarifies the earlier plan's stronger wording without
adding an unsupported process observation mechanism.

The installed rootless builder comparison above with `cache/` then
`!./cache/keep.txt` copied only the retained child. Removed the scratch image
by verified ID. The staging control failed before normalization. The competing
lock test likewise failed before the service entered `job_controls.mutation`.
The claimed worker now acquires the environment lock before verification and
holds it through recording the outcome. Tests check a contender during
dispatch, stale invocation refusal, changed argument rejection and reordered
argument acceptance after reopening.

```sh
uv run --locked pytest -q tests/test_frozen_images.py tests/test_image_boundaries.py \
    tests/test_image_receipts.py tests/test_job_controls.py tests/test_environment_mutation_lock.py
cs delta --staged 2605339 --error-on-warnings --output-format json --include-metadata
```

All 103 tests passed. Focused Ruff, ty, DF12 and Pylint passed. CodeScene
checked all 20 eligible files without findings.

### Installed verified worker on the repaired candidate

Package tree `4e40f2b575997ed4ee6e4ad855beb0a86ae7cbd3` produced wheel SHA-256
`ee8782944fe4da424043fea0e87f22bb472744f6df2d7d0b97576dd3d4faf28e` with the
offline commands above in leased `wheel77-4e40f2b`. The source lock and four
base digests matched the earlier receipts. Resolve the local Rust base by
digest because its tag was absent. All 57 installed Python files matched the
package on CPython 3.14.7.

Use fresh Git archives of the three exact revisions above. The updated
`refresh.py` and `repaired/restored.py` harnesses claim the invoking transient
user unit against its actual manager observation and pass
`ImageWorker(owner, EnvironmentLocks(directory), timeout=0)` to `execute`. Each
uses a fresh ledger. On reopening, verify all earlier receipt fields, accept
the planned empty arguments and reject an added public argument. The corrected
Ghillie harness retains the socket restriction above.

```sh
bash run.sh episodic-93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c 0
bash run.sh ghillie-bbdfa6177783d620ec905c1f3171669bdb07c6a1 7
bash run.sh ghillie-2a11d890b2d257edf3108777a4333a5e214ae3ea 0
```

All three fingerprints matched the previous pinned witnesses. Each tag uses the
prefix `localhost/khufu/build:`.

- Episodic `6c152b14e3a24320837498a90015ac01` reproduced the pristine image
  and manifest above.
- Pristine Ghillie `84fca3ad4e55440fa8b286e0f08947c2` recorded exit 1 without
  an image. The harness exited 7 as expected.
- Corrected Ghillie `1b09008b88f248139d5578d8218b46d7` produced image ID
  `sha256:c97b83370882be320f5967970f8fa677c74819282f1b31264667df6ac4a793c1` and
  manifest
  `sha256:06700bdb6cf36d5e69cf886e1217298e816a8e7e8e6fd36ac0f77b21f68fc9d7`.
  Its ID changed despite identical inputs. The isolated runtime verified UID
  1000, Ghillie 1.0.0, the previous native digest, absent build tools and HTTP
  200 on loopback. It still lacked `asyncpg`. This warm build establishes
  neither a cold build nor report parity.

All three stages were removed. The runtime container and all three tags were
verified absent after identity checks and scoped cleanup with `--no-prune`. No
platform lock, cluster or publication participated.

### Duplication repair and repeated installed checks

Nose flagged the type imports, fixture setup and redundant failure sentinel.
Qualify port and fixture names by module and let `pytest.raises` enforce the
competing lock refusal. Nose passed without suppressions. The revised 2,243 net
Python lines passed the focused commands above, adding
`tests/test_import_boundaries.py::test_production_dependencies` for 104 tests.

Repeat the same three installed commands in `wheel77-7d2c676`. Package tree
`7d2c676ba96b92d406846eac3159e53748c9f994` produced wheel SHA-256
`46790fcdac2ad923d38dbcdc76071b7f122999519db0863f6f1d00ce89c1ee22`. All 57
installed Python files, the source lock, the four local base digests and all
three input fingerprints matched. Each claimed worker reopened its receipt and
checked its outcome and public inputs as above.

- Episodic `fcdba81208004aa48628ca73c85e22ee` reproduced the pristine ID and
  manifest.
- Pristine Ghillie `009d2bc01cda41e9a6a9bc9576b1c3d6` failed with exit 1 and
  no image. The harness exited 7.
- Corrected Ghillie `f2a23c601a614e498ffa442150a5084d` produced ID
  `sha256:1c33e4ba98a8637f2389e1924bab8df0e73bd12d44665b868228bbb78299af28` and
  manifest
  `sha256:54b738d62bc3c0d9f48dd352bcbdc1b4df4c8d436c669414e47fd96723578a22`.
  The isolated warm runtime checks reproduced the native digest, UID, absent
  build tools, absent driver and HTTP 200 result.

All stages were removed. The container and three tags were verified absent
after the same scoped cleanup.

### Integrate the version 5 predecessor

At `cc488e4`, Act 52147805623 passed. CI 52147805624 passed 840 tests but
failed the coverage gate at 96.97% against a 97.99% baseline. Integrate
`00f422fa2ceeed4797946e589081db5f0907b44a` before measuring again. The
comparison adds 2,296 net Python lines. This predecessor records service events
in schema 4 and cancellation and retention in schema 5. Image receipts now
require schema 6. Do not treat earlier experimental receipt databases as
version 5 controls. Retain the schema verifier and restore a matching backup or
rebuild disposable fixtures.

Use the predecessor's digest restoration and recorded worker invocation before
claiming. The two historical worker fixtures both drop receipt, control and
worker event tables. Share that setup. Group image methods on the existing
transactional ledger. Nose passed after both changes without suppressions.

```sh
uv run --locked pytest -q tests/test_frozen_images.py tests/test_image_boundaries.py \
    tests/test_image_receipts.py tests/test_job_controls.py tests/test_environment_mutation_lock.py \
    tests/test_ledger_schema.py tests/test_job_migration.py tests/test_worker_supervision.py \
    tests/test_import_boundaries*.py --tb=short
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --json \
    --out /tmp/776-after.json --source khufu -m pytest -q tests/test_frozen_images.py \
    tests/test_image_boundaries.py tests/test_image_receipts.py --tb=short
```

All 223 focused tests passed. The instrumented image suite increased from 84 to
86 tests with one assertion rewriting warning. Added checks cover refusal of a
corrupted argument digest, read-only refusal before upgrade, rollback on failed
image DDL, cancellation blocking reservation after recovery and receipt removal
only after worker finalization. The focused run reached two additional digest
refusal lines and exercised cancellation and retention. It does not establish
whole-project coverage. Ruff, ty, DF12 and Pylint passed. CodeScene checked 19
files and reported a resolved complexity issue in schema verification.

### Installed probes on Ghillie PR 271 at fcd348b

Use the preceding offline wheel and fresh Git archive procedure. Run these
commands in the leased `wheel77-375fe1f` directory. The harness registers the
observed invocation before claiming it and uses the same transient unit and
socket isolation controls as the earlier probes.

```sh
bash run.sh episodic-93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c 0
bash run.sh ghillie-bbdfa6177783d620ec905c1f3171669bdb07c6a1 7
bash run.sh ghillie-fcd348bb52c7dd934aeca7973ce43e4a443657ae 0
```

The intermediate tree `725aabd` used wheel SHA-256
`afeddad38e6e153b85e6f242d6e2d33a44a5b8c7efb5ede6edd0ef167a205f6d`. It
reproduced the pristine witnesses and built the corrected Ghillie archive with
image ID
`sha256:e49721693a99440c84a05a635165dd7a5379b1c465725608d89f8436ab2abb61`.
Repeat all checks after the port change. The final package tree
`375fe1fa6e1d5eb772c9fcfa8889ab14987137f1` produced wheel SHA-256
`fe04fac47f6eb4c1c1a8c01c62859402e38936bd635afcc28822fa6807d89ab5`. All 71
installed Python files matched the checkout on CPython 3.14.7. The source lock,
four base digests, Ghillie recipe and consumer lock retained their recorded
identities. The leased `upgrade.py` used an export of `00f422f` in one isolated
interpreter and the installed wheel in another. The same ledger retained its
worker, pending cancellation and step across versions 5 and 6. Both foreign key
checks were clean.

All three builds reopened the ledger to verify their intent and outcome. Each
tag uses the prefix `localhost/khufu/build:`.

- Episodic `f7ecf70d288f4e0e92d0a1292274065a` reproduced the pristine
  fingerprint, image ID and manifest above.
- Pristine Ghillie `da4fe3dd1adb45bb868e34da62612a47` retained its fingerprint
  and recorded exit 1 without an image. The harness exited 7.
- Corrected Ghillie `5ead3f2a99d9420daafc33366d4bfbb0` matched the independently
  staged fingerprint
  `9be555176cf7f2fc62869c6389b3c4b2d98514d0074d7afdb8b0820f9c791750`. Its image
  ID was
  `sha256:69dfcce5de4e5562a86bb96b31dd39c36aa7c6eabc0a0948891b002bb299c49a` and
  its manifest was
  `sha256:cd9bb503bcfc3e28ba98659ceb7c9429f9ed3be20e1b4c8d4a547b4a25bc605c`.

Both runs verified UID 1000, Ghillie 1.0.0, the admitted native extension
digest, absent compiler tools and HTTP 200 on isolated loopback. The driver was
still absent. These are warm builds without report, cluster, platform lock or
publication claims. All private stages and the migration database were removed.
Verified the absence of both runtime containers and all six tags after identity
checks and scoped cleanup with `--no-prune`.

### Coverage repair and integration with 1722f32

Tree `da0e6687c8c2b93b803138c74b3dd3c73cd840f0` passed the nine local gates
with 1,256 tests. Its separate SlipCover measurement was 96.9739%, below
96.99%. Preserve that candidate in the leased recovery archive before replaying
the image increment onto `1722f328ac1cb7ed7df007c45c89be30fa0c9dd0`. The replay
tree `f15f2dc2596f0589ea11e513a029db4efc11bf9d` changed only the eight files in
the parent increment. Keep the explicit supported-version map, assigning
controls to version 5 and receipts to version 6.

The lead approved 2,380 net Python lines for additional failure controls. The
comparison uses 2,349. The previous report covered executable image logic but
missed the rejected worker claim and failed assertion messages. Require a
foreign invocation to leave the job queued with no intent. Submit an
unregistered step and require an empty event stream, no reservation and no
build after rollback. Compare independently reopened receipt identities for
simultaneous workers. Verify the identity at dispatch and observation, argument
value changes, rule changes and the absence of broken foreign keys after a
failed upgrade.

The preceding focused command passed 226 tests. Ruff, ty, DF12, Pylint and Nose
passed. These checks do not replace the project coverage measurement.

Repeated the installed probes above for package tree
`7c15dfb65068ebd452e084109862f858600744ab` using CPython 3.14.7 and wheel
SHA-256 `31d3ccf10b58693a03501f52e22efdc50feb07b97175d2d0a175aa3d7548aaa6`. All
71 files matched. The isolated upgrade from the exact parent retained the
worker, cancellation and step records with no invented receipt or foreign key
failures. The same source lock, base digests and consumer revisions produced
these results under `localhost/khufu/build:`.

- Episodic tag `109da94173114b018689fd15c28e0abd` reproduced image
  `sha256:5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83` and
  manifest
  `sha256:da05fb7c6ffc5bb89c903b3a5ba81a8c935b0d11cdc2a71d101f8c227a3fea37`.
- Pristine Ghillie tag `b6631b2073954ca1b154169d1d25d2db` failed as
  expected with Podman exit 1, harness exit 7 and no image identity.
- Ghillie PR 271 tag `2189ad74319a46d595c599cc9f26312c` built warm as
  `sha256:3cb7ab8797809433f1925ba638d91639c19984152d5065e92b33ce1ddcdd77ee`
  with manifest
  `sha256:99bdafefd2582dbc72234dff8ef859961b6ff2266c605acb7fe529435a4078f2`.
  Ghillie 1.0.0 ran as UID 1000 without build tools. The isolated loopback
  health probe returned HTTP 200 with the stub broker. The missing `asyncpg`
  driver remains a separate consumer gap.

Verified removal of the container and absence of all three tags. These checks
establish neither cold build reproducibility nor application parity.

### Assessment 8127784989 and the pre-merge checks

Head `46b9e81d077f087caf311815fa101361b8286e8a` has the exact tree
`da56d8c0656373bebd6b9c2145e3e5f4b38ed220`. All nine local gates passed with
1,259 tests and eight snapshots. The separate SlipCover run passed the same
suite and covered 13,532 of 13,933 project lines.
[CI](https://github.com/leynos/khufu/actions/runs/52154044185) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52154044117)
succeeded. Those results precede this repair. The lead approved 2,720 net
Python lines for the additional controls. The comparison with `1722f32` uses
2,676.

The new post-command control changes only the source and simulates exit zero.
Removing the second verification from a private checkout made the test fail
with a missing `StaleBuildError`. The unmodified guard rejected the result
before identity inspection. The stage change times stayed identical.

The build port now returns a verified ID. Only `BuildFailedError` indicates a
definite failure. Invalid responses keep the dispatch unconfirmed. The adapter
checks the local environment and effective UID before running either command.
The builders operate on explicit inputs. Allocation accepts an injectable UUID
source. Reusing an allocated nonce cannot overwrite the first stage. Copying
finishes before fingerprinting.

The image declaration adapter owns the qualified tag and canonical argument
encoding. It retains version 6 bytes. Replace the earlier `matches_arguments`
call with `receipt.arguments == argument_digest(inputs)`. The domain owns phase
transitions. The writer compares the prior declaration in the same transaction
as the matching event. The read-only ledger exposes the same receipt query
without write access or migration. A competing writer committed a failure after
the observer fetched the dispatch row. Before the savepoint, verification
incorrectly rejected the newer history. Now the first read returns the dispatch
and the second returns failure and exit 125.

Use the typed step events and receipt for operational diagnosis. Never log raw
options or process output. The private logging adapter from PR 63 is absent
from this base. No logging facade, metrics backend or tracing dependency was
introduced. Private runtime diagnostics remain an integration dependency. The
witness invokes the worker service directly. Public run coordination and
archive import remain downstream.

### Installed probes after the receipt and staging repairs

The preceding offline wheel commands produced SHA-256
`fde9d0f015db5f5e6fbe61117f6b61a290f3dff732067a92b6e974d8c39757a6` from package
tree `d911d80bb357127413f0c1ccf9cdd09ca9f28e19`. All 72 package files matched
on CPython 3.14.7. The source lock, four local base digests, consumer revisions
and fingerprints matched the preceding probes. The isolated version 5 upgrade
retained the worker, cancellation and step with no invented receipt or foreign
key failure.

The first Episodic probe used the retired argument comparison API. It failed
after the build. Verified the ID against its private file, removed that tag and
stage and repeated the three probes with the corrected comparison and
`read_ledger`. Each probe checked a changed argument set as a negative control.
The following tags use the prefix `localhost/khufu/build:`.

- Episodic `ba455a468053442d81090bb68e71d191` reproduced image
  `sha256:5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83` and
  manifest
  `sha256:da05fb7c6ffc5bb89c903b3a5ba81a8c935b0d11cdc2a71d101f8c227a3fea37`.
- Pristine Ghillie `b3dbb6983e604b9da7e9591ae2f3c006` returned Podman exit
  1 and harness exit 7 without an image ID.
- Ghillie `fcd348b` tag `2328ebe23e7249819f69ceba6d22171b` built warm as
  `sha256:b96e720bb8642b489fbaf3798a4c0413a9ddfb45fd925ef057085daec8446357`
  with manifest
  `sha256:87e3c9c6a64c8c022c5b698801b53aae6ff3dbe236f3329ffbb6969792d393ad`.
  The isolated health probe returned HTTP 200 as UID 1000. The runtime retained
  the native module without compiler tools. The missing `asyncpg` driver still
  prevents claiming database parity.

Verified removal of the container, owned tags and stages. No cold build,
cluster import, release or application parity is claimed.

For the builder comparison, use a scratch recipe containing `FROM scratch` and
`COPY . /`. Create empty files `src/!x`, `src/apple` and `src/banana`. Exclude
`Dockerfile` and `.containerignore` in the latter file. Append `src/[!a]*`. Run
the following with fresh names and a private directory.

```sh
podman --remote=false build --pull=never --network=none --no-cache --layers=false \
    -f "$context/Dockerfile" --iidfile "$d/iid" -t "$tag" "$context"
cid=$(podman --remote=false create --network=none --pull=never "$tag" /unused)
podman --remote=false export "$cid" | tar -tf - | grep -E 'src/|Dockerfile|containerignore'
```

Podman 5.8.2 with Buildah 1.43.1 copied only `src/banana` under `src/`. The
installed wheel refused the ambiguous class. Replacing the final pattern with
`src/apple` produced identical direct and staged listings containing `src/!x`
and `src/banana`. Neither control file was copied into either image. Removed
each created container and checked the ID against its private file before
removing each owned tag without pruning. Removed the fixture.

The focused suite passed 243 tests. Ruff, ty, Pylint, DF12, Nose and the
CodeScene delta passed. Full gates and hosted acceptance remain pending.

## Integrating the revised job controls on 29 December 2026

The previous tree `a061a436` passed 1,268 tests and eight snapshots locally
(`/tmp/test-khufu-roadmap-2.3.1-staged-a061a436.out`). GitHub reported a merge
conflict for PR 77 at `a587dc6` and no check runs. Hosted acceptance remains
pending. Merge PR 82 at `98d2119` with `git merge --no-ff --no-commit` before
repeating the gates. Preserve the version 5 partial indexes, control rows and
cancellation status. Populate controls only when upgrading from before version
5. Add the image table in the same writer transaction and validate its
declaration as a one-element tuple. Use the job projection recovered inside
each image transaction when recording intent or outcome.

Five checks failed when verification iterated the image declaration as text.
Another 21 failed with the earlier job transition signature. The corrected
candidate passed all 158 focused checks, including WAL initialization,
migration rollback, version 5 cancellation and concurrent receipt reads.

```sh
uv run --locked pytest -q tests/test_image*.py tests/test_frozen_images.py \
    tests/test_job_migration.py tests/test_ledger_schema.py \
    tests/test_job_listing.py tests/test_worker_supervision.py \
    tests/test_jobs_commands.py --tb=short
```

The host took 282 ms and then 77 ms on replay for a filesystem history in
`tests/test_image_boundaries.py::TestReservations::runTest`. Keep the original
200 ms deadline, 20 examples and 15 steps. Focused Ruff and ty checks passed.
Repeat full gates and installed qualification on this integration before
claiming acceptance.

The full gate on `ca940b47` caught an invalid version 4 fixture in
`tests/test_jobs_wheel.py`. It retained the version 6 image table while
dropping the version 5 controls. The writer correctly refused that shape. Drop
both extensions before resetting the fixture version. Seven focused checks
passed, including the independent observer processes, all five published job
examples, version 4 migration and version 5 rollback. Production schema
verification remains unchanged.

## Reconcile interrupted image builds and bound ignore syntax

Assessment 8175000632 on `ada2a94` identified a mismatch in Buildah's
interpretation of plus signs and an event-only settlement path for interrupted
images. The candidate already adds 2,665 net Python lines and 144 guide and
design lines against `98d2119`. The lead approved 2,900 and 160 respectively
before this repair to cover both controls and the atomic receipt update. Keep
the existing observer boundary. A digest alone cannot recover an image ID.

The preceding local gate log for `8702f5f1` recorded 1,292 tests and eight
snapshots. Hosted runs 52452905212 and 52452905180 passed on `ada2a94`. Neither
result qualifies this subsequent change.

Before the fix, five unsupported rules reached staging. The digest-only resume
case failed on reopening with `image receipt lacks matching history`. Two typed
completion cases failed because the image observer was missing. With rootless
Podman 5.8.2, create `foo`, `foo+` and `keep` alongside a Dockerfile containing
`FROM scratch` and `COPY . /`. Write `foo+` to `.containerignore`. Build once
from the source and once from the private stage, using a fresh local tag and ID
file each time. Export without starting the container.

```sh
podman --remote=false build --quiet --network=none --pull=never --no-cache \
    -t "$tag" --iidfile "$iid" "$src"
cid=$(podman --remote=false create --network=none "$tag" /never)
podman --remote=false export "$cid" | tar -tf - | grep -E 'foo|keep'
podman --remote=false rm "$cid"
```

The direct image contained `foo+` and `keep`. The stage lost `foo+`. The new
matcher refuses that rule. With `foo*` both exports contained only `keep` among
the probes. Removed all four test tags with `image rm --no-prune` after
checking the tag against its ID file.

The existing observer now accepts a checked terminal image receipt. Reject a
different declaration, leave a digest-only observation unresolved and roll back
the event when saving the receipt fails. Independent readers verified both
successful and failed outcomes after retrying reconciliation.

```sh
.venv/bin/python -m pytest -q tests/test_image*.py tests/test_job_controls.py \
    tests/test_frozen_images.py tests/test_job_migration.py --tb=short
```

All 123 focused tests passed. Moving local imports to resolve Pylint's local
variable limit left all 16 recovery checks green. Focused Ruff, ty, Pylint and
CodeScene delta checks passed. Net changes against `98d2119` are 2,798 Python
lines and 154 guide and design lines. Repeat full gates, installed consumer
qualification and review before closing this task.

## Reconcile a competing receipt and reject ambiguous paths

Assessment 8175541611 identified two defects at `958489e`. Both new tests
failed before repair. The recursive pattern `**/foo` let the freezer omit a
file below a directory named `line` followed by a newline and `break`. A direct
rootless Podman 5.8.2 build with that rule, `FROM scratch` and `COPY . /`
included the file. The exported container from image
`195e0e2467570548095c7cf5db7a248be78327890f78804f3bce1788a9fd1e00` contained
the literal newline path. The probe used `--network=none`, `--pull=never` and
`--no-cache`. After comparing the unique tag with the ID file, remove the
created container and the tag with `image rm --no-prune`. Both removals
succeeded and the tag was absent. Staging now refuses newline paths before
invoking the builder. The earlier real consumer witnesses do not establish
installed qualification of this revision.

The second test commits a failed receipt and outcome on another connection
between history and receipt reads. The stale observer ran before repair.
Recheck the history before offering an image receipt to the observer and retain
the final check under the writer reservation. This keeps callbacks outside
transactions. The test verifies the competing commit happened, the stale
callback was never called and the failed receipt survived.

The preceding focused command passed 125 tests. After extracting the history
check, all 18 recovery tests passed. Scoped Ruff, ty, DF12 Pylint and staged
CodeScene checks passed. Net Python growth is 2,873 against `98d2119`. Repeat
all gates and installed qualification before completion.

## Integrate the revised job controls and ledger

Hosted run 52458590194 failed on the synthetic merge of the image branch.
Pylint C0302 reported 401 lines in `khufu/application/job_controls.py`.
Integrating `ed3f6fa` into `825b65d` preserves both checks around observation
and shortens the explanatory comment. Both that module and the ledger writer
now occupy 400 lines. Net Python growth against `ed3f6fa` is 2,885 lines.

The merged writer installs the artefact index on initialization, migrates
controls only below version 5 and installs image receipts at version 6.
Verification requires the index in every non-empty predecessor. The first
focused run exposed a stale fault injection against the old writer import.
Patching `khufu.adapters.ledger_schema.IMAGES` now injects invalid SQL during
the version 5 upgrade. The test verifies rollback, then retries and checks
worker identity and cancellation.

```sh
.venv/bin/python -m pytest -q tests/test_image*.py tests/test_job_controls.py \
    tests/test_frozen_images.py tests/test_job_migration.py \
    tests/test_ledger_schema.py --tb=short
```

All 142 cases passed. The pinned Nose 0.20.0 check passed, as did both Pylint
4.0.9 configurations on changed Python files. Full gates, hosted checks and
installed qualification remain outstanding for this integration.

## Split ignore rules at line feeds

The integration published as `8812501` passed 1,556 tests and ten snapshots.
The installed receipt `wheel77-4a24c91a` records 74 package files checked with
CPython 3.14.7. The wheel SHA-256 was
`83ff025d4fc8ba1ac859e7422a8d7df70ac2b85431853e73a180c5a798e40e02`. Ghillie
still lacked the asynchronous database driver. Those results predate the parser
repair requested in assessment 8176415599.

Repeat the preceding rootless Podman probe with empty files `foo`, `bar` and
`keep`. Use `printf 'foo\\vbar\\n' > .containerignore` in the source directory.
Build directly and from the frozen stage, then compare the three names in each
container export. Before repair the direct image
`166fd1fecd3746f307df1f6cc58bfb17ac31741361e7ce62789b4f7f817e8b33` included all
three, while the staged image
`af3fa4061b0d9b57fc2e3a1dc23dfd897b58c447fe07f24232b272b229cd27bb` included only
`keep`. Splitting at LF leaves the embedded vertical tab inside one
unsupported rule and now stops staging before invocation.

Repeat with `printf 'foo\\r\\nbar\\n' > .containerignore`. The direct image
`8f98f3f6a3ac225a3a9c186c339a710e3e1805d5c223d0158a6294afae0b3b9d` and staged
image `ae60318f4fdf800712bc863c78ae4d802f539ee88a4752c75bcc37324c7be85e` each
contained only `keep` among those names. Each tag matched its ID file. The four
containers and tags were removed and tag absence checked.

All nine alternative separator cases failed before repair. The preceding
focused suite passed 152 cases after repair. Ruff, ty, Pylint, Nose and staged
CodeScene checks passed. Net Python growth is 2,899 against `ed3f6fa`. Repeat
full gates and installed qualification for this change.

## Keep each complete history within its own test timeout

Hosted run `52464258925` interrupted the generated `get` case during command
parsing at the 30-second pytest timeout. Hypothesis could not reproduce the
failure on replay. The earlier foreground integration in PR #86 used the same
three paired cases. After integrating `4733714` into `fe77cad`, those four
instrumented tests passed locally in 29.86 seconds including 7.47 seconds for
the paired `get` case. This does not reproduce hosted scheduling pressure.

Exercise all six permutations of the three reads explicitly, each with one
complete generated history. The total stays at six histories. Rotate the
generated state permutation by the case index so even the simplest examples
start at different states. Each history still requires all nine states, the
exact 19 outcomes, snapshot comparisons and the conflicting key refusal.
Preserve the separate evolving job scenario, pytest timeout and Hypothesis
deadline policy. The integrated Python delta is 2,900 lines against `4733714`.

```sh
uv run --locked --offline --with slipcover==1.1.0 python -m slipcover --branch --xml \
    --out "$d/race77d/final.xml" -m pytest -n 2 -q tests/test_jobs_stateful.py \
    --durations=8 --tb=short
```

All seven instrumented cases passed in 31.96 seconds, with a maximum case
duration of 10.96 seconds. SlipCover emitted one assertion rewrite warning. For
`d90ec59`, the nine local gates passed with 1,571 tests and ten snapshots.
Separately, hosted jobs `162308845495` and `162308845706` succeeded. The latter
included coverage. Assessment 8177201537 identified the normalization issue
below. Neither result qualifies the subsequent repair.

## Refuse ambiguous padding in ignore rules

The lead approved 2,920 net Python lines for the additional normalization guard
and controls. The measured delta against `4733714` is 2,914.

Repeat the preceding rootless Podman probe with the rule `" /foo"` (one leading
space). Before repair, direct image
`5e166b6cc669f96de11c27d99ff180d6ec338d88d0d33b5bde5bcd839e36c698` contained
all three probes, while staged image
`f88a0dfbeb207fe8cdc0a2ff71242fc5ada29f96e4f0b3d1459d13056edec55f` omitted
`foo`. The stage had stripped whitespace before stripping slashes.

Refuse padded slash rules and whitespace left at pattern boundaries after
removing negation and slashes. Preserve CRLF. All seven refusal cases failed
before repair. The original probe now fails before building. Repeat with `/foo`
followed by CRLF, `foo` followed by a separate `!/foo` rule and `foo` padded
with a space on each side. The first and last pairs of direct and staged
exports contained `bar` and `keep` only. Both negated exports contained all
three names. Each tag matched its ID file before cleanup. Containers and tags
were removed and tag absence checked.

All 159 focused cases passed. After extracting the padding predicate, all 35
recovery cases passed along with Ruff, ty, Pylint, Nose and staged CodeScene
checks. Repeat full gates, hosted checks and installed qualification before
completion.

## Constrain ignore-file normalization

Assessment 8177532787 on `6eecf60` identified two different selection failures.
The lead approved 3,030 net Python lines for the parser and differential
controls. The measured delta against `4733714` is 2,937 lines.

Use the preceding rootless Podman probe with the four files `foo`, `#foo`,
`bar` and `keep`. With a UTF-8 byte-order mark before `/foo`, direct image
`09e8f44ebed942f4307016c11ba8c2f8f38fbeaf612364f05c6b08dc0998c47e` included all
four. The previously staged image
`a72da89a7f09205b870277d05a58110296c182c54cf2616235c6f8928a82ff0f` omitted
`foo`. With a space before `#foo`, both exports omitted `#foo` but the old
stage included it. Comparing only the exports would miss the incorrect
fingerprint. Compare stage membership separately for every accepted case.

Accept only column-one comments, unpadded patterns, one optional root marker
and one optional trailing slash. Split at LF after translating CRLF. Keep the
existing `!./cache/keep.txt` exception. Refuse the byte-order mark, padded
comments, repeated separators and other dot segments. Never trim a line into a
different instruction.

The 30 direct builds covered marks before ordinary, absolute, comment and
negated rules, space and tab padding, slash and dot variants, CRLF, embedded
CR, duplicate exclusions and mixed exception ordering. The revised parser
refused 17 inputs. In all 13 accepted cases, the selected files matched both
the direct and staged exports. Each tag matched its ID file before removal. The
probe removed its containers and tags and checked tag absence. The leased
`race77f` directory records the rules, membership and image IDs. The SHA-256
values for `live`, `final.txt` and `final-live` respectively are

- `b78e7a669deae84b02d9b37e5907354ae9c0ab435a3faa33a6ff9f7e7db1e3cd`
- `b2d7c21e5936c7d204b09b735dc1bb58921d810e2f892beef48ca2a8d5495c75`
- `8be3943d91d961956b0fcabf9e4e82a02d290c263d8a2cfc99def7b5b9c214de`

The parser accepted all 25 effective Episodic rules at `93d0a3b`. Neither
Ghillie `bbdfa61` nor `fcd348b` supplied an effective ignore file. This checks
rule compatibility only. The first refusal controls exposed 16 failures. The
broader tests then caught a rejected leading `./` exception. After restoring
that form all 188 focused tests passed. Ruff, ty, Pylint, Nose and staged
CodeScene checks passed. The integrated results follow.

### Warm qualification after normalization repairs

Revision `2ebc4d9` on `4733714` passed the nine gates with 1,607 tests. Hosted
jobs 162322564604 and 162322564924 passed, including coverage. Assessment
8177881631 confirmed both parser repairs. The Podman matrix compared 13
accepted rules against direct exports and refused 17 ambiguous rules. The
installed CPython 3.14.7 wheel matched all 74 package modules at tree
`49d9150ad4c04ab62e0be22edc18986551b8adec`. Its SHA-256 was
`0b7ed07d8a22eec11353d3ca6217ad0a5f3c98bf35549284f631c0a07b0f821f`. The lock
SHA-256 was `8ba0c4abcdd325940dcbaf4c96265c10af4b1e45bf572407e38d342d4ee4954f`.

The same installed harness built Episodic `93d0a3b` with image ID
`5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83`. Pristine
Ghillie `bbdfa61` failed with builder exit 1 and harness exit 7. No image was
recorded. Ghillie `fcd348b` built image
`ed5490fd060f30550243285a201f9ade356f5ed71e51c9fcd2985058583eec8c`. The process
ran as UID 1000 with no build tools and served HTTP 200. The asynchronous
driver remained absent. All three ledgers reopened, changed arguments were
rejected, the controlled tags and container were absent after cleanup and all
four base digests remained unchanged. The lease retains
`wheel77-4eb244df/qualification.txt`. Cold builds and installed report-domain
acceptance remain unqualified.

### Integrate typed supervision from PR 82

The merge of `3d67127402446cae9fe1cde3ec6ae874e9437976` into `eb46b66` produced
tree `4a317cfdd2ccb7e0157d80ca809a654d6c7bea92`. Nine type errors identified
raw manager strings in three image test observations. The worker could no
longer claim its job, causing 17 failures and 24 setup errors with 1,686 tests
passing. Pylint also reported 401 lines in job controls and 404 in the worker
tests.

Reuse `tests.service_fixture.active_service` for the actual invocation under
test, including the null identity rejection. Use `ABSENT_SERVICE` for a
collected unit with absent load state, idle activity, successful result and
empty invocation. Keep all migration, claim and recovery assertions. The
production change here only shortens docstrings. An installed probe must
likewise translate manager fields to the typed observation before claiming a
worker. Never infer absence from an unrecognized state.

```sh
.venv/bin/python -m pytest -q tests/test_image*.py tests/test_frozen_images.py \
    tests/test_worker_supervision.py tests/test_job_controls.py tests/test_job_migration.py --tb=short
cs delta --staged 3d67127 --error-on-warnings --output-format json --include-metadata
```

All 188 focused tests passed. After consolidating imports, all 17 worker tests
passed again. Job controls now occupy 399 lines and the worker tests
394. The net Python delta against `3d67127` is 2,926 lines. Focused Ruff, ty,
Pylint and Nose passed. Repeat the full gates and installed qualification on
the repaired merge.

## EP-M1 amendment for interrupted partial staging

On 29 December 2026 assessment 8179169359 identified a process-loss gap in
`freeze`. Its exception handler cannot run after abrupt exit. A reservation
name or an old `pending` directory in a shared workspace proves neither
ownership nor death. There is no image receipt before staging returns.

### Integrated evidence before this amendment

Candidate `ae6c9108`, tree `3aefc48c31188a70da898b5604db7545aaccb4a8`, passed
the nine local gates with 1,752 tests and ten snapshots. Both hosted checks
passed with 97.16% coverage. The leased `wheel77-3aefc48c/qualification.txt`
records 79 matched package members on CPython 3.14.7. The wheel SHA-256 was
`55fcc5a4b33e0c37bf8a3efd7a86b397b74b85237c34cc7cea603833f110521b`. The
dependency lock SHA-256 was
`8ba0c4abcdd325940dcbaf4c96265c10af4b1e45bf572407e38d342d4ee4954f`. Warm
Episodic `93d0a3b` and corrected Ghillie `fcd348b` succeeded. Pristine Ghillie
`bbdfa61` failed as expected. The corrected image returned HTTP 200 but still
lacked `asyncpg`. The two tags and probe container were absent after cleanup.
Cold builds and application parity remain unqualified.

### Reviewed recovery boundary

Document and test a caller-owned recovery procedure for one live supervisor and
one staging child. Keep the existing adapter and allocation seam. Before
launch, the supervisor exclusively creates a fresh private workspace outside
the context, pins its directory descriptor, allocates a fresh UUID and gives
that workspace and UUID to exactly one child. Keep the workspace private until
exit. Never use a shared stage root for this procedure. The supervisor owns
this whole disposable workspace from creation. A path alone cannot reconstruct
that authority.

Wait for the exact child and all writers to exit within a finite deadline. On
timeout or uncertain ownership retain the stage. Recheck the open root against
its original entry, owner and private mode. In that root require exactly the
allocated reservation and only its unfinished `pending` child. Use
descriptor-relative checks without following symlinks. Refuse completed
fingerprint directories, unexpected siblings, replacement roots, active writers
and any missing evidence. Remove only the owned partial subtree through the
pinned directory with symlink-safe `shutil.rmtree`. Never delete the root by a
rediscovered pathname. Confirm absence before reporting success. Limit work to
this reservation and a bounded fixture. Preserve uncertainty on I/O failure.
Loss of the supervisor, legacy unidentified stages and the interval after final
rename require separate evidence and remain untouched. Do not add a scanner,
new public command, ledger migration or build retry.

### Verification and rollback

Use a real child process to call `freeze` with the allocated UUID. Stop it
abruptly after copying at least one entry and before digest publication.
Require a non-zero child status and actual partial bytes before recovery. Keep
a second reservation in a separate workspace under the same parent. Prove its
inode, content and verification survive recovery. Test refusal while the writer
is live and after root replacement. Remove the identity check in a disposable
copy and require the replacement control to fail.

```sh
.venv/bin/python -m pytest -q tests/test_stage_recovery.py tests/test_frozen_images.py tests/test_image_recovery.py
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie; do
    make "$gate" || exit 1
done
```

Measure against `2c287af`. Current growth is 2,926 Python lines and 156
documentation lines excluding plans. Keep the one new test module within 104
additional lines. Reuse existing guide space or revise the documentation
ceiling before exceeding 160 lines. On failed controls withdraw the procedure
and retain unverified reservations. No production data migration applies.

The reviewed caller procedure is limited to one known non-forking child with no
other writers or writable handles. Require a parent-observed barrier after
copying known bytes. Verify the child PID and expected termination signal, then
verify the bytes via the pinned root. Replace the root with an equally private
same-user decoy with identical reservation layout. Both trees must survive.
Include symlink substitution and post-rename refusal controls. Ordinary
shared-root stages remain unrecoverable after supervisor loss.

The lead revises the guide ceiling to 190 lines for these operating limits.
Keep the existing Python ceiling. If the controls require additional room,
reassess their scope before expanding it.

### EP-M1 supervised loss evidence

The lead approved 145 additional Python lines, raising the ceiling to 3,071 for
the four process controls and teardown. The initial 114-line draft still needed
separate barrier handling and explicit pipe and process closure. The final test
uses 143 lines, bringing growth against `2c287af` to 3,069. The developer guide
records the caller procedure. No runtime API changed.

The focused command above passed 104 tests. Each process reached its copy
barrier, reported its PID and refused live cleanup before the controlled
termination. Recovery checked the signal and staged bytes. Only the unfinished
case permitted removal. A same-user replacement, a substituted link and a
published directory each prevented removal. A neighbouring reservation kept its
inode and passed verification. In an isolated checkout removing the root
identity comparison caused the replacement test to fail because recovery
accepted the decoy. Scoped Ruff, ty, Pylint and CodeScene checks passed. The
prior installed evidence covers the unchanged package. Repeat the nine standard
gates for the amended candidate.

### EP-M1 repair for instrumented process startup

Hosted run `52482364975` failed all four loss cases on `8659692`. A separate
locked CPython 3.14 environment with SlipCover 1.1.0 reproduced the four
failures. The multiprocessing spawn path imported frozen `runpy` under the
coverage loader, which raised an attribute error for `get_resource_reader`
before launching the staging child.

Use the same interpreter to run the test module as a fresh process through
`asyncio.create_subprocess_exec`. Its stdout pipe carries the PID only after
the copier closes its output. Retain the live refusal, exact PID comparison,
bounded wait for the expected termination signal, byte and inode checks and all
four recovery controls. No coverage exclusions or skips were added.

With `python` from the isolated environment and the checkout as the working
directory, run the following command.

```sh
python -m slipcover --branch --xml --out build/stage.xml -m pytest -v -n 1 tests/test_stage_recovery.py
```

All four cases passed under instrumentation. Removing the root identity
comparison in an isolated copy failed the replacement case under the same
instrumentation. The ordinary focused command passed 104 tests. Scoped Ruff, ty
and CodeScene checks passed. The test module occupies 144 lines and the net
Python delta against `2c287af` is 3,070. Repeat the nine gates and hosted
coverage before treating this repair as qualified.

### Recovery predecessor refresh on 29 December 2026

All nine local gates passed for `2002737`, including 1756 tests. Hosted
[lint-test](https://github.com/leynos/khufu/actions/runs/52484132722) and
[Act](https://github.com/leynos/khufu/actions/runs/52484132713) passed. The net
addition was 3070 Python lines and 180 documentation lines excluding ExecPlans.
The earlier ceiling summary now reflects the approved revisions.

Integrate `105b004` from PR #82. The code and test patch retains stable ID
`42e0bd43ffbd2950daecf454c8aec384109c6c93` against the new parent. This brings
the installed worker diagnostic path into the candidate. The predecessor
remains open, so landing and final installed qualification remain outstanding.

### EP-M1 supervised partial staging repair

The lead accepts the testing finding in review comment 8124605310. Earlier
tests staged real bytes but implemented the recovery decision themselves. Move
the supervised path into a private adapter. Review identified a further
requirement. A path and a status supplied by the caller cannot authorize
deletion. Keep the existing ordinary freeze path and its callers intact.

The adapter must own a fresh private workspace, generated reservation and exact
process handle. Use only a fixed non-forking invocation of the existing freeze
logic. Do not accept a generic command, child handle, PID or status as proof. A
private bounded acknowledgement after the first closed copy must identify the
reservation. Pin the owner and pending inodes through the pinned root while the
child is blocked. Require the exact child to exit before an explicit one-shot
discard. Retain the workspace on missing acknowledgement, timeout, uncertain
writer lifetime, changed entries or successful publication. Check root, owner
and pending identities, effective owner, private access, layout and
symlink-safe descriptor-relative deletion. Verify absence before returning
success. Close all handles on exit. This assumes a private workspace and
cooperating processes. A directory descriptor alone cannot exclude concurrent
hostile renames. No scanner, public command or automatic cleanup.

Retain the focused command and nine gates above. Reproduce the gap before
repair. Use the shipped boundary for live refusal, proven loss, changed root,
same-name pending substitution, link, unexpected sibling, missing barrier,
wrong owner or mode and published output. Exercise two concurrent children and
prevent receipt substitution. Mutate the ownership guard and require the
replacement test to fail. Check the installed candidate under SlipCover and
verify the surviving published image with the original verifier.

Allow up to 3500 net Python lines, 225 guide lines and three additional modules
against `105b004` for the private adapter, child and controls. Keep the
configuration ceiling. Revert the increment together on uncertainty, retaining
partial work without a recovery claim. The earlier runbook remains historical
evidence. Dispatch and automatic restart recovery remain disabled.

### EP-M1 supervised adapter evidence

Before implementation the new regression could not import the product
supervisor. The fixed Cuprum invocation now launches the isolated interpreter
and private child module. The child shares the existing copier. Both peers
check kernel credentials and the supervisor compares its process result against
the original Cuprum start PID. Acknowledgement is limited to the reservation
identifier. Waiting for release after the first closed file leaves the pending
tree observable before publication. No caller-supplied receipt or status is
accepted. Recovery is an explicit single use within the same context. Closing a
ticket does not remove any stage.

The focused run passed 285 cases after moving test scratch to a private
directory. One earlier generated import-boundary case exceeded its 200 ms
Hypothesis deadline. The rerun retained that deadline. The command boundary run
passed 83 tests and one snapshot. Scoped Ruff, ty, Pylint, DF12, Nose and
CodeScene checks passed.

```sh
.venv/bin/python -m pytest -q tests/test_stage_recovery.py tests/test_frozen_images.py tests/test_image*.py \
  tests/test_import_boundaries.py tests/test_substrate_fitness.py --tb=short
.venv/bin/python -m pytest -q tests/test_command_builders*.py tests/test_command_registry.py --tb=short
uv build --wheel --no-sources --out-dir "$lease/wheel"
UV_PROJECT_ENVIRONMENT="$lease/env" uv sync --locked --python 3.14 --no-install-project
uv pip install --python "$lease/env/bin/python" slipcover==1.1.0 "$lease"/wheel/*.whl
cp tests/test_stage_recovery.py "$lease/run/"
cd "$lease/run"
"$lease/env/bin/python" -I -m slipcover --branch --xml --out ../test.xml -m pytest -v -n 1 test_stage_recovery.py
```

The installed CPython 3.14.7 candidate from package tree
`89d641d80ab40f76590afcb5c1b07b0539e19b78` passed all ten isolated cases. All
81 Python files matched the wheel and installation byte for byte. Wheel SHA-256
was `825e796d31af9653886fa57640ad3839d81e5076a32ca14d32fb144b69bf1fd7`. The
lock digest remained
`8ba0c4abcdd325940dcbaf4c96265c10af4b1e45bf572407e38d342d4ee4954f`. These tests
verified a surviving concurrent publication with the original verifier,
rejected a missing barrier and kept an expired ticket unusable.

In disposable checkouts of the staged source, remove each identity, owner, mode
or only-child check in `supervised_stage.py` separately. Run the following
selection for the matching case, restoring the adapter each time.

```sh
python -m pytest -q "tests/test_stage_recovery.py::test_supervised_loss[$case]" --tb=short
```

The initial pending replacement control still tripped the sibling check. Moving
the original outside the reservation made the inode control decisive. Removing
the inode comparison failed the root, owner and pending controls. Removing the
effective owner or mode comparison failed `uid` or `mode` respectively.
Removing the reservation layout check failed `sibling`. The revised integration
adds 3,478 net Python lines against `105b004`. No installed consumer build or
dispatch claim transfers to this new wheel.

### EP-M1 staging call-site repair

On tree `c8c1140f` Skylos reported three unrecognized staging calls during
lint. Use the specific ticket operations `wait_for_stager` and `publish_stage`.
Keep the descriptor-relative removal in a private module function called
directly by the one-shot ticket. No lint exception or expanded deletion
authority was required.

The pinned Skylos 4.33.2 check passed. All 285 focused cases passed again. The
replacement wheel from package tree `25e8d9a9804f1a263b6a7de5519139bd3899531b`
had SHA-256 `504cfb962a0ac9e2209ad4a9645fac96ffab22e17784a8d5087fe68a0b2e4c51`.
All 81 installed files matched and all ten isolated SlipCover controls passed
with the same lock. Net Python growth is 3,483 lines against `105b004`. Repeat
all nine gates and the consumer witness for this package.

### Warm qualification after the staging repair

All nine gates passed on `8dbbbf09`, including 1763 tests and ten snapshots.
The lease receipt `wheel77-8dbbbf09/qualification.txt` verifies 82 package
members including all 81 Python files. The wheel above ran on CPython 3.14.7.
Both pinned archives matched. Warm rootless Podman produced these identities.

- Episodic `93d0a3b` produced
  `sha256:5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83`.
- Ghillie `fcd348b` produced
  `sha256:f90eba32b807191db7cb6930a2a05b1e8aed81c587ed9d7f0f250e2eea23c440`.

Ghillie ran as UID 1000 and returned HTTP 200 without build tools. Its image
still lacks asyncpg. The probe removed both tags, the container, ledgers,
stages and private installation. Four base digests remained unchanged. Cold
build, report behaviour and cluster parity remain separate obligations.

### Review of the supervised copier

All nine gates passed on the production repair in `e22770b`, as did hosted
[lint-test](https://github.com/leynos/khufu/actions/runs/52490024295) and
[Act](https://github.com/leynos/khufu/actions/runs/52490024299). The pristine
Ghillie control at `bbdfa61` failed with Podman exit 1 and harness exit 7. A
separate restricted diagnostic confirmed missing Git during installation after
eight cache hits. Neither tag remained. The lease receipt is
`wheel77-e22770b-pristine/qualification.txt`.

The lead accepts the substantive findings in comment 8124605310 after the
architecture review. Allow 650 further Python lines and 80 documentation lines
for the following controls and corrections, preserving the existing substrate.

- Exercise a legal reserved to dispatching observation without a terminal
  result. Verify the observer receives the prior receipt once. Require refusal
  before the outcome writer and prove the reopened receipt remains unchanged.
  Removing the nonterminal guard must fail this test.
- Separate descriptor pinning and peer transport from process ownership.
  Keep a single coordinator and one acknowledgement after the first closed
  copy. Preserve the fixed interpreter and production-only local guard.
  Separate pure local validation from fresh identity and environment sampling
  on every build and inspection. Reject a changed environment between calls.
- Emit bounded failure reasons through the existing diagnostics service at
  the owning command boundary after writer exit. Preserve the primary outcome
  even if a sink refuses or raises. Test private canaries and unchanged public
  output. No metrics provider is introduced.

Gate each change with its focused controls and the nine standard gates. Revert
a failed change independently. Do not retry an uncertain build or delete
unverified data. Repeat installed controls after integration. The existing user
upgrade instructions apply to these unreleased schema changes. There is no
published previous Khufu release or ratified next release number for a
release-to-release migration guide.

### EP-M1 nonterminal observation control

On `59aa961` the real resume service read an interrupted reservation and passed
that receipt to the image observer exactly once. Advancing it from reserved to
dispatching is legal but supplies no terminal observation. Resume raised
`TransitionError` without calling the outcome writer. A fresh read-only
connection found the original reservation, the same pending intent and no
outcome.

```sh
.venv/bin/python -m pytest -q tests/test_image_recovery.py tests/test_image_receipts.py tests/test_job_recovery.py
.venv/bin/python -m pytest -q tests/test_image_recovery.py -k requires_terminal_image --tb=short
```

All 118 focused cases passed. In a disposable checkout, remove only the
`not outcome` guard from `job_controls._confirmed` and repeat the second
command. The writer spy rejects a late call with the same exception as the
observer boundary. Its zero-call assertion caught exactly one invocation in the
altered copy. The test therefore distinguishes an early refusal from an
accidental downstream failure. Scoped Ruff, ty, Pylint, DF12, Nose and
CodeScene checks passed. No runtime files changed.

### EP-M1 supervised staging responsibilities and local observations

On `06f40f4`, separate peer authentication and the release protocol in
`stage_peer` from descriptor pinning and discard in `stage_handles`. Keep one
process owner, fixed interpreter and private launch settings. The copier calls
the release function once after closing the first regular file. Both the parent
and the child use the same request bound.

Keep the existing `require_local()` and `verify_identity(plan, iid)` calls.
Sample UID and inherited connection overrides immediately before each process.
Validate the observation separately. No caller may override the live guard.
Receipt tests now use public transitions. Both absolute and relative escape
controls require the exact link refusal and prove the recipe was read while the
outside file was not.

The following focused runs passed 246 ordinary cases and 14 instrumented cases
respectively. SlipCover reported one assertion rewrite warning.

```sh
.venv/bin/python -m pytest -q tests/test_frozen_images.py tests/test_image*.py \
    tests/test_stage_recovery.py tests/test_import_boundaries.py --tb=short
uv run --locked --offline --with slipcover==1.1.0 python -m slipcover --branch --xml \
    --out "$d/stage77-06f4.xml" -m pytest -q -n 1 tests/test_stage_recovery.py tests/test_image_local.py --tb=short
```

Here `d` is the lease root. Removing the inspection guard in an isolated
checkout initially reached a mismatched test callable. After tightening that
control, both override cases failed specifically on the second process call.
The original passed all four local-engine tests again. On tree
`db92c4e170762c2e61409ca855cd3635e5ada160`, scoped Ruff, ty, Pylint, DF12 lint
and CodeScene passed. This increment adds 189 net Python lines and 14 guide
lines. Repeat full gates and installed qualification separately.

### EP-M1 private image diagnostics

Starting at `6a980ac`, the first focused test refused the new sink argument. An
initial supervisor import also failed the dependency test. Staging now accepts
a callback with no data, keeping publication in the application. The worker
reports typed drift and identity failures or a committed build exit. Recovery
reports an unresolved receipt only after committing its indeterminate result.
No writer remains open during publication.

The following focused command passed 273 tests.

```sh
.venv/bin/python -m pytest -q tests/test_frozen_images.py tests/test_image*.py \
    tests/test_stage_recovery.py tests/test_import_boundaries.py tests/test_job_controls.py --tb=short
```

The eleven diagnostic cases check empty public channels. The ten build variants
record the exact event through an independent ledger writer before rejecting or
raising. They reopen the ledger and exercise recovery for uncertain effects.
The staging case drives a real failed handshake. Replacing the reason name with
a constant in an isolated index export failed all eleven cases. The original
passed. Scoped Ruff, ty, Pylint, DF12, Vulture, Nose and staged CodeScene
checks passed.

This increment adds 415 net Python lines and 36 guide and design lines. The
cumulative amendment uses 649 of 650 Python lines and 50 of 80 prose lines
outside this plan. Keep existing file read and decode exceptions. The internal
sink is optional. Public dispatch, full gates and renewed installed
qualification remain separate.

### EP-M1 child protocol and diagnostic coverage

Architecture tree `203e7754` passed 1,766 local tests and diagnostics tree
`f40bc71f` passed 1,777. Hosted run `52499678049` on `458d2f5` passed the tests
but reported 96.98% coverage against a 96.99% floor. The approved repair allows
175 additional test lines and 36 plan lines. It adds 173 net test lines without
changing production code.

Run the same selection before and after the repair with separate leased output
paths in `out`.

```sh
uv run --locked --offline --with slipcover==1.1.0 python -m slipcover --branch --xml \
    --out "$out" -m pytest -q -n 1 tests/test_frozen_images.py tests/test_image*.py \
    tests/test_stage*.py tests/test_job_controls.py --tb=short
```

The selection grew from 193 to 203 passing tests with one SlipCover assertion
rewrite warning each time. Comparing hit lines under `khufu/` gave 38 new hits
and no losses. Of these, 29 came from importing and exercising the previously
separate child, seven from the peer and two from the copier. The threaded child
uses real Unix packet sockets and a substituted parent PID for the positive
handshake. Existing supervised tests retain the real process boundary.
Truncating the acknowledgement read to 32 bytes and the release read to one
byte in an isolated export failed both oversized packet cases. The expired
ticket still refuses removal when its callback throws. Absent and non-ASCII ID
files keep their original exceptions and pending intent with or without a sink.
Ruff, ty, Pylint, DF12, Vulture, Nose and staged CodeScene passed. Repeat full
gates and hosted coverage separately.

### Installed comparison at 458d2f5 on 29 December 2026

The CPython 3.14.7 installation matched all 85 wheel members. The SHA-256 was
`927d36e383032990d05fc9fbc3899b8ccf71f09f37de6d7df65ad9d5cd488bb9`. Repeat the
preceding restricted warm procedure with the following revisions. The lease
receipt is `wheel77-458d2f5e/qualification.txt`.

- Episodic `341e56ad06451a4de0db609b59e72045fc82ee04` invalidated cached
  inputs. Six layers hit the cache before uv needed downloads. The builder
  exited 1. The ledger recorded failure without an image identity. Earlier
  `93d0a3bfbb4b83967c4b21ed84f7fd47f3debb5c` still reproduced image
  `5f07476edf87cc59d68c461389ff03194e3bbea0f09d1205e95dfa4312deef83`.
- Ghillie `bbdfa6177783d620ec905c1f3171669bdb07c6a1` reproduced missing Git.
  The repair `fcd348bb52c7dd934aeca7973ce43e4a443657ae` produced image
  `581121f50197d30a46f41c81c08c8f81edafa8c260b9e292ea7b3c55e9660098`. It ran as
  UID 1000 and returned HTTP 200. It still lacked asyncpg.

The probe container, owned tags and private state were removed. All four base
digests stayed unchanged. Cold compilation and report parity remain open.

### Warm replay of the updated Episodic candidate

The initial failure above isolated the missing cached layer. A disposable copy
of a previous builder cache with the same source lock and uv 0.9.30 metadata
enabled one offline prime. Only the pure Python Episodic package needed
preparation. No native compiler ran. The installed Khufu replay used the
unchanged recipe without those mounts. Both attempts yielded image ID
`a833e2c01b2ef5cc040dcfa554162108fce6e874f1ef6308f4277c683599e174` and manifest
SHA-256 `1c3fea89ae1677bd6d167d4a1d0aa85f8c2b590150dcea09754c18bcf24e6b09`. The
ledger matched the installed replay. Both tags and stages, the ledger, cached
copies and private installation were removed. Four base digests remained
unchanged. The lease receipt is `ep-prime.PPbWWEl7/qualification.txt`.

The test-only coverage correction passed all nine gates with 1,787 tests and
ten snapshots. The package tree remains identical to `458d2f5`.

### EP-M1 review amendment for installed builds and lock contention

Following assessment 8182812366, the lead accepts the Wyvern and architecture
reviews. Keep the supervised build as the only execution path. A caller must
never select its own local engine identity or supply an arbitrary workspace.
Preserve the single reconciliation transaction. No cluster loading, public
command, tracing backend, dependency or alternate engine belongs here.

Allow 550 further net Python lines for automated installed qualification, 160
for lock diagnostics and recovery controls, 90 for module documentation and 40
further guide lines. Measure each against `cbe6bb3` independently. Keep the
configuration ceiling unchanged. The resulting total ceilings are 5,125 Python
lines and 345 guide lines. Stop and revise if the limits are exceeded.

1. Exercise the installed wheel outside the source tree using the existing
   wheel fixture conventions. Require a real local rootless Podman build from a
   minimal offline context twice with distinct attempts. Check the actual
   inspected identities, ledger outcomes and absence of unintended effects
   after stage drift. Reject root, remote selectors and invalid reservations. A
   wrong inspection result cannot qualify an image. Use only owned tags and
   private staging. On uncertain ownership retain the resource and fail. Run
   the explicit host test with
   `uv run --locked pytest -q tests/manual/installed_image_build.py`. Missing
   prerequisites must fail this invocation. Keep real consumer qualification
   separate. Corrupt the expected identity to prove failure.
2. Emit a bounded lock contention reason without changing the exception or
   dispatching. Exercise a refusing sink. Assert that reopening a receipt
   requires neither a write nor a child. Remove the signal in an isolated copy
   to prove the test fails. Run
   `uv run --locked pytest -q tests/test_*image*.py`.
3. Clarify module responsibilities, migration and private diagnostic limits.
   Run all nine gates in the order above. Repeat both hosted checks and
   CodeScene. Revert each increment separately on a regression and retain only
   bounded evidence. Do not mark the roadmap complete.

### EP-M1 amendment results

Tree `4b079b390570b3cb4f63639dea02e693f88aca0c` passed the explicit host
command above with `-s --tb=short`. Installed wheel SHA-256
`3771180205765fd052af0296085884f395f64fdc0bebf23e3c78e4765fc5a486` ran two
supervised rootless builds. The inspected IDs were
`bd425db4d6e882d3b2a24f8c572e4d93165702793a3a4aa739e9626e92a7a083` and
`618e9a6f7d85f4753a4b14db32c56bdb7234d9149864c4a7bc79f795b3862017`. Both
verified tags and private stages were removed. Replacing the wrong ID with the
actual ID caused the missing refusal assertion to fail. The altered run also
removed its verified tag. Root and remote guard inputs were simulated. The host
workflow used no cluster.

The focused image selection passed 173 cases. Removing the contention signal,
injecting a committed write and starting a child on reopen each failed both
targeted cases. The increment uses 342 host test lines, 68 contention and
reopen lines and 49 module documentation lines. Keep fresh local engine checks
inside the adapter and require the existing writer for reconciliation.

Vulture rejected assignment to the mock side effect. Configuring the mock
directly preserved both passing contention cases. The duplication gate then
identified repeated witness setup. The repaired 353-line host test on tree
`baa158a3` passed again with the same wheel and removed the verified tags for
`2844996a9eac8b47657efb6aac670707036bb753c6b9d250d2b12c6ec9b13c97` and
`07cf355a44b3379e1ce308cd73d466c729f862e7895711e869d4deb03bdbe009`. The
same-wheel negative control again detected the missing refusal.

CodeScene flagged the dispatch function at complexity ten after the added lock
branch. Grouping the closed failure classifications in the existing diagnostic
module preserved exception propagation. This used 27 additional net lines from
the contention allowance. All 175 focused cases passed. Repeating the host
command on `134052ba` with installed wheel SHA-256
`2d6776a78c886f810c6ec944fb09c4e95b55bed52c0d7c33abb50e32bc1b6bc1` verified and
removed the tags for both inspected identities
`67bf91aaf9104296846ec699169fdd1e83e1174abd614f6c8e049e371d745631` and
`3037cf52a7f526f222bbb71444300bef16cb092e4854b694eae065dfbf6c9bac`.

The duplication gate identified the repeated enumeration pattern. Each reason
now owns its operation and phase, with a unique discriminator for causes that
share a phase. All 19 diagnostic tests and the duplication check passed. Tree
`5d8a073b` passed the host command with installed wheel SHA-256
`4133ffa872a366bd4970ac6e6ad7d8bbc42dcf5e4f00d70ac6420cded737c553`. Verified
tag removal covered both inspected image IDs
`43e06e00ad401c0222dae9630eeca036ffad3df09b5376f8ec042b53d6a0ec69` and
`2c90e3b83a0f57fa276562196d699daf74cc1b64bebf33ceeb4fe283269b7277`.

### Ignore rule review amendment

The lead allocates 100 of the remaining 332 Python lines to one property
module. Exercise arbitrary UTF-8 rules, accepted literal rules and ordered
parent and child exceptions. Check rejection messages without echoing input. An
independent literal-path model must catch reversing precedence and matching
siblings by prefix. Mutate the rejection and precedence guards in isolated
copies. Run `uv run --locked pytest -q tests/test_image_ignore_properties.py`
and all nine gates. If a counterexample exposes different selection semantics,
record it before revising the shared subset. Keep engine verification inside
the command adapter. A caller-selectable guard could skip the fresh local check
and is outside the approved extension surface.

All three properties passed in the checkout and an isolated staged export.
Searching forward instead of taking the last match failed the literal-order
assertion. Omitting unsupported-rule rejection failed the ambiguous-path
assertion. Both mutations ran separately and exited one.

### Read-only witness control

Hosted coverage at `df18e04` fell to 96.98% against the 96.99% floor. A
corrected isolated run passed 1,794 cases and ten snapshots with 18,519 of
19,093 lines reached. The original scratch path triggered ledger refusal, so
that run was discarded. Use a short private temporary directory.

Use the remaining review allowance for explicit matching and rejected rule
examples and an independent SQLite writer. A rollback must pass the read-only
witness. A committed insert must trip it and remain visible afterwards. Run
`uv run --locked pytest -q tests/test_image_{observer,ignore_properties}.py`
and all nine gates. All four focused cases passed. Keep the hosted threshold
unchanged. Roll back both test changes together if the control is unreliable.

The initial lint rejected a multi-statement exception assertion. Moving the
independent commit to a single helper fixed the assertion. Two runners then
overlapped and wrote to the same logs. Discard both runs. A single runner
repeated all nine gates in order on tree
`903f7053bb3fdd1a5b91a7282adebee8af277e2f`. Each exited zero. The test gate
passed 1,795 cases and ten snapshots with one worker in 193.69 seconds. The
clean logs use `/tmp/<gate>-khufu-roadmap-2.3.1-903f7053-clean.out`. Both
hosted checks linked above passed on `4214313`. Recheck after #82 lands.

### Revision on 29 December 2026

- [x] Integrate the recovery base from #82 at `d5b04eb` and preserve both
  command builders. Type checking caught a stale capture import in the
  installed build witness. Switch it to `tests.protocol_child.capture`.
- [x] Run all nine gates on tree `86249e74aee653fd582b3bc8051ebcaa4e73eee2`,
  published as `afc24f5`. All exited zero, with 1,916 tests and ten snapshots.
  [Hosted lint and tests](https://github.com/leynos/khufu/actions/runs/52537720591)
  and
  [workflow validation](https://github.com/leynos/khufu/actions/runs/52537720578)
  passed. The change adds 4,888 net Python lines against the new base.
- [ ] Repeat consumer qualification after the predecessor lands and obtain
  managed admission for cold builds. Earlier warm receipts retain their
  original candidate identities. Keep 2.3.1 open.

### Integrate schema snapshots from the recovery parent

The merge of `7a932eb` into `93e80e5` conflicted in the schema verifier. Keep
the upstream transaction ownership guard and run the complete version 6
verifier inside its snapshot. Existing writer transactions retain their
reservation. The version 5 control declarations remain separate from the
version 6 image receipt declaration. No migration or schema version changed.

Tree `e801fdd845437cd0ecc0858a334b686890b232f2` passed 84 cases with the
following focused selection in Bash.

```bash
.venv/bin/python -m pytest -q tests/test_{image_receipts,job_migration,job_state_machine_hypothesis}.py \
    tests/test_ledger_{histories,locations,observer,schema}.py
```

In a private export, removing the snapshot failed both competing migration
cases. Rolling back a borrowed transaction failed both caller ownership cases.
Omitting the image declaration failed the version 5 upgrade and both migration
races. Restoring the verifier passed all five cases. Scoped Ruff, formatting
and ty passed. CodeScene scored the verifier module 10.00 and reported no
issues in its staged delta. Repeat the full gates and hosted checks before
reassessment.

### Review the observer lifetime and writer reservation

On 30 December 2026 run 52754856968 reached 96.97% against a 96.99% floor. The
lead approved up to 100 further net test lines and 30 plan lines against
`8140d6b`, counted with `git diff --numstat 8140d6b`. No production or
configuration changes are authorized. The focused SlipCover 1.1.0 report showed
that storage failure on an image receipt read was not exercised.

Require a missing receipt on a live reader to remain distinct from a closed
reader. Require the closed receipt and history queries to expose only bounded
ledger errors. A writer may neither install a new invocation outside its
transaction nor replace a claimed image owner inside a transaction. Verify the
committed owner and history after reopening. Run
`uv run --locked pytest -q tests/test_image_observer.py` and all nine gates. In
a private copy return absence on a closed receipt read and require the test to
fail. Revert the test increment if it cannot distinguish the two.

The focused selection above plus ledger and migration cases passed 286 before
and 288 after, with the same SlipCover assertion rewrite warning. It reached
eight further production lines without losing any. Returning absence instead of
refusing an expired image read failed the new assertion. The three observer
tests then passed unmodified. The increment uses 42 net test lines. Hosted
coverage remains a separate check.
