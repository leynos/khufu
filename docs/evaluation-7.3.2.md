# Evaluate orphan adoption (7.3.2)

Draft recommendation under [the design](khufu-design.md) §14 and §8.3. The
[roadmap](roadmap.md) decision awaits 2.5.3 and owner ratification. The
examples below are paper checks, not observed runs.

## Preserve reporting after ledger loss

Keep adoption deferred. A lost ledger removes the recorded relationship between
the environment and its resources. Episodic at `baa4d21a` uses writable
database storage. Ghillie at `494d7c8e` imports a named Secret. Reusing a
display name could expose another worktree's application data or destroy it
during cleanup. Neither chart identifies the owning Khufu job.

## Compare recovery paths

Reporting alone leaves resource costs with the operator and preserves evidence.
Creating a fresh environment costs another build and storage, and cannot
recover unsaved data. Restoring a protected ledger backup would require stale
inventory checks and a retention policy. Prefer reporting and independent
operator recovery while the frequency and cost of these incidents remain
unknown. This interim recommendation leaves recovery outside Khufu.

Adoption would add an independent record of ownership, protected custody
outside the ledger, revocation, conflict resolution and crash recovery. A
[Kubernetes object UID][reference] distinguishes object lifetimes. Reading a
UID from the candidate and then treating it as the expected value would accept
every replacement. The expected identity must predate loss.

## Test the threshold after cleanup qualification

In the 2.5.3 rehearsal record time to recreate and the disposition of retained
resources. Reconsider adoption only if verified owners repeatedly need
irreplaceable state and can maintain independent ownership evidence.

For a proposed recovery review, require a prior ownership receipt, explicit
operator intent, an authenticated private context, matching provider node,
certificate authority fingerprint and environment marker UID, and a reconciled
inventory without conflicting claims. A complete match passes the review
threshold only. Any later mutation still requires a separate authorized plan.
Replace the marker while preserving names and labels. The mismatch must leave
the candidate reported and untouched even with `--force`. Missing independent
evidence gives the same refusal. Record refusal categories and mutation counts,
without kubeconfig material.

[reference]: https://kubernetes.io/docs/concepts/overview/working-with-objects/names/
