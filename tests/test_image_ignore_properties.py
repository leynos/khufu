"""Exercise image selection independently of filesystem enumeration.

The literal model compares directory components directly. It shares neither
the production regular expressions nor the reverse search for a winning rule.
"""

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from khufu.adapters import image_ignore

_NAME = st.text(alphabet="abc012_-", min_size=1, max_size=12)


@given(st.text())
@example("a")
@example("a/../b")
def test_text_rules(text: str) -> None:
    """Every Unicode input yields usable patterns or a bounded rejection."""
    try:
        compiled = image_ignore.patterns(text.encode())
    except ValueError as error:
        if error.args != ("Unsupported ignore rule",):
            pytest.fail("Unexpected rejection")
        return
    for _, pattern, matcher in compiled:
        assert pattern, "Accepted an empty rule"
        assert all(part not in {"", ".", ".."} for part in pattern.split("/")), (
            "Accepted an ambiguous component"
        )
        if matcher.fullmatch("a"):
            assert not image_ignore.include("a", [(False, pattern, matcher)]), (
                "Ignored a matching exclusion"
            )


@given(_NAME, _NAME, st.lists(st.booleans(), min_size=1, max_size=12))
def test_literal_order(parent: str, child: str, choices: list[bool]) -> None:
    """The last matching parent or child wins without matching a sibling."""
    path = f"{parent}/{child}"
    lines = []
    for index, allow in enumerate(choices):
        name = path if index % 2 else parent
        lines.append(("!" if allow else "") + name)
    compiled = image_ignore.patterns("\n".join(lines).encode())
    assert image_ignore.include(path, compiled) is choices[-1], "Wrong precedence"
    assert image_ignore.include(f"{path}/file", compiled) is choices[-1], (
        "Lost a containing directory rule"
    )
    assert image_ignore.include(f"{parent}x/{child}", compiled), "Sibling excluded"
    assert image_ignore.descend(parent, compiled) is any(choices[1::2]), (
        "Wrong exception traversal"
    )


@given(_NAME, _NAME, st.sampled_from(["//", "/../", "/./", "+", "\\"]))
def test_refuse_ambiguous(left: str, right: str, separator: str) -> None:
    """Reject unsupported spellings without leaking the selected name."""
    with pytest.raises(ValueError, match=r"^Unsupported ignore rule$"):
        image_ignore.patterns(f"{left}{separator}{right}".encode())
