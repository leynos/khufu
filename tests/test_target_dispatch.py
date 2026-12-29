"""Drive the application guard with CmdMox client observations.

The namespace UID comes from intercepted kubectl output. All other evidence
comes from the authenticated test pair. A Helm dry run stands in for the
mutation port and never contacts a cluster.
"""

import asyncio
import dataclasses as dc
import os
from pathlib import Path
from unittest import mock

import cuprum
from cmd_mox import CmdMox
from pytest_bdd import given, parsers, scenario, then, when

from khufu.adapters.commands import ClusterTarget, namespace_query, release_status
from khufu.adapters.private_kubeconfig import publish, select, selectors
from khufu.application.target import Live, Recorded, dispatch
from khufu.schemas.envelope import Failure
from tests.test_client_document import document
from tests.test_target_verification import _LIVE, _RECORDED

_FOREIGN = "00000000-0000-4000-8000-000000000001"
_QUERY = ("get", "namespace", "kube-system")
_OUTPUT = "--output=jsonpath={.metadata.uid}"
_UPGRADE = ("upgrade", "ghillie", "./chart", "--dry-run=client")


def _run(command: cuprum.SafeCmd, target: ClusterTarget) -> str:
    """Execute a controlled child with selectors from the private target.

    Returns
    -------
    str
        Output from the intercepted command.
    """
    context = cuprum.ExecutionContext(env=selectors(target))
    result = asyncio.run(command.run(context=context))
    assert result.exit_code == 0, "Client failed before the guard could run"
    assert result.stdout is not None, "Missing client output"
    return result.stdout.strip()


def _observe(target: ClusterTarget) -> Live | Failure:
    """Read the selected namespace marker once.

    Returns
    -------
    Live | Failure
        A fresh client UID alongside the unchanged test administrator view.
    """
    selected = select(target, {})
    if isinstance(selected, Failure):
        return selected
    query = namespace_query(selected, "kube-system")
    uid = _run(dc.replace(query, argv=(*query.argv, _OUTPUT)), selected)
    client = _LIVE.node.client
    marker = dc.replace(client.marker, uid=uid)
    node = dc.replace(_LIVE.node, client=dc.replace(client, marker=marker))
    return dc.replace(_LIVE, kubeconfig=selected.kubeconfig, node=node)


def _issue(record: Recorded) -> None:
    """Use only the admitted client to issue a test-only Helm dry run."""
    target = ClusterTarget(
        record.kubeconfig, f"kind-{record.identity.request.environment_id}"
    )
    helm = release_status(target, "reports", "ghillie")
    probe = dc.replace(helm, argv=(*_UPGRADE, *helm.argv[2:]))
    assert _run(probe, target) == "intercepted", "Missing command receipt"


@dc.dataclass(frozen=True, slots=True)
class _Receipt:
    """Keep the intercepted outcome separate from the model effect ledger."""

    result: Failure | None
    ledger: list[str]
    calls: int


@given("a recorded private client", target_fixture="private_client")
def _client(tmp_path: Path) -> ClusterTarget:
    """Publish a test-owned client.

    Returns
    -------
    ClusterTarget
        The absolute client path and context used by both intercepted tools.
    """
    path = str(Path(tmp_path, "preview", "kubeconfig"))
    target = ClusterTarget(path, "kind-preview")
    assert publish(target, document(target.context)) is None, (
        "Control publication failed"
    )
    return target


def _attempt(target: ClusterTarget, samples: tuple[str, ...]) -> _Receipt:
    """Dispatch through the real guard using an ordered client response stream.

    Returns
    -------
    _Receipt
        The outcome, command count and resulting model ledger.
    """
    ledger = ["created"]

    def issue(record: Recorded) -> None:
        """Record effects only after receiving the intercepted command receipt."""
        _issue(record)
        ledger.append("applied")

    path = target.kubeconfig
    stored = dc.replace(_RECORDED, kubeconfig=path)
    env = {"KUBECONFIG": path, "HELM_KUBECONTEXT": target.context}
    args = (*_QUERY, "--kubeconfig", path, "--context", target.context, _OUTPUT)
    with (
        mock.patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True),
        CmdMox() as mox,
    ):
        outputs = iter(samples)
        query = mox.mock("kubectl").with_args(*args).with_env(env)
        query.times(len(samples)).runs(lambda _: (next(outputs), "", 0))
        helm = mox.spy("helm").returns(stdout="intercepted")
        mox.replay()
        result = dispatch(stored, lambda: _observe(target), issue)
    assert query.call_count == len(samples), "Wrong observation count"
    if helm.call_count:
        observed = helm.invocations[0].env
        assert all(observed.get(k) == v for k, v in env.items()), "Wrong Helm target"
        helm.assert_called_with(
            *_UPGRADE,
            "--namespace",
            "reports",
            "--kubeconfig",
            path,
            "--kube-context",
            target.context,
        )
    return _Receipt(result, ledger, helm.call_count)


@when(
    parsers.parse("the namespace marker changes on the {read} observation"),
    target_fixture="receipt",
)
def _changed(private_client: ClusterTarget, read: str) -> _Receipt:
    """Replace the UID on the named observation.

    Returns
    -------
    _Receipt
        A controlled dispatch result after the specified mismatch.
    """
    return _attempt(
        private_client,
        {"first": (_FOREIGN,), "second": (_RECORDED.identity.marker.uid, _FOREIGN)}[
            read
        ],
    )


@when("both namespace markers match", target_fixture="receipt")
def _matched(private_client: ClusterTarget) -> _Receipt:
    """Supply two independently intercepted matching observations.

    Returns
    -------
    _Receipt
        A controlled result for the valid target.
    """
    return _attempt(
        private_client, (_RECORDED.identity.marker.uid, _RECORDED.identity.marker.uid)
    )


@then("target verification refuses with exit 6")
def _refusal(receipt: _Receipt) -> None:
    """Distinguish a stale marker from tool or private-file failure."""
    assert isinstance(receipt.result, Failure), "Changed UID admitted"
    assert (receipt.result.exit, receipt.result.code) == (6, "TARGET_MISMATCH"), (
        "Wrong refusal"
    )


@then("Helm is never invoked and the effect ledger stays unchanged")
def _unchanged(receipt: _Receipt) -> None:
    """Verify both the child command count and the seeded effect history."""
    assert not receipt.calls, "Helm invoked after drift"
    assert receipt.ledger == ["created"], "Recorded a refused effect"


@then("Helm runs once and the effect ledger records the command")
def _admitted(receipt: _Receipt) -> None:
    """Require an observable command after two matches."""
    assert receipt.result is None, "Matching evidence refused"
    assert receipt.calls == 1, "Expected exactly one command"
    assert receipt.ledger == ["created", "applied"], "Lost command receipt"


@scenario("features/target_dispatch.feature", "Refuse a changed namespace marker")
def test_marker_before_command() -> None:
    """Reject drift on either observation before the child starts."""


@scenario("features/target_dispatch.feature", "Admit a matching private client")
def test_matching_marker() -> None:
    """Prove that the intercepted command boundary is reachable."""
