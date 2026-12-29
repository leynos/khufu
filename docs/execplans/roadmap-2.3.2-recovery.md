# 2.3.2. Require supervised ownership for archive publication and recovery

Status: In progress after integration review.

Branch: `roadmap-2.3.2-recovery`

## Purpose / big picture

A retained worker row supplies an attempt and invocation. It does not grant a
migrated or foreground job authority to use a supervised effect. The ordinary
lifecycle control checks the ledger mode. Apply the same rule to the
application mutation guard and to archive recovery before any inspection or
change. This prevents a stale worker from authorizing a transfer for either
Episodic or Ghillie.

## Constraints

Follow [the design](../khufu-design.md) sections 8, 9 and 10 and the
[archive plan](roadmap-2.3.2.md). Keep the existing execution modes, typed
ledger and lock. No migration, ownership inference, alternate provider,
automatic import, command dispatch or foreground enablement. Keep the
pending-reader guard and the independent finalizer and waiting observer. A
confirmed worker loss still does not prove that the archive has no readers.

## Context and orientation

The comparison branch `roadmap-2.3.2-recovery-base` joins #91 at `c011da0` and
PR #93 at `6f9774b` through `0158bda`, then #83 at `6c52834`. The latter
contains PR #77. The combined ledger includes #90 and the mode work through
`54fdac5`. It does not include #86 at `9352a1c`. Base `78006b2` contains all
three candidates. The combined tree passed all nine gates with 3,133 tests and
11 snapshots. These are unmerged candidates. Tasks 2.3.1 and 2.1.3 remain
prerequisites for live acceptance. Keep 2.3.2 open.

CodeGraph traces `archive_cleanup.managed` through `job_controls.mutation` and
`verified_job`. Recovery separately consults a retained worker through
`recover_cleanup`, then `_locked_recovery` and `ArchiveJournal.verify`. The
ledger reader returns a worker independently of execution mode. Reuse the
existing supervised predicate from lifecycle if its dependencies permit. Keep
the query near the claim checks. Do not duplicate the mode vocabulary.

## Tolerances

Allow 450 net Python lines, 50 guide lines and ten non-plan files over the
combined parent. Reassess unexpected caller changes before extending this
budget. Keep all code files within 400 lines. No additional dependencies.

## Risks

A legacy fixture that omits its mode may reject before reaching the intended
control. Use an otherwise coherent worker, receipt, intent and attempt. Do not
globally label migrated jobs supervised. Changing the mode during a test must
use the private test ledger only. Keep the writer transaction short and never
wait for the manager under it.

## Conformance basis

For every admitted effect, the persisted mode at the claim and locked recheck
must be supervised. For every journal write, the same invariant holds inside
the transaction. An absent mode is unknown. The environment lock serializes
cooperating workers but does not confer ownership. A non-supervised job with an
otherwise matching attempt must not reach manager inspection, archive
publication or cleanup. Recheck after observation and lock acquisition. An
invalidation before settlement cannot create a successful outcome. Existing
comparison, cancellation and pending guards remain necessary. A finite state
matrix and induced interleavings test these implications directly. No solver or
runtime extension is needed.

## Milestones and plateaus

- [x] Reproduce the missing check on private SQLite storage. Compare a
  migrated job with unknown mode and a foreground job against the same
  supervised history. Capture calls and reopen storage for each comparison.
- [x] Enforce ownership before observation, before acquiring the mutation
  lock, on entry under lock and before journal writes. Preserve existing
  transition errors for rejected claims and a negative result for ineligible
  recovery. Confirm stale observations cannot authorize publication.
- [x] Repeat the installed checks on the corrected candidate and verify the
  published package and test identities against the private export.
- [x] Record the repository and hosted checks on the combined candidate.
- [ ] Repeat qualification on the landed stack and the required live host.

## Acceptance criteria

