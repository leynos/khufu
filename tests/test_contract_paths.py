"""Verify checkout and HTTP path grammars preserve literal spelling."""

from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from khufu.schemas.contract import decode
from khufu.schemas.contract_fields import checkout_path, health_path

FIXTURES = Path(__file__).parent / "fixtures/contracts"
EXAMPLE = (FIXTURES / "corbusier.toml").read_bytes()


@given(
    st.lists(
        st.sampled_from([
            "a",
            ".",
            "..",
            "%20",
            "%2e.",
            "%2f..",
            "?",
            "#",
            " ",
            "%",
            "%ZZ",
            "",
        ]),
        min_size=1,
        max_size=10,
    )
)
def test_path_grammars(parts: list[str]) -> None:
    """HTTP escapes and query delimiters have no special checkout meaning."""
    relative = "/".join(["app", *parts, "end"])
    endpoint = "/" + relative
    valid_checkout = ".." not in parts
    valid_endpoint = set(parts) <= {"a", ".", "%20", ""}
    assert checkout_path(relative) == valid_checkout, "Wrong checkout grammar"
    assert not checkout_path(endpoint), "Accepted absolute checkout path"
    assert health_path(endpoint) == valid_endpoint, "Wrong HTTP grammar"
    assert not health_path(relative), "Accepted relative HTTP path"
    if valid_checkout:
        model = decode(
            EXAMPLE.replace(b'context = "."', f'context = "{relative}"'.encode())
        )
        assert model.image.context == relative, "Rewrote checkout spelling"
    if valid_endpoint:
        model = decode(EXAMPLE + f'\n[health]\nlive = "{endpoint}"'.encode())
        assert model.health.live == endpoint, "Rewrote endpoint spelling"
