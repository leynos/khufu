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
from khufu.cli.checks import failure
from khufu.domain.checks import CheckRefusal, Reason
from khufu.schemas.contract import ContractError, decode
from khufu.schemas.envelope import Exit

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
def _refuse(consumer: Contract) -> PlannedChecks | CheckRefusal:
    """Exercise omission.

    Returns
    -------
    PlannedChecks | CheckRefusal
        The consumer witness.
    """
    return plan_checks(consumer, REV)


@then("planning identifies missing host trust for alembic-upgrade")
def _assert_refused(refusal: PlannedChecks | CheckRefusal) -> None:
    """Observe the specific policy error."""
    assert refusal == CheckRefusal(Reason.HOST_TRUST, "alembic-upgrade"), (
        "Wrong refusal"
    )


def test_diagnostic(snapshot: syrupy.SnapshotAssertion) -> None:
    """Preserve domain reason and adapter mapping independently."""
    refusal = plan_checks(decode(EP), REV)
    assert isinstance(refusal, CheckRefusal), "Implicit approval"
    diagnostic = failure(refusal)
    assert diagnostic.exit == Exit.POLICY_REFUSAL, "Wrong exit"
    assert diagnostic.code == "HOST_TRUST_REQUIRED", "Wrong reason"
    assert diagnostic.field == PREFIX + "entrypoint", "Wrong trust field"
    assert (
        (refusal.reason.name, refusal.identifier),
        (diagnostic.code, diagnostic.field.split("/")[1:]),
    ) == snapshot, "Unexpected diagnostic"


@pytest.fixture(autouse=True)
def _no_command() -> cabc.Iterator[None]:
    """Catch attempts to run a consumer process during planning."""
    with mock.patch(
        "subprocess.Popen", side_effect=AssertionError("unexpected command")
    ) as command:
        yield
        command.assert_not_called()


def test_exact_approval_match() -> None:
    """Match every declared field in caller-supplied host approval."""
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
        assert isinstance(result, CheckRefusal), "Stale permission"
        assert failure(result).exit == Exit.POLICY_REFUSAL, "Incorrect exit"


def _with_ordered_checks(model: Contract, ordered: tuple[Check, ...]) -> Contract:
    """Return a contract with directly supplied declaration order.

    Returns
    -------
    Contract
        The consumer contract with the requested typed checks.
    """
    return dc.replace(model, checks=dc.replace(model.checks, ordered=ordered))


def _assert_invalid_checks(result: PlannedChecks | CheckRefusal, reason: str) -> None:
    """Require a malformed direct-domain request to fail before planning."""
    assert isinstance(result, CheckRefusal), reason
    assert failure(result).code == "INVALID_CHECKS", "Wrong malformed-contract result"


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
    with pytest.raises(ValueError, match="Invalid application requirement"):
        _with_ordered_checks(model, (job, host))
    # A caller bypassing the frozen constructor still cannot obtain a plan.
    object.__setattr__(model.checks, "ordered", (job, host))
    result = plan_checks(model, REV, (approval,))
    _assert_invalid_checks(result, "Broken prerequisite order approved")


def test_report() -> None:
    """Keep the report operation and Secret reference inert."""
    model = decode(GH)
    result = plan_checks(model, REV)
    assert isinstance(result, PlannedChecks), "Missing plan"
    assert not result.approvals, "Unexpected host trust"
    (report,) = result.ordered
    assert report.identifier == "deterministic-report", "Wrong operation"
    assert report.secret_refs == ("GHILLIE_DATABASE_URL",), "Lost binding"
    invalid = plan_checks(model, "main")
    assert isinstance(invalid, CheckRefusal), "Floating revision"
    assert failure(invalid).code == "INVALID_REVISION", "Wrong revision error"
    malformed = plan_checks(model, REV, typ.cast("tuple[HostApproval,...]", (True,)))
    assert isinstance(malformed, CheckRefusal), "Boolean approval"
    assert failure(malformed).code == "INVALID_APPROVAL", "Wrong approval error"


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
    count = draw(st.integers(min_value=2, max_value=8))
    return [[], [0]] + [
        draw(st.lists(st.integers(min_value=0, max_value=index - 1), unique=True))
        for index in range(2, count)
    ]


