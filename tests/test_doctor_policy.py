"""Check host qualification and probe admission independently of Linux adapters.

Generate preflight evidence to check independent dispatch gates.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.application.doctor import diagnose
from khufu.domain import preflight as policy

_STATE = st.sampled_from([True, False, None])


@pytest.mark.parametrize("uid", [0, 1000])
@pytest.mark.parametrize("active", [True, False, None])
@given(gates=st.tuples(_STATE, _STATE, _STATE))
def test_probe_policy(
    uid: int, gates: tuple[bool | None, ...], *, active: bool | None
) -> None:
    """Only a verified warm rootless store permits the version flag."""
    runtime, local, storage = gates
    session = {"systemctl", "loginctl", "busctl"}
    source = policy.Evidence(
        uid,
        {"XDG_RUNTIME": runtime, "PODMAN_LOCAL": local},
        session,
        active_store=active,
        available={"podman", "kind", *session},
    )
    expected = {"kind", "systemctl", "busctl"} if runtime else {"kind"}
    source.readings["STORAGE"] = storage
    if all((uid, active, *gates)):
        expected.add("podman")
    assert policy.permitted(source) == expected, "Unsafe warm command"
    source.available.difference_update(session)
    assert policy.permitted(source) == expected - session, "Missing tools admitted"


def test_forwarding_only() -> None:
    """An otherwise successful host still refuses disabled forwarding."""
    readings: policy.Readings = {
        item.code.removesuffix("_UNAVAILABLE"): True for item in policy.assess({})
    }
    readings["IP_FORWARD"] = False
    report = diagnose(readings)
    assert report.failed, "Disabled forwarding allowed"
    failures = [item.code for item in report.findings if item.status == "failed"]
    assert failures == ["IP_FORWARD_UNSUPPORTED"], "Wrong forwarding failure"


def test_engine_requirements() -> None:
    """Neither a remote filesystem nor an unrecognized driver qualifies."""
    cases = [
        ("overlay", "extfs", True),
        ("overlay", "nfs", False),
        ("vfs", "xfs", False),
        ("overlay", None, None),
    ]
    for driver, backing, expected in cases:
        assert policy.storage(driver, backing) is expected, (
            "Wrong storage qualification"
        )
    assert policy.log_driver("none") is False, "Disabled logging accepted"
    assert policy.log_driver("k8s-file") == "k8s-file", "Known driver lost"
    assert policy.log_driver(None) is None, "Invented log driver"
    assert policy.controllers("memory pids cpu io"), "Controller ordering"
    assert not policy.controllers("memory cpu"), "Missing pids ignored"
