"""Refuse ambiguous or incomplete published examples."""

import typing as typ

import pytest

from tests.guide_examples import example

if typ.TYPE_CHECKING:
    from pathlib import Path

_MARK = "<!-- tested-example: sample -->\n"
_BLOCK = "```python\nvalue = 1\n```\n"


@pytest.mark.parametrize(
    "text",
    [
        _BLOCK,
        _MARK + "\n" + _BLOCK,
        _MARK.replace("sample", "") + _BLOCK,
        _MARK + "```python\nvalue = 1\n",
        (_MARK + _BLOCK) * 2,
        _MARK.replace("sample", "other") + _BLOCK,
        _MARK + _BLOCK.replace("python", "toml"),
        _MARK + _BLOCK + _BLOCK,
    ],
)
def test_invalid_example(tmp_path: Path, text: str) -> None:
    """Even a matching first block cannot excuse an invalid later one."""
    guide = tmp_path / "guide.md"
    guide.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=r"Missing|Unterminated"):
        example("sample", "python", guide)
