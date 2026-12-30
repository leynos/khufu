"""Exercise local friction notes through the shared command protocol."""

import base64
import io
import json
import os
import secrets
import socket
import stat
import sys
import typing as typ
from pathlib import Path

import pytest
import pytest_bdd as bdd
from hypothesis import given
from hypothesis import strategies as st

from khufu import console
from khufu.adapters.feedback import Notes
from khufu.application.feedback import LIMIT, compose, decode
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError
from khufu.schemas.envelope import Exit
from tests.submission_fixture import pending_job, snapshot

bdd.scenarios("features/feedback.feature")


@bdd.given("a note referring to a validation command", target_fixture="credential")
def credential_value() -> str:
    """Generate an ephemeral witness.

    Returns
    -------
    str
        A fresh value for one note.
    """
    return f"note+{secrets.token_urlsafe(16)}"


@bdd.when("feedback is stored and read again", target_fixture="record")
def stored(tmp_path: Path, credential: str) -> bytes:
    """Persist the note through the real file adapter.

    Returns
    -------
    bytes
        The protected record.
    """
    note = compose(
        f"ghillie report {credential}".encode(),
        {"command": "run create"},
        frozenset({"run create"}),
        (credential,),
    )
    store = Notes(tmp_path)
    identifier = store.add(note)
    return Notes(tmp_path).get(identifier)


@bdd.then("the note references the command without the known credential")
def check_record(record: bytes, credential: str) -> None:
    """Require the reference and harmless text as well as redaction."""
    assert credential.encode() not in record, "Credential persisted"
    fields = json.loads(record)
    assert fields["command"] == "run create", "Lost reference"
    assert fields["message"].startswith("ghillie report"), "Missing note"


@given(st.binary(min_size=16, max_size=32))
def test_known_encodings(value: bytes) -> None:
    """Omit a supplied credential and its base64 representation."""
    canary = value.hex()
    encoded = base64.b64encode(canary.encode())
    note = compose(b"episodic " + encoded, {}, frozenset(), (canary,))
    assert encoded not in note, "Encoded credential leaked"
    assert b"episodic" in note, "Ordinary message removed"


def _invoke(args: str, data: bytes = b"", *, status: Exit = Exit.SUCCESS) -> dict:
    """Capture a single protocol envelope.

    Returns
    -------
    dict
        The decoded machine result.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "argv", ["khufu", "feedback", *args.split(), "--json"])
        patch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(data)))
        stream = io.StringIO()
        patch.setattr(sys, "stdout" if status == Exit.SUCCESS else "stderr", stream)
        assert console.main() == status, "Unexpected shell exit"
        return json.loads(stream.getvalue())


@pytest.fixture
def local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Reject any network attempt.

    Returns
    -------
    Path
        Isolated state root.
    """

    def offline(*_args: object, **_kwargs: object) -> typ.Never:
        """Fail on any connection attempt.

        Raises
        ------
        AssertionError
            Network access would violate local feedback.
        """
        message = "Unexpected network attempt"
        raise AssertionError(message)

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setattr(socket.socket, "connect", offline)
    return Path(tmp_path, "khufu", "feedback")


def test_commands(local: Path) -> None:
    """Exercise pagination and lookup without creating a ledger."""
    assert _invoke("list")["result"]["items"] == [], "Unexpected notes"
    assert not list(local.parent.parent.iterdir()), "Read mutated state"
    job = "job_" + "1" * 64
    created = _invoke(f"create --job {job}", b"episodic https://invalid.example/path")
    identifier = created["result"]["id"]
    result = _invoke(f"get {identifier}")["result"]
    assert result["job"] == job, "Missing job"
    assert result["message"] == "episodic [redacted]", "Unsafe message"
    other = _invoke("create --command doctor", b"ghillie")["result"]["id"]
    first = _invoke("list --limit 1")
    last = _invoke(f"list --limit 1 --cursor {first['next_cursor']}")
    ids = first["result"]["items"] + last["result"]["items"]
    assert ids == sorted([identifier, other]), "Wrong page"
    assert not (local.parent / "ledger.db").exists(), "Touched job ledger"
    assert stat.S_IMODE((local / identifier).stat().st_mode) == 0o600, "Public file"


@pytest.mark.parametrize(
    ("args", "data"),
    [
        ("create", b" "),
        ("create", b"x" * (LIMIT + 1)),
        ("create", b"\xff"),
        ("create --job bad", b"note"),
        ("create --command bad", b"note"),
        ("get ../other", b""),
    ],
)
@pytest.mark.usefixtures("local")
def test_input(args: str, data: bytes) -> None:
    """Reject invalid references, traversal, encoding and oversize input."""
    reply = _invoke(args, data, status=Exit.INVALID_INPUT)
    assert reply["status"] == "error", "Expected an input diagnostic"


