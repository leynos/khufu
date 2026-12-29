"""Check ordered, inert commitments against both consumer declarations.

The synthetic field changes below exercise selection semantics, independently
of rendered chart evidence and any subsequent execution.
"""

import dataclasses as dc
import json
from pathlib import Path
from unittest import mock

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from khufu.application.checks import HostApproval, plan_checks
from khufu.application.plan_checks import project_checks
from khufu.domain.checks import Check, CheckRefusal, Reason
from khufu.domain.contract import Checks, Contract
from khufu.domain.ledger import Digest
from khufu.domain.plans import Selection
from khufu.schemas.contract import decode

_ROOT = Path(__file__).parent / "fixtures/contracts"
_EP = decode((_ROOT / "episodic.toml").read_bytes())
_GH = decode((_ROOT / "ghillie.toml").read_bytes())
_REV = "a" * 40
_HOST, _JOB = _EP.checks.ordered
_REVIEW = HostApproval(_EP.application, _REV, _HOST)


def _expected(kind: str, app: str, revision: str, item: Check) -> Digest:
    """Calculate the independent v1 vector in the contract's positional order.

    Returns
    -------
    Digest
        The exact identity for a declaration or consumed authorization.
    """
    data = [f"khufu.check.{kind}.v1", app, revision, dc.astuple(item)]
    return Digest.of(json.dumps(data, separators=(",", ":")).encode())


def _project(contract: Contract, revision: str) -> tuple[Selection, ...]:
    """Approve only the host entries in a generated valid declaration.

    Returns
    -------
    tuple[Selection, ...]
        The complete selection with its public and committed fields checked.
    """
    app = contract.application
    ordered = contract.checks.ordered
    approvals = tuple(
        HostApproval(app, revision, item) for item in ordered if item.executor == "host"
    )
    items = project_checks(contract, revision, approvals)
    assert isinstance(items, tuple), "Refused valid declarations"
    assert len(items) == len(ordered), "Partial selection"
    for item, selected in zip(ordered, items, strict=True):
        assert isinstance(selected, Selection), "Returned a raw check"
        assert selected.identifier == item.identifier, "Changed check identity"
        assert selected.executor == item.executor, "Changed executor"
        digest = _expected("declaration", app, revision, item)
        assert selected.declaration == digest, "Incomplete declaration digest"
        if item.executor == "host":
            approval = _expected("authorization", app, revision, item)
            assert selected.authorization == approval, "Wrong authorization digest"
            assert approval != selected.declaration, "Conflated evidence domains"
        else:
            assert selected.authorization is None, "Granted unused approval"
    return items


def test_consumed_approvals() -> None:
    """Ignore valid unrelated reviews and duplicates while retaining exact order."""
    expected = _project(_EP, _REV)
    unused = HostApproval(_EP.application, _REV, _JOB)
    stale = dc.replace(_REVIEW, revision="b" * 40)
    actual = project_checks(_EP, _REV, (unused, stale, _REVIEW, _REVIEW))
    assert actual == expected, "Committed extra approvals"
    foreign = project_checks(_GH, _REV, (_REVIEW,))
    assert foreign == _project(_GH, _REV), "Applied a foreign approval"


@pytest.mark.parametrize(
    ("review", "reason"),
    [
        (dc.replace(_REVIEW, application="ghillie"), Reason.HOST_TRUST),
        (dc.replace(_REVIEW, revision="b" * 40), Reason.HOST_TRUST),
        (
            dc.replace(_REVIEW, declaration=dc.replace(_HOST, required=False)),
            Reason.HOST_TRUST,
        ),
        (
            dc.replace(_REVIEW, declaration=dc.replace(_JOB, deadline_seconds=0)),
            Reason.APPROVAL,
        ),
    ],
)
def test_untrusted(review: HostApproval, reason: Reason) -> None:
    """A malformed unused approval must still fail with a valid host match."""
    approvals = (review, _REVIEW) if reason is Reason.APPROVAL else (review,)
    refusal = plan_checks(_EP, _REV, approvals)
    assert isinstance(refusal, CheckRefusal), "Accepted untrusted input"
    assert refusal.reason is reason, "Wrong refusal control"
    assert project_checks(_EP, _REV, approvals) == refusal, "Lost approval refusal"


