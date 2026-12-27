"""Verify check contracts and reviewed host requests at the application edge.

The contract schema feeds these tests through public planning functions. They
pin dependency ordering, declared Secret references, bounded diagnostics, and
the requirement that host requests carry exact review evidence.
"""

import dataclasses as dc
import typing as typ
from pathlib import Path
from unittest import mock

import hypothesis
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.application.checks import HostApproval, PlannedChecks, plan_checks
from khufu.schemas.contract import ContractError, decode
from khufu.schemas.envelope import Exit, Failure

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import syrupy

from khufu.domain.contract import Check, Contract

REV = "a" * 40
REPORT = "/checks/declarations/deterministic-report/"
IMAGE_FIELD = REPORT + "image"
PREFIX = "/checks/declarations/alembic-upgrade/"
FIXTURES = Path(__file__).parent / "fixtures/contracts"
EP = (FIXTURES / "episodic.toml").read_bytes()
GH = (FIXTURES / "ghillie.toml").read_bytes()


def test_missing_declaration() -> None:
    """An ID alone must never authorize work."""
    with pytest.raises(ContractError) as error:
        decode(GH.split(b"[checks.declarations")[0])
    assert error.value.failure.field == "/checks/functional/0", "Wrong reference"


@scenario("features/checks.feature", "A host migration requires exact review")
def test_trust() -> None:
    """Reach a refusal through the planning service."""


@given("a consumer with a host migration", target_fixture="consumer")
def _consumer() -> Contract:
    """Read the actual fixture.

    Returns
    -------
    Contract
        The consumer witness.
    """
    model = decode(EP)
    assert isinstance(model, Contract), "Missing contract"
    return model


@when("the plan omits host approval", target_fixture="refusal")
def _refuse(consumer: Contract) -> PlannedChecks | Failure:
    """Exercise omission.

    Returns
    -------
    PlannedChecks | Failure
        The consumer witness.
    """
    return plan_checks(consumer, REV)


@then("planning refuses before running any command")
def _assert_refused(refusal: PlannedChecks | Failure) -> None:
    """Observe the specific policy error."""
    assert isinstance(refusal, Failure), "Implicit permission"
    assert refusal.exit == Exit.POLICY_REFUSAL, "Wrong classification"
    assert refusal.code == "HOST_TRUST_REQUIRED", "Wrong reason"


def test_diagnostic(snapshot: syrupy.SnapshotAssertion) -> None:
    """Preserve the refusal pointer."""
    refusal = plan_checks(decode(EP), REV)
    assert isinstance(refusal, Failure), "Implicit approval"
    assert refusal.field == PREFIX + "entrypoint", "Wrong trust field"
    location = refusal.field.split("/")[1:]
    assert (refusal.code, location) == snapshot, "Unexpected diagnostic"


@pytest.fixture(autouse=True)
def _no_command() -> cabc.Iterator[None]:
    """Catch attempts to run a consumer process during planning."""
    with mock.patch(
        "subprocess.Popen", side_effect=AssertionError("unexpected command")
    ) as command:
        yield
        command.assert_not_called()


def test_exact_review() -> None:
    """Only the exact reviewed request may pass."""
    model = decode(EP)
    host, job = model.checks.ordered
    assert job.dependencies == (host.identifier,), "Dependency order lost"
    approval = HostApproval(model.application, REV, host)
    expected = PlannedChecks("episodic", REV, (host, job), (approval,))
    assert plan_checks(model, REV, (approval,)) == expected, "Approval not consumed"
    for stale in (
        dc.replace(approval, application="other"),
        dc.replace(approval, revision="b" * 40),
        *(
            dc.replace(approval, declaration=changed)
            for changed in (
                dc.replace(host, identifier="other"),
                dc.replace(host, entrypoint="other"),
                dc.replace(host, required=False),
            )
        ),
    ):
        result = plan_checks(model, REV, (stale,))
        assert isinstance(result, Failure), "Stale permission"
        assert result.exit == Exit.POLICY_REFUSAL, "Incorrect exit"


def _with_ordered_checks(model: Contract, ordered: tuple[Check, ...]) -> Contract:
    """Return a contract with directly supplied declaration order.

    Returns
    -------
    Contract
        The consumer contract with the requested typed checks.
    """
    return dc.replace(model, checks=dc.replace(model.checks, ordered=ordered))


def _assert_invalid_checks(result: PlannedChecks | Failure, reason: str) -> None:
    """Require a malformed direct-domain request to fail before planning."""
    assert isinstance(result, Failure), reason
    assert result.code == "INVALID_CHECKS", "Wrong malformed-contract result"


def _episodic_review() -> tuple[Contract, Check, Check, HostApproval]:
    """Return the golden fixture and exact review for its host check.

    Returns
    -------
    tuple[Contract, Check, Check, HostApproval]
        The fixture, host declaration, Job declaration, and matching approval.
    """
    model = decode(EP)
    host, job = model.checks.ordered
    approval = HostApproval(model.application, REV, host)
    return model, host, job, approval


