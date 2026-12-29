"""Check typed overrides against controlled imports for both consumer shapes."""

import dataclasses as dc
import json
import secrets

import pytest

from khufu.domain.contract import Bindings
from khufu.domain.releases import BindingError, overrides
from tests.test_image_identity import _imports

_FIELDS = Bindings(
    "image.repository",
    "image.tag",
    "image.pullPolicy",
    "existingSecretName",
    None,
    None,
)


@pytest.mark.parametrize("nested", [False, True], ids=["episodic", "ghillie"])
def test_consumer(*, nested: bool) -> None:
    """Project the exact image and Secret reference, including nested values."""
    imports = _imports()
    fields = _FIELDS
    reference = "episodic-local"
    if nested:
        path = "secrets.existingSecretName"
        fields = dc.replace(fields, application_secret=path)
        reference = "ghillie-local"
    values = overrides(fields, reference, imports, imports.nodes)
    expected = {"existingSecretName": reference}
    binding = {"secrets": expected} if nested else expected
    assert {k: v for k, v in values.items() if k != "image"} == binding, "Wrong binding"
    image = values["image"]
    assert isinstance(image, dict), "Missing image values"
    assert image["pullPolicy"] == "Never", "Registry fallback enabled"
    actual = f"{image['repository']}:{image['tag']}"
    assert actual == imports.export.name, "Wrong image"


@pytest.mark.parametrize(
    "field", ["image", "image.tag", "image.tag.child", "ingress.host"]
)
def test_collisions(field: str) -> None:
    """A Secret binding may never replace another declared field or subtree."""
    imports = _imports()
    fields = dc.replace(
        _FIELDS,
        application_secret=field,
        ingress_enabled="ingress.enabled",
        ingress_host="ingress.host",
    )
    with pytest.raises(BindingError):
        overrides(fields, "private", imports, imports.nodes)


def test_canary() -> None:
    """Reject raw credential-shaped input without quoting it in diagnostics."""
    imports = _imports()
    canary = "postgres://" + secrets.token_hex(16)
    with pytest.raises(BindingError) as caught:
        overrides(_FIELDS, canary, imports, imports.nodes)
    assert canary not in json.dumps(caught.value.args), "Unsafe diagnostic"


def test_stale_nodes() -> None:
    """A scheduler change invalidates otherwise usable chart values."""
    imports = _imports()
    with pytest.raises(BindingError):
        overrides(_FIELDS, "private", imports, imports.nodes[:-1])
