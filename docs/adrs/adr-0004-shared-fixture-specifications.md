# Architectural decision record (ADR) 0004: Shared fixture specifications

## Status

Accepted (2026-11-20): Nile Valley owns the shared fixture specifications and
publishes them as a digest-addressed JSON artefact; Khufu vendors a pinned
revision and records its digest in the platform lock.

## Date

2026-12-11.

## Context and problem statement

Nile Valley renders the estate's shared data services from OpenTofu modules.
`infra/modules/cnpg/manifests.tf` emits `postgresql.cnpg.io/v1` `Cluster`
objects, and `infra/modules/valkey/manifests.tf` emits `hyperspike.io/v1`
`Valkey` objects, inside Flux `HelmRelease` objects. Nile Valley pins its own
operator chart versions, for example `chart_version` default `0.26.1` for
CloudNativePG (CNPG), and its production defaults (three instances, block
storage, 50Gi).

Khufu's typed renderers will render the same resources for direct Helm
execution during local validation. Design §3.2 records the cost of divergence:
Ghillie and Corbusier emit `valkey.io/v1alpha1`, while the upstream Hyperspike
example uses `hyperspike.io/v1`. Two implementations that drift produce two
different ideas of a supported data service.

Design §7.1 makes the platform lock own the custom resource definition (CRD)
schemas and operator versions Khufu qualifies. Something must own the typed
fixture specifications themselves, and that owner must be the same side that
owns the production operator pins; otherwise the local and production platforms
can disagree about what a fixture means.

## Decision drivers

- One specification source for Khufu's renderers and Nile Valley's GitOps
  rendering.
- One version axis, owned by the estate owner.
- Language neutrality: Python and OpenTofu must both consume the artefact.
- No dependency from production platform rendering onto a local-validation
  tool.
- No network discovery during ordinary validation; specifications are pinned.

## Options considered

### Option A: Khufu owns the specifications

Specifications ship in each Khufu release beside the platform lock. Nile Valley
vendors them from the Khufu release pinned in `validation-estate.toml`. One
release carries the lock and the specifications.

The cost is dependency direction: Nile Valley's production GitOps rendering
depends on releases of a local-validation tool. Nile Valley's own operator pins
either stay separate, which breaks alignment, or follow Khufu, which makes
every production platform upgrade wait for a Khufu release.

### Option B: Nile Valley owns the specifications (chosen)

Nile Valley owns the specifications and the production operator pins as the
estate baseline, and publishes them as a digest-addressed, language-neutral
JSON artefact. Khufu vendors a pinned revision and records the upstream
revision and digest in `platform.lock.toml`; Nile Valley's renderers read the
same artefact from its own tree, and its CI validates it.

### Option C: A third repository owns the specifications

A third repository adds a separate cadence, pin, and owner without removing the
dependency direction problem. It offers no benefit over option B.

| Dimension                  | A: Khufu owns         | B: Nile Valley owns        | C: third repository |
| -------------------------- | --------------------- | -------------------------- | ------------------- |
| Version axis               | Khufu release         | Estate baseline            | Third repository    |
| Dependency direction       | Production onto Khufu | Khufu onto estate baseline | Both onto a third   |
| Consumption in Khufu       | Shipped in release    | Vendored pinned revision   | Vendored revision   |
| Consumption in Nile Valley | Vendored from Khufu   | Read from its own tree     | Vendored revision   |

_Table 1: Trade-offs between the specification-ownership options._

## Decision outcome

`leynos/nile-valley` owns the shared fixture specifications and the production
operator pins as the estate baseline. The specification artefact is
digest-addressed JSON with a reproducible digest: either one canonical JSON
bundle, or a sorted manifest of per-file SHA-256 digests. Canonicalization
rules are part of the artefact contract so two equivalent trees produce the
same digest.

Khufu vendors a pinned revision of the artefact into its release and records
the upstream revision and digest in `platform.lock.toml`. Khufu qualifies the
vendored revision locally; it never fetches the artefact during ordinary
validation. Nile Valley's renderers read the same artefact from its own tree,
and Nile Valley CI validates the JSON against its schema before rendering.

The alignment rule is: the regression matrix in Nile Valley CI fails unless the
approved Khufu release's `platform.lock.toml` records the current baseline
digest. A new baseline therefore requires a Nile Valley change first and a
Khufu lock update second, which keeps one version axis.

A baseline change and the Khufu lock update are a coordinated pair. Nile Valley
publishes the new digest and records the candidate Khufu release in the estate
manifest; the regression matrix validates that candidate before the new digest
becomes the approved baseline. The previously approved release remains valid
until the candidate is approved, so the matrix never compares a new baseline
with an old lock during the transition.

File layout is left to roadmap task 3.1.1 (platform lock packaging). How Nile
Valley's OpenTofu decodes the data is left to Nile Valley; OpenTofu's `file()`
reads only local files and cannot validate JSON Schema, so Nile Valley
validates in CI and keeps the artefact in its tree.

### Consequences

- Design §1.1, §3.1, §7.1, §12.1 and the `docs/context.md` "Nile Valley" and
  "Platform lock" rows describe this ownership and digest.
- The GitOps suite (design §12.1; roadmap task 7.1.1) renders from these
  specifications rather than from a second source.
- Roadmap task 3.1.1 records the specification digest in the platform lock.
- Roadmap task 5.1.1 records Nile Valley's adoption of the specification
  artefact.
- Nile Valley adoption is a Nile Valley change, not a Khufu change.

## Known risks and limitations

- Nile Valley has not yet published a fixture-specification artefact, so this
  ADR records a contract the owning repository has not adopted. The regression
  matrix and roadmap task 5.1.1 track adoption.
- A Khufu lock change that needs a new specification requires a Nile Valley
  change first. That is deliberate: the estate baseline moves once.
- Digest reproducibility depends on canonical JSON rules; an implementation
  that sorts object keys differently produces a different digest for equivalent
  data.
- OpenTofu cannot validate JSON Schema while reading the artefact, so schema
  validation is a Nile Valley CI responsibility.
- The artefact's internal file layout is not fixed here; roadmap task 3.1.1
  owns it.
