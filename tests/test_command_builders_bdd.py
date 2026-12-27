"""Exercise the consumer-specific arguments with a conflicting host setting."""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from khufu.adapters import commands as cmd
from tests.command_targets import conflict_with_target

scenarios("features/command_builders.feature")


@given("a conflicting ambient kubeconfig", target_fixture="target")
def private_target(monkeypatch: pytest.MonkeyPatch) -> cmd.ClusterTarget:
    """Supply an explicit target alongside a different ambient path.

    Returns
    -------
    cmd.ClusterTarget
    """
    return conflict_with_target(
        monkeypatch, cmd.ClusterTarget("/private/preview", "kind-example")
    )


@when(
    parsers.parse("I build a {operation} query for {app} with the private target"),
    target_fixture="query",
)
def consumer_query(
    target: cmd.ClusterTarget, operation: str, app: str
) -> tuple[str, ...]:
    """Construct the consumer probe.

    Returns
    -------
    tuple[str, ...]
    """
    if operation == "namespace":
        return cmd.namespace_query(target, app).argv
    assert operation == "status", "Unexpected probe"
    return cmd.release_status(target, "reports", app).argv


@when("I request status with release name --help", target_fixture="release")
def option_injection() -> str:
    """Choose an option-like release.

    Returns
    -------
    str
    """
    return "--help"


@then("kubectl gets only the requested namespace and explicit target")
def check_namespace(query: tuple[str, ...]) -> None:
    """Check the entire Episodic argument vector."""
    prefix = ("get", "namespace", "episodic")
    expected = (
        *prefix,
        "--kubeconfig",
        "/private/preview",
        "--context",
        "kind-example",
    )
    assert query == expected, "Unexpected namespace query"


@then("Helm receives the release, namespace and explicit target")
def check_release(query: tuple[str, ...]) -> None:
    """Check the entire Ghillie argument vector."""
    prefix = ("status", "ghillie", "--namespace", "reports")
    expected = (
        *prefix,
        "--kubeconfig",
        "/private/preview",
        "--kube-context",
        "kind-example",
    )
    assert query == expected, "Unexpected status query"


@then("the builder rejects the release before producing a command")
def check_rejection(target: cmd.ClusterTarget, release: str) -> None:
    """Require the intended failure rather than a broken target."""
    with pytest.raises(ValueError, match="Invalid Helm release"):
        cmd.release_status(target, "reports", release)