def test_storage(local: Path) -> None:
    """Reject unsafe storage without echoing its contents."""
    identifier = "feedback_" + "a" * 32
    _invoke(f"get {identifier}", status=Exit.MISSING_RESOURCE)
    created = _invoke("create", b"note")["result"]["id"]
    target = local / created
    target.write_bytes(b"bad")
    _invoke(f"get {created}", status=Exit.POLICY_REFUSAL)
    target.unlink()
    target.symlink_to(local.parent)
    _invoke(f"get {created}", status=Exit.POLICY_REFUSAL)


def test_collision(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Preserve the previous file if an identifier repeats."""
    store = Notes(tmp_path)
    monkeypatch.setattr(secrets, "token_hex", lambda _: "b" * 32)
    key = store.add(b"first")
    with pytest.raises(FileExistsError):
        store.add(b"second")
    assert store.get(key) == b"first", "Overwrote previous record"


def test_round_trip(tmp_path: Path) -> None:
    """Keep the injected credential test executable without BDD discovery."""
    canary = credential_value()
    record = stored(tmp_path, canary)
    check_record(record, canary)
    result = decode(record, frozenset({"run create"}))
    assert result == json.loads(record), "Changed record"


def test_ledger_unchanged(local: Path) -> None:
    """A reference to a real submitted job must not alter any stored row."""
    job = pending_job(local.parent)
    before = snapshot(local.parent)
    reference = "job_" + job.job.value.hex()
    key = _invoke(f"create --job {reference}", b"feedback")["result"]["id"]
    result = _invoke(f"get {key}")["result"]
    assert result["job"] == reference, "Lost job reference"
    assert snapshot(local.parent) == before, "Feedback modified the ledger"


def test_revalidation(local: Path) -> None:
    """Reject records needing additional redaction or containing excess fields."""
    key = _invoke("create", b"ordinary")["result"]["id"]
    path = local / key
    raw = path.read_bytes()
    path.write_bytes(raw.replace(b"ordinary", b"https://example.invalid"))
    _invoke(f"get {key}", status=Exit.POLICY_REFUSAL)
    path.write_bytes(raw + b" " * 32768)
    _invoke(f"get {key}", status=Exit.POLICY_REFUSAL)
    path.write_bytes(raw)
    local.joinpath("other").hardlink_to(path)
    _invoke(f"get {key}", status=Exit.POLICY_REFUSAL)


def test_parent_redirect(local: Path) -> None:
    """Do not initialize a store through a symlink."""
    external = local.parent.parent / "elsewhere"
    external.mkdir()
    local.parent.symlink_to(external)
    _invoke("create", b"redirect", status=Exit.POLICY_REFUSAL)
    assert not list(external.iterdir()), "Followed a redirected ancestor"


def test_redaction_expansion() -> None:
    """Do not store text if replacement pushes it beyond the response budget."""
    with pytest.raises(ValueError, match="Redacted note too large"):
        compose(b"x" * LIMIT, {}, frozenset(), ("x",))


def test_bad_storage_key(tmp_path: Path) -> None:
    """Refuse path traversal even without the CLI checks."""
    with pytest.raises(UnsafeStorageError):
        Notes(tmp_path).get("../file")


@pytest.mark.parametrize(
    ("error", "status"),
    [(IndeterminateWriteError, Exit.INDETERMINATE), (OSError, Exit.EXECUTION_FAILURE)],
)
@pytest.mark.usefixtures("local")
def test_storage_fault(
    error: type[OSError], status: Exit, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Distinguish uncertain publication from ordinary I/O failure."""

    def fail(_store: Notes, _data: bytes) -> typ.Never:
        """Raise the selected publication failure."""
        raise error

    monkeypatch.setattr(Notes, "add", fail)
    _invoke("create", b"note", status=status)


@pytest.mark.usefixtures("local")
def test_interactive_input(monkeypatch: pytest.MonkeyPatch) -> None:
    """A terminal must never wait for the user to type a note."""
    monkeypatch.setattr(sys, "argv", ["khufu", "feedback", "create"])
    stream = io.StringIO()
    monkeypatch.setattr(stream, "isatty", lambda: True)
    monkeypatch.setattr(sys, "stdin", stream)
    assert console.main() == Exit.INVALID_INPUT, "Accepted interactive note"


def test_changed_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Never display a different note swapped in after directory inspection."""
    store = Notes(tmp_path)
    name = store.add(b"original")
    replacement = tmp_path / "replacement"
    replacement.write_bytes(b"other")
    replacement.chmod(0o600)
    original = os.open

    def change(
        path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        """Switch only the selected entry while its descriptor is being opened.

        Returns
        -------
        int
            An opened descriptor referencing the replacement.
        """
        if path == name:
            replacement.replace(tmp_path / name)
        return original(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", change)
    with pytest.raises(UnsafeStorageError):
        store.get(name)
    assert (tmp_path / name).read_bytes() == b"other", "Race never happened"
