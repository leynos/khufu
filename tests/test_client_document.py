"""Private selection rejects unsafe documents before any Kubernetes client runs."""

from pathlib import Path

import pytest

from khufu.adapters.commands import ClusterTarget
from khufu.adapters.private_kubeconfig import publish, select
from khufu.schemas.envelope import Failure


def document(context: str) -> bytes:
    """Supply the kind layout with inert embedded bytes.

    Returns
    -------
    bytes
        A single local client document.
    """
    return f"""apiVersion: v1
kind: Config
preferences: {{}}
current-context: {context}
clusters:
- name: {context}
  cluster:
    server: https://127.0.0.1:39121
    certificate-authority-data: Y2E=
contexts:
- name: {context}
  context:
    cluster: {context}
    user: {context}
users:
- name: {context}
  user:
    client-certificate-data: Y2VydA==
    client-key-data: a2V5
""".encode()


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("server:", "insecure-skip-tls-verify: true\n    server:"),
        ("server:", "proxy-url: http://foreign\n    server:"),
        ("127.0.0.1", "foreign"),
        ("39121", "65536"),
        ("https:", "http:"),
        ("client-key-data: a2V5", "exec: {command: foreign}"),
        ("client-key-data:", "client-key:"),
        ("certificate-authority-data:", "certificate-authority:"),
        ("Y2E=", "invalid!"),
        ("a2V5", "''"),
        ("current-context: kind-test", "current-context: foreign"),
        ("user: kind-test", "user: foreign"),
        ("kind: Config", "kind: Config\nkind: Config"),
        ("kind: Config", "kind: &k Config\nother: *k"),
        ("kind: Config", "kind: !!str Config"),
        ("kind: Config", "kind: ["),
        ("preferences: {}", "preferences: " + "[" * 16 + "]" * 16),
        ("preferences: {}", "preferences: {}\n---"),
        ("clusters:", "clusters: []\nforeign:"),
    ],
)
def test_refuse(tmp_path: Path, old: str, new: str) -> None:
    """Even a private matching path cannot authorize dangerous client settings."""
    target = ClusterTarget(str(tmp_path / "preview" / "kubeconfig"), "kind-test")
    original = document(target.context)
    assert publish(target, original) is None, "Missing control"
    assert select(target, {}) == target, "Invalid control"
    changed = original.replace(old.encode(), new.encode())
    assert changed != original, "Ineffective substitution"
    Path(target.kubeconfig).write_bytes(changed)
    result = select(target, {})
    assert isinstance(result, Failure), "Unsafe configuration accepted"
    assert result.exit == 6, "Wrong failure category"
    assert "foreign" not in repr(result), "Raw input disclosed"


def test_size_boundary(tmp_path: Path) -> None:
    """Read one byte beyond the limit to distinguish truncation from a valid file."""
    target = ClusterTarget(str(tmp_path / "preview" / "kubeconfig"), "kind-test")
    payload = document(target.context).ljust(65536)
    assert publish(target, payload) is None, "Missing control"
    assert select(target, {}) == target, "Refused exact limit"
    Path(target.kubeconfig).write_bytes(payload + b" ")
    refusal = select(target, {})
    assert isinstance(refusal, Failure), "Truncated oversized input"
    assert refusal.exit == 6, "Wrong failure category"
