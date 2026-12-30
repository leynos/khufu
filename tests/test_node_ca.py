"""Check public CA agreement independently of route and client authentication."""

import asyncio
import base64
import os
import ssl
from pathlib import Path
from unittest import mock

import pytest
from cmd_mox import CmdMox
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters import client_document, private_kubeconfig, trust_anchor
from khufu.adapters.commands import ClusterTarget, node_inspection
from khufu.domain import environment
from khufu.domain.bootstrap import TargetMismatchError
from khufu.schemas.envelope import Exit, Failure
from tests import test_node_inspection as node
from tests import test_node_route as route
from tests.test_client_document import document

_FIXTURES = Path(__file__).parent / "fixtures" / "node_ca"
_FIRST = (_FIXTURES / "first.pem").read_bytes()
_SECOND = (_FIXTURES / "second.pem").read_bytes()
_LEAF = (_FIXTURES / "leaf.pem").read_bytes()
_DER = ssl.PEM_cert_to_DER_cert(_FIRST.decode())
_DIGEST = "6623c940e9ab73c70b2c03c3c1f7480e8e784a8287bb99426d69e945162c1da4"
_PROBES = (node._FIRST, node._IMAGE, route._ROUTE)


def _client(context: str, certificate: bytes) -> bytes:
    """Embed the public test certificate without persisting keys.

    Returns
    -------
    bytes
        Inert client document.
    """
    return document(context).replace(b"Y2E=", base64.b64encode(certificate))


def _target(root: Path, name: str = "episodic") -> ClusterTarget:
    """Publish a valid reader control.

    Returns
    -------
    ClusterTarget
        The actual owner-only target.
    """
    target = ClusterTarget(str(root / name / "kubeconfig"), f"kind-{name}")
    result = private_kubeconfig.publish(target, _client(target.context, _FIRST))
    assert result is None, "Missing control"
    return target


def _inspect(target: ClusterTarget, name: str = "episodic") -> str | Failure:
    """Inspect one attributed node.

    Returns
    -------
    str | Failure
        Only the digest or a selector failure.
    """
    return asyncio.run(
        node_inspection.inspect_ca(
            environment.candidate(name), node._ORIGIN, target, {}
        )
    )


@pytest.mark.parametrize(
    ("name", "diagnostic"), [("episodic", ""), ("ghillie", ""), ("episodic", "foreign")]
)
def test_command(
    tmp_path: Path, name: str, diagnostic: str, capfd: pytest.CaptureFixture[str]
) -> None:
    """Check the only permitted public read, including the final stderr guard."""
    selected = _target(tmp_path, name)
    replies = iter([
        *((probe, "", 0) for probe in _PROBES),
        (_FIRST.decode(), diagnostic, 0),
    ])
    with (
        mock.patch.dict(
            os.environ, {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}, clear=True
        ),
        mock.patch.object(node_inspection, "identities", return_value=()) as tools,
        mock.patch.object(
            node_inspection, "current_worker", return_value=node._worker()
        ) as workers,
        CmdMox() as mox,
    ):
        podman = mox.mock("podman").times(4).runs(lambda _: next(replies))
        mox.replay()
        if diagnostic:
            with pytest.raises(TargetMismatchError) as caught:
                _inspect(selected, name)
            assert str(caught.value.__cause__) == "stderr", "Wrong refusal reason"
        else:
            assert _inspect(selected, name) == _DIGEST, "Wrong DER fingerprint"
    assert tools.call_count == workers.call_count == 4, "Skipped worker checks"
    calls = [tuple(event.args) for event in podman.invocations]
    assert [args[1] for args in calls] == ["container", "image", "container", "exec"], (
        "Wrong order"
    )
    assert calls[-1] == (
        "--remote=false",
        "exec",
        node._CONTAINER,
        "cat",
        "/etc/kubernetes/pki/ca.crt",
    ), "Unexpected public read"
    output = repr(capfd.readouterr())
    assert all(
        value not in output for value in ("foreign", "BEGIN CERTIFICATE", "Y2VydA==")
    ), "Private output leaked"


@pytest.mark.parametrize(
    "bad",
    [
        _LEAF,
        b"foreign",
        _FIRST + _SECOND,
        _FIRST + b"extra",
        _FIRST[:-1],
        _FIRST.replace(b"\n", b"\r\n"),
        _FIRST.replace(b"END", b"STOP"),
        b"x" * 16385,
        ssl.DER_cert_to_PEM_cert(_DER + b"x").encode(),
        ssl.DER_cert_to_PEM_cert(b"\x30\x83\x00" + _DER[2:]).encode(),
        ssl.DER_cert_to_PEM_cert(_DER[:-1]).encode(),
        ssl.DER_cert_to_PEM_cert(b"junk").encode(),
        _FIRST.replace(b"\n-----END", b"===\n-----END"),
    ],
    ids=[
        "leaf",
        "garbage",
        "bundle",
        "extra",
        "truncated",
        "crlf",
        "framing",
        "overflow",
        "der-extra",
        "der-long-form",
        "der-short",
        "invalid-der",
        "padding",
    ],
)
def test_invalid_client(tmp_path: Path, bad: bytes) -> None:
    """Do not reuse previous trust or accept equality of invalid material."""
    selected = _target(tmp_path)
    path = Path(selected.kubeconfig)
    with mock.patch.object(
        node_inspection,
        "_read",
        side_effect=[*_PROBES, _FIRST.decode(), *_PROBES, bad.decode()],
    ) as read:
        assert _inspect(selected) == _DIGEST, "Missing control"
        data = _client(selected.context, bad)
        path.write_bytes(data)
        result = _inspect(selected)
    assert read.await_count == 4, "Inspected node after malformed client"
    assert isinstance(result, Failure), "Invalid client accepted"
    assert (result.exit, result.code) == (Exit.POLICY_REFUSAL, "UNSAFE_TARGET"), (
        "Wrong error"
    )
    assert "foreign" not in repr(result), "Leaked client data"
    assert path.read_bytes() == data, "Changed private file"


