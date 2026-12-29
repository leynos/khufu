"""Exercise the fixed command catalogue without starting child processes."""

import inspect

import cuprum
import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters import commands as cmd
from tests.command_targets import conflict_with_target

TARGET = cmd.ClusterTarget("/private/config", "kind-preview")


def test_host_probes() -> None:
    """Host discovery has no user-controlled argument slots."""
    info = cmd.podman_info()
    version = cmd.kind_version()
    podman = ("podman", ("info", "--format", "json"))
    programs = {"podman", "kind", "kubectl", "helm"}
    assert (info.program, info.argv) == podman, "Podman info"
    assert (version.program, version.argv) == ("kind", ("version",)), "kind version"
    assert set(info.project.programs) == programs, "Unexpected program authority"
    with pytest.raises(cuprum.UnknownProgramError):
        cuprum.sh.make(cuprum.Program("sh"), catalogue=cmd._CATALOGUE)


@pytest.mark.parametrize(
    ("builder", "args"),
    [
        (cmd.kind_version, ()),
        (cmd.podman_info, ()),
        (cmd.namespace_query, (TARGET, "episodic")),
        (cmd.release_status, (TARGET, "reports", "ghillie")),
    ],
)
def test_no_arbitrary_arguments(builder: object, args: tuple[object, ...]) -> None:
    """No constructor may accept arbitrary verbs or extra flags."""
    assert callable(builder), "Expected a command builder"
    signature = inspect.signature(builder)
    signature.bind(*args)
    with pytest.raises(TypeError):
        signature.bind(*args, "delete")
    with pytest.raises(TypeError):
        signature.bind(*args, flags=["--all"])


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/",
        "relative",
        "/a/../b",
        "/a/..",
        "//a",
        "///a",
        "/a//b",
        "/./a",
        "/a/./b",
        "/a/.",
        "/a\0b",
        "/a/",
    ],
)
def test_invalid_config(path: str) -> None:
    """Refuse ambiguous paths before preparing a command."""
    with pytest.raises(ValueError, match="kubeconfig"):
        cmd.ClusterTarget(path, "kind-test")


@pytest.mark.parametrize("value", ["", " ", "--help", "a;b", "a/b", "a\n", "a" * 64])
def test_bad_names(value: str) -> None:
    """Check all caller-controlled name slots independently."""
    _reject_names(value)


def _reject_names(value: str) -> None:
    """Check both namespace positions and the release slot."""
    with pytest.raises(ValueError, match="namespace"):
        cmd.namespace_query(TARGET, value)
    with pytest.raises(ValueError, match="namespace"):
        cmd.release_status(TARGET, value, "ghillie")
    with pytest.raises(ValueError, match="release"):
        cmd.release_status(TARGET, "reports", value)


@pytest.mark.parametrize("context", [None, "", "--help", "a:b", "a b", "a\n", "$(id)"])
def test_bad_context(context: str) -> None:
    """Context selection must never admit a second flag."""
    with pytest.raises(ValueError, match="context"):
        cmd.ClusterTarget("/private/config", context)


@pytest.mark.parametrize("target", [None, "kind-example"])
def test_missing_target(target: cmd.ClusterTarget) -> None:
    """Untyped callers cannot select an implicit cluster."""
    with pytest.raises(TypeError, match="explicit cluster target"):
        cmd.namespace_query(target, "episodic")
    with pytest.raises(TypeError, match="explicit cluster target"):
        cmd.release_status(target, "reports", "ghillie")


def test_capacity_limits() -> None:
    """Helm reserves ten characters of the DNS label for derived names."""
    cmd.release_status(TARGET, "a" * 63, "b" * 53)
    with pytest.raises(ValueError, match="release"):
        cmd.release_status(TARGET, "reports", "b" * 54)


@given(
    name=st.from_regex("[a-z][a-z0-9]{0,40}", fullmatch=True),
    suffix=st.text(alphabet=st.characters(exclude_characters="/\0"), max_size=30),
)
def test_literal_arguments(name: str, suffix: str) -> None:
    """Generated shell punctuation remains literal and cannot change arity."""
    path = "/private/a b'\"$(echo x)`x`\n" + suffix
    target = cmd.ClusterTarget(path, "kind-" + name)
    namespace = cmd.namespace_query(target, name)
    status = cmd.release_status(target, name, "app")
    expected_namespace = (
        "kubectl",
        ("get", "namespace", name, "--kubeconfig", path, "--context", "kind-" + name),
    )
    expected_status = (
        "helm",
        (
            "status",
            "app",
            "--namespace",
            name,
            "--kubeconfig",
            path,
            "--kube-context",
            "kind-" + name,
        ),
    )
    assert (namespace.program, namespace.argv) == expected_namespace, "kubectl vector"
    assert (status.program, status.argv) == expected_status, "Incorrect Helm vector"


def test_episodic_release(monkeypatch: pytest.MonkeyPatch) -> None:
    """The preview uses episodic as both namespace and release."""
    target = conflict_with_target(monkeypatch, TARGET)
    status = cmd.release_status(target, "episodic", "episodic")
    expected = (
        "status",
        "episodic",
        "--namespace",
        "episodic",
        "--kubeconfig",
        "/private/config",
        "--kube-context",
        "kind-preview",
    )
    assert status.program == "helm", "Expected Helm"
    assert status.argv == expected, "Incorrect Episodic release vector"


def _reject_cluster_names(value: str) -> None:
    """Require each name slot to reject this value for the intended reason."""
    _reject_names(value)
    with pytest.raises(ValueError, match="context"):
        cmd.ClusterTarget("/private/config", value)


@given(st.text())
def test_option_prefix(text: str) -> None:
    """A leading dash is always invalid even with arbitrary Unicode suffixes."""
    _reject_cluster_names("-" + text)


@given(
    prefix=st.from_regex("[a-z]{1,16}", fullmatch=True),
    invalid=st.characters(min_codepoint=128),
    suffix=st.from_regex("[a-z]{1,16}", fullmatch=True),
)
def test_non_ascii_names(prefix: str, invalid: str, suffix: str) -> None:
    """A non-ASCII character inside an otherwise valid short name must fail."""
    _reject_cluster_names(prefix + invalid + suffix)
