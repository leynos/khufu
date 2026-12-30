"""Constrain the exported representations and local filesystem boundary."""

import dataclasses as dc
import hashlib
import json
import os
import stat
import typing as typ
from pathlib import Path

import hypothesis as hyp
import hypothesis.strategies as st
import pytest
from pytest_bdd import given, scenarios, then, when

from khufu.adapters.report_file import publish
from khufu.application.reports import deliver
from khufu.domain.ledger import Digest
from khufu.domain.plans import freeze
from khufu.domain.reports import Report, Run
from khufu.domain.runs import Outcome
from khufu.schemas.envelope import Exit, Failure, Success
from tests.test_plan_digest import witness

if typ.TYPE_CHECKING:
    from syrupy import SnapshotAssertion

scenarios("features/reports.feature")


def _run(app: str) -> Run:
    """Supply synthetic worker timings alongside a real historical image.

    Returns
    -------
    Run
        A single blocked application operation.
    """
    return Run(
        plan=freeze(witness(app)).digest,
        environment=Digest.of(b"preview"),
        release="0.1.0",
        dependencies={"cuprum": "0.1.0"},
        started_ms=1000,
        finished_ms=1900,
        outcomes={"operation": Outcome.BLOCKED},
        exclusions=("failover",),
    )


@given("a validation report", target_fixture="report")
def sample_report() -> Report:
    """Use the Ghillie source receipt.

    Returns
    -------
    Report
        Evidence for a missing operation.
    """
    return Report(freeze(witness("ghillie")), _run("ghillie"))


@when("delivery selects an unknown scheme", target_fixture="reply")
def unsupported(report: Report) -> Success | Failure:
    """Exercise scheme selection before any writer is available.

    Returns
    -------
    Success | Failure
        The actual delivery response.
    """
    return deliver(report, "https:invalid", publish)


@then("the supported destinations are returned without writing")
def refused(reply: Success | Failure) -> None:
    """Only supported schemes should be advertised."""
    assert isinstance(reply, Failure), "Unsupported destination accepted"
    assert reply.exit is Exit.INVALID_INPUT, "Wrong exit"
    assert reply.allowed == ("stdout", "file"), "Unexpected schemes"


@when("both representations are rendered", target_fixture="outputs")
def render(report: Report) -> tuple[bytes, bytes]:
    """Collect both encodings from the same observation.

    Returns
    -------
    tuple[bytes, bytes]
        Canonical JSON and JUnit.
    """
    return report.canonical, report.junit()


@then("the blocked check is an error in JUnit and blocked in JSON")
def distinguish(outputs: tuple[bytes, bytes]) -> None:
    """Keep unavailable operations separate from JUnit skips."""
    record, xml = outputs
    assert json.loads(record)["checks"] == {"operation": "blocked"}, "Lost status"
    assert b'<error type="blocked"' in xml, "Missing error"
    assert b"<skipped" not in xml, "Blocked check skipped"


@when("the destination is a symbolic link", target_fixture="redirect")
def redirected(tmp_path: Path, report: Report) -> tuple[Path, Success | Failure]:
    """Export against an existing redirect.

    Returns
    -------
    tuple[Path, Success | Failure]
        The protected target and actual reply.
    """
    target = Path(tmp_path) / "original"
    target.write_bytes(b"untouched")
    link = tmp_path / "result"
    link.symlink_to(target)
    return target, deliver(report, f"file:{link}", publish)


@then("the original target is untouched")
def untouched(redirect: tuple[Path, Success | Failure]) -> None:
    """Verify refusal as well as unchanged target bytes."""
    target, reply = redirect
    assert isinstance(reply, Failure), "Link accepted"
    assert target.read_bytes() == b"untouched", "Target changed"


