# Accept supervised loopback listeners only after startup (2.4.4)

Status: M1 implemented, candidate gates pending. M2 awaits dispatch.

## Purpose

Clients must never receive a port for a failed or foreign forward. The worker
must request an allocated loopback port and independently verify the listener
before recording it. Deletion must stop only the owning invocation.

## Conformance basis

At 79908e1 the terms of reference and roadmap 2.4.4 require 2.4.3. Design
sections 5.3, 8.3, 8.5, 9 and 11 require the existing Cuprum catalogue, an
authenticated target, supervised execution and no fixed port allocations. Keep
all four accepted foundation decisions unchanged. The pending predecessor has
no qualified environment command or forwarding worker.

## Context and orientation

The existing khufu/adapters/commands package builds namespace queries against
an explicit ClusterTarget. Reuse its catalogue and selector checks. No
forwarding builder appeared in the CodeGraph search. The 2.4.3 admission
increment used a 500 line budget for one boundary without repeated increases.
The installed kubectl port-forward help documents :5000 for allocation and
--address for a single loopback address.

## Constraints

Keep sockets, parsing and command construction outside the domain. Never
publish on text alone. Bind authenticated service and selected Pod identity,
generation, resolved numeric port and supervised invocation. No ambient
context, shell commands, fixed ports, host changes or alternate executor.

## Tolerances (exception triggers)

Against 79908e1 run git diff --numstat 79908e1 HEAD. Exclude ExecPlans. Stop
independently above 650 net Python and test lines for the two boundaries and
controlled witnesses, zero configuration or 45 lines of guide prose. Stop on
new persistence or supervision protocols.

## Risks

A different process may claim an announced port. Require a live independent
observation from the correct invocation. A named target port may differ from
the Service port. Compare resolved numeric target ports. A partial frame may be
confused with success. Bound and validate the entire startup frame.

## Milestones

M1 constructs the fixed command and verifies a startup frame against typed
observations before admitting a receipt. Revalidate it before deletion. Revert
this pure decision and adapter increment for rollback.

M2 requires the environment commands and worker integration from 2.4.3.
Register endpoint create, get, list and delete through the shared registry.
Obtain socket ownership and process identity from the supervisor, verify again
at the persistence boundary and reconcile termination immediately. Use
installed Khufu with concurrent Episodic and Ghillie services on real rootless
kind. Verify no port before startup or after exit. On interruption reconcile
only the recorded invocation and preserve unrelated listeners. Rollback
registration after draining owned forwards. Keep the roadmap open.

## Verification plan

Assume authenticated service resolution, trusted fresh process and socket
evidence, and one bounded startup frame assembled by the stream reader. A
complete line naming the correct numeric target plus a current matching
listener permits a receipt. Neither observation alone suffices. Exercise all
frame splits and exact bounds, wrong address family, cancellation, stale
identity, foreign socket, exit, duplicated lines and missing newline. Mutate
the invocation comparison and require a foreign-listener failure. Verify argv
via the actual Cuprum command. These tests cannot prove liveness after the last
observation. Do not equate admission with durable publication.

Run uv run pytest tests/test_endpoints.py for a missing module before
implementation and passing checks afterwards. Include
tests/features/endpoints.feature.

```gherkin
Feature: Forwarding admission
  Scenario: Listener acknowledged
    Given a planned forward
    When its worker confirms a listening loopback socket
    Then the allocated port can be recorded
  Scenario: Foreign listener
    Given a planned forward
    When a different worker owns the socket
    Then the port is withheld
```

Run make fmt, make check-fmt, make typecheck, make lint, PYTEST_XDIST_WORKERS=1
make test, make audit, make markdownlint and make nixie sequentially. Require
zero exits. For planning use formatting and Markdown gates only.

## Progress

- [x] 2026-12-30 12:39 UTC. Reviewed startup and ownership design.
- [ ] M1 adapter and typed decisions.
- [ ] M2 public commands and live listener qualification.

## Surprises & discoveries

The default localhost setting can bind two families. Require 127.0.0.1.

## Decision log

Independent review required socket attribution, bounded split frames, exit and
cancellation checks and immutable resolved target identity. Reuse the
supervisor for lifecycle management.

## Outcomes & retrospective

No live forwarding evidence yet.

Revision 2026-12-30 12:59 UTC. M1 collection failed first on the missing
adapter. All 60 focused cases passed under SlipCover. Reducing the ownership
comparison to environment identity failed the foreign listener and recheck
cases. Restored full equality. The socket allocation case uses the real kernel
with controlled worker evidence. It does not exercise a live cluster.
