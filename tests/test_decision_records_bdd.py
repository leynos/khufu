"""Behavioural binding for the foundational decision records."""

import pytest
from pytest_bdd import given, parsers, scenario, scenarios, then, when

import tests.decision_record_files as files
import tests.decision_records as dr
import tests.test_decision_record_rules as rule_tests
import tests.test_substrate_fitness as fitness


@pytest.mark.xfail(
    strict=True, reason="The four foundational ADRs land in EP-M2 to EP-M5"
)
@scenario(
    "features/decision_records.feature",
    "The four foundational ADRs are accepted and linked",
)
def test_the_four_foundational_adrs_are_accepted_and_linked() -> None:
    """Run the foundation scenario once every ADR has landed."""


scenarios("features/decision_records.feature")


@given("the decision records in the repository", target_fixture="records")
def given_the_decision_records() -> dict[str, str]:
    """Read the repository's decision records.

    Returns
    -------
    dict[str, str]
    """
    return files.read_records()


@when("the decision-record registry is validated", target_fixture="violations")
def when_the_registry_is_validated(
    records: dict[str, str],
) -> tuple[dr.Violation, ...]:
    """Validate the registry.

    Returns
    -------
    tuple[dr.Violation, ...]
    """
    return dr.registry_violations(records)


@then("ADRs 0001, 0002, 0003, and 0004 are accepted")
def then_the_foundational_adrs_are_accepted(records: dict[str, str]) -> None:
    """Assert every foundational record exists and is accepted."""
    foundational = tuple(files.FILES.values())
    missing = [name for name in foundational if name not in records]
    assert not missing, f"missing decision records: {missing}"
    rejected = [
        name
        for name in foundational
        if dr.record_status(records[name]) is not dr.Status.ACCEPTED
    ]
    assert not rejected, f"decision records not accepted: {rejected}"


@then("each of them is linked from the design document and the contents index")
def then_each_record_is_linked() -> None:
    """Assert every foundational record is linked from both indexes."""
    design_section = files.design_adr_section()
    contents = files.contents_index()
    missing = [
        f"adrs/{name} in {where}"
        for name in files.FILES.values()
        for where, text in (
            ("design §18", design_section),
            ("contents", contents),
        )
        if f"adrs/{name}" not in text
    ]
    assert not missing, f"missing links: {missing}"


@then("the registry reports no violations")
def then_the_registry_reports_no_violations(
    violations: tuple[dr.Violation, ...],
) -> None:
    """Assert the registry has no violations."""
    assert not violations, f"unexpected violations: {violations}"


@given(
    parsers.parse('a decision record "{file_name}" whose status is "{status}"'),
    target_fixture="records",
)
def given_a_record_with_status(file_name: str, status: str) -> dict[str, str]:
    """Build one record with the named status.

    Returns
    -------
    dict[str, str]
    """
    return {file_name: rule_tests.record_text(status=status)}


@given(
    parsers.parse('a decision record "{file_name}" titled "{title}"'),
    target_fixture="records",
)
def given_a_record_titled(file_name: str, title: str) -> dict[str, str]:
    """Build one record with the named title.

    Returns
    -------
    dict[str, str]
    """
    return {file_name: rule_tests.record_text(title=title)}


@then(parsers.parse('the registry reports the violation "{code}" for "{file_name}"'))
def then_a_violation_is_reported(
    violations: tuple[dr.Violation, ...], code: str, file_name: str
) -> None:
    """Assert the named record carries the named violation."""
    found = [
        item for item in violations if item.file_name == file_name and item.code == code
    ]
    assert found, f"expected {code} for {file_name}, got {violations}"


@given(
    parsers.parse('package metadata declaring the entry-point group "{group}"'),
    target_fixture="pyproject",
)
def given_package_metadata_with_a_group(group: str) -> dict[str, object]:
    """Build package metadata declaring the named group.

    Returns
    -------
    dict[str, object]
    """
    return {"project": {"entry-points": {group: {"plugin": "example:main"}}}}


@when("the substrate fitness rules are applied", target_fixture="violations")
def when_the_fitness_rules_are_applied(
    pyproject: dict[str, object],
) -> list[str]:
    """Apply the substrate fitness rules.

    Returns
    -------
    list[str]
    """
    return fitness.entry_point_violations(pyproject)


@then(parsers.parse('the rules report the violation "{code}"'))
def then_the_rules_report_a_violation(violations: list[str], code: str) -> None:
    """Assert the fitness rules report the named code."""
    assert code in violations, f"expected {code}, got {violations}"