Require a real supervised success through the same fixture, including lock and
publication. A positive recovery must reach its observer and retain the
unresolved descriptor intent. Require unchanged durable records and no effect
for each ineligible case. Inject loss of eligibility at lock entry and at
completion. Remove each new guard in isolated exports and require a specific
assertion to fail. Do not accept collection failures or skips.

Also verify a committed supervised replay and reject a non-supervised replay. A
malformed mode is a ledger error. Do not convert an unrelated verification
failure into a normal refusal. Check before the first manager inspection, again
after loss observation before taking the lock, and under the lock before
transition. Refuse publication before the anonymous file is created. Recheck
before reserve, evidence and completion. Preserve the primary exception if
settlement fails. Distinguish the existing supervised worker claim from any
future foreground effect. Audit all callers before modifying the shared claim.
If a valid non-supervised caller exists, isolate the guard at the supervised
archive boundary instead.

## Verification plan

Run the focused cases on both sides of the fix. In an isolated checkout-index
export, install the locked wheel into a private external environment and verify
the imported package path and all module bytes before the same tests. Use the
normal managed compiler environment. Run gates one at a time.

```sh
uv run --locked pytest -q tests/test_archive_mode.py
uv run --locked pytest -q tests/test_archive*.py tests/test_job_controls.py
make fmt && make check-fmt && make typecheck && make lint
PYTEST_XDIST_WORKERS=1 make test && make test-workflow-contracts
make audit && make markdownlint && make nixie
```

Record the exact commands for the private installation with the receipt. Do not
claim live execution. Confirm the full hosted checks and review, then requalify
after the parents land.

## Recovery and rollback

Revert this increment as a unit on an incompatible storage or command change.
Keep production dispatch disabled. Do not change any unknown mode or delete
unresolved inventory. Leave private failed cases in the scratch lease until
their evidence is recorded.

## Progress

- [x] Reconcile the candidate call paths and distinguish mode from invocation.
- [x] Execute the controls and record the results.

## Surprises and discoveries

The shared mutation guard verifies the worker independently of the mode. The
lifecycle gate alone cannot protect separate archive entry points.

## Decision log

Move the lifecycle predicate into `job_controls.is_supervised`. Lifecycle
already depends on job controls. Reversing this dependency to import lifecycle
would introduce a cycle. The shared claim is used only by supervised workers in
creation, target dispatch, image building and archive transfer. Keep the
separate target check. The image fixtures already call `enqueue_supervised`, so
no backfill or change to migrated rows is necessary.

A lost worker cannot supply a running claim. Check the mode separately around
manager observation and again in the locked writer before starting recovery.
Keep the journal check inside every transaction, including completion after a
primary transfer error. The adapter already preserves the original exception
when it cannot acknowledge release.

## Outcomes and retrospective

### Supervised ownership checks on 29 December 2026

At `5c8a4e2` the first private SQLite control reached unauthorized publication
after deletion of the mode row. The focused command exited 1. The invocation,
receipt and job were otherwise unchanged.

CodeScene flagged the first implementation for complexity. Group the control
row check with the running-state query and extract the locked recovery
transaction into `_begin_recovery`. Keep external descriptor work outside that
transaction. The staged runtime at `62f6927246574e5c1224de221b65f1edb433bf35`
passed scoped Ruff, ty, Pylint and the CodeScene delta. The following
regression selection passed all 376 cases with exit 0. The archive mode file
was being tested separately.

```sh
uv run --locked pytest -q $(git ls-files 'tests/test_archive*.py' | grep -v 'test_archive_mode.py') \
  tests/test_job_controls.py tests/test_target_worker.py tests/test_target_refusal*.py \
  tests/test_creation_readiness.py tests/test_image_{receipts,recovery}.py tests/test_foreground*.py --tb=short
```

This early selection preceded the installed and repository checks below.

### Independent guard mutations

The archive mode suite passed all 19 cases on the worktree and after restoring
the isolated export `c091fba2`. Both used test blob
`7525a886a7f4e4e1567bfedefc17d88850d2712a`. Run the first verification command
above after removing one guard at a time. Each mutation exited 1.

