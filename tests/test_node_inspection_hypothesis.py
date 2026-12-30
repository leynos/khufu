"""Generate repository names independently of Podman's projection parser."""

import hashlib
import json
import string
from unittest import mock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters.commands import node_inspection
from khufu.domain import environment
from tests import test_node_inspection as fixture

_WORD = st.text(string.ascii_lowercase + string.digits, min_size=1, max_size=5)
_LABEL = st.text(string.ascii_letters + string.digits, min_size=1, max_size=6)
_PORT = st.integers(1, 65535)
_COMPONENT = st.builds(
    "".join, st.tuples(_WORD, st.sampled_from([".", "_", "__", "-", "---"]), _WORD)
)
_PATH = st.lists(_WORD | _COMPONENT, min_size=1, max_size=4).map("/".join)


@st.composite
def _repository(draw: st.DrawFn) -> str:
    """Construct legal labels and paths without copying the validation pattern.

    Returns
    -------
    str
        Registry-qualified name with an explicit ASCII port.
    """
    host = "-".join(draw(st.lists(_LABEL, min_size=1, max_size=3)))
    domain = draw(_LABEL)
    return f"{host}.{domain}:{draw(_PORT)}/{draw(_PATH)}"


def _derive(name: str, tag: str) -> str:
    """Seal the generated candidate before asking the domain to validate it.

    Returns
    -------
    str
        The public pin computed from the isolated package bytes.
    """
    candidate = json.loads(environment._CANDIDATE)
    candidate["node"] = f"{name}{tag}@{fixture._DIGEST}"
    raw = json.dumps(candidate).encode()
    with mock.patch.multiple(
        environment, _CANDIDATE=raw, _DIGEST=hashlib.sha256(raw).hexdigest()
    ):
        return environment.candidate("episodic").repository_pin


@pytest.mark.parametrize("tag", ["", ":v1"])
def test_registry_port(tag: str) -> None:
    """A colon before the final slash belongs to the registry."""
    name = "registry:5000/node"
    assert _derive(name, tag) == f"{name}@{fixture._DIGEST}", "Lost registry port"


@given(_repository(), _WORD)
def test_preserve_components(name: str, tag: str) -> None:
    """A tag alone may disappear from the frozen reference."""
    expected = f"{name}@{fixture._DIGEST}"
    assert _derive(name, "") == expected, "Altered untagged name"
    assert _derive(name, ":" + tag) == expected, "Altered tagged name"


def _image(pins: list[str]) -> str:
    """Format the independently generated ordered list for the image command.

    Returns
    -------
    str
        One image projection.
    """
    return fixture._SECOND + json.dumps(pins) + "\n"


@given(st.lists(_repository(), min_size=1, max_size=4, unique=True), st.integers(0, 4))
def test_exact_membership(names: list[str], position: int) -> None:
    """Accept the exact pin in any position and reject omission or duplication."""
    digest = fixture._PIN.partition("@")[2]
    aliases = [f"{name}@{digest}" for name in names]
    pins = aliases.copy()
    pins.insert(position, fixture._PIN)
    with mock.patch.object(
        node_inspection, "_read", side_effect=[fixture._FIRST, _image(pins)]
    ):
        assert fixture._run().repository_pin == fixture._PIN, (
            "Position changed selection"
        )
    fixture._reject_image(_image(aliases))
    fixture._reject_image(_image([*pins, fixture._PIN]))
    fixture._reject_image(_image([*pins, aliases[0]]))


@given(_repository(), st.sampled_from(["..", "___", "-_", ".-", "_."]), _WORD)
def test_neighbour(name: str, separator: str, word: str) -> None:
    """One illegal separator makes a previously valid path ambiguous."""
    broken = f"{name}{separator}{word}@{fixture._DIGEST}"
    fixture._reject_image(_image([broken, fixture._PIN]))
    fixture._reject_image(_image([fixture._PIN, broken]))


def test_unsealed_candidate() -> None:
    """A changed reference cannot bypass the packaged digest check."""
    original = environment.candidate("ghillie")
    with mock.patch.object(environment, "_CANDIDATE", environment._CANDIDATE + b" "):
        with pytest.raises(ValueError, match="Candidate digest mismatch"):
            environment.candidate("ghillie")
        with pytest.raises(ValueError, match="Candidate digest mismatch"):
            _ = original.platform