def test_malformed_host_declaration_cannot_be_approved() -> None:
    """Reject an unsafe entrypoint even when approval matches its value."""
    model, host, _, approval = _episodic_review()
    malformed = dc.replace(host, entrypoint="run; shell")
    invalid_contract = _with_ordered_checks(model, (malformed, model.checks.ordered[1]))
    invalid_result = plan_checks(
        invalid_contract, REV, (dc.replace(approval, declaration=malformed),)
    )
    _assert_invalid_checks(invalid_result, "Malformed host declaration approved")


def test_mutable_job_image_cannot_hide_behind_host_approval() -> None:
    """Validate every declaration before returning the host request."""
    model, host, job, approval = _episodic_review()
    invalid_job = dc.replace(job, image="registry.example/app:mutable")
    contract = _with_ordered_checks(model, (host, invalid_job))
    invalid_job_result = plan_checks(contract, REV, (approval,))
    _assert_invalid_checks(invalid_job_result, "Mutable Job image accepted")
    pinned_job = dc.replace(
        job,
        image=("registry.example:5000/app@sha256:" + "a" * 64),
    )
    pinned_job_contract = _with_ordered_checks(model, (host, pinned_job))
    assert isinstance(
        plan_checks(pinned_job_contract, REV, (approval,)), PlannedChecks
    ), "Valid registry image rejected"


def test_direct_domain_order_cannot_bypass_review() -> None:
    """Reject a dependency inversion constructed without the schema decoder."""
    model, host, job, approval = _episodic_review()
    reordered_contract = _with_ordered_checks(model, (job, host))
    reordered_result = plan_checks(reordered_contract, REV, (approval,))
    _assert_invalid_checks(reordered_result, "Broken prerequisite order approved")


def test_report() -> None:
    """Keep the report operation and Secret reference inert."""
    model = decode(GH)
    result = plan_checks(model, REV)
    assert isinstance(result, PlannedChecks), "Missing plan"
    assert not result.approvals, "Unexpected host trust"
    (report,) = result.ordered
    assert report.identifier == "deterministic-report", "Wrong operation"
    assert report.secret_refs == ("GHILLIE_DATABASE_URL",), "Lost binding"
    assert isinstance(plan_checks(model, "main"), Failure), "Floating revision"


def test_job_secret_reference_must_be_declared() -> None:
    """Reject a job Secret name with no matching environment declaration."""
    declaration = b'secret_refs = ["GHILLIE_DATABASE_URL"]'
    undeclared = b'secret_refs = ["UNDECLARED_SECRET"]'
    with pytest.raises(ContractError) as error:
        decode(GH.replace(declaration, undeclared, 1))
    assert error.value.failure.field == (
        "/checks/declarations/deterministic-report/secret_refs/0"
    ), "Undeclared Secret reference accepted"


@hypothesis.strategies.composite
def _acyclic_graphs(draw: hypothesis.strategies.DrawFn) -> list[list[int]]:
    """Generate small DAGs where every edge points to an earlier node.

    Returns
    -------
    list[list[int]]
        A predecessor-index list for each generated node.
    """
    count = draw(st.integers(min_value=1, max_value=8))
    return [
        draw(st.lists(st.integers(min_value=0, max_value=index - 1), unique=True))
        if index
        else []
        for index in range(count)
    ]


@hypothesis.given(graph=_acyclic_graphs())
def test_dependency_graph_orders_every_prerequisite_first(
    graph: list[list[int]],
) -> None:
    """Every generated DAG orders each prerequisite before its dependent."""
    identifiers = [f"check-{index}" for index in range(len(graph))]
    rows = [
        "[checks]",
        "functional = [" + ", ".join(f'"{name}"' for name in identifiers) + "]",
    ]
    for index, dependencies in reversed(list(enumerate(graph))):
        name = identifiers[index]
        refs = ", ".join(f'"{identifiers[dep]}"' for dep in dependencies)
        rows.extend([
            f"[checks.declarations.{name}]",
            'category = "functional"',
            f"dependencies = [{refs}]",
            'executor = "job"',
            "deadline_seconds = 30",
            "required = true",
            'result_schema = "json-v1"',
            "artefacts = []",
            "secret_refs = []",
        ])
    contract = decode(EP.split(b"[checks]", 1)[0] + "\n".join(rows).encode())
    positions = {
        item.identifier: index for index, item in enumerate(contract.checks.ordered)
    }
    for dependent, prerequisites in enumerate(graph):
        for prerequisite in prerequisites:
            assert (
                positions[identifiers[prerequisite]] < positions[identifiers[dependent]]
            ), "Dependency order violated"