@pytest.mark.parametrize(
    "changed",
    [
        _SECOND.decode(),
        _LEAF.decode(),
        "foreign",
        TimeoutError("foreign"),
        OSError("foreign"),
    ],
    ids=["other", "leaf", "garbage", "timeout", "io"],
)
def test_repeated(tmp_path: Path, changed: str | Exception) -> None:
    """A second call must observe the node again and discard raw diagnostics."""
    selected = _target(tmp_path)
    with mock.patch.object(
        node_inspection,
        "_read",
        side_effect=[*_PROBES, _FIRST.decode(), *_PROBES, changed],
    ) as read:
        assert _inspect(selected) == _DIGEST, "Initial observation missing"
        with pytest.raises(TargetMismatchError) as caught:
            _inspect(selected)
    assert read.await_count == 8, "Cached CA observation"
    assert "foreign" not in str(caught.value), "Private input leaked"
    assert caught.value.__context__ is None, "Nested exception retained"


def test_replacement(tmp_path: Path) -> None:
    """Do not reopen the file to retrieve the certificate after selection."""
    selected = _target(tmp_path)
    path = Path(selected.kubeconfig)
    replacement = path.with_name("replacement")
    replacement.write_bytes(_client(selected.context, _SECOND))
    replacement.chmod(0o600)
    original = client_document.require_endpoint

    def replace(server: str) -> None:
        """Replace the pathname as soon as the first endpoint is validated."""
        if replacement.exists():
            replacement.replace(path)
        original(server)

    with (
        mock.patch.object(client_document, "require_endpoint", side_effect=replace),
        mock.patch.object(
            node_inspection, "_read", side_effect=[*_PROBES, _FIRST.decode()]
        ),
    ):
        assert _inspect(selected) == _DIGEST, "Client evidence crossed files"
    assert path.read_bytes() == _client(selected.context, _SECOND), "Swap not exercised"


def test_preconditions(tmp_path: Path) -> None:
    """No executable before selection and no public read after route mismatch."""
    selected = _target(tmp_path)
    stale = route._ROUTE.replace("39121", "39122")
    with mock.patch.object(
        node_inspection,
        "_read",
        side_effect=[node._FIRST, node._IMAGE, stale, _FIRST.decode()],
    ) as read:
        result = _inspect(selected, "ghillie")
        assert isinstance(result, Failure), "Wrong context used"
        read.assert_not_awaited()
        with pytest.raises(TargetMismatchError):
            _inspect(selected)
    assert read.await_count == 3, "Unexpected dependent read"


def test_cancellation(tmp_path: Path) -> None:
    """Propagate cancellation of the last read unchanged."""
    selected = _target(tmp_path)
    with (
        mock.patch.object(
            node_inspection, "_read", side_effect=[*_PROBES, asyncio.CancelledError]
        ) as read,
        pytest.raises(asyncio.CancelledError),
    ):
        _inspect(selected)
    assert read.await_count == 4, "Wrong cancellation boundary"


@given(st.binary(min_size=1, max_size=30))
def test_der_suffix(extra: bytes) -> None:
    """Even a canonical PEM cannot conceal trailing DER data."""
    with pytest.raises(ValueError, match="Invalid public certificate"):
        trust_anchor.fingerprint(ssl.DER_cert_to_PEM_cert(_DER + extra).encode())


def test_trust_isolation() -> None:
    """A previous successful load cannot supply a subsequent certificate."""
    other = trust_anchor.fingerprint(_SECOND)
    assert other != _DIGEST, "Second public CA did not differ"
    populated = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    populated.load_verify_locations(cadata=_DER)
    with (
        mock.patch.object(ssl, "SSLContext", return_value=populated),
        pytest.raises(ValueError, match="Invalid public certificate"),
    ):
        trust_anchor.fingerprint(_FIRST)


def test_decode_limit() -> None:
    """Reject oversized canonical-looking input before base64 processing."""
    with (
        mock.patch.object(base64, "b64decode", wraps=base64.b64decode) as decode,
        pytest.raises(ValueError, match="Invalid public certificate"),
    ):
        trust_anchor.fingerprint(_FIRST.ljust(16385))
    decode.assert_not_called()


@pytest.mark.parametrize("payload", [b"private: [unterminated", bytes([255])])
def test_parse_refusal(payload: bytes) -> None:
    """A bounded parser refusal must not retain the private parser exception."""
    with pytest.raises(ValueError, match="Invalid private client document") as caught:
        client_document.select_anchor(payload, "kind-preview")
    assert caught.value.__context__ is None, "Retained parser exception"
    assert caught.value.__cause__ is None, "Retained parser cause"
