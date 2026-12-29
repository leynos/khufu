"""Compose private profile storage and translate its errors for console dispatch.

The profile service and read-only inventory projection share one environment
mapping. No filesystem operation occurs when constructing the service.
"""

import typing as typ
from pathlib import Path

from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles
from khufu.cli import profiles as commands
from khufu.cli.agent_context import Inventory
from khufu.cli.protocol import StorageFailure, StorageFault
from khufu.cli.registry import setting_pointer
from khufu.domain import profiles as model
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.cli.registry import Request
    from khufu.schemas.bounds import Page


def profile_root(env: cabc.Mapping[str, str]) -> Path:
    """Choose the configuration root before constructing the file adapter.

    Returns
    -------
    Path
        An absolute XDG root or the current user's .config directory.

    Raises
    ------
    UnsafeStorageError
        Neither an absolute XDG root nor an absolute home was provided.

    Examples
    --------
    >>> profile_root({"XDG_CONFIG_HOME": "/config"}) == Path("/config")
    True
    """
    root = Path(env.get("XDG_CONFIG_HOME", ""))
    if root.is_absolute():
        return root
    home = Path(env.get("HOME", ""))
    if not home.is_absolute():
        raise UnsafeStorageError
    return home / ".config"


def _service(env: cabc.Mapping[str, str]) -> Profiles:
    """Bind the host store at the composition boundary.

    Returns
    -------
    Profiles
        Profile operations rooted at the selected configuration directory.
    """
    return Profiles(FileProfiles(profile_root(env)))


def inventory(env: cabc.Mapping[str, str]) -> Inventory | Failure:
    """Supply only public names to the context projection.

    Returns
    -------
    Inventory | Failure
        Context or a fixed diagnostic when the inventory cannot be trusted.
    """
    try:
        return Inventory(profiles=_service(env).names())
    except (UnsafeStorageError, OSError) as exc:
        return StorageFailure(
            Exit.POLICY_REFUSAL,
            "CONTEXT_INVENTORY_UNAVAILABLE",
            "Cannot safely read inventory.",
            fault=_cause(exc),
        )


def _cause(error: UnsafeStorageError | OSError) -> StorageFault:
    """Distinguish local policy from filesystem errors without copying any data.

    Returns
    -------
    StorageFault
        A closed private classification.
    """
    return (
        StorageFault.UNSAFE
        if isinstance(error, UnsafeStorageError)
        else StorageFault.IO
    )


def profiles(request: Request, env: cabc.Mapping[str, str]) -> Success | Failure | Page:
    """Keep host errors out of the protocol, including private path names.

    Returns
    -------
    Success | Failure | Page
        A profile operation or fixed failure.
    """
    try:
        return commands.handle(request, _service(env), env)
    except model.InvalidProfileError as exc:
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_PROFILE",
            "Invalid profile input.",
            field=setting_pointer(exc.setting) or "/profile",
        )
    except model.MissingProfileError:
        return Failure(
            Exit.MISSING_RESOURCE,
            "PROFILE_MISSING",
            "Profile does not exist.",
            field="/profile",
        )
    except model.ConflictError:
        return Failure(
            Exit.CONFLICT, "PROFILE_EXISTS", "Profile already exists.", field="/profile"
        )
    except IndeterminateWriteError:
        return StorageFailure(
            Exit.INDETERMINATE,
            "PROFILE_UNCERTAIN",
            "Read the profile before retrying.",
            fault=StorageFault.UNCERTAIN,
        )
    except (UnsafeStorageError, OSError) as exc:
        return StorageFailure(
            Exit.POLICY_REFUSAL,
            "PROFILE_STORAGE",
            "Cannot safely access profiles.",
            fault=_cause(exc),
        )


def effective(request: Request, env: cabc.Mapping[str, str]) -> commands.Explanation:
    """Resolve job preferences lazily, for example after validating a job ID.

    Returns
    -------
    commands.Explanation
        The same profile selection used by the inspection command.
    """
    return commands.effective(request, _service(env), env)
