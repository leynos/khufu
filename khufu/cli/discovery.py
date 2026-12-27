"""Project only public discovery facts onto the shared wire contract."""

import hashlib
import json
import typing as typ

from khufu.schemas.bounds import Page
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Contract


def listing(contracts: tuple[Contract, ...]) -> Page:
    """Return a revision-bound page, for example for app list.

    Returns
    -------
    Page
        Complete items for the shared selector.
    """
    records = tuple(public_contract(item, summary_only=True) for item in contracts)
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
    result = public_contract(contract)
    return Success(result, summary=json.dumps(result))


def public_contract(
    contract: Contract, *, summary_only: bool = False
) -> dict[str, object]:
    """Select safe facts for both app get and expanded agent context.

    Returns
    -------
    dict[str, object]
        Explicit fields only, excluding checkout paths and credential sources.
    """
    cache = contract.cache
    postgres = contract.postgres
    result: dict[str, object] = {
        "application": contract.application,
        "schema_version": contract.schema_version,
        "postgres": postgres is not None,
        "cache": cache is not None,
    }
    if summary_only:
        return result
    result.update(
        health={"live": contract.health.live, "ready": contract.health.ready},
        cache_requirements={
            "client_protocol": cache.client_protocol,
            "topology": cache.topology,
        }
        if cache
        else None,
        postgres_requirements={
            "instances": postgres.instances,
            "storage": postgres.storage,
        }
        if postgres
        else None,
        persistence_required=contract.storage.persistence_required,
        writable_mounts=len(contract.storage.writable_paths),
        codecs={item.name: item.codec for item in contract.environment},
        chart_binding=contract.chart.bindings.application_secret,
        variables=[item.name for item in contract.environment],
        functional=contract.checks.functional,
        migrations=contract.checks.migrations,
        fixtures=contract.checks.fixtures,
    )
    return result