@pytest.mark.parametrize("app", ["episodic", "ghillie"])
def test_source_projection(app: str, tmp_path: Path) -> None:
    """Bind the output to the source and verify the actual installed file."""
    inputs = witness(app)
    report = Report(freeze(inputs), _run(app))
    reply = deliver(report, "stdout", publish)
    assert isinstance(reply, Success), "Missing stdout result"
    record = reply.result
    assert record["application"] == app, "Wrong application"
    assert record["revision"] == inputs.revision, "Wrong source revision"
    assert record["image"] == inputs.image_record(), "Wrong image"
    lock = inputs.compatibility.lock.value.hex()
    assert record["platform_lock"] == lock, "Wrong lock"
    assert record["duration_ms"] == 900, "Wrong timing"
    assert record["release"] == "0.1.0", "Missing Khufu release"
    assert record["overlays"] == list(inputs.overlays), "Missing values digests"
    assert record["exclusions"] == ["failover"], "Missing coverage limit"
    assert inputs.bindings[0].secret.encode() not in report.canonical, "Leaked binding"
    path = tmp_path / "result"
    written = deliver(report, f"file:{path}", publish)
    assert isinstance(written, Success), "Export failed"
    assert path.read_bytes() == report.canonical, "Wrong bytes"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600, "Public export"
    digest = hashlib.sha256(report.canonical).hexdigest()
    assert written.result["sha256"] == digest, "Wrong digest"


@pytest.mark.parametrize("fault", ["plan", "missing", "extra"])
def test_plan_binding(fault: str) -> None:
    """Reject missing results, unrelated receipts and stale plans."""
    run = _run("episodic")
    match fault:
        case "plan":
            run = dc.replace(run, plan=Digest.of(b"stale"))
        case "missing":
            run = dc.replace(run, outcomes={})
        case _:
            run = dc.replace(run, outcomes={**run.outcomes, "extra": Outcome.PASSED})
    with pytest.raises(ValueError, match="report"):
        Report(freeze(witness()), run)


@hyp.given(st.permutations([("cuprum", "0.1.0"), ("cyclopts", "4.25.2")]))
def test_order(items: list[tuple[str, str]]) -> None:
    """Dependency insertion order must not affect canonical report bytes."""
    run = dc.replace(_run("ghillie"), dependencies=dict(items))
    reverse = dc.replace(run, dependencies=dict(reversed(items)))
    plan = freeze(witness("ghillie"))
    assert Report(plan, run).canonical == Report(plan, reverse).canonical, "Order drift"


def test_ancestor(tmp_path: Path) -> None:
    """A redirected ancestor must fail even above a safe private leaf."""
    real = tmp_path / "real"
    leaf = real / "private"
    leaf.mkdir(mode=0o700, parents=True)
    alias = tmp_path / "alias"
    alias.symlink_to(real)
    result = deliver(sample_report(), f"file:{alias}/private/result", publish)
    assert isinstance(result, Failure), "Ancestor redirect accepted"
    assert not list(leaf.iterdir()), "Wrote through redirect"


