"""Exercise the admission policy at the boundary between doctor and submission.

The environment_create feature distinguishes advisory findings from failures.
Each scenario checks whether admit can produce a frozen creation request.
"""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from khufu.application.doctor import diagnose
from khufu.application.environment import admit
from khufu.domain.environment import Creation
from khufu.domain.preflight import Readings, assess
from khufu.schemas.envelope import Exit, Failure
from tests.test_environment_create import TOOLS

scenarios("features/environment_create.feature")


@given(parsers.parse("a host with {condition} disabled"), target_fixture="readings")
def host(condition: str) -> Readings:
    """Change one supported host observation.

    Returns
    -------
    Readings
        A complete host report with the stated exception.
    """
    readings: Readings = dict.fromkeys(
        (f.code.removesuffix("_UNAVAILABLE") for f in assess({})), True
    )
    readings.update(TOOLS)
    readings[condition] = False
    return readings


@when("I check admission for environment creation", target_fixture="decision")
def check(readings: Readings) -> Creation | Failure:
    """Apply the shared decision.

    Returns
    -------
    Creation | Failure
        Frozen request or bounded refusal.
    """
    return admit("preview", readings, "linux/amd64")


@then(parsers.parse("admission returns exit 3 with {failure} and no creation request"))
def refusal(decision: Creation | Failure, failure: str) -> None:
    """Require the named doctor refusal before any request is built."""
    assert isinstance(decision, Failure), "Created a request on an unsupported host"
    assert decision.exit == Exit.HOST_PREREQUISITE, "Wrong exit"
    assert failure in decision.message, "Missing specific refusal"


@then("the frozen request remains available with a logout warning in doctor")
def warning(decision: Creation | Failure, readings: Readings) -> None:
    """Preserve logout guidance without blocking admission."""
    report = diagnose(readings)
    assert not report.failed, "Doctor refused a warning"
    assert any(
        f.code == "LINGERING_DISABLED" and f.status == "warning"
        for f in report.findings
    ), "Missing logout warning"
    assert isinstance(decision, Creation), "Warning blocked admission"


@pytest.mark.parametrize(
    ("name", "platform", "exit_code"),
    [("--bad", "linux/amd64", 2), ("preview", "linux/arm64", 3)],
)
def test_bad_request(name: str, platform: str, exit_code: int) -> None:
    """Separate malformed identifiers from unsupported tool platforms."""
    decision = admit(name, host("LINGERING"), platform)
    assert isinstance(decision, Failure), "Invalid request admitted"
    assert decision.exit == exit_code, "Wrong admission failure"


@pytest.mark.parametrize(
    "condition",
    ["IP_FORWARD", "PODMAN_STORE", "PODMAN_LOCAL", "PODMAN_ROOTLESS", "USER_MANAGER"],
)
def test_ambiguous_evidence(condition: str) -> None:
    """An observed string cannot prove a mandatory Boolean prerequisite."""
    readings = host("LINGERING")
    readings[condition] = "unknown"
    decision = admit("preview", readings, "linux/amd64")
    assert isinstance(decision, Failure), "Ambiguous host evidence was admitted"
    assert decision.exit == Exit.HOST_PREREQUISITE, "Wrong exit"