def test_invalid_inputs() -> None:
    """Preserve each refusal with its original reason and affected check."""
    invalid = dc.replace(_JOB, result_schema="unknown")
    contract = dc.replace(_EP, checks=dc.replace(_EP.checks, ordered=(_HOST, invalid)))
    assert project_checks(contract, _REV) == CheckRefusal(Reason.CHECKS), "Bad schema"
    assert project_checks(_GH, "main") == CheckRefusal(Reason.REVISION), "Bad revision"
    missing = CheckRefusal(Reason.HOST_TRUST, _HOST.identifier)
    assert project_checks(_EP, _REV) == missing, "Missing review"


def _ordered(item: Check) -> Contract:
    """Place a synthetic check after an alphabetically later migration.

    Returns
    -------
    Contract
        A consistent dependency order with the changed group membership.
    """
    first = dc.replace(_HOST, identifier="z-start")
    group = (item.identifier,)
    checks = Checks(
        (first.identifier,),
        group if item.category == "fixtures" else (),
        group if item.category == "functional" else (),
        (first, item),
    )
    return dc.replace(_EP, checks=checks)


_CHANGES = {
    "identifier": "another",
    "category": "fixtures",
    "dependencies": ("z-start",),
    "executor": "host",
    "deadline_seconds": 200,
    "required": False,
    "result_schema": "exit-v1",
    "artefacts": ("extra", "summary"),
    "entrypoint": "other-host",
    "image": "example/check@sha256:" + "f" * 64,
    "secret_refs": ("DATABASE_URL",),
}


@pytest.mark.parametrize("field", tuple(_CHANGES))
@settings(max_examples=4)
@given(deadline=st.integers(min_value=1, max_value=199))
def test_declaration_fields(field: str, deadline: int) -> None:
    """Require a successful projection and precise digest for every field variant."""
    assert set(_CHANGES) == {f.name for f in dc.fields(Check)}, "Untested field"
    base = dc.replace(_JOB, dependencies=(), deadline_seconds=deadline)
    if field == "entrypoint":
        base = dc.replace(base, executor="host", entrypoint="checked-host")
    if field == "executor":
        # A host requires an entrypoint and a Job forbids it.
        changed = dc.replace(base, executor="host", entrypoint="checked-host")
    else:
        changed = dc.replace(base, **{field: _CHANGES[field]})
    before = _project(_ordered(base), _REV)
    after = _project(_ordered(changed), _REV)
    assert before[0] == after[0], "Unrelated migration changed"
    assert before[1].declaration != after[1].declaration, "Unbound declaration field"


def test_identity_and_inertness() -> None:
    """Changing application or revision rebinds both identities without dispatch."""
    with mock.patch("subprocess.Popen", side_effect=AssertionError("Executed command")):
        first = _project(_EP, _REV)[0]
        changed = (
            _project(_EP, "b" * 64)[0],
            _project(dc.replace(_EP, application="another"), _REV)[0],
        )
    for item in changed:
        assert item.declaration != first.declaration, "Unbound declaration"
        assert item.authorization != first.authorization, "Unbound review"


def test_private_fields() -> None:
    """Preserve commitments without exposing private execution inputs."""
    migration = dc.replace(_HOST, entrypoint="private-argv-canary")
    image = "worker:nonce-canary@sha256:" + "f" * 64
    report = dc.replace(_JOB, image=image, secret_refs=("DATABASE_URL",))
    contract = dc.replace(
        _EP, checks=dc.replace(_EP.checks, ordered=(migration, report))
    )
    review = dc.replace(_REVIEW, declaration=migration)
    result = project_checks(contract, _REV, (review,))
    assert isinstance(result, tuple), "Refused valid private inputs"
    assert len(result) == 2, "Skipped checks rather than projecting them"
    for marker in ("private-argv-canary", "nonce-canary", "DATABASE_URL"):
        assert marker not in repr(result), "Leaked private input"
    assert result == _project(contract, _REV), "Changed commitment"


def test_declared_image_tag() -> None:
    """A fixed manifest does not erase the reviewed Job image tag."""
    declarations = []
    for tag in ("v1", "v2"):
        image = f"example/check:{tag}@sha256:{'f' * 64}"
        item = dc.replace(_JOB, dependencies=(), image=image)
        declarations.append(_project(_ordered(item), _REV)[1].declaration)
    assert declarations[0] != declarations[1], "Ignored the declared image tag"
