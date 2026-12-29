"""Cross-check consumer chart observations against the frozen plan inputs.

The image witnesses predate live qualification. Their compatibility ranges are
synthetic. Tests supply separate public evidence without running Helm.
"""

import dataclasses as dc
import json
import re
import secrets
import typing as typ
from base64 import b64encode
from pathlib import Path

import pytest

from khufu.adapters.image_declaration import local_tag
from khufu.application.checks import HostApproval
from khufu.application.plan_projection import ChartEvidence, project
from khufu.domain import plans
from khufu.domain.checks import CheckRefusal, Reason
from khufu.domain.ledger import Digest
from khufu.schemas.contract import decode
from tests.test_plan_digest import witness


def _snapshot(name: str) -> tuple[plans.Inputs, bytes, ChartEvidence]:
    """Pair an existing image receipt with a separately decoded contract.

    Returns
    -------
    tuple
        Resolved inputs, contract bytes and public preview metadata.
    """
    raw = (Path(__file__).parent / "fixtures/contracts" / f"{name}.toml").read_bytes()
    model = decode(raw)
    inputs = dc.replace(witness(name), contract=Digest.of(raw), checks=())
    evidence = ChartEvidence(
        application=name,
        revision=inputs.revision,
        contract=Digest.of(raw),
        chart_path=model.chart.path,
        chart=inputs.chart,
        overlays=tuple(zip(model.chart.values, inputs.overlays, strict=True)),
        bindings=inputs.bindings,
        fingerprint=inputs.build.fingerprint,
        identity=inputs.receipt.identity or "",
        manifest=inputs.manifest.digest,
    )
    return inputs, raw, evidence


@pytest.mark.parametrize("name", ["episodic", "ghillie"])
def test_snapshot(name: str) -> None:
    """A direct key and an unprefixed envFrom retain distinct representations."""
    inputs, raw, evidence = _snapshot(name)
    model = decode(raw)
    approvals = tuple(
        HostApproval(name, inputs.revision, item)
        for item in model.checks.ordered
        if item.executor == "host"
    )
    result = project(inputs, raw, evidence, approvals)
    assert isinstance(result, plans.FrozenPlan), "Matching evidence refused"
    body = json.loads(result.encoding)
    assert body["bindings"] == [dc.asdict(item) for item in inputs.bindings], (
        "Changed binding"
    )
    assert body["overlays"] == list(inputs.overlays), "Missing overlay"
    assert [item["id"] for item in body["checks"]] == [
        item.identifier for item in model.checks.ordered
    ], "Lost resolved checks"


def test_unapproved() -> None:
    """Input hashes cannot supply missing review authority."""
    inputs, raw, evidence = _snapshot("episodic")
    assert project(inputs, raw, evidence) == CheckRefusal(
        Reason.HOST_TRUST, "alembic-upgrade"
    ), "Lost refusal"


@pytest.mark.parametrize(
    "field",
    [
        "application",
        "revision",
        "contract",
        "chart_path",
        "chart",
        "overlays",
        "fingerprint",
        "identity",
        "manifest",
        "bindings",
    ],
)
def test_mixed_snapshot(field: str) -> None:
    """A plausible public reference from a different resolution must fail."""
    inputs, raw, evidence = _snapshot("ghillie")
    foreign = _snapshot("episodic")[2]
    replacement = getattr(foreign, field)
    assert replacement != getattr(evidence, field), "Indistinct fixture"
    with pytest.raises(ValueError, match="Inconsistent plan evidence"):
        project(inputs, raw, dc.replace(evidence, **{field: replacement}))


@pytest.mark.parametrize("field", ["path", "variable"])
def test_undeclared_binding(field: str) -> None:
    """Even mutually consistent inputs must agree with the typed contract."""
    inputs, raw, evidence = _snapshot("ghillie")
    binding = dc.replace(inputs.bindings[0], **{field: "UNDECLARED"})
    with pytest.raises(ValueError, match="Inconsistent plan evidence"):
        project(
            dc.replace(inputs, bindings=(binding,)),
            raw,
            dc.replace(evidence, bindings=(binding,)),
        )


def test_overlay_order() -> None:
    """Independent paths and digests must match in declared overlay order."""
    inputs, raw, evidence = _snapshot("ghillie")
    extra = ("settings.yaml", "a" * 64)
    raw = re.sub(rb"values\s*=\s*\[", b'values = ["settings.yaml", ', raw, count=1)
    digest = Digest.of(raw)
    inputs = dc.replace(inputs, contract=digest, overlays=(extra[1], *inputs.overlays))
    evidence = dc.replace(
        evidence, contract=digest, overlays=(extra, *evidence.overlays)
    )
    assert isinstance(project(inputs, raw, evidence), plans.FrozenPlan), (
        "Ordered overlays refused"
    )
    with pytest.raises(ValueError, match="Inconsistent plan evidence"):
        project(inputs, raw, dc.replace(evidence, overlays=evidence.overlays[::-1]))
    with pytest.raises(ValueError, match="Inconsistent plan evidence"):
        project(dc.replace(inputs, overlays=inputs.overlays[::-1]), raw, evidence)


