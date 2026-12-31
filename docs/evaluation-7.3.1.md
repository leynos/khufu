# Evaluate webhook report delivery (7.3.1)

Draft recommendation under [the design](khufu-design.md) §13.4. The
[roadmap](roadmap.md) decision awaits phase 5 and owner ratification. The
examples below are paper checks, not observed runs.

## Retain local delivery

Keep bounded standard output and atomic file delivery. Episodic at `baa4d21a`
exercises database readiness. Ghillie at `494d7c8e` needs a domain operation
beyond readiness. Neither observation establishes a need for Khufu to transmit
a report. A report produced by Ghillie belongs to its application. It must
never become the webhook payload by accident.

A caller can collect a redacted Khufu report as a workflow artefact at the cost
of retention policy and access control. A separate forwarder can own network
credentials, retries and audit records. That adds a handover but keeps
destination policy outside validation. Prefer this option if one consumer needs
centralized delivery.

## What native delivery would cost

A native adapter would need an endpoint allowlist, protected credential
references, bounded connection and response times, response size limits, no
cross-origin redirects and a durable delivery ledger.
[HTTP retry semantics][reference] make an ambiguous response especially
important. A receiver may have accepted the request before the connection
closed. Without receiver deduplication a retry can produce duplicate
notifications.

## Reconsideration test

Require a phase 5 consumer whose retention or acknowledgement requirement
cannot be met by the caller. In an isolated test receiver accept a redacted
report, persist its delivery key and discard the acknowledgement. Replay the
same delivery for the same destination and report digest. One receiver record,
one validation job and a recovered acknowledgement pass. Two jobs fail even if
the receiver deduplicates. A changed digest under the same key must conflict. A
redirect to a different origin must produce zero requests there. Record only
counts, digests and bounded outcome categories.

Without those receipts, keep delivery failures separate from validation
outcomes and leave the webhook outside scope.

[reference]: https://www.rfc-editor.org/rfc/rfc9110.html