def test_rename_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Before publication the old file survives and no staging file remains."""
    path = tmp_path / "result"
    path.write_bytes(b"old")
    path.chmod(0o600)
    calls = []

    def fail(*args: object, **kwargs: object) -> typ.Never:
        """Simulate a failed publication.

        Raises
        ------
        OSError
            Always, after recording the call.
        """
        calls.append((args, kwargs))
        raise OSError

    monkeypatch.setattr(os, "replace", fail)
    reply = deliver(sample_report(), f"file:{path}", publish)
    assert isinstance(reply, Failure), "Claimed success"
    assert len(calls) == 1, "Never attempted publication"
    assert path.read_bytes() == b"old", "Lost original"
    assert list(tmp_path.iterdir()) == [path], "Leaked temporary file"


def test_receipt_formats(tmp_path: Path, snapshot: SnapshotAssertion) -> None:
    """Check all categories including skipped and unrequested checks."""
    inputs = witness()
    choices = tuple(
        dc.replace(inputs.checks[0], identifier=status.value) for status in Outcome
    )
    plan = freeze(dc.replace(inputs, checks=choices))
    run = dc.replace(
        _run("episodic"),
        plan=plan.digest,
        outcomes={status.value: status for status in Outcome},
    )
    report = Report(plan, run)
    path = tmp_path / "report.xml"
    written = deliver(report, f"file:{path}", publish)
    assert isinstance(written, Success), "XML export refused"
    assert written.result["bytes"] == len(report.junit()), "Wrong length"
    assert path.read_bytes() == report.junit(), "Wrong encoding"
    counts = b'tests="5" errors="1" failures="1" skipped="2"'
    assert counts in report.junit(), "Wrong category counts"
    assert b'<testcase name="passed"></testcase>' in report.junit(), "False failure"
    assert report.junit().decode() == snapshot, "Unexpected JUnit structure"


def test_invalid_directory(tmp_path: Path) -> None:
    """Do not publish to a directory readable by another account."""
    exposed = tmp_path / "exposed"
    exposed.mkdir()
    exposed.chmod(0o750)
    result = deliver(sample_report(), f"file:{exposed}/result", publish)
    assert isinstance(result, Failure), "Public directory accepted"
    assert not list(exposed.iterdir()), "Published a public report"


def test_late_redirect(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the name itself when it changes after the initial check."""
    target = tmp_path / "target"
    target.write_bytes(b"untouched")
    path = tmp_path / "result"
    original = os.replace

    def redirect(src: str, dst: str, *, src_dir_fd: int, dst_dir_fd: int) -> None:
        """Insert a link just before publication."""
        path.symlink_to(target)
        original(src, dst, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)

    monkeypatch.setattr(os, "replace", redirect)
    report = sample_report()
    reply = deliver(report, f"file:{path}", publish)
    assert isinstance(reply, Success), "Replacement failed"
    assert target.read_bytes() == b"untouched", "Followed a redirect"
    assert path.read_bytes() == report.canonical, "Missing published bytes"
    assert stat.S_ISREG(path.lstat().st_mode), "Destination remained a link"


def test_export_mode(tmp_path: Path) -> None:
    """Preserve private owner access even under a restrictive umask."""
    path = tmp_path / "report"
    previous = os.umask(0o777)
    try:
        result = deliver(sample_report(), f"file:{path}", publish)
    finally:
        os.umask(previous)
    assert isinstance(result, Success), "Private export refused"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600, "Wrong permissions"


@pytest.mark.parametrize(
    "destination", ["file:", "file:.", "file:../path", "file:a\x00b"]
)
def test_invalid_destination(destination: str) -> None:
    """Reject untrusted path spellings before publication."""
    reply = deliver(sample_report(), destination, publish)
    assert isinstance(reply, Failure), "Invalid export accepted"


def test_durability_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Report uncertainty if the directory fails to sync after replacement."""
    path = tmp_path / "report"
    original = os.fsync

    def sync(fd: int) -> None:
        """Fail on directory sync only.

        Raises
        ------
        OSError
            Simulate unavailable directory durability.
        """
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError
        original(fd)

    monkeypatch.setattr(os, "fsync", sync)
    report = sample_report()
    result = deliver(report, f"file:{path}", publish)
    assert isinstance(result, Failure), "Claimed durable delivery"
    assert result.exit is Exit.INDETERMINATE, "Unclear retry policy"
    assert path.read_bytes() == report.canonical, "Missing visible file"


def test_oversize() -> None:
    """Separate the smaller response budget from the artefact budget."""
    plan = freeze(witness())
    run = _run("episodic")
    many = {f"library-{index}": "1.0" for index in range(5000)}
    report = Report(plan, dc.replace(run, dependencies=many))
    assert isinstance(deliver(report, "stdout", publish), Failure), "Unbounded response"
    huge = {f"library-{index}": "1.0" for index in range(60000)}
    with pytest.raises(ValueError, match="Oversized report"):
        Report(plan, dc.replace(run, dependencies=huge))


def test_nonregular_file(tmp_path: Path) -> None:
    """Never replace a directory, even with owner-only permissions."""
    target = tmp_path / "subdirectory"
    target.mkdir(mode=0o600)
    result = deliver(sample_report(), f"file:{target}", publish)
    assert isinstance(result, Failure), "Directory accepted"
    assert target.is_dir(), "Replaced directory"