def test_exact_contract() -> None:
    """A later equivalent document requires its own independent commitment."""
    inputs, raw, evidence = _snapshot("ghillie")
    canary = secrets.token_hex(24).encode()
    changed = raw + b"\n# " + canary + b"\n"
    digest = Digest.of(changed)
    assert decode(changed) == decode(raw), "Semantic drift"
    with pytest.raises(ValueError, match="Inconsistent plan evidence"):
        project(inputs, changed, evidence)
    revised = dc.replace(inputs, contract=digest)
    result = project(revised, changed, dc.replace(evidence, contract=digest))
    assert isinstance(result, plans.FrozenPlan), "New snapshot refused"
    assert json.loads(result.encoding)["contract"] == digest.value.hex(), (
        "Stale commitment"
    )
    for marker in (canary, b64encode(canary), inputs.build.nonce.encode()):
        assert marker not in result.encoding, "Private input disclosed"


def test_mutable_document() -> None:
    """Prevent mutation between decoding and hashing a caller-owned buffer."""
    inputs, raw, evidence = _snapshot("ghillie")
    with pytest.raises(ValueError, match="Inconsistent plan evidence"):
        project(inputs, typ.cast("bytes", bytearray(raw)), evidence)


@pytest.mark.parametrize("field", ["secret", "key"])
def test_foreign_secret(field: str) -> None:
    """An otherwise valid chart location cannot authorize a different Secret."""
    inputs, raw, evidence = _snapshot("episodic")
    approvals = tuple(
        HostApproval(inputs.application, inputs.revision, item)
        for item in decode(raw).checks.ordered
        if item.executor == "host"
    )
    changed = dc.replace(evidence.bindings[0], **{field: "another"})
    with pytest.raises(ValueError, match="Inconsistent plan evidence"):
        project(inputs, raw, dc.replace(evidence, bindings=(changed,)), approvals)


def test_overlay_count() -> None:
    """An extra source digest cannot disappear through a truncated zip."""
    inputs, raw, evidence = _snapshot("ghillie")
    changed = dc.replace(inputs, overlays=(*inputs.overlays, "b" * 64))
    with pytest.raises(ValueError, match="Inconsistent plan evidence"):
        project(changed, raw, evidence)


def test_pinned_check_tag() -> None:
    """Changing only a declared tag must rebind the check and the plan."""
    inputs, raw, evidence = _snapshot("ghillie")
    results = []
    for tag in (b"v1", b"v2"):
        image = b"example/check:" + tag + b"@sha256:" + b"f" * 64
        contract = raw + b'\nimage = "' + image + b'"\n'
        digest = Digest.of(contract)
        result = project(
            dc.replace(inputs, contract=digest),
            contract,
            dc.replace(evidence, contract=digest),
        )
        assert isinstance(result, plans.FrozenPlan), "Tagged image refused"
        results.append(result)
    assert results[0].digest != results[1].digest, "Tag retained the plan digest"
    first, second = (json.loads(plan.encoding) for plan in results)
    assert first["contract"] != second["contract"], "Unchanged contract commitment"
    assert first["checks"][0]["declaration"] != second["checks"][0]["declaration"], (
        "Only the contract bytes changed"
    )


def test_attempt_tag() -> None:
    """Reallocating a coherent local tag must preserve the entire frozen body."""
    inputs, raw, evidence = _snapshot("ghillie")
    nonce = f"{int(inputs.build.nonce, 16) ^ 1:032x}"
    build = dc.replace(inputs.build, nonce=nonce, name=local_tag(nonce))
    assert build.name != inputs.build.name, "Reused the original tag"
    receipt = dc.replace(inputs.receipt, name=build.name, nonce=nonce)
    revised = dc.replace(inputs, build=build, receipt=receipt)
    before = project(inputs, raw, evidence)
    after = project(revised, raw, evidence)
    assert isinstance(before, plans.FrozenPlan), "Original receipt refused"
    assert isinstance(after, plans.FrozenPlan), "Replacement receipt refused"
    assert before.encoding == after.encoding, "Attempt entered the frozen body"
    assert before.digest == after.digest, "Attempt entered the plan digest"
