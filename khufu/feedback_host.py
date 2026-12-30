"""Bind local feedback operations to bounded stdin and private state."""

import sys
import typing as typ
from pathlib import Path

from khufu.adapters.feedback import Notes
from khufu.application import feedback
from khufu.application.ledger import ledger_directory
from khufu.cli.descriptors import COMMANDS
from khufu.cli.paging import NamePage
from khufu.domain.feedback import valid_id
from khufu.domain.ledger import Digest
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError
from khufu.schemas import envelope as wire

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.cli.registry import Request

_COMMANDS = frozenset(" ".join(item.path) for item in COMMANDS)
_INVALID = wire.Failure(
    wire.Exit.INVALID_INPUT, "INVALID_FEEDBACK", "Check the note and references."
)


def _operate(request: Request, store: Notes) -> wire.Success | wire.Failure | NamePage:
    """Resolve the generated request using only local note operations.

    Returns
    -------
    Success | Failure | NamePage
        For example, feedback list yields a revision-bound page of IDs.
    """
    match request.command.path[-1]:
        case "create":
            if sys.stdin.isatty():
                return _INVALID
            raw = sys.stdin.buffer.read(feedback.LIMIT + 1)
            note = feedback.compose(raw, request.values, _COMMANDS)
            identifier = store.add(note)
            return wire.Success({"id": identifier}, summary=identifier)
        case "get":
            identifier = str(request.values["identifier"])
            if not valid_id(identifier):
                return _INVALID
            data = store.get(identifier)
            record = feedback.decode(data, _COMMANDS)
            return wire.Success(
                {"id": identifier, **record}, summary=str(record["message"])
            )
        case _:
            names = store.names()
            revision = Digest.of("".join(names).encode()).value.hex()
            return NamePage(
                names, revision, metadata=wire.Success({}, summary="No feedback.")
            )


def handle(
    request: Request, env: cabc.Mapping[str, str]
) -> wire.Success | wire.Failure | NamePage:
    """Map private storage faults to fixed diagnostics without path data.

    Returns
    -------
    Success | Failure | NamePage
        A local result or a bounded refusal.
    """
    directory = ledger_directory(env, Path(env.get("HOME", ""))) / "feedback"
    try:
        return _operate(request, Notes(directory))
    except UnsafeStorageError:
        return wire.Failure(
            wire.Exit.POLICY_REFUSAL, "UNSAFE_FEEDBACK", "Unsafe local feedback."
        )
    except IndeterminateWriteError:
        return wire.Failure(
            wire.Exit.INDETERMINATE,
            "FEEDBACK_UNCERTAIN",
            "Check local feedback before retrying.",
        )
    except FileNotFoundError:
        return wire.Failure(
            wire.Exit.MISSING_RESOURCE, "FEEDBACK_NOT_FOUND", "Feedback not found."
        )
    except OSError:
        return wire.Failure(
            wire.Exit.EXECUTION_FAILURE, "FEEDBACK_FAILED", "Feedback operation failed."
        )
    except ValueError:
        return _INVALID
