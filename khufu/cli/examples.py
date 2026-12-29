"""Typed expectations for published command examples.

The example helper tokenizes an argument string and stores its independent
expected bindings in an Example. The khufu.cli.descriptors catalogue uses
aligned to check pair counts before registration. The generated registry
uses matches to compare parsed values and types with those bindings.
SMOKE_PLANS supplies the two consumer examples for plan creation.
"""

import dataclasses as dc
import shlex

type Bindings = tuple[tuple[str, str | int | bool], ...]


@dc.dataclass(frozen=True, slots=True)
class Example:
    """Pair literal argument tokens with their independent typed expectations."""

    argv: tuple[str, ...] = ()
    expected: Bindings = ()


def example(arguments: str, **values: str | int | bool) -> Example:
    """Tokenize the arguments without deriving expected values from them.

    Returns
    -------
    Example
        Immutable argument and binding records.

    Raises (from shlex.split)
    ------
    ValueError
        Quotation or escaping is incomplete in the catalogue text.
    """
    return Example(tuple(shlex.split(arguments)), tuple(values.items()))


def matches(actual: dict[str, str | int | bool], expected: Bindings) -> bool:
    """Compare bindings without treating True as 1.

    Returns
    -------
    bool
        True for exactly matching keys, types and values.
    """
    return actual == dict(expected) and all(
        type(actual[name]) is type(value) for name, value in expected
    )


def aligned(argv: tuple[tuple[str, ...], ...], bindings: tuple[Bindings, ...]) -> bool:
    """Check that each command has examples and equally many expectations.

    Returns
    -------
    bool
        True for one or more matching pairs.
    """
    return bool(argv) and len(argv) == len(bindings)


SMOKE_PLANS = (
    example(
        "--app ghillie --suite smoke --json",
        app="ghillie",
        suite="smoke",
        json=True,
    ),
    example(
        "--app episodic --suite smoke --json",
        app="episodic",
        suite="smoke",
        json=True,
    ),
)

JOB_ID = "job_" + "93bd" * 16
JOB_WAIT = example(
    f"{JOB_ID} --wait --wait-timeout 60s --json",
    identifier=JOB_ID,
    wait=True,
    wait_timeout="60s",
    json=True,
)
PRUNE = example(f"--job {JOB_ID}", job=JOB_ID)
_ENVIRONMENT = "env_" + "5c9a" * 16
JOB_LIST = example(
    f"--environment {_ENVIRONMENT} --json", environment=_ENVIRONMENT, json=True
)
