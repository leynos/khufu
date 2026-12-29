# khufu Users' Guide

This guide is for consumer-repository maintainers, coding agents and reviewers
who validate Kubernetes applications through Khufu. No release has been
published. The planned interfaces may change before release.

## Khufu status

The Python package can parse the command examples in design section 9. For
example, the registry binds both Ghillie and Episodic smoke-plan arguments
without contacting a cluster. See the
[developer guide](developers-guide.md#command-descriptors) to exercise the
parser. The installed `khufu` executable supports the two inspection commands
below. Application orchestration and validation reports remain planned. The
workflow below describes planned behaviour. The [Khufu design](khufu-design.md)
is the source of truth: the application contract in §6.2, the command surface
in §9, the agent-native protocol and exit codes in §10, durable jobs in §11,
and reports in §13. The [roadmap](roadmap.md) sequences delivery; this guide
will document each command as it ships, starting with the Episodic golden path
in phase 2.

The application examples below have not yet been exercised against a live Khufu
deployment. They are temporary specifications of the
[Khufu design](khufu-design.md); when that implementation ships, the examples
must become executable and be loaded from this guide by the shared
tested-example loader.

## Prerequisites

The toolchain targets Linux with rootless container execution. Run
`khufu doctor` before the first validation to classify the host rather than
infer readiness from a distribution version. The design (§8.1) specifies these
host checks:

- Linux with rootless Podman, kind, kubectl, and Helm on `PATH`, at supported
  versions.
- A non-root user ID with subordinate ID mappings and cgroup v2 delegation.
- A working Podman connection that resolves to the local user.
- A usable systemd user manager for detached jobs. Hosts without one refuse
  mutating submissions until the foreground mode ships (see
  [Execution modes](#execution-modes)).
- Writable runtime, state, and cache directories with sufficient disk
  headroom.

Khufu never runs `sudo`, edits sysctls, changes global container configuration,
or switches to rootful containers. When a prerequisite fails, `doctor` reports
the supported value and a specific remediation that the maintainer applies
explicitly.

### Rootless networking and logging

Doctor checks IPv4 and IPv6 tables and network address translation (NAT)
support. Built-in and loaded support pass. An installed module that is absent
from the running kernel gives an `_UNLOADED` failure. A disabled kernel option
gives `_MISSING`. A lack of evidence gives `_UNAVAILABLE`. Ask the
administrator to check these prerequisites. Doctor never loads modules. An
unreadable link state can also leave routing unavailable.

The `LOG_DRIVER_TAIL_RISK` warning means kind may miss startup messages with
journald. If affected, use `k8s-file` for the invocation. Doctor never changes
the host configuration. Empty remote selectors still select remote mode. Unset
them before checking a local engine. A customized store or unrecognized pause
process can leave Podman observations unavailable. Doctor requires a verified
existing store before querying the client version. It obtains engine details
from local configuration and metadata. If the selected store changes during
inspection or a setting cannot be established, the corresponding check can
remain unavailable. Doctor never initializes a store to fill in missing data.

### Reading a doctor report

If you used a development build where `doctor` returned `COMMAND_UNAVAILABLE`,
update scripts to handle a prerequisite refusal instead. Run
`khufu doctor --json` without a cluster. A successful check returns
`result.findings`. A failed prerequisite returns exit 3 and one error on
stderr. Read `error.message` for the stable code, severity, observed value,
supported value and action for every check. The `error.received` string
summarizes the observations. Doctor does not apply the suggested fixes.

- A missing executable requires the named tool on the invoking account's
  `PATH`. Versions and positive resource counters are observations until a
  platform lock qualifies them. An observed value alone does not establish
  compatibility.
- Pre-release tools produce an unavailable version finding. Use a stable
  release. Build metadata such as Helm's Git identifier is allowed.
- For a remote or ambiguous Podman connection, select the local rootless
  engine explicitly outside Khufu. Doctor skips engine queries on a cold store.
  Unexamined connection or storage drop-ins also prevent the version probe. Do
  not initialize a store merely to obtain a diagnostic.
- A missing or unsafe XDG directory requires an existing directory owned by
  the invoking account with safe permissions. Doctor inspects the metadata and
  available bytes without a test write. An unavailable directory observation
  can mean a parent denies access. Check traversal permissions before creating
  any directory. If storage inspection fails, independent logging findings
  still apply.
- Manager presence and user bus reachability are separate checks. Missing
  lingering warns that logout can interrupt jobs. An inaccessible linger marker
  produces `LINGERING_UNAVAILABLE`. A missing stop delay means the host did not
  expose the effective value. Never infer logout survival from an unavailable
  value. Reboot interrupts jobs regardless of lingering.
- PID, inotify, controller and network findings describe local kernel state.
  The default IPv4 route must be enabled on an interface reporting `up`. Doctor
  checks overlay backing storage and reports disabled logging. Ask the host
  administrator to review failed prerequisites. No test contacts a Kubernetes
  API or sends network traffic to a remote host.

The Python baseline for working on Khufu itself is `3.14` (minimum: `3.12`).

## Installation and pinning

No release has been published yet; the commands below describe the intended
contract. Khufu is distributed on the Python Package Index (PyPI) as
`khufu-cli`, and the planned import package and command remain `khufu`
([ADR 0001](adrs/adr-0001-implementation-home.md)). Consumers pin the
distribution by exact version and SHA-256, and supported installs verify the
hashes. Before installing, verify both the release wheel's SHA-256 and the
release lock's SHA-256 against the estate manifest, then create a virtual
environment and install from the release lock:

<!-- tested-example: install-from-release-lock -->
```sh
uv venv
source .venv/bin/activate
uv pip install --require-hashes -r khufu-cli-X.Y.Z-requirements.txt
khufu --help
```

The release lock is this hash-pinned requirements file; it pins
`khufu-cli==X.Y.Z` with its wheel hash and the full runtime dependency set. A
release that carries only a `pylock.toml` is not supported. The `khufu` command
is available while the virtual environment is active.

A project may record `khufu-cli==X.Y.Z` and install with `uv sync --locked`, but
`uv add` and `uv sync` use the project's own `uv.lock`, not the release lock.
Treat that project lock as trusted only after comparing the `khufu-cli` wheel
and dependency hashes with the verified release lock.

Do not install `khufu` from PyPI: that distribution name belongs to an
unrelated project, so `pip install khufu`, `uv tool install khufu`, and
`uvx khufu` fetch the wrong package. A bare
`uvx --from 'khufu-cli==X.Y.Z' khufu` or `uv tool install 'khufu-cli==X.Y.Z'`
pins the version but does not verify the hash; use it only when a version pin
without hash verification is acceptable.

## Application contract

Each consumer declares its deployable surfaces in a `.khufu.toml` file at the
repository root. The contract names the image, chart, chart bindings, data
services, environment bindings, and checks. It cannot select a cluster engine,
pin an operator version, or supply platform manifests; the schema rejects every
field listed as consumer-forbidden in the design (§4.2).

The following illustrative Corbusier contract shows the implemented schema
version 1 and is reproduced from the design (§6.2):

```toml
schema_version = 1
application = "corbusier"

[image]
context = "."
dockerfile = "Dockerfile"

[chart]
path = "charts/corbusier"
values = ["charts/corbusier/values.local.yaml"]

[chart.bindings]
image_repository = "image.repository"
image_tag = "image.tag"
image_pull_policy = "image.pullPolicy"
application_secret = "existingSecretName"

[services.postgres]
database = "corbusier"
owner = "corbusier"
instances = 1
storage = "1Gi"

[services.cache]
client_protocol = "redis"
topology = "single-primary"

[environment.DATABASE_URL]
source = "postgres.application-uri"
codec = "postgresql-uri"

[environment.VALKEY_URL]
source = "cache.application-uri"
codec = "redis-uri"
```

The installed Python package can inspect a checkout before the discovery
commands are available. For example, run this from a repository containing the
contract and the referenced files.

```python
from pathlib import Path

from khufu.adapters.contract import Checkout
from khufu.application.contract import discover

contract = discover(Checkout(Path.cwd()))
print(contract.application)
```

With the Corbusier example, this prints `corbusier`. Invalid contracts raise
`ContractError` from `khufu.schemas.contract_fields`. Its `failure.field`
contains a JSON Pointer such as `/chart/values/0` for the first overlay. For a
fixed forbidden field, `failure.field` identifies that field, for example
`/services/postgres/operator`. For other unknown keys, `failure.field`
identifies the containing table. The empty pointer identifies the document root.
`failure.allowed` contains only the valid alternatives. See the
[version 1 decoding rules](khufu-design.md#version-1-decoding-rules) for
optional check IDs, health endpoints, storage and ingress fields.

A `postgres` declaration always uses the bundled CloudNativePG implementation,
and a `cache` declaration always uses the bundled Hyperspike Valkey
implementation. The application neither chooses nor versions them. A
`single-primary` topology expresses a client requirement, not a custom-resource
field.

Relative application paths resolve from the consumer repository root, not the
caller's working directory. An application contract cannot escape its own root.
Discovery is read-only and never imports application Python modules or runs
hooks. Unknown fields and unknown schema versions fail with JSON Pointer field
locations and the valid alternatives.

### Check execution and trust

Checks normally run as Kubernetes Jobs using the application image or a
separately pinned test image, with credentials supplied through Secret
references. An application-owned host test entrypoint instead requires explicit
trust authorization in the reviewed plan and runs through `cuprum` without a
shell. Host entrypoints may perform migrations, fixtures, or assertions, but
never provision or tear down infrastructure.

Host execution is trusted code, not a sandbox, so the reviewed plan is where
that trust is granted and the design (§6.3) defines the boundary. No template
expression evaluates arbitrary Python.

## Workspace and profiles

Two further inputs select how a contract runs:

- `khufu.workspace.toml` maps application IDs to local checkouts and selects
  an exact Khufu toolchain.
- A named user profile records host preferences, execution budgets, and
  delivery policy. Profiles never hold plaintext credentials.

When values conflict, precedence from highest to lowest is: explicit flags,
`KHUFU_*` environment variables, the selected profile, the workspace, the
application contract, and packaged defaults. The platform lock is a hard
compatibility constraint, not a layer in that order.

### First use of host profiles

No import or conversion is needed. Leave existing automation unchanged to keep
using explicit flags and environment variables. To adopt a profile, create it
once and check the winning sources with `profile get --json`. Clients reading
`agent-context` should follow each `next_cursor` until null to discover all
profile names. The storage and exit rules below apply to the first use as well
as later changes.

### Saving and inspecting host settings

Use a public name of up to 32 lower-case ASCII letters, digits and internal
single hyphens, starting with a letter. Avoid credential prefixes. For example,
in a clean environment with no saved profiles, run the following commands.

```sh
khufu profile create episodic --cpu 2 --json
KHUFU_CPU=3 khufu profile get episodic --cpu 4 --json
khufu profile update episodic --cpu 5 --json
khufu profile get episodic --json
khufu profile list --json
khufu profile delete episodic --json
khufu profile get --json
```

The first inspection reports 4 from `flags` in `result.settings.cpu`. The
second reports 5 from `profile`. Each setting has a `value` and a `source`.
Without a name, get uses `KHUFU_PROFILE` when present. Without either, the last
inspection reports only the packaged default delivery of `stdout`. Inspecting a
name does not select it for subsequent commands. The plan and run parsers accept
`--profile` ahead of `KHUFU_PROFILE`. Execution and workspace and application
settings readers remain pending.

Use positive integers through 2147483647 for `--cpu` (CPU count),
`--memory-mib` and `--disk-mib` (mebibytes) and `--deadline-seconds`. Use
`--delivery stdout` or `--delivery file` to record a preference. This does not
authorize writing a file. The corresponding environment variables are
`KHUFU_CPU`, `KHUFU_MEMORY_MIB`, `KHUFU_DISK_MIB`, `KHUFU_DEADLINE_SECONDS` and
`KHUFU_DELIVERY`. Create and update store only explicit settings. Update
requires at least one setting. Invalid settings identify the relevant field in
the error, for example `/cpu` for a rejected CPU count.

`profile list` returns names in `result.items`. On a terminal it prints one
name per line followed by a `--cursor` argument if more names remain.
`agent-context` pages the same names under `result.profiles` after the command
index and application IDs. A page may end before reaching the profile names.
Both accept `--limit` (default 20, maximum 200) and `--cursor`. For JSON
output, pass `next_cursor` back to the same command with unchanged options
until it is null. Restart from the first page if the profile inventory changes.

Khufu uses `$XDG_CONFIG_HOME/khufu/profiles.json` or
`$HOME/.config/khufu/profiles.json` when the configured root is absent or
relative. If `HOME` is unset, the installed command tries the current account's
home directory. A relative `HOME` or an unresolvable home without an absolute
XDG root makes profile and inventory requests fail with exit 6. Khufu never
uses the working directory as a fallback. Keep the Khufu directory private
(0700) and its file private (0600). The complete file may contain at most 256
KiB. Invalid input exits with 2, a missing name with 4, a conflict with 5 and
unsafe storage with 6. After exit 10, inspect the named profile or list before
retrying. Replacement succeeded but its durability is uncertain.

`PROFILE_STORAGE` (exit 6) can mean that the storage policy refused access or
that an operating system operation failed. At the selected configuration root,
check free space, free inodes, ownership and write permissions. Keep the
private modes above. Try `khufu profile list --json` to check reading. A
successful read does not prove that Khufu can write a replacement. Only a
configured private observer receives the `PROFILE_IO` classification. If the
observer reports `PROFILE_UNCERTAIN`, follow the exit 10 advice above.

Updating or deleting a missing name leaves storage unchanged, even before the
first profile exists. If the inventory cannot be read safely, `agent-context`
exits with 6 and reports `CONTEXT_INVENTORY_UNAVAILABLE`. It leaves the
original file untouched.

## Validation workflow

The workflow starts with the read-only `doctor` check before planning a run.
`plan create` freezes sources and effects into a typed, redacted plan and
prints its plan ID. `run create` submits that frozen plan as a durable job and
can wait for its verdict.

```bash
# Read-only host prerequisite report
khufu doctor

# Freeze inputs and effects into a plan; note the plan ID it returns
khufu plan create --app ghillie --suite smoke --json

# Submit the plan as a durable job and wait for the verdict
khufu run create --plan <plan-id> \
  --idempotency-key ghillie-pr-42-smoke --wait --json
```

`run create` rejects a stale or incompatible plan rather than replanning under
an approved ID. A run creates a disposable environment unless the plan selects
an existing one. The design (§9) documents the full command surface; the
principal commands are:

| Command                                                       | Contract                                                  |
| ------------------------------------------------------------- | --------------------------------------------------------- |
| `khufu doctor`                                                | Read-only prerequisite report.                            |
| `khufu app list` / `get`                                      | Discover contracts and capabilities without running them. |
| `khufu plan create` / `get`                                   | Compute and optionally persist a typed, redacted plan.    |
| `khufu environment create` / `get` / `delete`                 | Explicit environment lifecycle; mutations submit jobs.    |
| `khufu run create`                                            | Submit a validation job from a frozen plan.               |
| `khufu jobs get` / `list` / `cancel` / `resume`               | Inspect, reattach, cancel, or recover jobs.               |
| `khufu logs get`                                              | Bounded, redacted logs for a job, step, or resource.      |
| `khufu report get`                                            | Structured check report and artefact references.          |
| `khufu endpoint create` / `get` / `list` / `delete`           | Supervised loopback forwarding for an environment.        |
| `khufu profile create` / `update` / `get` / `list` / `delete` | Persistent host configuration, never credentials.         |
| `khufu agent-context`                                         | Versioned, filterable machine-readable metadata.          |
| `khufu tui`                                                   | Optional espressoTUI observer and command client.         |

_Table 1: Principal planned commands._

Every submitting mutation supports `--wait`, a finite execution `--timeout`,
`--idempotency-key`, `--dry-run`, and `--json`. `--wait-timeout` bounds the
observer only and never cancels an in-flight job. `jobs get` succeeds when it
retrieves a job, even a failed one; `jobs get --wait` and `run create --wait`
propagate the job's terminal outcome.

### Validation suites

A plan selects one or more suites. The design (§12) defines their coverage; the
essentials are:

- **Contract.** Parses the schemas, resolves required files, verifies lock and
  chart dependency hashes, runs Helm lint and deterministic rendering, and
  validates against the exact Kubernetes and CRD schemas, including namespace
  scope, Secret bindings, probes, volumes, and requested capabilities. Contract
  validation needs no running cluster.
- **Smoke.** Creates or verifies the rootless kind environment, installs the
  selected operators, proves service connectivity and authentication from
  inside the cluster, runs declared migrations, deploys the built image, checks
  liveness and readiness, and runs at least one non-health application
  operation. A database `SELECT 1` is not evidence that schema and business
  operations work.
- **Integration.** Executes application-owned, deterministic acceptance
  scenarios using local dependency fakes and synthetic credentials. Contacting
  a live external service, such as an AI provider, requires an explicit profile
  capability recorded as a distinct coverage mode; the default never spends API
  credits or contacts production systems.

Each consumer also has a minimum smoke contract in the design (§12.2), and the
generic bullets above do not lower it. Ghillie, for example, requires full
runtime configuration, the packaged PostgreSQL driver, domain endpoint
availability, and a deterministic report-domain scenario with the required
fixtures or fakes; a health-only profile cannot satisfy full smoke validation.
The other consumers have equivalent minimums recorded there.

A missing declared functional test blocks the corresponding validation level,
so a suite cannot report success by skipping the behaviour it exists to prove.
The GitOps and platform extension suites are deferred and appear in reports as
coverage exclusions until roadmap tasks deliver them.

## Machine-readable output

The shared parser and response library implement these channel rules.
Registration alone does not provide an executable service for every command. An
invalid command or option returns exit 2. In machine mode the error code is
`INVALID_ARGUMENTS` and the response omits the original argument text. A piped
stdout selects machine mode even when stderr is a terminal.

Requesting help for a command such as `plan create --help` shows the generated
options and choices without starting an operation. In machine mode, read the
text from `result.help` and the matching paths from `result.commands`. On a
terminal, `doctor --help --json=true` selects JSON and `--json=false` keeps the
plain help text. Piped output always uses JSON. Invalid assignments and
repeated switches fail before dispatch.

Non-interactive use is the default: ordinary commands do not prompt, and
missing inputs fail before side effects. JSON is the non-TTY default and is
always available through `--json`. Successful stdout contains exactly one JSON
document; failures emit one structured error document on stderr. Incidental
stderr chatter is suppressed in machine mode.

Every machine-mode success shares a stable outer envelope. Values below are
illustrative.

```json
{
  "schema_version": "1.0",
  "command": "run.create",
  "request_id": "req_671d",
  "status": "succeeded",
  "job_id": "job_93bd93bd93bd93bd93bd93bd93bd93bd93bd93bd93bd93bd93bd93bd93bd93bd",
  "environment_id": "env_5c9a5c9a5c9a5c9a5c9a5c9a5c9a5c9a5c9a5c9a5c9a5c9a5c9a5c9a5c9a5c9a",
  "result": {
    "plan_id": "plan_7e4c",
    "report_id": "report_93bd",
    "checks": {"passed": 12, "failed": 0, "skipped": 0},
    "coverage": ["render", "deployment", "dependencies", "application-smoke"]
  },
  "artifacts": [],
  "warnings": [],
  "truncated": false,
  "next_cursor": null
}
```

Submission without waiting returns `status: accepted`, not `succeeded`. Errors
use the same versioned envelope and add a stable `error.code`, the offending
`field`, the `received` value, the `allowed` set, and whether the request is
`retryable`.

The exit code is a coarse classification for shells; the JSON error code
carries the precise category. The planned taxonomy is:

| Code  | Meaning                                             |
| ----- | --------------------------------------------------- |
| `0`   | Successful request or submission.                   |
| `2`   | Invalid input.                                      |
| `3`   | Host prerequisite failure.                          |
| `4`   | Missing resource.                                   |
| `5`   | Conflict or stale plan.                             |
| `6`   | Policy refusal.                                     |
| `7`   | Execution or infrastructure failure.                |
| `8`   | Failed validation checks.                           |
| `9`   | Deadline or observer wait expiry.                   |
| `10`  | Interrupted or indeterminate work.                  |
| `70`  | Internal defect.                                    |
| `130` | Client interrupted by SIGINT; the worker continues. |

_Table 2: Planned exit codes._

### Reading bounded results

The shared response library defaults to 20 list entries and accepts limits from
1 to 200. Logs default to 100 whole lines and accept a positive limit. The
library uses 65,536 bytes as the aggregate log budget. The complete JSON
response including its newline also fits within 65,536 bytes. Escaped text and
metadata can reduce the number of records on a page.

The `report get` parser accepts the same `--limit` and `--cursor` options for a
pageable summary. Keep the report identifier and delivery options unchanged
between pages. This parser support does not provide a report producer.

When `truncated` is true, pass `next_cursor` as `--cursor` on the same query
with the same effective limit. A null cursor ends the sequence. An invalid
limit or token returns `INVALID_PAGE` (exit 2). A revision mismatch returns
`STALE_PAGE` (exit 5). Restart from the beginning in that case. The producer
must update its revision whenever the source changes. The cursor cannot detect
changes under an unchanged revision. If an individual record cannot fit,
`RESPONSE_TOO_LARGE` (exit 70) replaces the result. An oversized failure
retains its shell category and drops excessive detail. A producer that attempts
to return an unusable cursor fails with `CONTINUATION_UNAVAILABLE` (exit 70).
Both exit 70 codes also reach the private diagnostic observer when configured.
For profile storage the optional observer distinguishes `PROFILE_UNSAFE`,
`PROFILE_IO` and `PROFILE_UNCERTAIN`. It receives a fixed code, command and
stage only. Khufu creates no diagnostic file for these events. No partial JSON
is written.

## Durable jobs

`run create` and environment mutations submit durable jobs. The ledger lives
under `$XDG_STATE_HOME/khufu`, falling back to `~/.local/state/khufu`, and
stores environments, plans, jobs, steps, idempotency keys, events, and artefact
references. It never stores secret values or credential-bearing command input.

Submission is idempotent. Resubmitting the same scope-qualified idempotency key
with the same plan returns the same job; reusing the key with a different plan
hash is a conflict (exit `5`). Two agents cannot concurrently mutate one
environment, because a worker holds a per-environment mutation lock for the
whole of a state-sensitive run.

A job moves from `queued` to `running` and then to `succeeded`, `failed`,
`cancelled`, `timed_out`, or `interrupted`. A queued job can be cancelled or
become interrupted before it starts. After a crash, recovery reconciles the
recorded worker identity and re-queries Kubernetes and Helm rather than
assuming an operation failed because a client lost its response. An operation
that cannot be safely replayed may end `indeterminate`. The design (§11)
defines the state machine.

Cancellation is explicit and does not roll back completed work. A queued job
with no reserved worker moves directly to `cancelled`. If a start request is in
flight, a missing unit can still appear later. Khufu keeps the job queued with
cancellation recorded. A late worker cannot claim it. Khufu only requests a
stop for a verified invocation.

For a running job, Khufu records the request durably, stops supervised
subprocess groups with a bounded grace period, and reconciles work Kubernetes
has already accepted, stopping owned test Jobs where necessary. Whether the
environment is retained or deleted afterwards follows the job's cleanup policy
(§14), not the cancellation itself.

Cancelling a job is distinct from an observer timeout. `--wait-timeout` and an
expired deadline end only the local wait; the durable worker continues unless a
`jobs cancel` request stops it. The design (§11.5) defines the full sequence.

### Execution modes

On rootless Linux, each long operation runs in a named transient systemd user
service. A waiting terminal only observes; killing the waiting `khufu` process
does not kill its worker. User services are not assumed to survive logout or
reboot: after a reboot the ledger remains durable while execution has stopped,
and recovery marks the job interrupted and reconciles environment clusters as
stopped. Keeping jobs and environments beyond logout requires lingering, or an
effective `UserStopDelaySec=infinity` on a manager that has already started;
`khufu doctor` reports whether lingering is enabled and the effective
`UserStopDelaySec=`
([ADR 0003](adrs/adr-0003-systemd-user-service-supervision.md)).

Hosts without a usable systemd user manager, including some CI runners, cannot
run mutating jobs yet. A mutating submission refuses with exit code `3` before
committing a job; read-only commands still run. A foreground execution mode is
planned but not yet available (roadmap task 5.1.2). When it ships, it will
record foreground execution in the job and report, never claim detached
durability, and mark the job interrupted when its process is lost.

Supervised image transfer and recovery require a job explicitly recorded as
supervised. A retained worker entry cannot authorize an older job with an
unknown execution mode. If ownership cannot be confirmed, a pending archive
cleanup stays unresolved. Do not infer successful cleanup from service exit.

## Reports and evidence

`khufu report get` returns the structured check report and artefact references.
`--deliver=stdout` returns a bounded structured report payload;
`--deliver=file:<path>` atomically writes the report or evidence bundle and
returns metadata. Binary archives never share stdout with a JSON envelope, and
unknown schemes return the supported set.

Each report records the source revision and frozen content fingerprint, image
identities, CLI and dependency versions, platform lock hash, chart artefact and
values hashes, environment identity, executed check IDs, execution mode,
timestamps, durations, outcomes, and coverage exclusions. It records the Khufu
release, platform lock digest, contract schema version, and application source
fingerprint, so different toolchains cannot masquerade as equivalent validation.

Reports distinguish `passed`, `failed`, `blocked`, `skipped`, and
`not_requested`. A required check cannot skip its way to success. A capability
that was not requested, such as ingress, appears as `not_requested` coverage
rather than implying that it works.

An evidence bundle contains the summary, canonical report JSON, JUnit XML, the
redacted plan, relevant rendered manifests, bounded Kubernetes events, Pod
status and termination data, available container logs, migration and test Job
results, Helm and Flux observations, and cleanup results. Failed Helm installs
and test Jobs keep their diagnostics before TTL cleanup, namespace deletion, or
any configured rollback removes them.

The primary validation failure and any cleanup failure are both preserved; a
cleanup problem never overwrites the original error. A failed required
leak-cleanup check prevents a disposable run from succeeding. The design
(§13.1) defines the bundle contents.

## Secrets and safety

Secrets are typed sensitive values. They never appear in CLI flags, profiles,
Helm values files, the ledger, artefact names, or URLs. Khufu prefers Secret
references and redacts stdout, stderr, logs, and persisted artefacts before
writing. Structured manifests have `data`, `stringData`, token fields,
kubeconfig credentials, and credential-bearing URLs removed.

Khufu does not promise perfect redaction of arbitrary application output. A
raw, unredacted bundle requires a separate, explicit, local-only action.
Private directories are user-only, sensitive files use mode `0600`, and output
paths are validated to refuse attacker-controlled symlinks.

## Environments and cleanup

An environment is a dedicated kind cluster owned by Khufu, identified by an ID
and proven by an environment marker recorded in the ledger. Names and labels
alone never prove ownership. Each environment has a private kubeconfig with mode
`0600`; Khufu never merges into or changes `~/.kube/config`.

A disposable environment defaults to retain-on-failure and delete-on-success,
after evidence collection. CI may select retain-never. A pre-existing
environment is retained unless a separate deletion operation authorizes its
destruction.

```bash
khufu environment delete env_5c9a --dry-run --json
khufu environment delete env_5c9a --force --allow-data-loss --wait --json
```

The delete plan determines whether `--allow-data-loss` is required. `--force`
authorizes deletion without prompting but never bypasses ownership, credential
policy, compatibility, or target checks. Deleting a kind environment removes
its node-local volumes; a stuck finalizer produces diagnostics, never an
automatic force-removal. The design (§14) defines the full cleanup sequence.

## Hosts and connectivity

Default connectivity is supervised, loopback-only port forwarding on allocated
high ports, via `khufu endpoint create`. Khufu records the target resource and
bound port only after the listener starts, avoiding fixed host-port collisions,
and never edits `/etc/hosts`.

The optional `ingress` capability installs the locked Traefik release with
explicit per-application hosts and ingress classes. Ingress checks run through
a loopback forward to Traefik with the appropriate `Host` header, separately
from direct service checks.

## Feedback

`khufu feedback create` records local friction reports that reference a command
or job ID with redacted free text. Khufu performs no automatic telemetry, issue
creation, upstream POST, or artefact upload unless a separately configured and
authorized delivery adapter is in use.

## Constraints and non-goals

The following are deliberate limits, not missing features:

- **Fixed substrate.** Linux, rootless Podman, kind, kubectl, and Helm only.
  There is no provider matrix, k3d or Docker path, rootful fallback, or plug-in
  cluster backend.
- **Local only.** Khufu does not create cloud resources, publish GitOps
  changes, alter real DNS, or require production credentials.
- **No host remediation.** Khufu does not run `sudo`, change sysctls, or edit
  global container configuration.
- **No umbrella chart or operator.** Consumers keep their own charts. Existing
  operators reconcile resources; Khufu sequences work, verifies conditions, and
  records evidence.
- **No production-property proof.** High availability, failover, backup and
  restore, and multi-host resilience are out of scope unless a separately
  requested extension suite runs them; otherwise they appear as coverage
  exclusions.
- **No legacy wrappers.** Khufu does not invoke the four existing preview
  scripts as permanent adapters.

## Interpreting a validation result

A successful run means the frozen plan's requested checks passed against the
recorded inputs. It does not mean every possible production property was
tested. When reading a report, confirm:

- The application source fingerprint and image identity match the change under
  review, including uncommitted inputs.
- The Khufu release and platform lock digest are the approved baseline.
- Every required check is `passed`; `blocked`, `skipped`, and `not_requested`
  entries are understood coverage exclusions.
- No check passed only because a health endpoint masked missing domain
  functionality; declared checks exercise real application behaviour.
- Cleanup results are present and separate from the validation outcome.

The design's release-acceptance list (§15.3) states the behaviours a
consolidated release must demonstrate; the [roadmap](roadmap.md) tracks which
are implemented.

## Repository quality gates

Before the first quality-gate run, initialize Git at the generated project root
with `git init`. Python source discovery and Markdown table formatting use Git
repository metadata.

Generated projects use `make all` as the standard local quality gate. It runs
these targets in order:

- `build`: create the local virtual environment and install development
  dependencies with `uv sync --group dev`.
- `check-fmt`: check Ruff formatting for Python sources and, when Rust is
  enabled, `cargo fmt` for the Rust extension.
- `lint`: run `lint-python` and, when Rust is enabled, `lint-rust`.
- `typecheck`: run `ty check`.
- `test`: run pytest and, when Rust is enabled, Rust tests.
- `spelling`: regenerate `typos.toml` and check repository-wide spelling.

Run `make markdownlint` separately to lint Markdown and run the same spelling
gate. Run `make audit` separately to check dependencies with `pip-audit` and,
when Rust is enabled, `cargo audit`.

The Python baseline is `3.14` (minimum: 3.12).

Git discovers Python sources from tracked and untracked files, including hidden
action directories. `lint-python` runs Ruff 0.17.8 and Interrogate for 100%
docstring coverage, followed by the pinned base Pylint (`PYLINT_VERSION`). It
uses the interpreter selected for the baseline:

uv-managed CPython 3.14 (`PYLINT_PYTHON`)

The base sweep keeps `syntax-error` enabled, so a module that the interpreter
cannot parse fails linting rather than being skipped.

The DF12 Python Lints v0.4.0 Pylint plugin adds its configured project rules.
DF12 Pylint, Ambrleaks, Skylos, Vulture, and the duplication detector run as
isolated tools on Python 3.14. Ambrleaks checks `tests/`; Skylos checks the
repository, and Vulture checks test helpers. The duplication gate installs its
pinned Nose detector with the shared verified installer before checking
duplication families. `make lint-actions` validates GitHub Actions sources with
actionlint, action-validator, yamllint, and shellcheck.

Ruff and `ty` run as isolated tools on Python 3.14; `ty` is pinned to 0.0.56.
The Makefile pins mdtablefix to 0.6.1 for Markdown table formatting. CI
installs these CLI tools and runs `make markdownlint`.

The spelling target regenerates `typos.toml` from the live shared dictionary
and the `typos.local.toml` overlay on every run, so `typos.toml` is never drift
checked in continuous integration. Run `make spelling` directly when updating
documentation; commit the regenerated `typos.toml`. An ignored local cache
remains usable when the shared source is temporarily offline.

Pytest discovery is limited to the top-level `tests/` tree. Keep generated
project unit tests there rather than in package module directories or
`unittests/` subdirectories, because CI coverage runs through xdist-backed
SlipCover support.

When the Rust extension is enabled, `lint-rust` runs:

- `cargo doc` with warnings denied;
- `cargo clippy` with the generated Clippy configuration; and
- Whitaker with `whitaker --all`.

The generated Makefile never installs Whitaker; it fails with a clear error
when the wrapper is missing. Install it yourself with `whitaker-installer` (see
<https://github.com/leynos/whitaker>) before running local Rust linting.

## Dependency auditing

Run `make audit` to check generated project dependencies for known
vulnerabilities. All generated projects run `pip-audit` against the Python
environment created by `uv sync --group dev`. CI skips `make audit` for
Dependabot pull requests; a weekly scheduled audit on the default branch is the
compensating control. Rust-enabled projects also run `cargo audit` from the
`rust_extension` crate directory.

## Scheduled mutation testing

The `.github/workflows/mutation-testing.yml` workflow runs mutation testing
daily at 09:30 UTC and can also be started manually from GitHub Actions. Adjust
the generated cron schedule to stagger it against other repositories.

For projects whose minimum Python version is 3.13 or newer, the workflow runs
mutmut against `khufu/`. The Python mutation job is omitted for older baselines
because the shared workflow helpers require Python 3.13 or newer.

## Rust test behaviour

Rust-enabled projects use `cargo nextest run` when `cargo-nextest` is
available. If `cargo-nextest` is not installed, the generated `test` target
falls back to `cargo test`. Rust documentation tests still run through
`cargo test --doc`.

If cargo is missing from the local environment, generated Rust test targets
fail early with a clear error instead of falling through to an unusable `cargo`
invocation.

## Local GitHub Actions validation

The generated Makefile supports optional local workflow validation using
[`act`](https://github.com/nektos/act). When `act` is installed and Docker is
available, pass `WITH_ACT=1` to the `test` target:

```bash
make test WITH_ACT=1
```

This sets `RUN_ACT_VALIDATION=1` for the pytest invocation, enabling the
act-based integration tests that run the generated CI workflow locally. Omitting
`WITH_ACT` (or setting it to `0`) skips act validation; the rest of the test
suite runs unchanged.

## Cleaning local state

Run `make clean` to remove local build and cache outputs, including `.venv`,
`.uv-cache`, `.uv-tools`, Python cache directories, coverage outputs, and Rust
`target` output when the Rust extension is enabled.

### Detached worker guarantees

Khufu's internal supervisor requires a reachable systemd user manager before it
reserves a new job. A degraded manager can still run a service. Closing an
observer does not cancel that service. Without lingering, the last logout can
stop the user manager after its configured delay. A reboot stops the service. A
missing unit alone cannot tell you whether the work finished.

The ledger records how Khufu reserved each new job. Repeating a request keeps
its original ownership, even if manager availability changes. Old jobs without
a recorded mode remain unclassified. Foreground execution is still unavailable.

These guarantees describe the internal worker. This increment adds no public
job command or application deployment operation.

## Inspecting workflow instructions

The candidate wheel includes a workflow skill. Its examples bind
`plan create --app episodic --suite smoke --json` and
`plan create --app ghillie --suite smoke --json`. Parsing those examples does
not run either application. The intended smoke checks exercise a series profile
in Episodic and deterministic report generation in Ghillie.

The command index describes potential effects before any dry run. Public
profile names are available now. Application discovery is pending. A page may
have empty profile and application arrays even when later pages contain IDs.
Follow `next_cursor` until `truncated` is false. Repeat the same filters and
limit with `--cursor` and the returned token. The default limit is 20 total
records. Commands come first, followed by application IDs and profile names.
Concatenate each array separately. Restart if the source changes. Use the
installed executable to inspect the index, then request the plan contract. The
skill path points to a file that remains available after exit.

```sh
khufu agent-context --json
khufu agent-context --command "plan create" --detail --json
khufu skill-path --json
```

Use `--application` only with an advertised ID. Unknown selectors return exit
2. A missing skill or a command without an implemented handler returns exit 4.
In machine mode, read the successful payload from `result` on stdout and the
error record from stderr. Piped output defaults to JSON.

For a selected command, read `request_schema.properties` for the argument
names, JSON types, enum choices and `x-cli-flag` spellings. A null flag marks a
positional argument. The `required` array lists mandatory names. Expanded
metadata includes a shared `response_schema` for the success and error
envelopes. Its result object leaves operation-specific data open. Effects
describe what a command can do, including file delivery and cancellation of
owned Jobs. Availability still depends on the installed handlers.

### Observe and control a local job

Use `khufu jobs list --json` to find complete job identifiers. The default page
has up to 20 entries, with a maximum `--limit` of 200. To select one
environment, pass `--environment` with the full `env_` identifier and all 64
lowercase hexadecimal digits. Pass `next_cursor` back as `--cursor` with the
same limit and filter. If jobs were added or pruned, restart the listing. A job
identifier is `job_` followed by all 64 hexadecimal digits from the receipt.
Prefixes cannot select a job.

With `JOB` set to the identifier, inspect the current state or wait for a
terminal outcome.

```bash
khufu jobs get "$JOB" --json
khufu jobs get "$JOB" --wait --wait-timeout 60s --json
```

A plain read succeeds even for a failed job. When a supervised worker records a
target mismatch before dispatch, the state is `failed` and a waiter returns 6
(`TARGET_MISMATCH`). This result survives worker shutdown. A command or
observer returning 6 does not establish a target mismatch. A waiter returns 7
for ordinary failure or cancellation, 9 for a job deadline, and 10 for
interrupted or indeterminate work. Inconsistent retained evidence produces
`JOB_STORAGE` even on a plain read.

A worker lock expiry returns retryable conflict 5 (`JOB_BUSY`). The retryable
error `WAIT_TIMEOUT` distinguishes observer expiry (also 9) from the terminal
`JOB_TIMED_OUT` error. Ctrl+C ends the observer with exit 130. Neither observer
expiry nor Ctrl+C cancels the worker. Use positive whole durations with `ms`,
`s`, `m` or `h`. Supplying `--wait-timeout` implies waiting.

Use `khufu jobs cancel "$JOB"` to request cancellation. An unconfirmed stop
returns 10. Inspect the job again before deciding whether to retry.
`khufu jobs resume "$JOB" --dry-run` shows the recovery lock budget and its
source. An explicit `--timeout` overrides the resolved profile deadline. Lock
contention returns retryable conflict 5. Resume checks the saved job and plan
and enters reconciliation only after the previous worker stops or its loss is
confirmed. A definite failure can settle as `failed`. Missing evidence or an
unavailable continuation leaves the result `indeterminate`. No unresolved
application operation is replayed automatically.

After interruption, `jobs resume` reconciles the original `environment create`
attempt. Without verified readiness the job becomes `indeterminate`. A waiter
returns 10. A plain `jobs get` succeeds and reports the state. A generic
observation of success or failure cannot settle creation, even when the step
and attempt match. Inspect the job with `khufu jobs get "$JOB" --json` and
review the original attempt in the ledger. Do not retry creation automatically
or assume that a similarly named cluster belongs to this job.

For a legacy job without a recorded execution mode, cancellation and resume
leave the job unchanged. A missing service cannot prove that the original
worker stopped. Even for a completed legacy job, pruning returns `JOB_RETAINED`
with exit 6 without inspecting a service. The ledger keeps the job history and
step evidence. Restoring manager access cannot establish missing ownership.

Use `khufu jobs prune --job "$JOB"` to remove one completed job's local detail.
Omitting the selection or selecting active or uncertain work returns a policy
refusal. A foreign service returns `JOB_ORPHAN` and exit 6. If Khufu cannot
inspect the service, it retains the job and reports retryable
`JOB_INSPECTION_UNAVAILABLE` with exit 10. Restore access to the user manager
before retrying. Pruning keeps the submission key and shared content. It does
not remove clusters.

### Upgrade an earlier job ledger

A read-only job query requires schema version 11. With a version 1 through 10
ledger it returns `JOB_STORAGE` until a writer performs the upgrade. Finish
active jobs with the earlier installation first. Preserve a consistent backup
of the private state directory, including SQLite side files. Use the same user
and `XDG_STATE_HOME` as the original installation. Run the following once with
the Python interpreter from the new Khufu installation.

```bash
python -I - <<'PYTHON'
import os
from pathlib import Path

from khufu.adapters.ledger import ledger
from khufu.application.ledger import ledger_directory

directory = ledger_directory(os.environ, Path.home())
if not (directory / "ledger.db").is_file():
    raise SystemExit("Existing job ledger not found")
with ledger(directory):
    pass
PYTHON
khufu jobs list --json
```

The writer checks the recorded schema and adds missing tables and indexes in
one transaction. Existing jobs keep their identities. Jobs from before version
7 remain unclassified. The upgrade preserves recorded execution modes from
version 7 onwards and stored plans from version 8. Version 9 adds creation
requests and readiness evidence. The upgrade cannot reconstruct this evidence
for earlier jobs. Never infer ownership from a name or an old worker record.

Version 10 preserves those records and adds storage for supervised target
refusals. Version 11 records local argument refusals before a worker can start.
Repeating the same submission keeps its original job. Waiting still reports
`JOB_FAILED` with exit 7. A pending cancellation can win before the refusal
commits. Keep that reservation for recovery. Upgrading does not classify past
failures.

Reopening the writer does not repeat the migration. If the writer refuses the
storage or schema, preserve the original files for diagnosis. Do not edit the
schema version manually or point an older client at the upgraded ledger. For
rollback, restore the complete backup with all writers stopped.

## Frozen image inputs

Image builds use a private copy of the selected working directory. Review
uncommitted and untracked files as well as tracked files. Use the effective
Podman ignore file to exclude credentials, local caches and unrelated data.
Khufu keeps the recipe and effective ignore file available to the builder. Use
simple globs such as `*.py[cod]` and `**/cache`. Khufu rejects ambiguous
patterns such as `foo+`, `ab**cd` and `[!a]` before dispatch. Review the
supported patterns in the developers' guide before changing exclusion rules.

A changed input or damaged copy prevents the queued build from starting. Create
a new plan for the changed content. If the source or private copy changes
during the build, Khufu refuses the result. A recorded dispatch alone cannot
establish that the image exists. Check the stored receipt before repeating work.

The worker uses local rootless Podman with a unique, fully qualified image tag.
Base images must already be present. The source fingerprint identifies what was
staged. The image ID identifies the actual build result. A successful build
alone does not import an image into kind or establish application readiness.
The installed library exposes this step to workers. There is no standalone
image build command.
