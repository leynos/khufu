# Architectural decision record (ADR) 0002: Fixed kind rootless substrate

## Status

Accepted (2026-12-11): Linux, rootless Podman, kind, kubectl, and Helm are the
only supported execution stack, with no provider or engine plug-in surface.

## Date

2026-12-11.

## Context and problem statement

The four local preview implementations Khufu replaces differ in cluster
provider (k3d or kind) and container engine (Docker or rootless Podman). Each
difference multiplies the qualification surface: every provider and engine
combination needs its own cluster lifecycle, networking, storage, and operator
behaviour checked. The drift is the problem Khufu exists to remove.

Episodic demonstrates the operational baseline: kind on rootless Podman. The
design fixes that stack and states that the cluster adapter contains one
implementation, "a module, not a registry" (design §§1-2 and §5.2). A free-text
provider option would reintroduce the matrix behind a new name and let
consumers select an unqualified path.

kind's rootless documentation lists host prerequisites and known hazards:
cgroup v2, CPU-controller delegation for user services, Podman 3.0 or later,
subordinate ID mappings, and constraints on inotify, iptables modules,
privileged ports, and log drivers.[^1] Those are properties of the host, not
choices for the tool.

## Decision drivers

- Remove provider and engine drift from the estate.
- Keep one qualification surface that tests can cover exhaustively.
- Preserve rootless operation and avoid rootful fallbacks.
- Make the unsupported case a reported prerequisite failure, never a silent
  substitution.

## Options considered

### Option A: Fixed kind on rootless Podman

One implementation, one qualification suite, and one documentation path. Hosts
that cannot satisfy the prerequisites are diagnosed and refused.

### Option B: Provider matrix behind a plug-in interface

k3d, kind, Docker, and Podman become selectable backends. The matrix returns,
and every backend needs its own qualification evidence.

### Option C: kind fixed, engine selectable

Cluster provider drift is removed, but engine drift and the Docker path remain.
Rootless guarantees become conditional on the selected engine.

### Option D: Rootful fallback when rootless fails

Unsupported hosts silently change security properties. The tested path and the
executed path diverge, which is the failure mode Khufu is meant to prevent.

| Dimension             | Option A      | Option B     | Option C    | Option D            |
| --------------------- | ------------- | ------------ | ----------- | ------------------- |
| Drift removed         | Yes           | No           | Partly      | No                  |
| Qualification surface | One stack     | Multiplied   | Two engines | Two privilege modes |
| Rootless guarantee    | Unconditional | Conditional  | Conditional | Lost on fallback    |
| Extension cost        | New ADR       | Plug-in work | Engine work | Security review     |

_Table 1: Trade-offs between the substrate options._

## Decision outcome

The only supported execution stack is Linux with rootless Podman, kind,
kubectl, and Helm. There is no `--provider` option and no `--engine` option.
There is no k3d implementation, no Docker implementation, no rootful fallback,
and no alternate-cluster plug-in interface. `KIND_EXPERIMENTAL_PROVIDER=podman`
is internal configuration of the single kind adapter, not a provider option.

Test doubles isolate effects in tests. They substitute ports and are never
selectable by users, configuration, environment variables, or entry points; a
test double is not a production extension point.

The decision is enforced now by fitness rules in
`tests/test_substrate_fitness.py`. They fail when package metadata declares any
`[project.entry-points]` group (console scripts remain allowed in
`[project.scripts]`); when source imports `entry_points` from
`importlib.metadata`, or imports `pluggy`, `stevedore`, or `pkg_resources`;
when a function parameter is named `provider`, `engine`, or `backend`; or when
a string literal names the `--provider` or `--engine` option. Cyclopts derives
`--provider` from a parameter named `provider`, so the parameter rule catches
the generated option. Detection uses the Python syntax tree, so comments and
docstrings are not violations. Roadmap task 1.4 extends the check to the
generated command descriptors and the profile schema once the command surface
exists.

### Consequences

- `khufu doctor` reports host prerequisites with stable codes, supported
  values, and remediation, and never repairs the host.
- A consumer that cannot satisfy the prerequisites fails validation visibly
  instead of selecting another provider.
- A new substrate requires a superseding ADR and a new qualification suite, not
  a plug-in, environment variable, or configuration key.
- The fitness rules are cheap enough to run in every commit gate and exact
  enough that a seeded forbidden surface fails them.

## Known risks and limitations

- Rootless kind host requirements vary across machines; a host may be unable to
  run the supported stack. Diagnosis is the promised behaviour, not repair.
- GitHub-hosted runners may not provide the cgroup delegation rootless kind
  needs, so the regression matrix cannot assume them.
- The fitness rules cover package metadata and Python source. They do not yet
  inspect generated command descriptors or profile schemas; roadmap task 1.4
  owns that extension.

[^1]: kind, "Rootless", <https://kind.sigs.k8s.io/docs/user/rootless/>,
    inspected 2026-11-20.
