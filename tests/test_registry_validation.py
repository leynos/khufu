"""Protect registry preflight and example ownership against valid-looking edits.

Exercise the invariants in khufu.cli.descriptors and the khufu.cli.registry
preflight that rejects malformed leaves before allocating a parser. Also
check that well-formed examples retain their expected argument bindings.
"""

import dataclasses as dc
import string
import typing as typ
from unittest import mock

import pytest
from cyclopts import CycloptsError, UnknownCommandError
from hypothesis import example, given
from hypothesis import strategies as st

from khufu.cli import registry
from khufu.cli.descriptors import COMMANDS, VOCABULARY, validate
from khufu.cli.examples import aligned, matches

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.cli.descriptors import Command, Parameter

PLAN = next(item for item in COMMANDS if item.path == ("plan", "create"))


@pytest.mark.parametrize(
    ("change", "diagnostic"),
    [
        ({"examples": PLAN.examples[:1]}, r"Invalid command example.*plan.*create"),
        ({"expected": PLAN.expected[:1]}, r"Invalid command example.*plan.*create"),
        (
            {"parameters": (*PLAN.parameters, VOCABULARY["identifier"])},
            "Invalid parameter order",
        ),
        ({"effect": "read"}, "Invalid effect"),
        ({"submits": 1}, "Invalid submission"),
        ({"aliases": ("other",)}, "Forbidden command alias"),
        ({"path": ("doctor",)}, "Duplicate command"),
        ({"path": ("doctor", "get")}, "Duplicate command"),
    ],
)
def test_preflight(
    change: dict[str, object], diagnostic: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No root or subgroup may be allocated before all definitions pass."""
    unexpected_app = mock.Mock(side_effect=AssertionError("Premature registration"))
    monkeypatch.setattr(registry.cyclopts, "App", unexpected_app)
    with pytest.raises(ValueError, match=diagnostic):
        registry.build_app((COMMANDS[0], dc.replace(PLAN, **change)))
    unexpected_app.assert_not_called()


@pytest.mark.parametrize("change", ["contract", "missing", "extra", "type", "invalid"])
def test_example_drift(change: str) -> None:
    """Reject same-path drift, including True being numerically equal to one."""
    first, second = PLAN.examples
    replacements = {
        "contract": (*first[:-2], "contract", "--json"),
        "missing": first[:-1],
        "extra": (*first, "--no-input"),
        "invalid": (*first, "--unknown"),
    }
    broken = dc.replace(PLAN, examples=(replacements.get(change, first), second))
    if change == "type":
        expected, other = PLAN.expected
        altered = tuple((k, 1 if k == "json" else v) for k, v in expected)
        broken = dc.replace(PLAN, expected=(altered, other))
    with pytest.raises(
        ValueError, match=r"Invalid command example.*plan.*create"
    ) as error:
        registry.build_app((broken,))
    if change == "invalid":
        assert isinstance(error.value.__cause__, CycloptsError), "Missing parser cause"


_GET = next(item for item in COMMANDS if item.path == ("app", "get"))
_WORD = st.from_regex(r"[a-z]+(?:-[a-z]+)*", fullmatch=True)


def _assert_binding(changed: Command) -> None:
    """Verify a reordered descriptor still receives its original examples."""
    app = registry.build_app((changed,))
    for tokens in changed.examples:
        parsed = registry.parse_request(app, tokens)
        assert parsed.command is changed, "Valid parameter order rejected"


@given(st.permutations(_GET.parameters))
def test_positional_order(parameters: list[Parameter]) -> None:
    """A positional identifier must precede every keyword-only option."""
    changed = dc.replace(_GET, parameters=tuple(parameters))
    if parameters[0].name != "identifier":
        with pytest.raises(ValueError, match="Invalid parameter order"):
            registry.build_app((changed,))
    else:
        _assert_binding(changed)


@given(st.permutations(PLAN.parameters))
@example(list(reversed(PLAN.parameters)))
def test_keyword_order(parameters: list[Parameter]) -> None:
    """Required keyword-only parameters may follow optional keyword options."""
    changed = dc.replace(PLAN, parameters=tuple(parameters))
    _assert_binding(changed)


@given(st.lists(st.one_of(_WORD, st.text()), max_size=3))
@example(["local", "get"])
@example(["app", "local"])
@example(["a--b"])
def test_path_grammar(words: list[str]) -> None:
    """Compare path validation with a split-based ASCII grammar."""
    command = dc.replace(PLAN, path=tuple(words))
    pieces = [part for word in words for part in word.split("-")]
    letters = set(string.ascii_lowercase)
    valid = all(part and set(part) <= letters for part in pieces)
    if words[:1] == ["local"]:
        with pytest.raises(ValueError, match="Forbidden command alias"):
            validate(command)
    elif len(words) in {1, 2} and valid:
        validate(command)
    else:
        with pytest.raises(ValueError, match="Invalid command name"):
            validate(command)


@given(_WORD.filter(lambda word: word != "local"), _WORD)
def test_generated_collisions(group: str, word: str) -> None:
    """Distinguish a shared prefix from a leaf occupying its group."""
    leaf = dc.replace(PLAN, path=(group,))
    child = dc.replace(PLAN, path=(group, word))
    sibling = dc.replace(PLAN, path=(group, word + "-other"))
    registry._preflight((child, sibling))
    for commands in ((leaf, child), (child, leaf), (child, child)):
        with pytest.raises(ValueError, match="Duplicate command"):
            registry._preflight(commands)


@pytest.mark.parametrize(
    "argv",
    [
        "skill_path",
        "skillpath",
        "DOCTOR",
        "DOCTOR --help",
        "JOBS list",
        "jobs List",
        "plan cre-ate --app x --suite smoke",
    ],
)
def test_reject_folded_command(argv: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Cyclopts ignores case and separators; Khufu declares no such aliases."""
    with pytest.raises(UnknownCommandError):
        registry.parse_request(registry.build_app(), argv.split())
    assert capsys.readouterr() == ("", ""), "Rejection leaked diagnostics"


_APP = registry.build_app()


@given(st.data())
def test_only_declared_spellings(data: st.DataObject) -> None:
    """Changing one path word's case or separators must lose the command."""
    item = data.draw(st.sampled_from(COMMANDS))
    tokens = list(item.examples[0])
    position = data.draw(st.integers(0, len(item.path) - 1))
    word = tokens[position]
    cut = data.draw(st.integers(1, len(word)))
    mark = data.draw(st.sampled_from("-_"))
    folded = {word.upper(), word.title(), word[:cut] + mark + word[cut:]}
    folded |= {word.replace("-", ""), word.replace("-", "_")} - {word}
    assert registry.parse_request(_APP, tokens).command is item, "Declared path lost"
    for spelling in sorted(folded):
        tokens[position] = spelling
        with pytest.raises(UnknownCommandError):
            registry.parse_request(_APP, tokens)


def test_operand_may_resemble_command() -> None:
    """Exact matching stops at the leaf, so operands keep their spelling."""
    request = registry.parse_request(_APP, ["jobs", "get", "DOCTOR"])
    assert list(request.values.values()) == ["DOCTOR"], "Operand was rewritten"


@given(key=st.text(), flag=st.booleans())
def test_boolean_binding(key: str, *, flag: bool) -> None:
    """Reject numerically equal boolean and integer substitutions both ways."""
    number = int(flag)
    for actual, other in ((flag, number), (number, flag)):
        assert matches({key: actual}, ((key, actual),)), "Identical binding rejected"
        assert not matches({key: actual}, ((key, other),)), "Type drift accepted"


def test_alignment() -> None:
    """Require one expectation for each example and at least one pair."""
    assert not aligned((), ()), "Empty catalogue leaf"
    assert not aligned(PLAN.examples[:1], PLAN.expected), "Extra expectation"
    assert not aligned(PLAN.examples, PLAN.expected[:1]), "Missing expectation"
    assert aligned(PLAN.examples, PLAN.expected), "Valid examples refused"


def test_vocabulary_is_read_only() -> None:
    """A failed replacement leaves the catalogue and its validator in agreement."""
    original = VOCABULARY["json"]
    # Simulate a caller that disregards the static read-only contract.
    unsafe = typ.cast("cabc.MutableMapping[str, object]", VOCABULARY)
    with pytest.raises(TypeError):
        unsafe["json"] = dc.replace(original, flag="--replaced")
    assert VOCABULARY["json"] is original, "Replaced parameter"
    assert original in PLAN.parameters, "Catalogue lost its original definition"
