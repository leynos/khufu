# Architectural decision record (ADR) 0003: Systemd user service supervision

## Status

Accepted (2026-12-11): transient systemd user services own job workers, waiting
command-line processes are observers, and the foreground mode is deferred to
roadmap task 5.1.2.

## Date

2026-12-11.

## Context and problem statement

A Khufu job can run for many minutes while it creates a kind cluster, installs
operators, deploys an application, and executes checks. The invoking terminal,
CI shell, or coding agent may exit, time out, or be killed before the work
finishes. Coupling execution to that process would lose work and leave
Kubernetes state unrecorded.

The durable record is the SQLite ledger under `$XDG_STATE_HOME/khufu` (design
§11.1; roadmap task 2.2.1). The ledger records intent before each effect and
the observed outcome afterwards. The supervision mechanism must outlive the
observer without inventing a second service to keep alive, and its guarantees
must be honest about logout, reboot, and hosts without a user manager.

`systemd-run(1)` provides transient user services that run detached from the
invoking process.[^1] A `--scope` instead runs the command synchronously in the
caller's context, so the caller remains the owner and receives terminal signals.
`--collect` unloads a unit after it stops, with successful units unloaded
immediately.

## Decision drivers

- Detached durability for multi-minute work.
- Crash recovery without a Khufu-owned daemon.
- Observer independence: a waiting process is not the worker.
- Honest guarantees about logout, reboot, and unavailable user managers.
- One mechanism whose behaviour `khufu doctor` can report and
  `tests/test_substrate_fitness.py`-style checks can bound.

## Options considered

### Option A: Transient systemd user services

`systemd-run --user` starts one transient service per attempt. The service owns
the worker; the CLI observes it. Systemd records the unit's result and
invocation identity.

### Option B: A Khufu-owned daemon

A long-lived daemon accepts submissions and owns workers. It duplicates systemd
supervision, needs its own lifecycle, upgrade, and failure handling, and
becomes a second service that must be kept alive.

### Option C: `nohup` or double-fork

The worker detaches from the terminal but has no supervisor. No unit result is
recorded, no cgroup containment is guaranteed, and crash recovery is guesswork.

### Option D: Foreground-only execution

The invoking process is the worker. It is simple and works on hosts without a
user manager, but losing the process interrupts the job and no detached
durability is promised.

### Option E: `systemd-run --scope`

The command runs synchronously in the caller's process and receives its
terminal hang-up and interrupts. The CLI becomes the worker, contradicts the
observer rule, and no main-process result is recorded.

| Dimension             | A: transient service | B: daemon | C: nohup     | D: foreground | E: scope |
| --------------------- | -------------------- | --------- | ------------ | ------------- | -------- |
| Detached durability   | Yes                  | Yes       | Process only | No            | No       |
| Recorded unit result  | Yes                  | Custom    | No           | No            | No       |
| Extra service to keep | No                   | Yes       | No           | No            | No       |
| Observer independence | Yes                  | Yes       | Partial      | No            | No       |

_Table 1: Trade-offs between the supervision options._

## Decision outcome

Each long operation runs as a transient service of the user's systemd manager:
`systemd-run --user`, service type `exec`, `--collect`. It never uses a
`--scope`, and never `--pty`, `--pipe`, or `--wait`.

The unit name is `khufu-job-<job-id>-a<attempt>.service`. Job identifiers match
`[a-z0-9_-]{1,64}` and attempts are one to four digits, so no unit-name
escaping is needed and names stay under 255 characters. The examples in the
design and users' guide use `job_93bd`, which the pattern accepts. The unit's
identity is its `InvocationID`, which the worker writes to the ledger at start.
An `ExecStopPost=` finalizer writes `$SERVICE_RESULT` and `$EXIT_STATUS` to the
ledger. Recovery reads `LoadState`, `ActiveState`, `Result`, and `InvocationID`;
`LoadState=not-found` means there is no live worker, and the outcome then
comes from ledger records only.

