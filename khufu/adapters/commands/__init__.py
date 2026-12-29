"""Construct read-only infrastructure probes for Khufu's command adapter.

Callers choose operations, never arbitrary subcommands. The adapter retains
the resulting cuprum commands. No process runs during construction.

commands.host reconstructs these fixed probes before launching a child.
"""

import dataclasses as dc
import re

import cuprum

_PODMAN = cuprum.Program("podman")
_KIND = cuprum.Program("kind")
_KUBECTL = cuprum.Program("kubectl")
_HELM = cuprum.Program("helm")
_PROJECT = cuprum.ProjectSettings(
    name="khufu",
    programs=(_PODMAN, _KIND, _KUBECTL, _HELM),
    documentation_locations=(),
    noise_rules=(),
)
_SYSTEMCTL = cuprum.Program("systemctl")
_LOGINCTL = cuprum.Program("loginctl")
_BUSCTL = cuprum.Program("busctl")
_JOURNAL = cuprum.Program("journalctl")
_RUN = cuprum.Program("systemd-run")
_SESSION = cuprum.ProjectSettings(
    name="khufu-session",
    programs=(_SYSTEMCTL, _LOGINCTL, _BUSCTL),
    documentation_locations=(),
    noise_rules=(),
)
_SUPERVISION = cuprum.ProjectSettings(
    name="khufu-supervision",
    programs=(_SYSTEMCTL, _RUN, _JOURNAL),
    documentation_locations=(),
    noise_rules=(),
)
_CATALOGUE = cuprum.ProgramCatalogue(projects=(_PROJECT, _SESSION))
_MANAGER = cuprum.ProgramCatalogue(projects=(_SUPERVISION,))
_session_systemctl = cuprum.sh.make(_SYSTEMCTL, catalogue=_CATALOGUE)
_systemctl = cuprum.sh.make(_SYSTEMCTL, catalogue=_MANAGER)
_loginctl = cuprum.sh.make(_LOGINCTL, catalogue=_CATALOGUE)
_busctl = cuprum.sh.make(_BUSCTL, catalogue=_CATALOGUE)
_journalctl = cuprum.sh.make(_JOURNAL, catalogue=_MANAGER)
_systemd_run = cuprum.sh.make(_RUN, catalogue=_MANAGER)
_podman = cuprum.sh.make(_PODMAN, catalogue=_CATALOGUE)
_kind = cuprum.sh.make(_KIND, catalogue=_CATALOGUE)
_kubectl = cuprum.sh.make(_KUBECTL, catalogue=_CATALOGUE)
_helm = cuprum.sh.make(_HELM, catalogue=_CATALOGUE)

_NAMESPACE_LIMIT = 63
_RELEASE_LIMIT = 53
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
_ABSOLUTE_PATH = re.compile(r"/[^\x00]*")
_CONTEXT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


@dc.dataclass(frozen=True, slots=True)
class ClusterTarget:
    """Explicit selection for a read probe, without an ownership claim.

    Examples
    --------
    >>> ClusterTarget("/private/config", "kind-preview").context
    'kind-preview'
    """

    kubeconfig: str
    context: str

    def __post_init__(self) -> None:
        """Check the lexical path and reject option-like context names.

        Raises
        ------
        ValueError
            The config path or context is invalid.
        """
        path = self.kubeconfig
        if _invalid_text(path, _ABSOLUTE_PATH):
            msg = "Expected an absolute kubeconfig file path"
            raise ValueError(msg)
        parts = path.split("/")[1:]
        if not {"", ".", ".."}.isdisjoint(parts):
            msg = "Invalid kubeconfig file path"
            raise ValueError(msg)
        if _invalid_text(self.context, _CONTEXT):
            msg = "Invalid cluster context"
            raise ValueError(msg)


def _invalid_text(
    name: str, pattern: re.Pattern[str], limit: int | None = None
) -> bool:
    """Check a lexical argument with an optional length limit.

    Returns
    -------
    bool
        True for non-string, oversized or malformed names.
    """
    if not isinstance(name, str):
        return True
    if limit is not None and len(name) > limit:
        return True
    return not pattern.fullmatch(name)