- Removing the claim check allowed four unauthorized publications.
- Removing the journal check let reservation, evidence and completion proceed
  and falsely settled cleanup during an exception. Four cases failed.
- Omitting the check before inspection caused two unexpected manager reads.
- Omitting the check after observation caused two unexpected lock attempts.
- Omitting the locked check let a transition error escape in two cases that
  required a negative recovery result.

The staged CodeScene delta passed. A scoped Nose 0.20.0 check covering the four
application files and eight archive test files found no duplication families on
the default surface. The increment uses 261 net Python lines, 21 guide lines
and seven non-plan files.

### Integrating existing diagnostics

The initial installed export passed 395 focused cases. The full suite exposed
three failures and the duplication gate identified five test families. Checking
mode in `require_claim` masked the two creation reconstruction errors. Move
that check to `verified_job` so the effect window still checks mode twice and
reconstruction retains its specific ledger reference error. Preserve the target
worker's independent mode check. Seed the replacement test with a supervised
submission so it reaches both lookups. Keep legacy fixtures for tests of
missing authority. All 77 focused cases passed after the change. Consolidate
the archive test setup and repeat installed checks.

### Installed qualification after the diagnostic repair

The private index for the corrected runtime used tree
`b3f85db32f9ff8b4f14b7bbb135e96ac659caec8` over
`5c8a4e2f92b14f24e8e6af85c2a118ce5551047f`. The published commit
`8fbeea968497bacf75bacce4d7a9238348229c73` has tree
`e26983e855cf85f8e3debb1ec1b6d3eb02d3cc6e`. Running
`git diff --name-only b3f85db3 8fbeea9` locally listed only
`docs/developers-guide.md` and this plan. Both trees have the following
identical Git objects. The earlier guard mutations used `7525a88`. The
installed run used the consolidated test blob `1951b77`.

```plaintext
khufu                       073f072508b65b625900a42a3d74ba5f9cde5508
tests                       455d001f49627895466f1277f934d2339e2cd054
tests/test_archive_mode.py  1951b77d82d035f07ccdc99fc57c0e01faa9d73e
uv.lock                     5404306fccee2a3028e667a398a20ca45fb866a9
pyproject.toml              76308b3e6ee3577e8b6c3e696ea6b549c70f1b79
```

The staged tree is local. For an independent replay from the repository root,
use the published commit below. The original run set `tree` to the full staged
tree above. Use Bash, a fresh private directory `$r` with an absolute path, the
managed CPython 3.14.7 interpreter and populated offline caches.

```sh
set -eu -o pipefail
umask 077
tree=8fbeea968497bacf75bacce4d7a9238348229c73
git rev-parse "$tree:khufu" "$tree:tests" "$tree:tests/test_archive_mode.py" "$tree:uv.lock" "$tree:pyproject.toml"
mkdir "$r/src" "$r/run"
export GIT_INDEX_FILE="$r/candidate.index"
git read-tree "$tree"
test "$(git write-tree)" = "$(git rev-parse "$tree^{tree}")"
git checkout-index -a --prefix="$r/src/"
unset GIT_INDEX_FILE PYTHONPATH
export UV_OFFLINE=1 UV_PYTHON=3.14
cd "$r"
cp -r src/tests run/
cd src
uv build --offline --wheel --no-sources --out-dir "$r/dist"
UV_PROJECT_ENVIRONMENT="$r/env" uv sync --offline --locked --no-build --no-install-project
uv pip install --offline --no-deps --python "$r/env/bin/python" "$r"/dist/*.whl
sha256sum uv.lock ../dist/*.whl tests/test_archive_mode.py
cd "$r/run"
```

Save the following private verification harness as `$r/check.py`. It checks the
installed package before adding the copied tests to the import path and checks
the origins of all loaded Khufu modules again after pytest exits.

