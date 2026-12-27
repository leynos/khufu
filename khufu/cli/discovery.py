"""Project only public discovery facts onto the shared wire contract."""

import hashlib
import json
import typing as typ

from khufu.schemas.bounds import Page
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Contract


def _summary(contract: Contract) -> dict[str, object]:
    """Describe capabilities without exposing paths or credential references.

    Returns
    -------
    dict[str, object]
        Stable public application metadata.
    """
    return {
        "application": contract.application,
        "schema_version": contract.schema_version,
        "postgres": contract.postgres is not None,
        "cache": contract.cache is not None,
    }


def listing(contracts: tuple[Contract, ...]) -> Page:
    """Return a revision-bound page, for example for app list.

    Returns
    -------
    Page
        Complete items for the shared selector.
    """
    records = tuple(map(_summary, contracts))
    revision = hashlib.sha256(json.dumps(records).encode()).hexdigest()
    return Page(records, revision)


def detail(contracts: tuple[Contract, ...]) -> Success | Failure:
    """Expose the selected application's public checks and bindings.

    Returns
    -------
    Success | Failure
        A missing resource or the single validated projection.
    """
    if not contracts:
        return Failure(
            Exit.MISSING_RESOURCE, "APPLICATION_NOT_FOUND", "Unknown application."
        )
    (contract,) = contracts
    result = _summary(contract)
    result.update(
        chart_binding=contract.chart.bindings.application_secret,
        variables=[item.name for item in contract.environment],
        functional=contract.checks.functional,
        migrations=contract.checks.migrations,
        fixtures=contract.checks.fixtures,
    )
    return Success(result, summary=json.dumps(result))
