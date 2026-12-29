"""Refuse inconsistent plans before effects or persistence are possible."""

import base64
import dataclasses as dc
import secrets
from urllib.parse import quote

import pytest

from khufu.adapters.image_declaration import argument_digest
from khufu.domain import plans
from khufu.domain.image_receipts import ImageReceipt
from tests.test_plan_digest import witness


@pytest.mark.parametrize(
    "change",
    [
        {"node": (1, 29, 0)},
        {"node": (1, 33, 0)},
        {"platform": "linux/arm64"},
        {"ranges": {}},
        {"lock": None},
        {"node": (1, True, 0)},
        {"ranges": {"chart": ((1, 34, 0), (1, 32, 0))}},
        {
            "ranges": {
                "chart": ((1, 34, 0), (1, 35, 0)),
                "operator": ((1, 30, 0), (1, 31, 0)),
            }
        },
    ],
)
def test_incompatible(change: dict[str, object]) -> None:
    """Missing, reversed, disjoint or out-of-range witnesses cannot pass."""
    case = witness()
    compatibility = dc.replace(case.compatibility, **change)
    with pytest.raises(ValueError, match=r"^Incompatible platform$"):
        plans.freeze(dc.replace(case, compatibility=compatibility))


def test_changed_receipt() -> None:
    """Even a matching platform cannot substitute for the frozen image."""
    case = witness()
    for changed in (
        dc.replace(case, receipt=ImageReceipt.reserve(case.build)),
        dc.replace(case, receipt=dc.replace(case.receipt, fingerprint="a" * 64)),
        dc.replace(case, build=dc.replace(case.build, nonce="b" * 32)),
        dc.replace(
            case, manifest=dc.replace(case.manifest, config="sha256:" + "a" * 64)
        ),
    ):
        with pytest.raises(ValueError, match=r"^Inconsistent image receipt$"):
            plans.freeze(changed)


def test_refuse_check() -> None:
    """A missing host review or duplicate name invalidates the plan."""
    case = witness()
    check = case.checks[0]
    for checks in (
        (dc.replace(check, authorization=None),),
        (check, check),
        (dc.replace(check, executor="shell"),),
    ):
        with pytest.raises(ValueError, match=r"^Invalid check selection$"):
            plans.freeze(dc.replace(case, checks=checks))


def test_no_argument_values() -> None:
    """An injected value reaches the build receipt but never the public plan."""
    case = witness()
    canary = "probe/+=" + secrets.token_hex(16)
    representations = [
        canary,
        quote(canary, safe=""),
        base64.b64encode(canary.encode()).decode(),
    ]
    frozen = freeze_arguments(case, representations)
    assert frozen.digest != plans.freeze(case).digest, "Missing argument commitment"
    for value in representations:
        assert value.encode() not in frozen.encoding, "Argument value leaked"


def test_public_fields() -> None:
    """Reject identifiers and fields outside the public projection."""
    case = witness()
    for changed in (
        dc.replace(case, application="uri://private"),
        dc.replace(case, revision="main"),
        dc.replace(case, chart="latest"),
        dc.replace(case, suite="plugin"),
        dc.replace(case, bindings=(dc.replace(case.bindings[0], path="a..b"),)),
    ):
        with pytest.raises(ValueError, match=r"^Invalid plan inputs$"):
            plans.freeze(changed)


def test_job_with_no_host_grant() -> None:
    """A Job carries no host trust. Mutating the input cannot alter frozen bytes."""
    case = witness()
    job = dc.replace(case.checks[0], executor="job", authorization=None)
    plan = plans.freeze(dc.replace(case, checks=(job,)))
    before = plan.digest
    case.compatibility.ranges.clear()
    assert before == plan.digest, "Retained mutable ranges"
    assert b'"authorization":null' in plan.encoding, "Invented authorization"


def freeze_arguments(
    case: plans.Inputs, representations: list[str]
) -> plans.FrozenPlan:
    """Pass raw values through typed build parameters before freezing.

    Returns
    -------
    plans.FrozenPlan
        The committed projection for storage and domain controls.
    """
    arguments = tuple((f"ARG_{n}", value) for n, value in enumerate(representations))
    parameters = dc.replace(case.build.parameters, arguments=arguments)
    build = dc.replace(
        case.build, parameters=parameters, argument_digest=argument_digest(parameters)
    )
    receipt = dc.replace(case.receipt, arguments=build.argument_digest)
    assert receipt.arguments != case.receipt.arguments, "Missing canary"
    return plans.freeze(dc.replace(case, build=build, receipt=receipt))