```python
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import khufu
import pytest

root = Path(__file__).resolve().parent
site = Path(khufu.__file__).resolve().parent.parent
assert site.is_relative_to(root / "env") and Path(sys.prefix).resolve() == root / "env"
assert Path.cwd() == root / "run" and not Path("khufu").exists()
with zipfile.ZipFile(next((root / "dist").glob("*.whl"))) as wheel:
    names = [name for name in wheel.namelist() if name.startswith("khufu/") and not name.endswith("/")]
    assert len(names) == len(set(names)) == 133
    for name in names:
        assert (site / name).read_bytes() == (root / "src" / name).read_bytes() == wheel.read(name)
    for directory in (site, root / "src"):
        assert all(str(p.relative_to(directory)) in names for p in (directory / "khufu").rglob("*.py"))

sys.path.append(str(Path.cwd()))
label, *files = sys.argv[1:]
assert files and all(Path(name).is_file() for name in files)
xml = root / (label + ".xml")
assert pytest.main(["-q", "--tb=short", "--junitxml=" + str(xml), *files]) == 0
cases = ET.parse(xml).findall(".//testcase")
assert len(cases) == {"mode": 19, "archive": 141, "related": 296}[label]
assert all(not list(case) for case in cases)
for name, module in sys.modules.items():
    if (name == "khufu" or name.startswith("khufu.")) and getattr(module, "__file__", None):
        assert Path(module.__file__).resolve().is_relative_to(site / "khufu")
```

Run the three selections in order from `$r/run`.

```sh
"$r/env/bin/python" -I ../check.py mode tests/test_archive_mode.py
"$r/env/bin/python" -I ../check.py archive tests/test_archive*.py tests/test_job_controls.py
"$r/env/bin/python" -I ../check.py related tests/test_control_boundaries.py tests/test_creation_submission.py \
  tests/test_target_worker.py tests/test_target_refusal*.py tests/test_creation_readiness.py \
  tests/test_image_{receipts,recovery}.py tests/test_foreground*.py
```

The original installation and all three selections exited zero. All 133 package
members matched. The mode suite's 19 cases were included in the 141 archive and
job control cases. Comparing JUnit class and test names confirmed that the
other 296 cases were disjoint, including ten control boundary and 32 creation
submission cases. All 437 distinct cases passed without skips. Recorded SHA-256
values follow.

```plaintext
uv.lock               4e4b4b35d93df7a258d2f3bf944a99801583e5185d4bb58a31bb062e32b09e1c
wheel                 164551f80730fb5d579864afaa8e6686e709db5717c1aa05176690535a0fd63f
test_archive_mode.py  1137a6a4f55c92fe9f54a528d2b2fe1340b25d7297bbb18af1cd1bff0662805b
private receipt       3cfd2c2893f4d85f3c59338cf1d454edde80561e258d443933900544d162d878
```

A second private export using the published commit and the commands extracted
from this plan reproduced the wheel digest and the same three sets of JUnit
test identities. The private indexes, source exports, copied tests,
environments and wheels were removed.

Keep 2.3.2 open. Repeat qualification after #91, #93 and #83 land. Live
dispatch, reader settlement after worker death and consumer migration remain
outside this installed evidence.

### Repository, hosted and mutation results

On `b3f85db32f9ff8b4f14b7bbb135e96ac659caec8`, the nine sequential Make
commands in the verification plan each exited 0. The suite passed 3,152 cases
and 11 snapshots. The audit excludes the unpublished project itself.
[CI](https://github.com/leynos/khufu/actions/runs/52563415746) and
[Act Validation](https://github.com/leynos/khufu/actions/runs/52563415557)
passed on `8fbeea9`.

Repeat the guard removals on the final test blob
`1951b77d82d035f07ccdc99fc57c0e01faa9d73e`. The five isolated mutants failed
four publication, four journal, two early inspection, two early lock and two
locked recovery cases respectively. Omitting the independent target check
failed six mode races. Using the legacy replacement fixture missed the second
lookup. Moving the check back into `require_claim` masked both reconstruction
errors. All eight runs exited 1. Restoring the source passed all 19 archive
controls and nine integration cases.
