# Architectural decision record (ADR) 0001: Implementation home

## Status

Accepted (2026-12-11): Khufu's code, package, and releases live in
`leynos/khufu`; Nile Valley hosts the estate manifest and regression matrix.

## Date

2026-12-11.

## Context and problem statement

The source design, "Khufu local validation design, revision 2,
15 October 2026", placed the implementation inside `leynos/nile-valley`.[^1]
Khufu now has its own repository, and the terms of reference ask which
repository hosts the implementation and which responsibilities remain with Nile
Valley.[^2]

Nile Valley is the df12 platform repository. It provisions shared cloud
infrastructure with OpenTofu, renders platform fixtures for Flux, and follows a
cadence set by production infrastructure. Khufu is a local validation tool used
by application maintainers and coding agents on rootless Linux workstations.
Coupling the two release cycles would make every Khufu test-only release a
platform event and every platform upgrade a validation-tool event.

The design also fixes the pinning contract. Workspaces and consumer continuous
integration (CI) use an exact toolchain pin, floating versions are rejected,
and ordinary local validation never contacts a service to discover a moving
version (design §4.3). The release channel therefore has to name an artefact
that standard installers resolve without a direct URL.

The name `khufu` on the Python Package Index (PyPI) belongs to an unrelated
project, so the distribution cannot use it.[^3] The user decided on 2026-11-20
that the distribution is named `khufu-cli`, which installs the `khufu` import
package and the `khufu` command. The name `khufu-cli` was unclaimed on that
date.[^4]

## Decision drivers

- One installable Python package with its own release cadence.
- Anti-drift enforcement in one place, with a bounded CI surface.
- Exact, hash-verified pins that resolve through standard installers.
- No dependency-confusion exposure from a similarly named distribution.
- No dependency from production platform rendering onto a local-validation
  tool.

## Options considered

### Option A: Khufu in `leynos/khufu`

Khufu ships as its own Python package and release from this repository. Nile
Valley keeps the estate manifest, the regression matrix, its GitOps rendering,
and the shared fixture specifications recorded in ADR 0004.

### Option B: Khufu inside `leynos/nile-valley`

Khufu lives beside the platform repository's OpenTofu and Flux trees, matching
the source design. Release cadence, review ownership, and CI scope follow Nile
Valley's production infrastructure.

### Option C: A separately published package inside Nile Valley

Khufu's package is built and published from Nile Valley but remains a distinct
distribution. The code still shares Nile Valley's repository, review, and CI
cadence.

| Dimension        | Option A                        | Option B                      | Option C                       |
| ---------------- | ------------------------------- | ----------------------------- | ------------------------------ |
| Release coupling | Independent Khufu releases      | Coupled to platform releases  | Coupled to platform releases   |
| CI scope         | One tool's suites               | Tool and platform suites      | Tool and platform suites       |
| Review ownership | Khufu maintainers               | Platform maintainers          | Platform maintainers           |
| Pin clarity      | One distribution, exact version | Moving target inside the tree | One distribution, shared cycle |

_Table 1: Trade-offs between the implementation-home options._

Option A keeps the version axis of a local validation tool separate from the
production platform. Option B and option C make Khufu a platform release
artefact, which re-couples the cadences the extraction is meant to separate.

## Decision outcome

Khufu's code home is `leynos/khufu`. That repository owns the Python package,
the command, the tests, and the release workflow. The estate manifest
`validation-estate.toml` and the central regression matrix live in
`leynos/nile-valley`, together with Nile Valley's GitOps rendering and the
shared fixture specifications recorded in ADR 0004. Nile Valley CI consumes a
pinned Khufu release and never installs "latest".

Khufu is published on PyPI as the distribution `khufu-cli`, which installs the
`khufu` import package and the `khufu` command. Releases are cut from protected
`vX.Y.Z` tags of `leynos/khufu`. The release workflow uploads the wheel and
source distribution to PyPI through trusted publishing (OpenID Connect from
GitHub Actions, with PEP 740 attestations) and creates a GitHub Release for the
same tag. The GitHub Release carries release notes, a hash-pinned requirements
file that pins `khufu-cli==X.Y.Z` with its wheel hash and includes the full
runtime dependency set with `--hash` entries, and a `SHA256SUMS` file. That
requirements file is the release lock; a release carrying only a `pylock.toml`
is not supported, because the supported installation command must always apply.

