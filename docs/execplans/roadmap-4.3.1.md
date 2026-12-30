# Plan and verify optional ingress routes (4.3.1)

Status: Approved for draft implementation under the roadmap mandate.

## Purpose

Prove that a loopback check addresses the intended application. A direct
service response cannot prove routing. A disabled capability must remain
visible as `not_requested`.

## Conformance basis

Use the terms of reference, roadmap 4.3.1 and design sections 3.2, 7.1 and 8.5
at `56fe3eeee7708ad18bc836c7a830ac563e94affe`. ADRs 0002 and 0004 fix the
substrate and fixture ownership. Parent #104 supplies the 3.1.2 coordinator.
Its draft does not qualify installation.

## Context and orientation

CodeGraph found no ingress service. Reuse the closed chart and image shapes in
`khufu/platform/lock.py` and the operator coordinator's projection of canonical
bytes. The parent plan separates coordination and live evidence. It supplies no
comparable ingress budget history. Ghillie's chart at `8f767cf1` omits the host
when blank and omits the class when unspecified. Its readiness path is
`/ready`. Exercise this chart and distinct Episodic and Ghillie routes without
assuming their application responses agree.

## Constraints

Keep one lock. No unpinned fallback, host DNS change, TLS, redirects, proxy
discovery or direct service substitution. No production deployment. Use the
caller's existing, attributed Traefik forward. Preserve domain purity. Never
persist response bodies or reflect diagnostic headers.

## Tolerances (exception triggers)

Against #104 run `git diff --numstat 56fe3ee` and count additions less
deletions separately. Allow 500 code lines for lock, planning, probe and tests
including fixtures, zero configuration lines, and 80 guide lines. Exclude
ExecPlans. Stop for a new dependency, expanded authority or excess.

## Risks

A wildcard or repeated host can mask a valid rule. Compare complete route sets
with multiplicity before any probe. A synthetic pin cannot authorize
installation. Keep the existing packaged resource refusal.

## Milestones

M1 extends candidate decoding with an optional complete Traefik pair. Plan
distinct names per application and worktree, require explicit class and
validate the rendered observations. Probe loopback with an explicit Host
header. Document the integration boundary in the developers' guide.

M2 requires an admitted 3.1.1 lock, 3.1.2 installation, authenticated
deployment and 2.4.4 listener ownership. Install only the pinned release,
observe its controller and verify each consumer's declared HTTP path through
that forward. Compare with direct checks and record both results in 2.5.1.
Retain the environment on failure. Release the owned forward on exit. Revert M1
as one commit before deploying if its contract fails.

## Verification plan

Write `tests/test_ingress.py` first. Run the following in the worktree.

```sh
uv run --locked pytest -q tests/test_ingress.py
for gate in fmt check-fmt typecheck lint test test-workflow-contracts audit markdownlint nixie
do
    make "$gate" PYTEST_XDIST_WORKERS=1 || exit 1
done
```

Expect missing implementation first and then zero exits. Use the same focused
command after each deliberate defect and after restoration.

- M1 section 7.1. Reject partial pins and prove changing a pin changes
  the fingerprint. Assume upstream provenance only in M2.
- M1 section 3.2. A validated DNS label plus a fixed-width split digest
  preserves both identities. Generate distinct pairs and compare names. Remove
  a host or duplicate a valid rule and require refusal.
- M1 section 8.5. Use a real local HTTP listener. Assert its exact request
  target and Host. Return a redirect and require failure. Removing the header
  must fail. Assume the worker owns the supplied listener and HTTP represents
  routing only. No unbounded proof is needed for string concatenation and
  transport integration.
- M2 section 8.5. Require actual release, image and listener receipts,
  successful checks and teardown. No fake response can discharge M2.

The following scenario belongs in `tests/features/ingress.feature` and runs
through pytest-bdd in the focused module.

```gherkin
Feature: Optional ingress
  Scenario: Disabled routing
    Given ingress was not requested
    When the application is planned
    Then coverage is not_requested and there is no route
```

## Progress

- [x] 2026-12-30 12:20 UTC. Verify the base and inspect chart semantics.
- [x] 2026-12-30 12:30 UTC. M1 candidate and local acceptance.
- [ ] M2 live qualification.

## Surprises and discoveries

The production lock loader refuses all candidates. Preserve that boundary.

## Decision log

Keep the optional pair atomic so disabled plans need no placeholder pins.

## Outcomes and retrospective

Live acceptance remains pending. Leave the roadmap unchecked.

Revision after independent review. Bind the host to a frozen digest including
both worktree scope and source. Compare application-owned routes exactly,
including the Traefik class, and reject catch-all defaults before opening HTTP.
Use only numeric loopback and an allocated high port. Verify Ghillie's actual
default Helm render fails and the explicit replacement succeeds. Require
matching chart and controller pins before accepting a check.

### M1 evidence

On 30 December 2026 integrate the readiness update from #104 at
`757064cc2b4c042c11c6b0447dc1d6af5d0505ae`. Initial collection failed on the
missing adapter. All 20 focused tests passed. Omitting the Host header failed
all three wire checks. Restoration passed all 20.

Run the following from the Ghillie checkout at `8f767cf1`. Its default Ingress
lacks both fields. The corrected render below uses the plan for a synthetic
scope of 64 lower-case a characters.

```sh
helm template gh charts/ghillie --show-only templates/ingress.yaml
host=ghillie.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.test
helm template gh charts/ghillie --show-only templates/ingress.yaml \
  --set-string ingress.className=traefik --set-string "ingress.hosts[0].host=$host" \
  --set-string 'ingress.hosts[0].paths[0].path=/' --set-string 'ingress.hosts[0].paths[0].pathType=Prefix'
```

With identical synthetic pin observations, comparing all rules rejected the
first render and accepted the second. This proves chart shape only.

Revision note. Parent readiness changes do not affect the optional lock layout.
M2 still requires actual admission, installation and live probes.

Revision after M1 checks. The first complete run passed 1,343 tests and eight
snapshots. The isolated wheel passed the 20 ingress cases. CodeScene identified
extra branches in the lock decoder. Treat a malformed document as an empty
inventory so the same mandatory-field check rejects both without exposing
parser diagnostics. Repeat the gates and wheel tests.
