# 2.1.1. Report host prerequisites with `khufu doctor`

This ExecPlan is a living document. Keep `Constraints`, `Tolerances`, `Risks`,
`Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan`
current.

Status: APPROVED (review corrections incorporated; implementation not started)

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
- [ ] Review exact probe catalogue and observation coverage.
- [ ] Integrate actual 1.3.3 and 1.3.4 candidate revisions in dependency order.
- [ ] Implement pure finding evaluation and read-only probe orchestration.
- [ ] Verify non-mutation, safe output, and installed command behaviour.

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

Not started. Record delivered probes, supported versions, host-only evidence,
negative-control outcomes, and remaining limitations here.

## Probe catalogue and observation sources

Every §8.1 observation must map to a bounded source. Commands below are exact
read-only forms; typed builders may add fixed safe options but must not accept
arbitrary argv.

| Observation                                                 | Read-only probe or source                                                                                                             | Required finding                                               |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| Linux and effective UID                                     | Python `sys.platform` and `os.geteuid()`                                                                                              | `PLATFORM_UNSUPPORTED`, `ROOTFUL_USER`, or supported values    |
| Subordinate UID/GID mappings                                | Parse the invoking UID's entries in `/etc/subuid` and `/etc/subgid`                                                                   | Separate missing/invalid mapping codes                         |
| Executable availability                                     | Resolve fixed `podman`, `kind`, `kubectl`, and `helm` paths without executing                                                         | One stable missing-executable code per tool                    |
| Supported versions                                          | `podman version --format json`, `kind version`, `kubectl version --client`, `helm version --short`                                    | One stable unsupported/unavailable code per tool               |
| Podman locality, rootless state, storage and cgroup manager | After rejecting remote effective connection settings, `podman info --format json`; inspect typed fields only                          | Separate locality, rootless, storage, and cgroup-manager codes |
| Cgroup v2 and delegation                                    | Read `/proc/self/mountinfo` and `/proc/self/cgroup`; inspect relevant cgroup files and controllers without writes                     | Separate version and delegation codes                          |
| PID limits                                                  | Read `/proc/sys/kernel/pid_max` and applicable cgroup `pids.max`                                                                      | `PID_CAPACITY_UNAVAILABLE` or below-supported-capacity code    |
| Inotify limits                                              | Read `/proc/sys/fs/inotify/max_user_instances`, `max_user_watches`, and `max_queued_events`                                           | Separate unavailable/below-supported-limit codes               |
| User systemd manager reachability                           | Check existing user bus socket and use typed read-only `systemctl --user show` only after confirming the manager is already reachable | `USER_MANAGER_UNAVAILABLE`; never start or activate it         |
| Lingering and `UserStopDelaySec=`                           | Typed `loginctl show-user UID -p Linger`; read-only `loginctl show-user` properties for effective manager stop delay                  | Separate unavailable/disabled guarantee codes                  |
| Delegated controllers                                       | Read-only user manager `systemctl --user show` properties and cgroup controller files                                                 | `DELEGATED_CONTROLLERS_UNAVAILABLE`                            |
| XDG runtime, state, cache writability                       | Inspect ownership/mode and existing directory metadata; do not create a file or directory                                             | Separate missing, unsafe, and non-writable codes               |
| Disk headroom                                               | `statvfs` for existing XDG paths and relevant filesystem                                                                              | `DISK_HEADROOM_UNAVAILABLE` or low-headroom code               |
| Network prerequisites                                       | Read-only kernel proc/sys network settings and local interface/route state; no DNS lookup, socket connect, or traffic probe           | Separate unavailable/unsupported network codes                 |
| Rootless kind log-driver hazard                             | Parse the typed Podman info log-driver field and compare with supported value                                                         | `LOG_DRIVER_UNSUPPORTED` or unavailable code                   |

Use supported thresholds from the accepted design/platform qualification, not
new guesses. Include supported value and remediation for pass, fail, and
unavailable results. No `kubectl get`, cluster context discovery, Helm status,
DNS query, socket connection, service activation, `systemd-run`, transient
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