The worker's environment is passed explicitly with `--setenv`, because a
transient service does not inherit the caller's environment. Every worker
subprocess stays in the worker unit's control group (cgroup), except cluster
containers, which deliberately live in Podman's own scopes. A nested `--scope`
is forbidden unless it is bound to the worker unit. The exact flags are
implemented and tested by roadmap task 2.2.4; whether the worker unit needs
`Delegate=yes` for kind is checked empirically by roadmap task 2.1.2.

A waiting command-line process is an observer. Killing it never stops the
worker; cancellation is the explicit `jobs cancel` operation. Killing a worker
either reconciles the effect already recorded or reports `indeterminate`.

The foreground execution mode is deferred to roadmap task 5.1.2, not abandoned.
The contract that task must honour is recorded here: record foreground
execution in the job and the report, never claim detached durability, and mark
the job interrupted when the process is lost.

Until that mode exists, a mutating submission checks for a usable user manager
before committing a job and refuses with exit code `3` (host prerequisite
failure), leaving no queued job. Read-only commands are never refused. A start
failure after the commit marks the job `failed` (exit `7`); a `--wait` observer
whose unit is lost at logout exits `10`. Missing lingering is a `doctor`
warning, not a refusal.

`doctor` reports, and never repairs:

- whether a user manager is running, separately from whether the invoking
  environment can reach it (`XDG_RUNTIME_DIR` and the user bus are often absent
  under `sudo`, cron, non-PAM Secure Shell (SSH) sessions, containers, and CI
  agents even when a lingering manager runs);
- lingering, read from `/var/lib/systemd/linger/<user>` without D-Bus or
  `loginctl show-user --property=Linger` with it;
- the effective `UserStopDelaySec=`: without lingering, `user@.service` stops
  that long after the last session ends (default 10 seconds), stopping jobs
  and, through Podman's scopes, environment clusters; `infinity` keeps the
  manager after the first login but does not start it at boot;
- that no transient unit or kind node survives a reboot, so recovery marks
  jobs interrupted and reconciles environments as stopped;
- the controllers delegated to `user@.service`;
- Podman's cgroup manager, which must be `systemd`;
- informationally, whether `systemd-oomd` manages the user slice.

`systemctl --user is-system-running` returning `degraded` (some unit failed)
does not make the manager unusable. `KillUserProcesses=` governs session
scopes, not services under the user manager; it only ends a waiting observer at
logout, which is harmless.

The SQLite ledger under `$XDG_STATE_HOME/khufu` is a premise stated in this
context, not a separate decision.

### Consequences

- Roadmap task 2.1.1 adds the session-survival findings above to `doctor`.
- Roadmap task 2.1.2 checks whether the worker unit needs `Delegate=yes` for
  kind.
- Roadmap task 2.2.4 implements and tests the flags, unit naming,
  `InvocationID`, finalizer, and recovery reads.
- Recovery reconciles environments as well as jobs, because Podman's scopes
  stop cluster containers when the user manager stops.
- The design §11.3 and users' guide text describe the deferral rather than
  presenting a foreground mode as available.

## Known risks and limitations

- Hosts without a usable user manager cannot run mutating jobs until roadmap
  task 5.1.2; early slices run on developer hosts.
- A reboot always interrupts running jobs and stops environment clusters.
- The compiled `KillUserProcesses=` default differs between distributions; it
  does not affect services under the user manager.
- Rootless Podman on a host using the `systemd` cgroup manager places kind node
  containers in `libpod-*.scope` units under `user@.service`, not in the
  worker's cgroup. Logout without lingering (or an effective
  `UserStopDelaySec=infinity` on a manager that has started), or a reboot,
  therefore stops environment clusters as well as jobs.
- `--collect` unloads successful units immediately, so reconciliation by a
  fixed unit name cannot distinguish "never started" from "succeeded"; the
  attempt suffix and ledger records exist for that reason.

[^1]: `systemd-run(1)`, from systemd 257. See also `logind.conf(5)` and
    `loginctl(1)` for `UserStopDelaySec=`, lingering, and
    `KillUserProcesses=`.
