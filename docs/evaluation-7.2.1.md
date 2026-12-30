# Evaluate TLS and external Secret delivery (7.2.1)

Draft recommendation under [the design](khufu-design.md) §8.5 and §12.1. The
[roadmap](roadmap.md) decision awaits phase 5 and owner ratification. The
examples below are paper checks, not observed runs.

## Separate transport from Secret delivery

Keep both extensions deferred. Wildside at `9f4baf0b` mounts a session key.
Changing the key on a timer could invalidate existing sessions. Ghillie at
`494d7c8e` consumes an existing Secret through `envFrom`. Rendering Ghillie at
`bbdfa617` with `secrets.existingSecretName` selected the supplied name. Moving
the value to the root silently omitted it. This chart failure is detectable
before introducing a provider.

## Compare the costs

Plain local ingress already tests routing. Transport Layer Security (TLS) adds
a test issuer, isolated client trust, certificate renewal and disposal. It can
reveal a hostname mismatch but cannot demonstrate provider rotation. Prefer a
suite only after reproducing a consumer failure specific to trust or renewal.
Avoid installing a local issuer in the host trust store.

The External Secrets Operator (ESO) adds a controller, provider identity,
access policy and synchronization delay. The [ESO contract][reference] allows
periodic refresh or creation without subsequent updates. Keep direct Secret
creation for stable keys. If provider semantics become essential, compare a
disposable provider fixture with a separately approved integration against the
actual provider. The fixture cannot qualify external permissions.

## Independent acceptance checks

A trusted chain for the requested host and a successful routed operation pass
the TLS example. A valid certificate for another name fails even with a
reachable backend. For ESO, require a recorded source version change, the
corresponding target update, an explicit workload restart for environment
variables and a successful Ghillie report operation using the new binding. That
sequence passes. A healthy Pod using the previous version fails. Compare only
version identities and outcomes. Never export key material. Measure renewal
time and refresh delay separately on the pinned estate before recommending
either suite.

[reference]: https://external-secrets.io/latest/api/externalsecret/
