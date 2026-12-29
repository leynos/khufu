"""Generate host preferences and compare persistent edits with a dictionary.

The codec and application service run against independently generated inputs.
A fresh private directory isolates every example, including shrunk replays.
"""

import re
import string
import tempfile
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from khufu.adapters import profile_codec
from khufu.adapters.profiles import FileProfiles, _encode
from khufu.application.profiles import Profiles
from khufu.cli.profiles import _environment
from khufu.domain import profiles as model

_NAME = r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"
_RESERVED = ("sk-", "xoxb-", "xoxp-", "ghp-")
_VALID = st.from_regex(_NAME, fullmatch=True).filter(
    lambda name: len(name) <= 32 and not name.startswith(_RESERVED)
)
_LIMIT = 2**31 - 1
_SETTINGS = st.fixed_dictionaries(
    {},
    optional={
        **{key: st.integers(1, _LIMIT) for key in model.BUDGETS},
        "delivery": st.sampled_from(("file", "stdout")),
    },
)


@given(st.dictionaries(_VALID, _SETTINGS, max_size=5))
def test_round_trip(records: model.Records) -> None:
    """The encoded versioned document must retain every setting and name."""
    assert profile_codec.decode(_encode(records)) == records, "Profile codec lost data"


@given(st.one_of(st.text(), _VALID, st.from_regex(_NAME, fullmatch=True)))
@example("a" * 32)
@example("a" * 33)
@example("sk-local")
@example("ghp-local")
@example("xoxb-local")
@example("xoxp-local")
def test_name_grammar(name: str) -> None:
    """Check all grammar conditions together, including reserved prefixes."""
    valid = (
        len(name) <= 32 and not name.startswith(_RESERVED) and re.fullmatch(_NAME, name)
    )
    if valid:
        assert model.profile_name(name) == name, "Name spelling changed"
    else:
        with pytest.raises(model.InvalidProfileError):
            model.profile_name(name)


@given(st.sampled_from(model.BUDGETS), st.integers())
@example("cpu", 1)
@example("disk_mib", _LIMIT)
@example("deadline_seconds", _LIMIT + 1)
@example("memory_mib", 0)
def test_budget(key: str, amount: int) -> None:
    """Each positive signed 32-bit budget survives without coercion."""
    record = {key: amount}
    if 1 <= amount <= _LIMIT:
        assert model.settings(record) == record, "Changed valid budget"
    else:
        with pytest.raises(model.InvalidProfileError):
            model.settings(record)


@given(st.one_of(st.text(), st.text(alphabet=string.digits, max_size=12)))
@example("00000000001")
@example("+1")
@example("\u0661")
@example("0000000001")
def test_environment_number(raw: str) -> None:
    """Only one through ten ASCII digits reach subsequent budget validation."""
    env = {"KHUFU_CPU": raw}
    if re.fullmatch(r"[0-9]{1,10}", raw):
        assert _environment(env) == {"cpu": int(raw)}, "Incorrect ASCII number"
    else:
        with pytest.raises(model.InvalidProfileError):
            _environment(env)


type Step = tuple[str, str, int]
_STEP = st.tuples(
    st.sampled_from(("create", "update", "delete")),
    st.sampled_from(("episodic", "ghillie")),
    st.integers(1, _LIMIT),
)


def _edit(service: Profiles, step: Step) -> None:
    """Apply one generated operation to the profile service."""
    operation, name, value = step
    match operation:
        case "create":
            service.create(name, {"delivery": "file", "cpu": value})
        case "update":
            service.update(name, {"cpu": value})
        case "delete":
            service.delete(name)


def _snapshot(path: Path) -> bytes | None:
    """Read the exact bytes without requiring a previous successful edit.

    Returns
    -------
    bytes | None
        Existing bytes or absence on a new host.
    """
    return path.read_bytes() if path.exists() else None


def _refused(service: Profiles, step: Step, path: Path, error: type[Exception]) -> None:
    """Require the model's specific refusal and unchanged snapshot bytes."""
    before = _snapshot(path)
    with pytest.raises(error):
        _edit(service, step)
    assert _snapshot(path) == before, "Refusal changed snapshot"


def _transition(root: Path, records: model.Records, step: Step) -> None:
    """Compare one edit with its expected outcome, including byte preservation."""
    service = Profiles(FileProfiles(root))
    path = root / "khufu/profiles.json"
    operation, name, value = step
    if operation == "create" and name in records:
        _refused(service, step, path, model.ConflictError)
    elif operation != "create" and name not in records:
        _refused(service, step, path, model.MissingProfileError)
    else:
        _edit(service, step)
        if operation == "delete":
            del records[name]
        else:
            records.setdefault(name, {"delivery": "file"})["cpu"] = value
    assert FileProfiles(root).read() == records, "Reopened store diverged from model"


@given(st.lists(_STEP, min_size=1, max_size=8))
@example([
    ("delete", "episodic", 1),
    ("create", "episodic", 2),
    ("create", "ghillie", 3),
    ("update", "episodic", 4),
    ("create", "ghillie", 5),
    ("delete", "ghillie", 6),
    ("update", "ghillie", 7),
])
def test_profile_history(steps: list[Step]) -> None:
    """Reopen storage at each transition to catch lost updates and refusals."""
    with tempfile.TemporaryDirectory() as directory:
        records: model.Records = {}
        for step in steps:
            _transition(Path(directory), records, step)
