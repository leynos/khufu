"""Project validated application contracts into public discovery records.

The console passes domain Contract values to listing and detail for conversion
into a bounded Page or a Success or Failure envelope. Expanded agent context
uses the same field allowlist, keeping private paths and Secret references out.
"""

import dataclasses as dc
import hashlib
import json
import typing as typ

from khufu.domain import workspace
from khufu.schemas.bounds import Page
from khufu.schemas.contract_fields import ContractError
from khufu.schemas.envelope import Exit, Failure, Success
from khufu.schemas.workspace import WorkspaceError, inspection_failure

if typ.TYPE_CHECKING:
    from khufu.application.workspace import Discovery
    from khufu.cli.registry import Request
    from khufu.domain.contract import Contract


class _ApplicationPage(Page):
    """Render IDs only after the shared selector has bounded the page."""

    def result(self, items: list[object], cursor: str | None) -> Success:
        """Show selected IDs and a replay argument, for example --cursor TOKEN.

        Returns
        -------
        Success
            The unchanged public fields with a terminal summary.
        """
        rows = typ.cast("list[dict[str, object]]", items)
        lines = [str(row["application"]) for row in rows]
        if cursor is not None:
            lines.append(f"--cursor {cursor}")
        summary = "\n".join(lines) or "No applications found."
        return dc.replace(super().result(items, cursor), summary=summary)


def listing(contracts: tuple[Contract, ...]) -> Page:
    """Return a revision-bound page, for example for app list.

    Returns
    -------
    Page
        Complete items for the shared selector.
    """
    records = tuple(public_contract(item, summary_only=True) for item in contracts)
    revision = hashlib.sha256(json.dumps(records).encode()).hexdigest()
    return _ApplicationPage(records, revision)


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
    bindings = contract.chart.bindings
    result.update(
        image_bindings={
            "repository": bindings.image_repository,
            "tag": bindings.image_tag,
            "pull_policy": bindings.image_pull_policy,
        },
        ingress_bindings={
            "enabled": bindings.ingress_enabled,
            "host": bindings.ingress_host,
        }
        if bindings.ingress_enabled is not None
        else None,
        services={
            item.name: item.source.partition(".")[0] for item in contract.environment
        },
        health={"live": contract.health.live, "ready": contract.health.ready},
        cache_requirements={
            "client_protocol": cache.client_protocol,
            "topology": cache.topology,
        }
        if cache
        else None,
        postgres_requirements={
            "database": postgres.database,
            "owner": postgres.owner,
            "instances": postgres.instances,
            "storage": postgres.storage,
        }
        if postgres
        else None,
        persistence_required=contract.storage.persistence_required,
        writable_mounts=len(contract.storage.writable_paths),
        writable_paths=contract.storage.writable_paths,
        codecs={item.name: item.codec for item in contract.environment},
        chart_binding=bindings.application_secret,
        variables=[item.name for item in contract.environment],
        functional=contract.checks.functional,
        migrations=contract.checks.migrations,
        fixtures=contract.checks.fixtures,
    )
    return result


def discover(request: Request, discovery: Discovery) -> tuple[Contract, ...] | Failure:
    """Classify discovery without disclosing operating system error details.

    Returns
    -------
    tuple[Contract, ...] | Failure
        Verified inputs for projection or a bounded public error.
    """
    identifier = request.values.get("identifier")
    try:
        return discovery.contracts(identifier if isinstance(identifier, str) else None)
    except OSError:
        return WorkspaceError("").failure
    except (
        workspace.MissingIdentityError,
        workspace.PinMismatchError,
        workspace.ApplicationMismatchError,
        workspace.UnavailableWorkspaceError,
    ) as error:
        return inspection_failure(error)
    except (WorkspaceError, ContractError) as error:
        return error.failure