def _check_query(target: ClusterTarget, namespace: str) -> None:
    """Check the target and namespace even for untyped callers.

    Raises
    ------
    TypeError
        Missing explicit target.
    ValueError
        Invalid namespace.
    """
    if not isinstance(target, ClusterTarget):
        msg = "Expected an explicit cluster target"
        raise TypeError(msg)
    if _invalid_text(namespace, _LABEL, _NAMESPACE_LIMIT):
        msg = "Invalid namespace"
        raise ValueError(msg)


def podman_info() -> cuprum.SafeCmd:
    """Request structured engine information.

    Returns
    -------
    cuprum.SafeCmd
        Host discovery command.

    Examples
    --------
    >>> podman_info().argv
    ('info', '--format', 'json')
    """
    return _podman("info", "--format", "json")


def kind_version() -> cuprum.SafeCmd:
    """Request the installed kind version.

    Returns
    -------
    cuprum.SafeCmd
        Version query without provider selection.

    Examples
    --------
    >>> kind_version().argv
    ('version',)
    """
    return _kind("version")


def namespace_query(
    target: ClusterTarget, namespace: str, *, uid_only: bool = False
) -> cuprum.SafeCmd:
    """Inspect one namespace on an explicit target.

    Returns
    -------
    cuprum.SafeCmd
        Fully targeted kubectl query.

    Examples
    --------
    >>> namespace_query(ClusterTarget("/cfg", "kind-test"), "episodic").argv[:3]
    ('get', 'namespace', 'episodic')
    """
    _check_query(target, namespace)
    return _kubectl(
        *_namespace_args(
            target.kubeconfig, target.context, namespace, uid_only=uid_only
        )
    )


def _namespace_args(
    path: str, context: str, namespace: str, *, uid_only: bool
) -> tuple[str, ...]:
    """Format a checked client target or fixed node-local admin selection.

    Returns
    -------
    tuple[str,...]
        For example, UID reads request only the namespace metadata field.
    """
    projection = (
        ("--request-timeout=3s", "--output", "jsonpath={.metadata.uid}")
        if uid_only
        else ()
    )
    return (
        "get",
        "namespace",
        namespace,
        "--kubeconfig",
        path,
        "--context",
        context,
        *projection,
    )


def _check_release(target: ClusterTarget, namespace: str, release: str) -> None:
    """Check the shared Helm selectors, for example rejecting option-like names.

    Raises
    ------
    ValueError
        If the release name is invalid.
    """
    _check_query(target, namespace)
    if _invalid_text(release, _LABEL, _RELEASE_LIMIT):
        msg = "Invalid Helm release"
        raise ValueError(msg)


def release_status(
    target: ClusterTarget, namespace: str, release: str
) -> cuprum.SafeCmd:
    """Inspect one Helm release on an explicit target.

    Returns
    -------
    cuprum.SafeCmd
        Namespaced Helm status query.

    Examples
    --------
    >>> target = ClusterTarget("/cfg", "kind-test")
    >>> release_status(target, "reports", "ghillie").argv[:2]
    ('status', 'ghillie')
    """
    _check_release(target, namespace, release)
    return _helm(
        "status",
        release,
        "--namespace",
        namespace,
        "--kubeconfig",
        target.kubeconfig,
        "--kube-context",
        target.context,
    )


def probes(uid: int) -> tuple[cuprum.SafeCmd, ...]:
    """Build the complete host-only inspection set without selecting a cluster.

    Returns
    -------
    tuple[cuprum.SafeCmd, ...]
        Fixed commands for the tools and the invoking user's manager.

    Raises
    ------
    ValueError
        If the user identifier is not an unsigned integer.
    """
    if type(uid) is not int or uid < 0:
        msg = "Expected a numeric user identifier"
        raise ValueError(msg)
    return (
        _podman("--version"),
        kind_version(),
        _kubectl("version", "--client"),
        _helm("version", "--short"),
        _session_systemctl("--user", "show", "--property=SystemState"),
        _loginctl("show-user", str(uid), "-p", "Linger"),
        _busctl(
            "--system",
            "--auto-start=no",
            "get-property",
            "org.freedesktop.login1",
            "/org/freedesktop/login1",
            "org.freedesktop.login1.Manager",
            "UserStopDelayUSec",
        ),
    )
