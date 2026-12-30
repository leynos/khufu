# 2.1.1. Report host prerequisites with `khufu doctor`

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: IN PROGRESS. Renew gates after the pre-merge controls. The installed
candidate passed cold namespace controls. Strict isolated-host qualification
remains open.

Branch: `roadmap-2.1.1`

Roadmap item: `2.1.1` in `docs/roadmap.md`

## Purpose / big picture

Before a user asks Khufu to change a host or cluster, `khufu doctor` reports
whether the required rootless toolchain and user session are usable. Each
finding gives a stable code, the supported value, and concrete remediation. The
command diagnoses the host and never repairs it. Tests must prove every probe
uses read-only commands and no command can mutate the host.

## Conformance basis

- Roadmap 2.1.1, which requires steps 1.3–1.4. This worktree is based on
  candidate `7ab48c1f223bac884dd07fee12f93c9792de903e` (PR #70); verify the
  actual PR base and head before making it the implementation base.
- `docs/khufu-design.md` §§5.1–5.3, 8.1–8.3, 9, 10.1–10.5, and 13.3.
- `docs/terms-of-reference.md` host and execution constraints and
  `docs/context.md` doctor definition.
- Accepted ADR 0002 for the fixed rootless substrate and ADR 0003 for systemd
  user job supervision and reported session guarantees.
- Cross-branch integration prerequisites are 1.3.4 command catalogue and
  typed builders, candidate `roadmap-1.3.4`, and 1.3.3 redacted diagnostics,
  candidate `roadmap-1.3.3`. Verify their current exact heads and immediate
  predecessor relationships before integration. Do not treat either candidate
  as merged or released.

## Constraints

- `doctor` is read-only. Never invoke sudo, mutate sysctls, write global
  container configuration, change subordinate IDs, start or stop services, or
  use a rootful fallback.
- Use only private, allowlisted typed command builders from the 1.3.4 Cuprum
  catalogue. Do not expose arbitrary subprocess or `exec` capability.
- Reuse 1.3.3 application-owned diagnostic events and pre-handler redaction.
  Findings must not include raw command output, environment dumps, credential
  paths, kubeconfig contents, or unfiltered exceptions.
- Keep host observations and policy evaluation separate. Pure domain rules
  receive typed observations. Adapters perform read-only probes through
  existing ports.
- No dependency or substrate changes are expected. Preserve Linux, rootless
  Podman, kind, kubectl, and Helm. Do not inspect an ambient cluster. Use only
  `kubectl version --client` and `helm version --short`. Reject an explicitly
  remote Podman connection from effective environment and connection settings
  before invoking the Podman executable.
- Do not activate services, start managers, create transient scopes, or issue
  filesystem write probes. Query only an already reachable user manager.
- If a required observation cannot be obtained safely from a read-only probe,
  report it as unavailable with a stable finding rather than probing through a
  mutating operation. Each unavailable observation has its own stable code.

## Tolerances

Compare against the verified integrated predecessor. Count changed non-ExecPlan
files with `git diff --name-only BASE...HEAD`; use `git diff --numstat` and
classify hunks by purpose. Production and test Python are code, config changes
are configuration, and prose outside ExecPlans is documentation. Exclude all
ExecPlan files from every size budget.

The 1.3.4 plan established one private four-program catalogue for Podman, kind,
kubectl, and Helm with typed builders and explicit target validation. The 1.3.3
plan established bounded safe diagnostic serialization before handler dispatch.
This task should reuse both boundaries rather than add host-specific command or
logging frameworks.

- Files: stop above 14 changed non-ExecPlan files.
- Code: stop above 500 net lines.
- Configuration: stop above 80 net lines.
- Documentation: stop above 120 net lines, excluding ExecPlans.
- Interface: stop if an arbitrary command entrypoint or production test-double
  extension point is required.
- Dependencies: stop if a new dependency is required.
- Architecture: stop if a probe requires mutation, rootful execution, or a
  second command catalogue.
- Iterations: stop after three focused repair rounds per milestone.
- Ambiguity: stop if supported versions or required host guarantees conflict
  with the accepted design or ADR 0003.

## Risks

- Risk: a nominally informational probe causes a mutation. Severity: high.
  Likelihood: low. Mitigation: permit only enumerated read-only builders and
  use CmdMox to assert exact argv and command invocation shape.
- Risk: host output contains credentials or private paths. Severity: high.
  Likelihood: medium. Mitigation: map command results to typed observations,
  discard raw output, and use the 1.3.3 redaction boundary before handlers.
- Risk: systemd guarantees vary by host. Severity: medium. Likelihood: high.
  Mitigation: report observed user-manager reachability, lingering,
  `UserStopDelaySec=`, delegated controllers, and Podman cgroup manager
  independently. Do not infer detached-job viability from a single signal.

## Progress

- [x] Read roadmap 2.1.1 and governing host preflight and session design.
- [x] Read the 1.3.3 diagnostics and 1.3.4 command-catalogue plans.
- [x] Review exact probe catalogue and observation coverage.
- [x] Integrate the 1.3.3 and 1.3.4 candidate revisions through `82eb4b9`.
- [x] Implement pure finding evaluation and read-only probe orchestration.
- [x] Verify the controlled command inventory and cold installed behaviour.
- [x] Record the active engine observations and host qualification limits.
- [ ] Track platform-lock qualification separately under 3.1.1.
- [x] Preserve profile and context routing when adding doctor dispatch.
- [x] Repeat installed warm and cold host observations on the integrated tree.
- [x] Renew integrated gates and coverage on `060b956` after the host tests.
- [x] Repeat ordinary integrated gates after assessment 8126257352.
- [x] Renew integrated gates and coverage through `bd5da77`.
- [ ] Establish strict host isolation separately from shared-host observations.

## Surprises & discoveries

- The 1.3.4 command catalogue currently defines explicit builders for Podman
  info, kind version, kubectl namespace observation, and Helm status with
  explicit cluster target arguments. Confirm the integrated API before adding
  any doctor probe. A missing read-only probe requires extending the existing
  catalogue through its own reviewed contract, not bypassing it.
- The 1.3.3 plan makes logging failure independent from application outcomes
  and serializes safe event objects before handlers. Doctor findings should use
  that application-owned event path and remain safe before first handler.

## Decision log

- Reuse the 1.3.4 private Cuprum catalogue and typed builders for all process
  observations. Reuse 1.3.3 safe diagnostic events for findings.
- Represent each check outcome as typed observed data and a stable finding
  with code, supported value, status, and remediation. Do not retain raw
  process output in domain values.
- No architecture decision is changed by this plan.

## Outcomes & retrospective

Controlled host checks and initial installed evidence are recorded below. Both
prerequisite pull requests remain open. No downstream cluster execution or
version qualification is claimed.

## Probe catalogue and observation sources

Every §8.1 observation must map to a bounded source. Commands below are exact
read-only forms; typed builders may add fixed safe options but must not accept
arbitrary argv.

| Observation                                                 | Read-only probe or source                                                                                                                                     | Required finding                                                                     |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| Linux and effective UID                                     | Python `sys.platform` and `os.geteuid()`                                                                                                                      | `PLATFORM_UNSUPPORTED`, `ROOTFUL_USER`, or supported values                          |
| Subordinate UID/GID mappings                                | Parse the invoking UID's entries in `/etc/subuid` and `/etc/subgid`                                                                                           | Separate missing/invalid mapping codes                                               |
| Executable availability                                     | Resolve fixed `podman`, `kind`, `kubectl`, and `helm` paths without executing                                                                                 | One stable missing-executable code per tool                                          |
| Observed versions                                           | `podman --version` only for a verified local active rootless store with supported storage, `kind version`, `kubectl version --client`, `helm version --short` | One observed or unavailable finding per tool                                         |
| Podman locality, rootless state, storage and cgroup manager | Inspect connection settings, pause identity and scope, storage paths, immutable SQLite graph metadata and mount device                                        | Separate locality, store, rootless, storage and manager codes                        |
| Cgroup v2 and delegation                                    | Read `/proc/self/mountinfo` and `/proc/self/cgroup`; inspect relevant cgroup files and controllers without writes                                             | Separate version and delegation codes                                                |
| PID limits                                                  | Read `/proc/sys/kernel/pid_max` and applicable cgroup `pids.max`                                                                                              | `PID_CAPACITY_UNAVAILABLE` or below-supported-capacity code                          |
| Inotify limits                                              | Read `/proc/sys/fs/inotify/max_user_instances`, `max_user_watches`, and `max_queued_events`                                                                   | Separate unavailable/below-supported-limit codes                                     |
| User systemd manager reachability                           | Existing bus and private manager sockets, then `systemctl --user show --property=SystemState`                                                                 | Separate presence and reachability findings                                          |
| Lingering and `UserStopDelaySec=`                           | Inspect the local account marker under `/var/lib/systemd/linger`. Read effective delay through the fixed busctl call below.                                   | Separate lingering and stop-delay findings                                           |
| Delegated controllers                                       | Read cgroup controller files                                                                                                                                  | `DELEGATED_CONTROLLERS_UNAVAILABLE`                                                  |
| XDG runtime, state, cache writability                       | Inspect ownership/mode and existing directory metadata; do not create a file or directory                                                                     | Separate missing, unsafe, and non-writable codes                                     |
| Disk headroom                                               | `statvfs` for existing XDG paths and relevant filesystem                                                                                                      | Separate disk observations per XDG directory                                         |
| Network prerequisites                                       | Read-only kernel proc/sys network settings and local interface/route state; no DNS lookup, socket connect, or traffic probe                                   | Separate unavailable/unsupported network codes                                       |
| Rootless kind log-driver hazard                             | Read unambiguous local containers configuration independently of the active store                                                                             | `LOG_DRIVER_TAIL_RISK` for journald, otherwise supported, unsupported or unavailable |

The session catalogue includes a `loginctl` builder for controlled tests.
Doctor excludes it from dispatch. For an existing local session and verified
logind process, the delay query disables service activation.

```sh
busctl --system --auto-start=no get-property org.freedesktop.login1 \
  /org/freedesktop/login1 org.freedesktop.login1.Manager UserStopDelayUSec
```

Use supported thresholds from the accepted design/platform qualification, not
new guesses. Include supported value and remediation for pass, fail, and
unavailable results. No `kubectl get`, cluster context discovery, Helm status,
DNS query, network connection, service activation, `systemd-run`, transient
scope, or write test is allowed in doctor.

## Verification plan

Model a probe as a finite allowlisted read-only command request. It returns a
bounded typed observation or a classified unavailable result. Pure evaluation
maps observations to stable findings. For each probe, the emitted command must
match one catalogue builder and its read-only invocation shape. No reachable
path may invoke a mutation builder.

Cover these observations from roadmap 2.1.1 and design §8.1:

1. Linux platform, non-root effective UID, and subordinate UID/GID mappings.
2. Presence and supported versions of Podman, kind, kubectl, and Helm.
3. Rootless Podman connection locality and Podman cgroup manager.
4. Cgroup v2, delegation availability and delegated controllers.
5. User systemd manager reachability, lingering, and configured
   `UserStopDelaySec=` guarantees.
6. Writable XDG runtime, state, and cache directories and available disk
   headroom, with bounded values and stable permission or capacity findings.
7. Storage and networking prerequisites required by the supported rootless
   kind substrate.

Use CmdMox for exact executable, argv, environment, streams, exit status, and
cancellation assertions. Lock and enumerate every entry in the complete command
catalogue, including every read-only systemd/loginctl builder. Exercise every
command error path: executable absent, non-zero status, timeout or
cancellation, malformed stdout, and sensitive or unexpected stderr. Include
unsupported versions, permission failure, absent manager, disabled lingering,
absent delegation, remote Podman, low disk headroom, PID and inotify limits,
storage and log-driver failures, and each networking prerequisite failure. Each
observation failure produces its own stable unavailable finding without
preventing independent probes. Any failed prerequisite sets process exit status
3 while preserving all findings in the bounded report. Each finding includes
its stable code, supported value, and specific remediation. Snapshots should
cover only stable public diagnostics. Hypothesis may generate malformed
observation data and verify bounded findings and forbidden-field absence. Do
not require a solver proof for ordinary host diagnostics.

The central non-mutation property is that every executable request is an
allowlisted read-only builder and the complete doctor invocation emits no
mutating command. Assert that remote Podman settings are rejected before any
Podman process starts, and that no ambient Kubernetes API is contacted. Add
failure-inducing controls that replace one safe builder with an unlisted or
mutating command and prove the catalogue or CmdMox assertion fails. Restore the
safe implementation before running gates.

## Interfaces and dependencies

Reuse the 1.3.4 command catalogue at `khufu/adapters/commands` and its typed
builders, after confirming integrated names and signatures. Add systemd and
loginctl read-only typed builders to that same private catalogue, and update
its CmdMox lock and tests so every admitted invocation is enumerated. Reuse the
1.3.3 diagnostic event and serialization interfaces from
`khufu/application/diagnostics.py` and `khufu/adapters/diagnostics.py` where
they remain the integrated API. Put pure observation interpretation in the
domain/application layers and host access in adapters behind existing ports. Do
not expose a production command-injection hook.

No new dependency is planned. Use standard-library interfaces and existing
locked dependencies.

## Plan of work

### EP-M1. Integrate and map reusable probes

Record exact heads and bases for 1.3.3 and 1.3.4. Integrate them in dependency
order. Inventory the existing allowlisted read-only builders, input types,
error mapping, and safe diagnostic event path. Map every required observation
to an existing builder. For missing observations, establish whether a narrow
read-only catalogue builder is required and keep that addition in this
reviewable task only if its contract remains within 1.3.4's established
catalogue boundary. Otherwise record the blocked dependency and continue
independent work.

### EP-M2. Implement doctor findings and command

Write tests first for observation mapping, stable codes, supported values, and
remediation. Add CmdMox cases that prove exact argv and no mutating command.
Then implement pure finding evaluation and orchestration through the private
typed command catalogue. Verify unavailable probes become findings and do not
abort unrelated checks. Serialize only safe typed finding fields through the
1.3.3 diagnostic path.

### EP-M3. Qualify output and user guidance

Test non-TTY machine output for bounded response shape, stable exit taxonomy,
no prompts, no ANSI, and absence of raw probe output. Exercise the installed
wheel on a real rootless Linux host and record the exact host/tool versions.
Verify before and after that no process/service was activated, no file was
created or changed, no Podman connection was made if the effective connection
is remote, and no ambient Kubernetes cluster was contacted. Add a separate
cold-start safety case using isolated temporary homes with no user bus or XDG
paths. It must not activate systemd, create XDG directories, or contact any
cluster; report unavailable probes and retain exit 3 for failed prerequisites.
Update the user guide with supported values, finding meanings, and explicit
remediation boundaries. Confirm `doctor` never attempts remediation.

## Concrete steps

Working directory: the `roadmap-2.1.1` worktree. Verify exact predecessor
branches and target bases before integration. Run focused tests red before
implementation and green after each milestone. Then run repository gates
sequentially:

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

Capture command, exit status, candidate revision, and bounded log path for each
gate. Do not count a skipped or unavailable required gate as passing. Keep
host-only evidence separate from ordinary gates. The installed real-host run
must record before/after process inventory and filesystem state, excluding
atime, and demonstrate no service activation, transient scope, file creation,
connection, or cluster contact. The separate cold-start run must use an
isolated home with absent user bus and XDG paths and show that doctor reports
unavailable probes without creating paths or activating systemd. No real host
remediation or cluster creation is part of this task.

## Validation and acceptance

- `khufu doctor` checks every roadmap-listed prerequisite and session guarantee
  through read-only allowlisted probes.
- Every finding contains a stable code, supported value, and remediation.
- CmdMox locks and covers the complete catalogue and proves no mutating
  command is issued on success, probe failure, or malformed output.
- Remote Podman is rejected before Podman invocation. kubectl and Helm are
  checked only with client/version commands and never contact an ambient
  cluster. No service is activated and no transient scope is created.
- Raw command output and secret canaries do not reach handlers, terminal
  output, or machine documents.
- Unavailable observations produce classified findings while other probes
  continue.
- Installed wheel behaviour matches source tests, with no prompts or ANSI in
  non-TTY output. Real-host evidence confirms read-only operation. A separate
  cold-start safety case confirms absent manager and XDG prerequisites remain
  unavailable without activation or writes.
- All local and applicable hosted gates pass on the final candidate.

## Idempotence and recovery

Doctor is read-only and repeatable. Tests use controlled fake observations and
CmdMox. Never “repair” a host to make a test pass. If a probe's real behaviour
cannot be reproduced safely, keep the production logic pure and use explicit
host-only qualification as additional evidence. If a command builder would need
mutation or arbitrary execution, stop and record the conflict.

## Artefacts and notes

Record exact 1.3.3 and 1.3.4 heads, prerequisite target bases, focused test
counts, command vectors, negative-control failures, installed wheel digest, and
host-only observations. Do not store credentials, unbounded logs, or raw
command output in the plan.

## Milestones and plateaus

- EP-M1: reusable probe catalogue integrated and mapped to all required
  observations.
- EP-M2: typed findings and doctor orchestration; verify complete
  non-mutation and redaction.
- EP-M3: installed candidate and user-facing behaviour qualified.

## Revision note

- 2026-12-27: Initial task plan drafted from roadmap 2.1.1, design §8.1,
  1.3.3 diagnostics, and 1.3.4 typed command catalogue. Exact integration
  revisions and probe coverage require confirmation against the current stack.

- 2026-12-27: Review mapped every §8.1 hazard to an exact read-only command or
  file source, rejected remote Podman before invocation, prohibited ambient
  cluster access, service activation, transient scopes, and write probes, and
  required read-only systemd/loginctl builders under the locked Cuprum
  catalogue. Added per-observation unavailable findings, exit 3 failures, full
  CmdMox inventory/error-path coverage, real installed rootless-host evidence,
  and a separate cold-start safety case. Approved for implementation.

## EP-M1 integration evidence and revised tolerances

The planning checkpoint `897ec2a` follows `7ab48c1`. The implementation
worktree temporarily overlays only the production package from catalogue
`23f94bdd25834f4be181a4752a64059596d6b3bd` and diagnostics
`34cedc0ac3c6a7bae1cf443ac09c7ce71bde40be`. The overlays are integration
inputs, not landed dependencies. Reconcile the actual parent before publication.

The catalogue provides pure builders and no command runner. CmdMox is absent
from the project environment. Under the marathon mandate the lead approved a
development-only locked CmdMox wheel and a revised allowance of 1200 net
implementation and test lines plus the measured lock change. This covers the
read-only catalogue additions, probe and policy separation, command effects and
negative controls. Retain the file, runtime dependency and guide limits.

ADR 0003 explicitly makes missing lingering a warning. A degraded but reachable
manager is usable. Design sections 7.1 and 8.1 defer numeric version and
capacity qualification to the platform lock. Do not invent thresholds or
certify observed versions solely because they parse. Preserve the existing
error schema. On exit 3 put safe bounded observations in the received string
and stable finding codes with actionable remediation in the message.

Both #61 and #63 target `529931eb137668f33d00e1c690b7aa3b6991e7dc`. The shared
catalogue keeps the existing project and adds one project for systemctl and
loginctl. The locked CmdMox 0.2.0 development wheel adds one manifest line and
24 lock lines. The initial session vector proposal was superseded by the
passive linger marker and the non-activating busctl query in the catalogue
above. The manager's private socket and session bus are independent evidence.

## EP-M2 and EP-M3 observations

The first test failed during collection because the adapter was missing. CmdMox
0.2.0 shares one mock per executable. Two registrations for Podman overwrote
the first expected vector, so the test now checks both invocations in order and
resolves each response from the independent expected vectors. The catalogue
rejects a namespace query before execution.

On the first installed run the actual kubectl client reported both its own
release and a second Kustomize line. A new CmdMox case reproduced the missing
version observation before the parser was corrected to read the first line. The
temporary cold home stayed empty. The active engine's own subprocesses opened
local files for writing. Do not equate read-only commands with a proof of zero
incidental host I/O.

The lead extended the three-round repair tolerance for final type narrowing,
Vulture and installed qualification. This leaves the interfaces, file count and
revised line budget unchanged. Doctor calls the shared `serialize(Event)` API
directly for the public report. It does not publish an additional log record.
The 1.3.3 extraction of diagnostic publishing preserves that API.

## EP-M3 installed evidence

The controlled run passed 67 cases including one snapshot. This included
`tests/test_doctor.py`, `tests/test_console_context.py`, the production import
scan and the package substrate check. Replacing the actual kubectl client flag
with `--unlisted` failed `test_probes` at vector index 3 before execution.
Restoring the builder passed the same test. Focused Ruff, ty, Pylint, DF12,
Vulture, interrogation, spelling and duplication passed. CodeScene scored all
nine changed Python files 10.00. The implementation uses 14 files outside the
plan, 1127 net code and fixture lines, 25 configuration lines and 51 guide
lines, excluding the staged parent overlays.

The following commands built and installed the working candidate above
`897ec2a` with the two recorded prerequisite overlays. The wheel SHA-256 was
`4e94d242809f6be9f08faf6425bab8556bb469a12acce92bd6542c46d71c2c68`.

```sh
export UV_PYTHON=3.14
d=build/doctor-qualified
uv build --wheel --out-dir "$d"
uv venv --python 3.14 "$d/.venv"
UV_PROJECT_ENVIRONMENT="$d/.venv" uv sync --locked --no-dev --no-build --no-install-project
uv pip install --no-deps --python "$d/.venv/bin/python" "$d"/*.whl
sha256sum "$d"/*.whl
busctl --no-pager list --acquired
busctl --user --no-pager list --acquired
PYTHONDONTWRITEBYTECODE=1 "$d/.venv/bin/khufu" doctor --json </dev/null
```

The Python 3.14.7 environment had existing owners for login1 and the user
systemd manager, an existing engine database, a live pause process and an
active run directory. The warm command reported Podman 5.8.2, kind 0.32.0,
kubectl 1.36.2 and Helm 4.1.1. It returned exit 3 with 5008 stderr bytes. The
failing check was disabled IPv4 forwarding. The effective stop delay and the
user slice memory pressure policy were unavailable. No remediation ran.

The cold probe used a private empty home and absent XDG subdirectories with the
session bus address removed. An explicit remote Podman endpoint caused exit 3
with 5247 stderr bytes. The only tools executed were kind, kubectl and Helm. No
XDG entry was created. Repeating without a remote override or JSON flag
produced exit 3, empty stdout, 5227 stderr bytes and no ANSI escapes or home
entries. Both cases used closed stdin.

The host harness compared process identities and immediate file metadata in the
engine, Khufu and systemd runtime directories before and after each run. It
inspected `strace -f` events in memory for execution, connect, open, directory
creation, removal and rename. Neither run showed an IPv4 or IPv6 connection, a
systemd-run invocation or new tracked service processes. The cold case had zero
write-capable opens. Warm tool descendants made 35 write-capable opens
including 33 with create flags. Create flags do not prove new files. The
repeated observation showed concurrent changes under the shared transient scope
directory in both runs. No change was seen in the other monitored paths. This
cannot prove an unchanged host or attribute all concurrent activity. Retain the
strict host qualification and platform-lock checks as outstanding evidence.

## Integrated candidate verification

The updated working candidate combines PR #70 at
`6cf4f82f020a3e3cfb319c4d3005a9ff09f9cf03`, the PR #63 diagnostics at
`1328b2322118f46b70fca6c4c2d41349f2beeb92` and the PR #61 catalogue at
`23f94bdd25834f4be181a4752a64059596d6b3bd`. The staged diagnostic modules match
the new parent including the extracted publication service. These are working
integration inputs. Actual branch ancestry and whole-repository gates still
require verification. The focused run added `tests/test_diagnostics*.py` to the
prior selection. All 170 tests and the snapshot passed. Ruff, ty and Skylos
passed. The nine measured Python files each scored 10.00 in CodeScene.

Repeating the installed procedure in `build/doctor-6cf4f82` produced wheel
SHA-256 `49d212417cc12e53826526d8a9f78dc553665dcb193c6ac37e74ca7a0f1b778c`.
Both service names were already acquired. The closed-input probes reproduced
the preceding tool versions, exit 3 and stderr sizes of 5247 bytes for a remote
override, 5227 bytes for a cold local home and 5008 bytes for the existing
engine. Neither cold home gained any entries. The warm host's sole failed check
was IPv4 forwarding. Neither traced run showed network connects over IPv4 or
IPv6 or any change to the tracked process identities. No monitored metadata
changed on the remote-override run. The warm observation again saw 35
write-capable opens, 33 with create flags, and four transient directory
metadata differences. The earlier host qualification limits still apply.

## Qualified parent integration

The merge target `82eb4b9f843754681cd449b3c82dbc769d11a167` includes the
command catalogue at `23f94bdd25834f4be181a4752a64059596d6b3bd`, diagnostic
publication at `fbf3daa02f028728d5810655a9dfcb2d73865f6c` and profiles at
`5f5d696ccdb1eb0b65736c7cc3530e0d2c9b9ee3`. Verify ancestry using
`git merge-base --is-ancestor` for each input. The staged merge preserves the
separate inventory and profile handlers. The doctor case does not open a
profile store. The preceding installed host results belong to earlier trees.

Reconstructing the earlier combined work from its saved index and unstaged plan
produced the same tree as replaying the isolated doctor patch on the old
overlay. The replay on the new parent had identical changed lines before the
following test adjustment. The integrated run passed 312 tests and two
snapshots with this command.

```sh
uv run --locked pytest -q tests/test_doctor.py tests/test_command_builders*.py tests/test_console_context.py \
  tests/test_profiles*.py tests/test_diagnostics*.py tests/test_context_pages.py tests/test_installed_context.py \
  tests/test_protocol_wheel.py --tb=short
```

Nose then flagged the environment override shared in shape with the catalogue
test fixture. Scope the remote endpoint to the mocked query using
`mock.patch.dict`. All 141 doctor, catalogue and console tests and one snapshot
passed again. Ruff, ty, DF12 Pylint, Skylos and Nose passed. CodeScene scored
all nine changed Python modules 10.00. The task has 14 files outside the plan,
1129 net code and fixture lines, 25 configuration lines and 51 guide lines
against the merge target.

## Host failure controls on the integrated parent

The initial integrated run passed 836 tests and eight snapshots. Project-only
coverage measured 6667 of 6892 lines, 96.74%, below the 96.99% threshold.
Before expanding, the lead approved 1250 net code and fixture lines for
negative cases covering incomplete cgroup information, filesystem errors,
ambiguous local engines, session identity and malformed subordinate ranges.
Keep 14 files outside this plan and retain all coverage and timing gates.

Run the focused checks from the branch root.

```sh
uv run --locked --with slipcover==1.1.0 python -m slipcover --branch --xml \
  --out build/sc-doctor-extra.xml -m pytest -n 1 -q tests/test_doctor.py --tb=short
```

All 40 tests and one snapshot passed. The focused run reached every runtime
line in the host adapters, host commands, policy and doctor test module. Only
type-checking imports remained uncovered there. This measurement requires a
separate project-wide rerun. Ruff, ty, Pylint, DF12 lint, Vulture, Skylos and
Nose passed. CodeScene scored the 399-line test module 10.00. The task uses
1238 net code and fixture lines against `82eb4b9`.

## Installed doctor on the qualified integration

Export the index with `git checkout-index -a --prefix="$out/source/"` into a
fresh directory in the lease. Apply the earlier isolated wheel build and
installation commands from that export. The source tree was
`596cde2f4aa47b128876a3b991b70c57a7ce27ee` and the package tree was
`4fce089ced4081ffc91d4e877caf2244e1bdf188`. All 37 installed Python files
matched their staged counterparts. The wheel SHA-256 was
`f0463aa4cc32dd8ab453a7df5ab0d614730bb71aa0d98b9a98629760cf0f6d54`.

Repeat the closed-input doctor procedure above from outside the checkout under
CPython 3.14.7. Run three passes of the remote override, isolated cold home and
existing local store cases. Each returned exit 3, empty stdout and one bounded
error with 38 findings. The remote override and cold home emitted 5247 and 5227
bytes respectively. Both skipped Podman and session queries, leaving the
private homes empty. The warm run emitted 5012 bytes and reported only
`IP_FORWARD_UNSUPPORTED` as failed. It observed rootless Podman 5.8.2, kind
0.32.0, kubectl 1.36.2 and Helm 4.1.1. No remediation ran.

The final trace joined unfinished system calls by process before counting.
Neither cold case opened a file successfully for writing. The warm trace
reported 36 write-capable open attempts, 33 with create flags, and three
directory creation attempts that returned `EEXIST`. No traced process made an
IPv4 or IPv6 connection or invoked sudo or systemd-run. The acquired login and
user-manager owners stayed stable. Shared systemd metadata changed and earlier
runs also saw transient process and engine metadata changes. These observations
cannot establish absence of file creation or service activity on an isolated
host.

The staged package and wheel contain no `platform.lock.toml`. Design section
7.1 requires qualified versions and evidence references. Task 3.1.1 owns
packaging and depends on 2.1.2, which requires this prerequisite report. Retain
compatibility qualification as a later obligation. The observed versions and
capacities supply no support thresholds or lock digest.

### Doctor verification against 82eb4b9

The staged tree `d55088ec` combining `897ec2a` with `82eb4b9` passed the nine
local Make gates, including 849 tests and eight snapshots. Instrumentation
passed all 849 tests and measured 6,772 of 6,966 tracked lines (97.22%). The
logs are at `/tmp/<target>-roadmap211-d55088e.out` and
`/tmp/coverage-roadmap211-d55088e.out`. These results do not resolve the host
observation limits above.

## PR 78 review checkpoint

Assessment 8125664459 verified hosted runs 52140975445 and 52140975489 on
`52a4507`. The lead authorized 1,850 net implementation and test lines, 21
non-plan files and 170 documentation lines before this repair. The additional
space covers explicit probe inputs, separate rendering, a read-only login
manager query and independent process, kernel and range controls. No new
dependencies or release numbers are authorized. Repeat focused tests and
installed qualification. The isolated-host evidence remains outstanding.

### Review repair and host evidence

The controlled test set now challenges rootless overrides, mounted PID limits,
route flags and link state, Podman backing storage, disabled logging and login
manager delay. The actual read-only manager query returned `t 10000000`. The
user query supplied only lingering. The manager probe disables automatic
activation. Effective oomd supervision remains unavailable because unit
settings alone do not prove active watches. See the developer guide for that
boundary. The user guide records migration from the earlier unavailable
development command. No published release boundary exists.

The first focused evidence run had 14 failures. In disposable source exports,
changing the ID boundary, removing saturation or the mounted limit, inverting
the link state, forwarding or disk predicate, accepting the wrong storage,
loosening delay bounds or ignoring rootless configuration each failed its
control. Increasing the deadline initially escaped detection because an empty
reply also counted as a timeout. The stalled coroutine now explicitly fails if
allowed to finish. Both that mutant and omission of the mounted limit failed
again on the final export.

Repeat the build above from index tree
`b9fd0dc88209de8c2cf91ce16050ecd03a91086b`, package tree
`73dfe26ef2aa3c6ad0e519ece4c11aabd736f29c`. The installed wheel SHA-256 was
`b5484e465ded8e3a234e878d44e5a6c568bf13a448932b32ea0df11bb1b2715d`. The leased
`211-review-52a4507-qualify-final/qualify.py` driver ran the installed command
with closed stdin outside the source tree. Cold, remote and warm cases gave 38
checks, exit 3, empty stdout and 5227, 5247 and 5004 stderr bytes respectively.
Both private homes remained empty. The warm result observed the stop delay and
failed only IPv4 forwarding. Keep real installed qualification separate from
portable tests because ambient session, engine and kernel state determine its
expected findings. This shared host still cannot establish isolated
non-activation. No forwarding change ran.

The focused command below passed 176 tests and one snapshot. Ruff, ty, both
Pylint passes, duplication, Vulture and Skylos passed. CodeScene rated all nine
edited Python files 10.00. Against `82eb4b9` this uses 1,670 net code and
snapshot lines in 17 non-plan files. Renew the full gates and project coverage
before publication.

```sh
uv run --locked pytest -q tests/test_doctor*.py tests/test_console_context.py tests/test_command_builders*.py
```

### Assessment 8126257352

The lead approved 2,100 net code and test lines and 21 non-plan files to cover
effective storage, pause-process identity, selector presence and the documented
kernel and logging hazards. Retain the earlier documentation budget. The
previous head `060b956` passed the nine local gates and 882 tests according to
the integration report. Hosted runs 52144575918 and 52144575948 both passed on
that exact head. Requalify all changed behaviour.

The earlier integrated coverage report recorded 7,034 of 7,232 tracked lines
and eight snapshots in 882 tests. This supersedes the earlier 6,963 of 7,197
result. It predates the following five repairs.

1. [Podman 5.8.2 remote selection][remote-selection] uses variable presence.
   Both empty selectors now block even an otherwise admissible warm store.
2. Reject an unrecognized pause executable, argument list or UID mapping.
   Withhold Podman for ambiguous storage configuration, overrides and
   redirected data roots. The observed installed binary uses
   `/usr/libexec/catatonit/catatonit` with `-P`. Other layouts require
   independent qualification. A same-user Python process failed the new
   recycled-PID control. Passive evidence cannot guarantee process liveness
   between observation and launch.
3. [kind rootless guidance][rootless-observations] identifies a log-tailing
   hazard. Warn for journald and recommend per-invocation file logging.
   Recognize `k8s-file` and its Podman alias `json-file`.
4. An unreadable link state leaves the route unavailable unless another
   usable default route proves reachability.
5. Check the four documented packet-filter modules. Distinguish built-in,
   loaded, present on disk but unloaded, explicitly disabled and unknown
   support. Never load a module or infer absence from the loaded list.

The first focused run failed 13 controls. The final instrumented run of
`tests/test_doctor*.py` passed 87 cases and one snapshot. The updated code and
tests use 2,092 net lines against `82eb4b9` across 19 non-plan files.

The wheel built from package tree `20c157ff0632a6b4a336d167b65cc4dc09091e48`
has SHA-256 `4b0cfc451caa095c01727c48f0e247e5945ee196f3fbcb11ba9774f3327e1266`.
Run the installed `khufu doctor --json` with closed stdin, temporary empty home
and only PATH and HOME, then with each empty selector separately. Each exit was
3 with empty stdout and 42 checks. The cold response was 5,854 bytes and both
selector cases were 5,874 bytes. All three homes stayed empty. Forwarding was
disabled and all four modules were installed but unloaded. Warm metadata
collection alone recognized the existing store. No live warm engine query or
activation experiment was attempted on this revision. EP-M3 remains open for
isolated-host qualification. The earlier shared-host trace and wheel
measurements apply only to their recorded revisions.

[remote-selection]: https://github.com/containers/podman/blob/v5.8.2/cmd/podman/registry/remote.go
[rootless-observations]: https://kind.sigs.k8s.io/docs/user/rootless/

### Hosted repair for e684f9a

Run 52147653290 found the stale-PID fixture dependent on machine-local storage
and the installed pause executable. An injected storage override reproduced its
`None` result. The lead authorized 2,350 net implementation and test lines
across 23 files for deterministic process metadata, domain qualification rules,
warm permission tests and conservative probe withholding. Keep all earlier
limits on activation, writes and release claims.

The lead reassessed the ceiling to 2,700 lines and 26 files to qualify a
positive observation path. Suppressing every engine reading permanently
prevented positive diagnosis. An initial restricted wheel trace found zero
write-capable opens, directory operations and network connections on the warm
host. Investigate the client-only version flag plus existing rootless metadata.
Only an already existing runtime directory can be used. Keep all engine
initialization and service activation outside doctor.

### Warm observation and recovery evidence

The earlier `060b956` integrated coverage command wrote
`/tmp/coverage-khufu-roadmap-2.1.1.out` and `build/coverage.xml`. It recorded
7,034 of 7,232 tracked lines (97.26%). The failed hosted fixture on `e684f9a`
now uses explicit process and executable paths in a private tree. Running the
same test with `CONTAINERS_STORAGE_CONF=/nonexistent` failed before the fix and
passed afterwards. The fixture distinguishes a live but unrelated executable
from a missing process without assuming any particular host storage, executable
path or PID. Production still requires the matched UID, namespace mapping,
executable and pause command.

The domain now owns admission and qualification. Pure tests isolate root UID,
missing active-store evidence, session tool availability and forwarding as the
only failed check. The warm command test drives the selected CmdMox vectors
through diagnosis. The adapter reads the selected root's graph configuration
without creating SQLite sidecars, observes the backing device, explicit log
driver and actual pause scope, and withholds engine queries on ambiguity. The
installed command never asks Podman for engine information. Only a verified
warm root can admit `podman --version`. No RPM parser or additional dependency
was introduced. A migration to an invented release number would misstate the
project's publication status. The development transition remains documented in
the user guide.

The focused suite passed 210 tests and one snapshot. Ruff, ty, both Pylint
passes, Vulture, Skylos and duplication passed. CodeScene scored the 13 edited
Python files 10.00. The candidate uses 2,388 net code and fixture lines against
`82eb4b9`.

```sh
uv run --locked pytest -q tests/test_doctor*.py tests/test_host_engine.py tests/test_command_builders*.py \
  tests/test_console_context.py
```

Package tree `f2f195ef522e383a6ffd8f84784faeaa25088829` produced wheel SHA-256
`9abdc52d2a1a08e403666e0c2c134f8fa3d13d49c0e94b5ce9dac590e5deaf8c`. Repeat the
earlier wheel procedure in a fresh lease, then run the following warm control
from its installation directory with closed stdin. The leased
`211-warm-e684-positive/check.py` also covers a cold home and each empty remote
selector. Keep raw trace events in memory. Report only counts and fixed
classifications.

```sh
.venv/bin/python -I - <<'PY'
import json
import os
import re
import subprocess
from khufu.adapters.doctor import collect, permitted

source = collect(os.geteuid(), os.environ)
assert source.active_store and "podman" in permitted(source)
fd = os.memfd_create("doctor")
calls = "open,openat,openat2,creat,mkdir,mkdirat,unlink,unlinkat,rename,renameat,renameat2,connect,chmod,chown,execve"
try:
    result = subprocess.run(
        ["strace", "-f", "-qq", "-o", f"/proc/self/fd/{fd}", "-e", "trace=" + calls,
         ".venv/bin/khufu", "doctor", "--json"],
        stdin=subprocess.DEVNULL, capture_output=True, pass_fds=(fd,),
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    os.lseek(fd, 0, 0)
    trace = os.read(fd, 8_000_000)
finally:
    os.close(fd)
assert len(trace) < 8_000_000 and b"execve(" in trace
assert result.returncode == 3 and not result.stdout
message = json.loads(result.stderr)["error"]["message"]
assert "PODMAN_VERSION_OBSERVED" in message and "PODMAN_STORE_OK" in message
assert not re.search(rb"(creat|unlink|rename|chmod|chown)\w*\(|AF_INET", trace)
assert not re.search(rb'execve\("[^"]*/(sudo|systemd-run|loginctl)"', trace)
for line in trace.splitlines():
    if re.search(rb"O_(WRONLY|RDWR|CREAT|TRUNC|APPEND|TMPFILE)", line):
        assert b'"/dev/tty"' in line and b"ENXIO" in line and b"O_CREAT" not in line
    if b"mkdir" in line:
        assert b'EEXIST' in line and b'/libpod"' in line
    if re.search(rb'execve\("[^"]*/podman"', line):
        assert b'"--version"' in line
PY
```

Each installed case returned 43 findings and exit 3 with empty stdout. Cold
stderr measured 6,023 bytes, both remote cases 5,912 bytes and warm 5,755
bytes. Neither cold nor remote cases launched Podman. The warm result observed
Podman 5.8.2 and failed only forwarding and the four unloaded modules. Every
run attempted an unsuccessful `/dev/tty` read-write open (`ENXIO`). Only the
warm case attempted directory creation, which returned `EEXIST` for the
verified existing `libpod` directory. No write-capable open or directory
creation succeeded. No create flags, observed removals, renames, network
connections to IPv4 or IPv6, or blocked programs appeared. These shared-host
traces do not establish atomicity against concurrent directory removal or
isolated service non-activation. Keep EP-M3 and the roadmap item open pending
that qualification.

### Assessment 8127136289

At `cc8e05a1fc335fff9e4bc82b2754a49a91c325a4` the local suite reported 905
tests. [CI](https://github.com/leynos/khufu/actions/runs/52150047074) and
[Act](https://github.com/leynos/khufu/actions/runs/52150047090) passed. The
97.26% measurement belongs to the earlier 882-test source. Recheck coverage
separately after the changes below.

Rocky Linux packages Podman 5.8.2 and containers-common 5.8. Its installed
`containers.conf(5)` describes `/etc/containers/containers.rootless.conf` after
general system settings and before user settings, and the directory
`containers.rootless.d`. The
[Red Hat unified configuration guide](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/deploy-configuring_unified_configuration)
also describes `containers.rootless.conf.d`, including per-user
subdirectories. The packaged `containers-storage.conf(5)` describes replacement
files, without documenting storage drop-ins. Do not infer support from naming.
Withhold Podman if either connection layout or a storage drop-in could affect
the admitted default. Verify a warm positive control before adding each
override. Use explicit system rootless settings for passive findings and
withhold ambiguous observations. Distinguish missing linger markers from
inaccessible metadata. Repeat installed probes without changing host
configuration.

### Review repair and installed evidence

The initial focused run failed six cases at `cc8e05a`. System and user
connection and storage overrides retained admission, the conflicting system
rootless log setting was lost and a permission error became disabled lingering.
The new checks require a warm control before every override. The consolidated
precedence test checks general settings, the rootless journal and cgroup
overrides, then user logging with the inherited cgroup setting. Unexpected
rootless locations and unreadable files cannot supply a positive observation.
The final focused command above passed 219 tests and one snapshot. This count
includes a combined precedence test. The changes against `82eb4b9` use 24
non-plan files, 2,520 net code and fixture lines, 25 configuration lines and
141 documentation lines.

The package tree `9ebdd8313eb4eb35d0f0147854c4c3848bc5802e` produced wheel
SHA-256 `4041fbb36576a512886f7a185c246cdf63dcf016f8eb7ac33424f88a8194edfc`.
Repeat the earlier wheel procedure in the private lease directory
`211-doctor-review-cc8e05a`. From there run `.venv/bin/python -I check.py`.
This harness extends the recorded in-memory trace with two temporary
`XDG_CONFIG_HOME` cases. Confirm warm Podman admission with an empty root. Add
`containers/containers.rootless.conf.d/test.conf` with engine remote enabled or
`containers/storage.conf.d/test.conf` with a different rootless storage path.
Confirm admission is withdrawn and the directory entries and modification times
remain unchanged through the probe.

All six cases returned 43 findings, exit 3 and empty stdout. The cold home
produced 6,023 stderr bytes, each empty remote selector 5,912, both drop-in
cases 5,924 and the existing warm environment 5,755. Only the warm case
attempted Podman, exclusively with `--version`. It observed 5.8.2 and reported
the same five forwarding and module failures. Each trace showed one failed
write-capable open of `/dev/tty` with `ENXIO`. The only directory creation
attempt returned `EEXIST` for the existing warm `libpod` directory. No traced
filesystem mutation succeeded, no IPv4 or IPv6 connection appeared and no
blocked program ran. These are shared-host observations. Strict isolated-host
qualification remains outstanding.

A separate installed Python 3.14.7 check used `host_files.local` and
`preflight.assess`. The actual host reported `LINGERING_OK`. Redirecting only
the marker directory in that process to a temporary fixture yielded
`LINGERING_DISABLED` for absence, `LINGERING_OK` for a regular marker and
`LINGERING_UNAVAILABLE` after removing directory access. Restore mode 0700 in a
finally block and remove the fixture. The check verified cleanup. No host login
policy, engine configuration or service was changed.

### Complexity review at 6741ac7

The lead reported 914 local tests passing before this refactor. The CodeScene
delta against `82eb4b9` flagged mean complexity 4.06 in `host_files.py`.
Separate lingering evidence from general host collection and split each account
record once. The existing permission and absence tests remain intact.
`cs delta --staged --error-on-warnings --output-format json --include-metadata`
reported the finding fixed at 3.95 and file health 10.00. The focused run above
passed 219 tests and one snapshot. Renew full gates on the new tree.

### Assessment 8127665605 on cb640ea

The first controls exposed a lost log setting after SQLite failure, a false
unloaded module and a hidden directory reported missing. The directory control
now models denial of both following and non-following metadata reads. Python
3.14 boolean file probes suppress inspection errors. Use a single directory
lookup and typed marker reads for store files, loaded modules and the manager
socket. The text reader and session allowlist already withhold evidence or
commands on either absence or error. Separate graph, configuration and pause
observations. The reverse control also preserves storage when settings fail.
The focused suite above passed 222 tests and one snapshot. Ruff and ty passed.
CodeScene scored all eight edited Python files 10.00. The change against
`82eb4b9` uses 25 non-plan files and 2,638 net code and fixture lines.

Package tree `365ea9a38d8ad8c173c1ecea2219bdabb0703cca` produced wheel SHA-256
`f3ebf9ca9a8a2d19af850c5d4bb2302c9c21129eec4c87615b912d22b2cfd539` under the
earlier offline procedure. In lease `pr78-cb640ea`, run
`.venv/bin/python -I warm.py` for the preceding warm trace and
`.venv/bin/python -I passive.py` for temporary fixtures. Both exited zero. The
warm installed CLI refused the host with exit 3 and empty stdout while
preserving the verified store and version observations. The XDG state finding
moved from missing to OK after creation, unavailable under a mode 000 parent,
then OK after restoring mode 0700. A corrupt private database yielded
`STORAGE_UNAVAILABLE` alongside `LOG_DRIVER_TAIL_RISK` for explicit journald.
Fixture removal was verified. No host configuration was changed.

### Version qualification for downstream assessment 8127812397

A shared doctor reading must distinguish a qualified release from a pre-release
before creation compares the numeric pin. Withhold the reading for a hyphen
suffix after the numeric version or malformed build metadata. Accept the public
numeric version of a release with a valid build suffix, including Helm's Git
identifier. Keep kind's trailing Go and platform fields out of the observation.
No suffix text reaches the report.

The lead reported nine local gates and 917 tests passing at `2282b71`. Six
negative controls then failed and the dotted Helm metadata control passed.
After the change, 229 focused cases and one snapshot passed. Ruff, ty and
CodeScene passed. Staged package tree
`461e1a1bfba3efccbbbb3a100796e9dd10978343` produced wheel SHA-256
`f38518e54ffe0a41d8ec76d3ed380ba39431f267debafe6097c687c15b2e97cf`. The same
isolated warm trace and passive permission and SQL controls passed again under
`pr80-releases/doctor`. The installed doctor still returned exit 3.

### Collector assessment 8174205431

At `c909ae9` all three collector controls lost the explicit journal warning
when storage was inactive or uncertain or the runtime unavailable. Retain
unambiguous local configuration in each case. Pass a runtime to the passive
adapter only after store verification. Each control requires an available
Podman executable, verifies that dispatch excludes it and checks that no graph
query occurs. The focused run passed 232 tests and one snapshot. After
extracting the pause PID read, all 36 engine and rootless tests passed. Ruff,
ty and CodeScene passed. The delta uses 2,700 net code and fixture lines.

The offline procedure produced wheel SHA-256
`d38a8b5ce34034adc96dde197310ded6ed3d647c1bb56e401827e95b1e2eee29` from package
tree `2f36100c98ae39fb61303c963856ecdc29409222`. In lease `doctor-passive-8174`,
`venv/bin/python -I check.py` verified the installed collector against a
temporary home with explicit journald and no store. It reported
`LOG_DRIVER_TAIL_RISK`, withheld the available Podman executable and left only
the configuration directory. Fixture removal succeeded. Full isolated-host and
traced cold-start qualification remain outstanding.

### Assessment 8174563950 and renewed installed traces

The nine local gates passed for `bd5da77ce7f3f788e38a00f6818fffbfadae385f`. The
logs at `/tmp/*-khufu-roadmap-2.1.1-9a0cbed8.out` include 927 passing tests and
eight snapshots. Hosted
[Act validation](https://github.com/leynos/khufu/actions/runs/52450435989) and
[lint-test](https://github.com/leynos/khufu/actions/runs/52450436037) passed.
The latter reported 97.13% coverage against a 97.99% baseline, a decrease of
0.86 percentage points. Recheck review and merge requirements separately.
Platform-lock qualification belongs to 3.1.1.

The package tree matches the preceding collector receipt. Rechecked the wheel
digest and used its installation in `doctor-passive-8174`. Linux
`6.12.0-211.62.1.el10_2.x86_64`, CPython 3.14.7, Bubblewrap 0.10.0 and strace
6.12 were used. Run `venv/bin/python -I renew.py` for the preceding warm trace
with the installed path adjusted. It passed, including the verified active
store and Podman version assertions.

Run `bash cold.sh` twice from the lease. Each run uses a read-only root,
private PID, IPC and network namespaces, fresh proc and dev mounts, empty
temporary filesystems at `/run` and `/tmp`, and an empty home. Clear the
environment except for HOME, the system and user tool path, and disabled
bytecode writes. Repeat once outside Bubblewrap with a new empty home.

```sh
mkdir cold-home
env -i HOME="$PWD/cold-home" PATH="/usr/bin:$HOME/.local/bin" PYTHONDONTWRITEBYTECODE=1 \
  "$PWD/venv/bin/python" -I cold.py
rmdir cold-home
```

The harness traces the installed `khufu doctor --json` with closed stdin. Keep
the trace in a memory file and fail on truncation. All three runs returned exit
3, empty stdout and undecorated JSON on stderr. The isolated reports measured
6,083 bytes each and the shared-host report 6,023 bytes. Each reported missing
runtime, unavailable manager access and unavailable Podman version. Only Khufu,
kind, kubectl and Helm executed successfully. No write-capable open, traced
filesystem mutation, bind, connect or message send appeared. The empty home and
its modification time were unchanged.

The namespace controls hide the host runtime and isolate network access. They
share a kernel and do not establish service or process continuity on a
dedicated host with a functioning rootless session. Keep EP-M3 open.

### Pre-merge controls from comment 8125552829

On `d5af3f9298717f5ed205e0aa8c16863a0f88d1b7` the hosted
[Act validation](https://github.com/leynos/khufu/actions/runs/52452028162) and
[lint-test](https://github.com/leynos/khufu/actions/runs/52452028176) passed.
Coverage remained 97.13% against a 97.99% baseline. The lead approved a ceiling
of 2,900 net code and fixture lines and 27 non-plan files for these requests.
The existing wheel harness and its feature require two additional paths. The
revised delta uses 2,893 lines and 27 files against `82eb4b9`.

Document module responsibilities and consumers across the reviewed surface. The
installed protocol scenario retains the original wheel qualification and adds
two closed-input doctor requests. A discoverable marker executable detects
engine launches. Require exit 3, empty stdout, bounded JSON without the
endpoint, a classified remote refusal and an untouched home. CmdMox covers
exact-limit and overflowing successful responses with a valid first line. A
generated gate matrix varies runtime, storage and locality for every UID class
and active-store state. Real directory modes cover shared writes.

Pass `Evidence.uid` into command validation. The storage configuration control
first returned false for unreadable evidence. It now returns unknown. The
bounded text helper intentionally projects both absent and unreadable records
to unavailable where the distinction is immaterial. Callers needing absence
first inspect metadata through `present`, `marker` or `directory`. A file
disappearing after a successful metadata lookup cannot authorize default
storage. Keep these distinctions at the observation boundary.

The proposed replacement host interface combines process execution, clocks,
kernel metadata and filesystem access. That would add a general production
substitution surface to a fixed substrate. Retain the concrete Linux adapters,
fixed command catalogue, timeout and typed evidence boundary. Storage, pause
and settings already have independent functions. The existing
`test_linux_metadata` uses filenames. Converted the remaining ordered capacity
and engine read doubles to path-based observations. Preserve the cancellation
assertion because a second launch after cancellation is itself a defect. The
review did not identify a behavioural change requiring further module splits.

In the `doctor-guards-78` lease, removing directory mode validation, storage
admission, runtime admission and overflow rejection separately failed the new
tests. Each mutant exited 1. The restored focused command passed 252 tests and
one snapshot. Ruff, ty and CodeScene passed on the edited modules.

```sh
uv run --locked pytest -q tests/test_doctor*.py tests/test_host_engine.py tests/test_command_builders*.py \
  tests/test_console_context.py tests/test_protocol_wheel.py --tb=short
```

Staged package tree `c1cdfd40ae1942a50aab60b9470a42b59eeb60ea` produced wheel
SHA-256 `d8a1ef353ee1fe676f4bf389700668fa6f0bbd07f9781772a9bde13612e51ab8`. In
the same lease the prior warm trace and one namespace cold trace passed again.
The latter returned exit 3, empty stdout and 6,083 stderr bytes with zero
write-capable opens. Dedicated-host qualification remains outstanding.

The next local run exposed duplicate CmdMox setup and an annotation that
pytest-bdd evaluated at runtime. The initial fix registered cleanup before
installation and returned a runtime `Path`. The good, failed and malformed
probes now share a parametrized command test. The 14 affected cases passed.
Ruff, ty, CodeScene and the pinned duplication check passed. Repeat full gates
before publication.

Pylint R1732 required a context manager for the temporary directory. The step
now yields from inside that context. A lazy iterator type alias keeps
pytest-bdd annotation inspection independent of typing-only imports. The
installed scenario passed again, as did Ruff, ty and both Pylint 4.0.9 passes,
including the pinned DF12 plug-in.

The nine local gates passed for `1e600de` with 936 tests and eight snapshots.
Hosted Act validation 52457918858 and lint and test run 52457918895 passed.
Assessment 8175765742 verified the package tree against the installed witness.
Dedicated-host process and filesystem observations are still required for
EP-M3. No host configuration was changed.

## Integrate the context and profile console changes

Merged `ac1f8f1` into `4286a13` for verification. Doctor now receives the same
explicit environment as profile and context dispatch. Retain the parent’s
read-only inspection and missing-skill checks. Use `jobs list` to exercise the
unavailable operation because doctor now has a handler.

The focused command above initially passed 261 tests and failed three. Both
CmdMox refusal cases needed the explicit dispatch environment and the wheel
scenario needed the extracted `protocol_child.capture` helper. After adapting
these callers, 264 tests and one snapshot passed, including the installed cold
and remote checks. Ruff lint, format checks and ty passed on the four affected
modules. The delta against `ac1f8f1` uses 2,890 net code and fixture lines
across 27 non-plan files. Renew the full gates and host evidence before
claiming qualification of this integration.

## Review amendment for process environment consistency

All nine gates passed on the integration at `1d3be07` with 1,206 tests and
eight snapshots. Both hosted checks passed. Assessment 8187850744 identified an
admission mismatch. A warm synthetic store and two private version stubs
reproduced it. The selected stub ran when environments agreed. A conflicting
search path ran the ambient stub. Ambient remote and storage selectors reached
the child despite their absence from the admitted environment.

Architecture review confirmed that Cuprum overlays its settings on the process
environment. Approve a bounded repair on the same base `ac1f8f1`. Allow up to
3,100 net code and fixture lines and 29 non-plan files for the adapter checks
and regressions, from 2,890 and 27 respectively. Allow 175 net documentation
lines, from 154, to explain refusal and the process boundary. Keep the existing
configuration and dependency limits. Do not mutate the process environment or
record its contents in evidence.

- [x] Freeze the caller's mapping before collection. Keep profile defaults
  separate. Require the admitted environment to match the effective inherited
  one before each probe. Refuse drift without starting another process. Keep
  environment values out of evidence objects and machine responses.
- [x] Use private stubs in the doctor tests to assert
  the intended invocation on agreement and zero unintended launches on
  conflicting paths, remote and storage settings. Exercise drift between probes
  and check canaries on both channels. Remove the guard in isolation and
  require failure. Document the limit of pre-launch checks for concurrent
  mutation in the embedding process.
- [ ] Repeat the nine gates, installed controls and accounting. Keep the
  dedicated host requirement open. On regression, withdraw the candidate and
  preserve cold and remote refusal while revising the repair.

The amendment at `4fd3c63` led to a single snapshot inside `inspect_host`
before metadata collection. The catalogue loop compares it with the process
environment before every probe. A mismatch discards partial command readings
and stops the sequence. Profile home fallback remains separate. The developers'
guide records the interval between comparison and spawn. Embedders must avoid
concurrent environment mutation.

The new cases live in `tests/test_doctor_environment.py` to keep the original
module below 400 lines. Before the repair only the aligned case passed. The
five failures demonstrated conflicting paths, remote and storage selectors,
drift during collection and drift between commands. In isolated copies,
removing the guard failed five cases, checking only once failed the second
launch control, and aliasing the mapping failed both drift cases. All six
passed on restoration. The lease records these runs under `dr78.bquOkKde`.

```sh
uv run --locked pytest -q tests/test_doctor.py tests/test_doctor_environment.py --tb=line
```

The pair passed 44 tests and one snapshot. The broader focused command above
passed 270 tests and one snapshot including the installed protocol scenario.
Ruff, ty, both Pylint passes and CodeScene passed on affected modules. The
pinned duplication check passed after sharing the test query setup. Against
`ac1f8f1`, the change uses 3,032 net code and fixture lines, 165 documentation
lines and 28 non-plan files. Renew full gates and host witnesses separately.

### Empty configuration selector

Assessment 8188590737 against `351d62a` identified a difference between the
working directory and the effective Podman configuration root. The same lookup
appeared in remote admission, passive engine observations and storage override
detection. All three now use `host_storage.user_config` to resolve empty and
absent selectors under the user's home. An explicit configuration root still
takes precedence.

Before the repair, three of twelve environment cases failed. With a warm store
the private Podman marker appeared despite a remote home configuration. Passive
observation missed the configured journal driver and storage admission missed
an override. The corrected warm case launched only the kind stub and reported
the remote refusal. Reverting each lookup independently in an isolated copy
failed exactly its corresponding case. See `empty-red.log`, `mut5.log` and
`focus5.log` under the same lease.

The broader focused command passed 275 tests and one snapshot. Ruff, ty, both
Pylint passes, pinned duplication and CodeScene passed. The delta against
`ac1f8f1` uses 3,082 net code and fixture lines, 171 documentation lines and 28
non-plan files. Renew the full gates and host witnesses separately.

The first full run on `1ab28402` passed eight gates. The test gate passed 1,216
cases but `test_digest_contract` exceeded the 200 ms Hypothesis deadline at
309.72 ms. Replay that property with the retained examples and keep the
deadline unchanged for the full rerun.

The focused replay passed with the prior examples. All nine gates then passed on
`ba470f0e` with 1,217 tests and eight snapshots. The isolated CPython 3.14.7
wheel had SHA-256
`1553ffef2289d4b3784b92d239e55289e9df7aa8fbed910333487739817e4a05`. All 45
package members matched. Cold homes remained empty and the remote controls did
not launch the marker, including with empty `XDG_CONFIG_HOME` and a remote home
configuration. The warm probe verified the local rootless store and Podman
version. Forwarding and four unloaded packet-filter modules still prevent host
qualification. No host configuration changed. The receipt in
`evidence/khufu-78-ba470f0e-doctor` records the observations and cleanup.

### Review amendment for empty home selectors

Review 8189262919 exposed inconsistent handling of empty state and cache
selectors. Existing default directories were reported missing. Independent
checks found the same discrepancy for the data root. A relative configuration
root could also redirect remote selection checks into the current directory.
The lead approves 3,260 net code lines, 190 guide lines and 30 non-plan files
for these related checks. Keep configuration and architecture limits unchanged.

- [x] Require empty and absent state, cache and data selectors to use the
  home defaults without creating directories. Check missing and unsafe defaults
  and explicit absolute overrides. Keep runtime checks strict and refuse
  ambiguous relative engine configuration and data roots.
- [x] Use a decoy working directory. Exercise each lookup independently in
  the focused doctor suite above and remove the fallback to establish red
  controls. Keep the environment guard.
- [ ] Renew the installed probes and nine gates. Preserve the rollback
  obligations of the previous amendment.

The amendment at `0eb3ffe` adds `tests/test_doctor_xdg.py`. Seven initial
failures distinguished unavailable defaults, relative working-directory decoys
and a missed store. A further control replaces a valid store with a symlink.
The state and cache checks ignore relative selectors. An absolute selector
still wins if its target is absent. Runtime has no implicit default.

The shared `host_metadata.podman_root` supersedes `host_storage.user_config`.
It handles empty configuration and data roots consistently across admission and
passive inspection and withholds relative roots. This keeps path selection
separate from storage and pause-process verification.

In isolated copies, reversing the state, cache, storage and passive data
lookups independently failed their respective controls. Admitting relative
engine paths, removing stale store protection and inferring a runtime directory
also failed. All 16 cases passed on restoration. The `dr78.bquOkKde` lease
records the initial failures and mutation results in `xdg-red.log` and
`mut6.log`. The delta against `ac1f8f1` uses 3,241 net code and fixture lines,
178 documentation lines and 29 non-plan files.

The focused command above passed 291 tests and one snapshot, including the
installed protocol scenario. See `focus6.log`. Ruff, ty, both Pylint passes,
the pinned duplication check and CodeScene passed after consolidating the
engine root selection. The separate host qualification remains open.

### First-read repair on 30 December 2026

The ingress run 52751058560 exposed a false refusal on the shared doctor code.
Adopt the independently reviewed 2.1.1 store metadata repair from the operator
stack without importing that stack. The lead approves 3,310 net code and
fixture lines against `ac1f8f1` under the roadmap execution authority. The
previous 3,241 plus 52 lines for this repair fit. Keep the existing file,
configuration and guide limits. Reuse the private snapshot and fixture.

Age access time before reading a real SQLite fixture. Require the first and
second reads to return overlay. Exercise all retained stat fields independently
and require a missing second observation to fail. Compare nanosecond change and
modification times where the filesystem supports them. Exclude only access
time, which the immutable read can advance. Metadata alone cannot prove the
absence of concurrent writers. Keep journal and symlink refusals intact.

Run `uv run --locked pytest -q tests/test_host_engine.py` before and after the
repair, then repeat all repository gates above. Revert the isolated patch if
any admission check weakens. Host qualification remains separate.
