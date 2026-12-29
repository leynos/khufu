"""Exercise plan identity with recorded consumer inputs and controlled changes.

The lock, settings, contract and check commitments below are synthetic domain
inputs. The receipt vectors do not qualify a consumer installation.
"""

import dataclasses as dc
import hashlib
import json
import tomllib
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters.image_declaration import argument_digest, local_tag
from khufu.domain import images, plans
from khufu.domain.image_export import Manifest
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.jobs import Effect
from khufu.domain.ledger import Digest

_RECORDS = tomllib.loads(
    (Path(__file__).parent / "fixtures/plans/receipts.toml").read_text(encoding="utf-8")
)


def witness(application: str = "episodic") -> plans.Inputs:
    """Combine the latest installed image and chart witnesses.

    Returns
    -------
    plans.Inputs
        One pure smoke example with synthetic compatibility and checks.
    """
    item = _RECORDS[application]
    parameters = images.Inputs("linux/amd64", "Dockerfile")
    nonce = item["nonce"]
    build = images.ImagePlan(
        item["fingerprint"],
        nonce,
        parameters,
        local_tag(nonce),
        argument_digest(parameters),
    )
    receipt = dc.replace(
        ImageReceipt.reserve(build), phase=Phase.SUCCEEDED, identity=item["identity"]
    )
    binding = plans.Binding(
        item["path"], item["secret"], item["variable"], item.get("key")
    )
    ranges = {"chart": ((1, 29, 0), (1, 32, 0)), "operator": ((1, 30, 0), (1, 34, 0))}
    return plans.Inputs(
        application,
        item["revision"],
        Digest.of(b"contract"),
        Digest.of(b"settings"),
        "smoke",
        build,
        receipt,
        Manifest(parameters.platform, item["manifest"], item["identity"]),
        item["chart"],
        (item["overlay"],),
        (binding,),
        plans.Compatibility(
            Digest.of(b"synthetic"), parameters.platform, (1, 31, 0), ranges
        ),
        (
            plans.Selection(
                "operation", Digest.of(b"check"), "host", Digest.of(b"review")
            ),
        ),
        (Effect.DEPLOY, Effect.CHECK),
    )


@pytest.mark.parametrize("app", ["episodic", "ghillie"])
def test_witness(app: str) -> None:
    """Require the exact public receipt and binding without attempt metadata."""
    inputs = witness(app)
    frozen = plans.freeze(inputs)
    record = json.loads(frozen.encoding)
    expected = _RECORDS[app]
    assert record["application"] == app, "Wrong application"
    assert record["revision"] == expected["revision"], "Wrong source"
    assert record["image"]["identity"] == expected["identity"], "Wrong image"
    assert record["image"]["manifest"] == expected["manifest"], "Wrong manifest"
    assert record["image"]["fingerprint"] == expected["fingerprint"], "Wrong snapshot"
    assert record["chart"] == expected["chart"], "Wrong chart"
    assert record["overlays"] == [expected["overlay"]], "Wrong overlay"
    assert record["bindings"] == [dc.asdict(inputs.bindings[0])], (
        "Wrong Secret reference"
    )
    assert inputs.build.nonce.encode() not in frozen.encoding, "Attempt entered plan"
    assert frozen.digest.value == hashlib.sha256(frozen.encoding).digest(), "Wrong hash"


@given(st.binary(min_size=16, max_size=16), st.sampled_from(["episodic", "ghillie"]))
def test_attempt_and_order(nonce: bytes, application: str) -> None:
    """Rebuilding or reordering mappings keeps the semantic bytes identical."""
    inputs = witness(application)
    build = dc.replace(inputs.build, nonce=nonce.hex(), name=local_tag(nonce.hex()))
    receipt = dc.replace(inputs.receipt, name=build.name, nonce=build.nonce)
    order = dict(reversed(inputs.compatibility.ranges.items()))
    rebuilt = dc.replace(inputs, build=build, receipt=receipt)
    changed = dc.replace(
        rebuilt, compatibility=dc.replace(inputs.compatibility, ranges=order)
    )
    assert inputs.compatibility.ranges == order, "Changed requirements"
    assert plans.freeze(inputs) == plans.freeze(rebuilt), "Nonce changed identity"
    assert plans.freeze(rebuilt) == plans.freeze(changed), "Key order entered hash"
    assert plans.freeze(inputs) == plans.freeze(changed), "Metadata entered hash"


def variants(inputs: plans.Inputs) -> dict[str, plans.Inputs]:
    """Apply one semantic change per case including coherent image updates.

    Returns
    -------
    dict[str, plans.Inputs]
        Variants independently changing each class of reviewed input.
    """
    check = inputs.checks[0]
    changed = Digest.of(b"changed")
    pin = changed.value.hex()
    image = "sha256:" + pin
    platform = inputs.compatibility
    ranges = {**platform.ranges, "chart": ((1, 31, 0), (1, 32, 0))}
    return {
        "application": dc.replace(inputs, application="other"),
        "contract": dc.replace(inputs, contract=changed),
        "settings": dc.replace(inputs, settings=changed),
        "revision": dc.replace(inputs, revision=pin[:40]),
        "source": dc.replace(
            inputs,
            build=dc.replace(inputs.build, fingerprint=pin),
            receipt=dc.replace(inputs.receipt, fingerprint=pin),
        ),
        "suite": dc.replace(inputs, suite="integration"),
        "chart": dc.replace(inputs, chart=pin),
        "overlay": dc.replace(inputs, overlays=(pin,)),
        "binding": dc.replace(
            inputs,
            bindings=(
                dc.replace(inputs.bindings[0], secret=inputs.application + "-changed"),
            ),
        ),
        "image": dc.replace(
            inputs,
            receipt=dc.replace(inputs.receipt, identity=image),
            manifest=dc.replace(inputs.manifest, config=image),
        ),
        "manifest": dc.replace(
            inputs, manifest=dc.replace(inputs.manifest, digest=image)
        ),
        "lock": dc.replace(inputs, compatibility=dc.replace(platform, lock=changed)),
        "node": dc.replace(inputs, compatibility=dc.replace(platform, node=(1, 32, 0))),
        "range": dc.replace(inputs, compatibility=dc.replace(platform, ranges=ranges)),
        "declaration": dc.replace(
            inputs, checks=(dc.replace(check, declaration=changed),)
        ),
        "authorization": dc.replace(
            inputs, checks=(dc.replace(check, authorization=changed),)
        ),
        "effect": dc.replace(inputs, effects=(*inputs.effects, Effect.CLEANUP)),
    }


@pytest.mark.parametrize("app", ["episodic", "ghillie"])
def test_semantic_changes(app: str) -> None:
    """Changing each semantic input independently changes bytes and hash."""
    original = witness(app)
    before = plans.freeze(original)
    mutations = variants(original)
    assert len(mutations) == 17, "Missing semantic mutation"
    for label, inputs in mutations.items():
        assert inputs != original, f"Ineffective mutation: {label}"
        after = plans.freeze(inputs)
        assert before.encoding != after.encoding, f"Omitted input: {label}"
        assert before.digest != after.digest, f"Unchanged identity: {label}"
