# Evaluate local Flux reconciliation (7.1.1)

Draft recommendation under [the design](khufu-design.md) §12.1. The
[roadmap](roadmap.md) decision awaits phase 5 and owner ratification. The
examples below are paper checks, not observed runs.

## Keep direct Helm for the core suite

Nile Valley at `c87163b6` reconciles through Flux. Episodic at `baa4d21a` needs
a chart, database bootstrap and a working application operation. Direct Helm
can expose a broken chart at lower setup cost. It cannot catch a controller
serving an earlier revision. Keep that exclusion visible until an estate
regression shows that reconciliation changes the outcome.

## Choose a source by the failure it must reproduce

A local Git server preserves paths and commit history but needs an additional
repository, access policy and teardown. Prefer it for a path selection defect.
A local Open Container Initiative (OCI) registry needs registry reachability,
trust and artefact retention. Prefer it for immutable bundle promotion.
[Flux's source controller][reference] resolves the OCI digest. The digest
identifies the fetched input. A successful fetch alone says nothing about the
release applied to the cluster.

## Evidence that would change the recommendation

Replay a pinned estate failure with identical shared fixture inputs from ADR
0004 and separate environments for each executor. Budget controller startup,
source hosting, image pulls and cleanup against the phase 5 limits. Record peak
memory, elapsed time and teardown for both paths.

For revision B, accept a Flux witness only when the source and Kustomization
report B, the HelmRelease reconciles the chart selected by B, Flux alone owns
the release and the Episodic operation succeeds. That example passes. Hold the
Kustomization at A while the old release stays healthy and the same operation
succeeds. Reject the result because B never reached the application. Recommend
a separate suite only if the replay exposes a defect missed by direct Helm
within the measured budget.

[reference]: https://fluxcd.io/flux/components/source/ocirepositories/
