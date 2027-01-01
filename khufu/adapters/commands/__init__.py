"""Construct read-only infrastructure probes for Khufu's command adapter.

Callers choose operations, never arbitrary subcommands. The adapter retains
the resulting cuprum commands. No process runs during construction.
"""

import dataclasses as dc
import re
from pathlib import PurePosixPath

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
_CATALOGUE = cuprum.ProgramCatalogue(projects=(_PROJECT,))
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

    Parameters
    ----------
    kubeconfig : str
        Absolute POSIX path to a file, with one root and no ``.``, ``..`` or
        repeated separators. The path is not resolved or opened.
    context : str
        Context name that starts with a letter or digit, then uses only
        letters, digits, ``_``, ``.`` and ``-``.

    Raises
    ------
    ValueError
        The kubeconfig path or context is invalid.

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
        config = PurePosixPath(path)
        # pathlib folds dots and repeated separators but preserves a double root.
        requirements = (
            config.root == "/",
            str(config) == path,
            bool(config.name),
            ".." not in config.parts,
        )
        if not all(requirements):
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


def namespace_query(target: ClusterTarget, namespace: str) -> cuprum.SafeCmd:
    """Inspect one namespace on an explicit target.

    Parameters
    ----------
    target : ClusterTarget
        Validated kubeconfig path and context.
    namespace : str
        Lower-case DNS label of at most 63 characters.

    Returns
    -------
    cuprum.SafeCmd
        Fully targeted kubectl query.

    Notes
    -----
    Validation raises ``TypeError`` for a target that is not a
    ``ClusterTarget`` and ``ValueError`` for an invalid namespace.

    Examples
    --------
    >>> namespace_query(ClusterTarget("/cfg", "kind-test"), "episodic").argv[:3]
    ('get', 'namespace', 'episodic')
    """
    _check_query(target, namespace)
    return _kubectl(
        "get",
        "namespace",
        namespace,
        "--kubeconfig",
        target.kubeconfig,
        "--context",
        target.context,
    )


def release_status(
    target: ClusterTarget, namespace: str, release: str
) -> cuprum.SafeCmd:
    """Inspect one Helm release on an explicit target.

    Parameters
    ----------
    target : ClusterTarget
        Validated kubeconfig path and context.
    namespace : str
        Lower-case DNS label of at most 63 characters.
    release : str
        Lower-case DNS label of at most 53 characters.

    Returns
    -------
    cuprum.SafeCmd
        Namespaced Helm status query.

    Raises
    ------
    ValueError
        The release is invalid.

    Notes
    -----
    Validation also raises ``TypeError`` for a target that is not a
    ``ClusterTarget`` and ``ValueError`` for an invalid namespace.

    Examples
    --------
    >>> target = ClusterTarget("/cfg", "kind-test")
    >>> release_status(target, "reports", "ghillie").argv[:2]
    ('status', 'ghillie')
    """
    _check_query(target, namespace)
    if _invalid_text(release, _LABEL, _RELEASE_LIMIT):
        msg = "Invalid Helm release"
        raise ValueError(msg)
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
