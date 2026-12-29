"""Join one resolved source snapshot to its independent public chart evidence.

The caller supplies observations from the existing chart and image adapters.
Only their public commitments enter the domain plan. This comparison cannot
authenticate an issuer or detect later edits in an external working tree.
"""

import dataclasses as dc
import typing as typ

from khufu.application.plan_checks import project_checks
from khufu.domain import plans
from khufu.domain.checks import CheckRefusal
from khufu.domain.ledger import Digest
from khufu.schemas.contract import decode

if typ.TYPE_CHECKING:
    from khufu.application.checks import HostApproval
    from khufu.domain.contract import Contract


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class ChartEvidence:
    """Verified references and ordered source digests, excluding render bytes."""

    application: str
    revision: str
    contract: Digest
    chart_path: str
    chart: str
    overlays: tuple[tuple[str, str], ...]
    bindings: tuple[plans.Binding, ...]
    fingerprint: str
    identity: str
    manifest: str


def _binding_match(model: Contract, bindings: tuple[plans.Binding, ...]) -> bool:
    """Check declared variables and the chart's public Secret location.

    Returns
    -------
    bool
        True for one verified binding per declared environment variable.
    """
    names = tuple(item.variable for item in bindings)
    return all((
        isinstance(bindings, tuple),
        names == tuple(variable.name for variable in model.environment),
        all(item.path == model.chart.bindings.application_secret for item in bindings),
    ))


def _matches(inputs: plans.Inputs, model: Contract, evidence: ChartEvidence) -> bool:
    """Compare the public chart observation with the selected source and image.

    Returns
    -------
    bool
        True only for the same ordered overlay paths and content digests.
    """
    return all((
        inputs.application == model.application == evidence.application,
        inputs.revision == evidence.revision,
        inputs.contract == evidence.contract,
        model.chart.path == evidence.chart_path,
        inputs.chart == evidence.chart,
        len(model.chart.values) == len(inputs.overlays),
        evidence.overlays
        == tuple(zip(model.chart.values, inputs.overlays, strict=False)),
        inputs.bindings == evidence.bindings,
        _binding_match(model, evidence.bindings),
        inputs.build.fingerprint == evidence.fingerprint,
        inputs.receipt.identity == evidence.identity,
        inputs.manifest.digest == evidence.manifest,
    ))


def project(
    inputs: plans.Inputs,
    contract: bytes,
    evidence: ChartEvidence,
    approvals: tuple[HostApproval, ...] = (),
) -> plans.FrozenPlan | CheckRefusal:
    """Resolve the declarations in the same bytes whose digest the plan pins.

    Returns
    -------
    plans.FrozenPlan | CheckRefusal
        The inert plan or the original refusal, for example missing host trust.

    Raises
    ------
    ValueError
        A verified reference disagrees with the immutable resolution.
    """
    if type(contract) is not bytes:
        message = "Inconsistent plan evidence"
        raise ValueError(message)
    model = decode(contract)
    checks = project_checks(model, inputs.revision, approvals)
    if isinstance(checks, CheckRefusal):
        return checks
    if Digest.of(contract) != inputs.contract or not _matches(inputs, model, evidence):
        message = "Inconsistent plan evidence"
        raise ValueError(message)
    return plans.freeze(dc.replace(inputs, checks=checks, bindings=evidence.bindings))
