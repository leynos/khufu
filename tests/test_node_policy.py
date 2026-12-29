"""Check node identity agreement without a command or Podman fixture."""

import dataclasses as dc

import pytest

from khufu.domain import bootstrap, environment


@pytest.mark.parametrize("field", ["config", "digest", "platform", "repositories"])
def test_disagreement(field: str) -> None:
    """A different valid identity must fail independently of parsing."""
    request = environment.candidate("ghillie")
    config = "a" * 64
    digest = "sha256:" + "b" * 64
    pin = request.repository_pin
    image = bootstrap.InspectedImage(config, digest, request.platform, (pin,))
    bootstrap.require_image(request, config, digest, image)
    wrong = {
        "config": "c" * 64,
        "digest": "sha256:" + "d" * 64,
        "platform": "linux/arm64",
        "repositories": ("registry/other@" + digest,),
    }
    with pytest.raises(bootstrap.TargetMismatchError):
        bootstrap.require_image(
            request, config, digest, dc.replace(image, **{field: wrong[field]})
        )