def _document(graph: list[list[int]], identifiers: list[str]) -> bytes:
    """Encode the supplied graph in descending list and declaration order.

    Returns
    -------
    bytes
        A contract requiring reordering for every generated DAG.
    """
    rows = [
        "[checks]",
        "functional = ["
        + ", ".join(f'"{name}"' for name in reversed(identifiers))
        + "]",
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
    return EP.split(b"[checks]", 1)[0] + "\n".join(rows).encode()


@hypothesis.given(graph=_acyclic_graphs())
def test_dependency_graph_orders_every_prerequisite_first(
    graph: list[list[int]],
) -> None:
    """Every generated DAG orders each prerequisite before its dependent."""
    identifiers = [f"check-{index}" for index in range(len(graph))]
    contract = decode(_document(graph, identifiers))
    positions = {
        item.identifier: index for index, item in enumerate(contract.checks.ordered)
    }
    assert set(positions) == set(identifiers), "Missing declarations"
    for dependent, prerequisites in enumerate(graph):
        for prerequisite in prerequisites:
            assert (
                positions[identifiers[prerequisite]] < positions[identifiers[dependent]]
            ), "Dependency order violated"


@hypothesis.given(size=st.integers(min_value=1, max_value=12))
def test_cycle_reports_a_participating_edge(size: int) -> None:
    """Close each chain with a back edge and require a real cycle pointer."""
    names = [f"node-{index}" for index in range(size)]
    graph = [[(index - 1) % size] for index in range(size)]
    with pytest.raises(ContractError) as error:
        decode(_document(graph, names))
    assert error.value.failure.field in {
        f"/checks/declarations/{name}/dependencies/0" for name in names
    }, "Cycle did not report an offending edge"


def test_already_ordered_chain_with_independent_tail() -> None:
    """Do not promote the tail over a newly ready earlier reference."""
    model = decode(_document([[], [2], []], ["c", "b", "a"]))
    assert tuple(item.identifier for item in model.checks.ordered) == ("a", "b", "c"), (
        "Independent check displaced a ready prerequisite successor"
    )


def test_decoded_names_are_plannable() -> None:
    """Check ID limits do not constrain application or environment names."""
    data = GH.replace(
        b'application = "ghillie"', b'application = "' + b"x" * 129 + b'"'
    )
    model = decode(data.replace(b"GHILLIE_DATABASE_URL", b"_DATABASE_URL"))
    assert isinstance(plan_checks(model, REV), PlannedChecks), "Valid names rejected"


def test_incomplete_ingress_precedes_category_mismatch() -> None:
    """Chart validation must precede check declaration validation."""
    data = GH.replace(
        b"[chart.bindings]", b'[chart.bindings]\ningress_host = "ingress.host"'
    )
    with pytest.raises(ContractError) as error:
        decode(data.replace(b'category = "functional"', b'category = "fixtures"'))
    assert error.value.failure.field == "/chart/bindings/ingress_enabled", (
        "Lost ingress error"
    )


@pytest.mark.parametrize(
    "field", ["artefacts", "secret_refs", "functional", "dependencies"]
)
def test_direct_collection_bound(field: str) -> None:
    """Require a complete, otherwise valid model at and just beyond the cap."""
    for size in (128, 129):
        candidate = _bounded_contract(field, size)
        result = plan_checks(candidate, REV)
        if size == 128:
            assert isinstance(result, PlannedChecks), "Boundary rejected"
        else:
            _assert_invalid_checks(result, "Oversized collection accepted")


def _bounded_contract(field: str, size: int) -> Contract:
    """Construct a Ghillie variant with just one list at the requested size.

    Returns
    -------
    Contract
        A typed candidate for application validation.
    """
    model = decode(GH)
    (report,) = model.checks.ordered
    names = tuple(f"id-{index}" for index in range(size))
    match field:
        case "secret_refs":
            return _secret_contract(model, report, size)
        case "artefacts":
            return _with_ordered_checks(model, (dc.replace(report, artefacts=names),))
        case _:
            jobs = tuple(dc.replace(report, identifier=name) for name in names)
            groups = dc.replace(model.checks, functional=names, ordered=jobs)
            if field == "dependencies":
                final = dc.replace(report, dependencies=names)
                groups = dc.replace(
                    groups,
                    migrations=names[:2],
                    functional=(*names[2:], final.identifier),
                    ordered=(
                        *(dc.replace(job, category="migrations") for job in jobs[:2]),
                        *jobs[2:],
                        final,
                    ),
                )
            return dc.replace(model, checks=groups)


def _secret_contract(model: Contract, report: Check, size: int) -> Contract:
    """Supply a matching environment declaration for every reference.

    Returns
    -------
    Contract
        A report with the given number of Secret references.
    """
    refs = tuple(f"VAR_{index}" for index in range(size))
    variables = tuple(dc.replace(model.environment[0], name=ref) for ref in refs)
    return _with_ordered_checks(
        dc.replace(model, environment=variables),
        (dc.replace(report, secret_refs=refs),),
    )