Consumers and the estate manifest pin a release by distribution name and exact
version (`khufu-cli==X.Y.Z`), the wheel's SHA-256, the commit SHA of the tag,
and the release lock's SHA-256. Before installing, consumers verify both the
wheel's SHA-256 and the downloaded release lock's SHA-256 against the estate
manifest; both checks must pass. A version pin selects an immutable PyPI file
name but does not by itself verify hashes. Supported installs verify them:

- The supported route installs from the release's hash-pinned lock:
  `uv pip install --require-hashes -r khufu-cli-X.Y.Z-requirements.txt`.
- A project may record `khufu-cli==X.Y.Z`, but `uv add` and `uv sync --locked`
  use the project's own `uv.lock`, not the release lock. Verify both manifest
  hashes first, then compare the `khufu-cli` wheel and dependency hashes in the
  project lock with the verified release lock before trusting it.

The unsafe forms are `pip install khufu`, `uv tool install khufu`, `uvx khufu`,
and an unpinned `khufu-cli`; they fetch an unrelated project or a floating
version. A bare `uvx --from 'khufu-cli==X.Y.Z' khufu` or
`uv tool install 'khufu-cli==X.Y.Z'` pins the version but does not verify the
hash, so those forms are not a supported integrity guarantee.

A release candidate is a PEP 440 pre-release (`X.Y.ZrcN`) published the same
way and selected explicitly, or a local build selected by explicit path. Either
identity is recorded in the report (design §4.3).

### Consequences

- The estate manifest records the distribution name, version, tag, commit SHA,
  wheel SHA-256, dependency-lock SHA-256, platform lock digest, and
  fixture-specification digest.
- Roadmap task 1.5.2 (workspace pins) rejects a pin that is not `khufu-cli` at
  an exact version with hashes, and rejects any pin naming the `khufu`
  distribution.
- Before the first tag: a trusted publisher is registered for `khufu-cli` on
  PyPI; `femtologging` is published on PyPI, because PyPI rejects direct-URL
  dependencies; a tag ruleset restricts `refs/tags/v*` to release maintainers;
  the workflow refuses tags that do not match `^v\d+\.\d+\.\d+(rc\d+)?$` or do
  not equal `project.version`; GitHub immutable releases are enabled, with the
  GitHub Release created as a draft, given its assets, then published.
- Roadmap task 2.6.4 (Episodic's thin delegate) requires the pinned `khufu-cli`
  release to satisfy those preconditions, and roadmap task 1.3.1 (locked
  runtime dependencies) requires `femtologging` to be published on PyPI.
- Nile Valley CI installs the pinned version and records its identity in the
  regression-matrix report.

## Known risks and limitations

- PyPI never allows a file name to be uploaded twice, even after deletion, so a
  pinned version and wheel hash identify one artefact. That guarantees
  integrity, not availability: a release can be yanked or deleted, and CI
  runners start with empty caches, so installation requires egress to PyPI.
  Mirroring or caching is left to the estate.
- The first `khufu-cli` release that depends on `femtologging` waits for that
  distribution to reach PyPI.
- Someone else could register `khufu-cli` before the first release; registering
  a pending trusted publisher is an owner action outside this decision.
- The regression-matrix runner choice remains with roadmap task 5.1.3.

[^1]: Khufu local validation design, revision 2, 15 October 2026, supplied by
    the estate owner; not published in a repository.

[^2]: `docs/terms-of-reference.md`, §9 open-questions register, row 1.

[^3]: PyPI JSON API, <https://pypi.org/pypi/khufu/json>: the `khufu`
    distribution belongs to an unrelated project ("Twitter Bootstrap elements
    via Python", versions 1.2.0-1.3.3), inspected 2026-11-20.

[^4]: PyPI JSON API, <https://pypi.org/pypi/khufu-cli/json>: returned HTTP 404
    on 2026-11-20.
