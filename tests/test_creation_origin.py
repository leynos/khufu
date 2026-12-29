"""Refuse incomplete or ambiguous journal evidence without inferring ownership."""

import dataclasses as dc
import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters.creation_origin import Expected, matches_create
from khufu.domain import bootstrap as b
from tests.test_bootstrap import _ORIGIN, _SAMPLE, _request

_EXPECTED = Expected(
    uid=_SAMPLE.backend.uid,
    unit=f"khufu-job-{'a' * 64}-a1.service",
    invocation="a" * 32,
    executable="/usr/bin/podman",
    container=_SAMPLE.container,
)
_EVENT = {
    "PODMAN_TYPE": "container",
    "PODMAN_EVENT": "create",
    "PODMAN_ID": _EXPECTED.container,
    "_UID": str(_EXPECTED.uid),
    "_EXE": _EXPECTED.executable,
    "_SYSTEMD_USER_UNIT": _EXPECTED.unit,
    "_SYSTEMD_INVOCATION_ID": _EXPECTED.invocation,
    "_BOOT_ID": "b" * 32,
    "__CURSOR": "s=abc;i=123;b=def;m=456;t=789;x=abc",
    "__MONOTONIC_TIMESTAMP": "101",
    "__REALTIME_TIMESTAMP": "100001",
    "__SEQNUM": "99",
    "__SEQNUM_ID": "c" * 32,
}


def _line(event: object) -> bytes:
    """Encode the test projection as one terminated record.

    Returns
    -------
    bytes
        A single JSON line, including its final newline.
    """
    return json.dumps(event).encode() + b"\n"


_RECORD = _line(_EVENT)


def test_matching_event() -> None:
    """A matching event alone cannot establish prior absence."""
    assert matches_create(_RECORD, _EXPECTED, complete=True), "Refused exact event"
    prior = dc.replace(_ORIGIN, absent=False)
    with pytest.raises(b.TargetMismatchError):
        b.confirm_agreement(_request(), prior, _SAMPLE, _SAMPLE)


@pytest.mark.parametrize("field", tuple(_EVENT))
def test_exact_projection(field: str) -> None:
    """Even identical duplicate values and missing metadata are ambiguous."""
    partial = _EVENT.copy()
    value = partial.pop(field)
    duplicate = _RECORD[:-2] + b"," + _line({field: value})[1:]
    for raw in (_line(partial), duplicate, _line({**_EVENT, field: [value]})):
        assert not matches_create(raw, _EXPECTED, complete=True), f"Accepted {field}"


@pytest.mark.parametrize("field", tuple(_EVENT))
@given(
    value=st.one_of(
        st.none(),
        st.booleans(),
        st.integers(),
        st.text(max_size=48).map(lambda s: "\0" + s),
    )
)
def test_malformed_field(field: str, value: object) -> None:
    """Mutate each scalar independently even in the transport metadata."""
    _reject_replacement(field, value)


def _reject_replacement(field: str, value: object) -> None:
    """Vary exactly one projected value while holding the expectation fixed."""
    raw = _line({**_EVENT, field: value})
    assert not matches_create(raw, _EXPECTED, complete=True), f"Trusted {field}"


@pytest.mark.parametrize(
    ("field", "other"),
    [
        ("_UID", "1002"),
        ("_EXE", "/opt/bin/podman"),
        ("_SYSTEMD_USER_UNIT", _EXPECTED.unit.replace("a1.service", "a2.service")),
        ("_SYSTEMD_INVOCATION_ID", "f" * 32),
        ("PODMAN_ID", "d" * 64),
        ("PODMAN_EVENT", "start"),
        ("PODMAN_TYPE", "image"),
        ("__SEQNUM", str(2**64)),
        ("__REALTIME_TIMESTAMP", "1.5"),
        ("__MONOTONIC_TIMESTAMP", "-1"),
        ("__SEQNUM_ID", ""),
        ("_BOOT_ID", "0" * 32),
        ("__CURSOR", ""),
        ("MESSAGE", "forbidden"),
        ("PODMAN_NAME", "preview"),
        ("unknown", "extra"),
    ],
)
def test_mismatch(field: str, other: str) -> None:
    """The selected projection cannot change identity or include extra fields."""
    assert _EVENT.get(field) != other, "Mutation retained the original value"
    _reject_replacement(field, other)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("invocation", "0" * 32),
        ("invocation", "A" * 32),
        ("container", "a" * 12),
        ("container", "A" * 64),
        ("unit", ""),
        ("executable", "podman"),
        ("uid", 0),
    ],
)
def test_invalid_expectation(field: str, value: str | int) -> None:
    """Malformed inputs cannot authenticate themselves by equality."""
    keys = {
        "invocation": "_SYSTEMD_INVOCATION_ID",
        "container": "PODMAN_ID",
        "unit": "_SYSTEMD_USER_UNIT",
        "executable": "_EXE",
        "uid": "_UID",
    }
    expected = dc.replace(_EXPECTED, **{field: value})
    raw = _line({**_EVENT, keys[field]: str(value)})
    assert not matches_create(raw, expected, complete=True), "Invalid pair"


@pytest.mark.parametrize(
    "second", [_RECORD, _line({**_EVENT, "PODMAN_ID": "d" * 64}), b"{", b"\n"]
)
def test_extra_event(second: bytes) -> None:
    """A second create or truncated tail invalidates the entire window."""
    assert not matches_create(_RECORD + second, _EXPECTED, complete=True), (
        "Accepted tail"
    )


def test_incomplete_window() -> None:
    """Partial transport success cannot turn one plausible event into proof."""
    assert not matches_create(_RECORD, _EXPECTED, complete=False), (
        "Ignored reader failure"
    )
    for raw in (
        b"",
        b"\n",
        _RECORD[:-1],
        _RECORD[:-2] + b"\n",
        b"\xff\n",
        b"[" * 1400 + b"]" * 1400 + b"\n",
        b" " * 8192 + _RECORD,
    ):
        assert not matches_create(raw, _EXPECTED, complete=True), "Malformed window"


def test_byte_ceiling() -> None:
    """The entire window, including the final newline, counts towards the cap."""
    full = _RECORD.rjust(8192)
    assert matches_create(full, _EXPECTED, complete=True), "Refused exact limit"
    assert not matches_create(b" " + full, _EXPECTED, complete=True), "Read past cap"
