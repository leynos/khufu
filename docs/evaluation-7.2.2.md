# Evaluate persistence, recovery and failover (7.2.2)

Draft recommendation under [the design](khufu-design.md) §7.2 and §12.1. The
[roadmap](roadmap.md) decision awaits phase 5 and owner ratification. The
examples below are paper checks, not observed runs.

## Keep three distinct exclusions

Episodic at `baa4d21a` puts its local object store on `emptyDir`. Database
persistence cannot preserve those objects across Pod replacement. Corbusier at
`613f23b3` uses CloudNativePG and Valkey. Reaching either service says little
about a committed application record. The single database instance in §7.2 has
no standby to promote.

## Order future experiments by cost and claim

1. Start with a retained volume and replacement Pod if an application needs
   restart continuity. This costs a storage provisioner, capacity and cleanup.
   Verify the Pod identity changed, the claim identity stayed fixed and an
   application read returns the written record. Test object bytes separately
   only where the application declares persistent storage.
2. Consider restore only with a real backup requirement. [CloudNativePG
   recovery][reference] bootstraps a new cluster. Budget a backup target, a
   second data volume and time for replay. Back up after committing record A,
   then write B. Recover to the agreed point between the writes. A new cluster
   returning A and omitting B passes. A ready empty database fails. Record the
   elapsed recovery time and which writes survived.
3. Consider failover only if the estate relies on promotion. Budget additional
   nodes and replicas, placement checks and failure injection. Isolate the
   primary, observe promotion and verify acknowledged data under the selected
   replication policy. Require a successful new write and a single writable
   primary. Record the outage. Nodes on one host cannot establish resilience to
   loss of that host.

Defer all three. Reconsider each independently after phase 5 if a pinned
consumer reproduces a failure beyond its current checks. Require measured
resource limits, an agreed loss window, teardown of disposable data and
separate owner approval before adding any suite.

[reference]: https://cloudnative-pg.io/documentation/current/recovery/
