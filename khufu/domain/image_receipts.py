"""Recoverable image provenance without a private workspace or argument values."""

import dataclasses as dc
import enum
import re

from khufu.domain import jobs
from khufu.domain.images import ImagePlan, Inputs
from khufu.domain.ledger import Digest, LedgerError

_MAX_EXIT_CODE = 255


class Phase(enum.StrEnum):
    """Dispatch is uncertain until a verified outcome arrives."""

    RESERVED = "reserved"
    DISPATCHING = "dispatching"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dc.dataclass(frozen=True, slots=True)
class ImageReceipt:
    """One bounded declaration, with the nonce identifying its private reservation."""

    fingerprint: str
    nonce: str
    name: str
    platform: str
    recipe: str
    arguments: Digest
    attempt: Digest = dc.field(init=False)
    phase: Phase = Phase.RESERVED
    identity: str | None = None
    exit_code: int | None = None

    @classmethod
    def reserve(cls, plan: ImagePlan) -> ImageReceipt:
        """Redact argument values, for example ImageReceipt.reserve(plan).

        Returns
        -------
        ImageReceipt
            The public plan fields and a deterministic parameter digest.
        """
        inputs = plan.parameters
        return cls(
            plan.fingerprint,
            plan.nonce,
            plan.name,
            inputs.platform,
            inputs.recipe,
            plan.argument_digest,
        )

    def __post_init__(self) -> None:
        """Reject invalid declarations and inconsistent terminal results.

        Raises
        ------
        LedgerError
            For an invalid reservation or ambiguous identity.
        """
        Inputs(self.platform, self.recipe)
        object.__setattr__(self, "attempt", Digest.of(self.name.encode()))
        valid = (
            re.fullmatch(r"[a-f0-9]{64}", self.fingerprint),
            re.fullmatch(r"[a-f0-9]{32}", self.nonce),
            bool(self.name),
            isinstance(self.phase, Phase),
            isinstance(self.arguments, Digest),
            self._valid_exit_code(),
        )
        if not all(valid) or not self._valid_identity():
            message = "invalid image receipt"
            raise LedgerError(message)

    def _valid_exit_code(self) -> bool:
        """Accept only a definite nonzero command exit on failure.

        Returns
        -------
        bool
            Whether this status can accompany the receipt.
        """
        if self.exit_code is None:
            return True
        return (
            self.phase is Phase.FAILED
            and type(self.exit_code) is int
            and 1 <= self.exit_code <= _MAX_EXIT_CODE
        )

    def _valid_identity(self) -> bool:
        """Only verified success carries a full image ID.

        Returns
        -------
        bool
            Whether phase and image ID agree.
        """
        if self.phase is Phase.SUCCEEDED:
            return bool(re.fullmatch(r"sha256:[a-f0-9]{64}", self.identity or ""))
        return self.identity is None

    def advance(
        self, phase: Phase, *, identity: str | None = None, exit_code: int | None = None
    ) -> ImageReceipt:
        """Advance a declaration, for example receipt.advance(Phase.DISPATCHING).

        Returns
        -------
        ImageReceipt
            The next state with the immutable plan fields preserved.

        Raises
        ------
        LedgerError
            For an invalid transition or inconsistent evidence.
        """
        updated = dc.replace(self, phase=phase, identity=identity, exit_code=exit_code)
        if not updated.follows(self):
            message = "illegal image transition"
            raise LedgerError(message)
        return updated

    def follows(self, prior: ImageReceipt | None) -> bool:
        """Check the persisted declaration and its allowed phase transition.

        Returns
        -------
        bool
            True only for dispatch after reservation or a result after dispatch.
        """
        if self.phase is Phase.RESERVED:
            return False
        expected = (
            Phase.RESERVED if self.phase is Phase.DISPATCHING else Phase.DISPATCHING
        )
        return prior == dc.replace(self, phase=expected, identity=None, exit_code=None)

    def intent(self, step: Digest) -> jobs.Intent:
        """Bind the plan to its declared step, for example receipt.intent(step).

        Returns
        -------
        jobs.Intent
            The non-replayable build declaration.
        """
        return jobs.Intent(
            step,
            self.attempt,
            jobs.Effect.BUILD,
            Digest.of(self.fingerprint.encode()),
            self.attempt,
            jobs.Retry.NEVER,
            jobs.Recovery.NO_REPLAY,
        )

    def observation(self, step: Digest) -> jobs.Observation | None:
        """Derive the corresponding evidence, for example receipt.observation(step).

        Returns
        -------
        jobs.Observation | None
            No observation until the outcome is confirmed.
        """
        if self.phase not in {Phase.SUCCEEDED, Phase.FAILED}:
            return None
        result = jobs.Result.SUCCESS if self.identity else jobs.Result.FAILURE
        evidence = Digest.of((self.identity or "failed").encode())
        return jobs.Observation(step, self.attempt, result, evidence)
