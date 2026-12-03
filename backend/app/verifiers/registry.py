from __future__ import annotations

from ..models import CoincidentalCorrectnessInfo, ConfirmedStepInput
from .base import (
    DomainVerificationResult,
    DomainVerifier,
    MathematicalContext,
    StepTransitionInput,
    StepVerificationOutcome,
)
from .factored_quadratic import FactoredQuadraticVerifier
from .linear_verifier import LinearEquationVerifier


class UnsupportedDomainVerifier(DomainVerifier):
    """
    Safe fallback verifier returned when no registered domain verifier supports the problem.
    NEVER fabricates a mathematical verdict or misconception diagnosis.
    """

    verifier_id = "unsupported-domain-fallback"
    verifier_label = "Unsupported Domain Guard"
    supported_topics = ()

    def can_handle(self, context: MathematicalContext) -> bool:
        return True

    def _build_reason(self, context: MathematicalContext) -> str:
        if context.scope_note:
            return context.scope_note
        return (
            f"No verified domain checker is registered for '{context.topic}' ({context.question_expression}). "
            "StepWise currently verifies single-variable linear equations and tested factored-product quadratics."
        )

    def verify_sequence(
        self,
        session_id: str,
        learner_id: str,
        context: MathematicalContext,
        steps: list[ConfirmedStepInput],
    ) -> DomainVerificationResult:
        reason = self._build_reason(context)
        outcomes = [
            StepVerificationOutcome(
                step_number=s.step_number,
                expression=s.expression,
                status="unsupported",
                evidence=[
                    f"Detected topic/expression outside registered verifiers: {context.topic}",
                    "No misconception diagnosis was generated because domain verification is unavailable.",
                ],
                error_category="unsupported_domain",
                confidence=1.0,
                ocr_confidence=s.ocr_confidence,
                is_first_error=False,
                explanation=reason,
                unsupported_reason=reason,
            )
            for s in steps
        ]
        return DomainVerificationResult(
            verifier_id=self.verifier_id,
            verifier_label=self.verifier_label,
            domain_supported=False,
            all_steps_valid=False,
            is_complete_solution=False,
            first_incorrect_step=None,
            first_error_category="unsupported_domain",
            step_outcomes=outcomes,
            coincidental_correctness=CoincidentalCorrectnessInfo(),
            summary=reason,
            uncertainty_note=reason,
        )

    def verify_transition(self, transition: StepTransitionInput) -> StepVerificationOutcome:
        reason = self._build_reason(transition.context)
        return StepVerificationOutcome(
            step_number=transition.step_number,
            expression=transition.current_step,
            status="unsupported",
            evidence=["No registered verifier covers this mathematical domain."],
            error_category="unsupported_domain",
            confidence=1.0,
            ocr_confidence=transition.ocr_confidence,
            explanation=reason,
            unsupported_reason=reason,
        )


class VerifierRegistry:
    """Extensible registry mapping mathematical contexts to verified DomainVerifier plugins."""

    def __init__(self) -> None:
        self._verifiers: list[DomainVerifier] = []
        self._fallback = UnsupportedDomainVerifier()

    def register(self, verifier: DomainVerifier) -> None:
        self._verifiers.append(verifier)

    def list_verifiers(self) -> list[dict[str, object]]:
        return [
            {
                "verifier_id": v.verifier_id,
                "label": v.verifier_label,
                "supported_topics": list(v.supported_topics),
            }
            for v in self._verifiers
        ]

    def resolve(self, context: MathematicalContext) -> DomainVerifier:
        for verifier in self._verifiers:
            if verifier.can_handle(context):
                return verifier
        return self._fallback


default_verifier_registry = VerifierRegistry()
default_verifier_registry.register(LinearEquationVerifier())
default_verifier_registry.register(FactoredQuadraticVerifier())

