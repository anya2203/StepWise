from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from ..models import (
    CoincidentalCorrectnessInfo,
    ConfirmedStepInput,
    ErrorCategory,
    StepStatus,
    StepVerificationResult,
)


@dataclass
class MathematicalContext:
    """Domain-agnostic mathematical context passed into any DomainVerifier."""

    topic: str
    question_expression: str
    target_variable: str = "x"
    question_text: str = ""
    is_out_of_scope: bool = False
    scope_note: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class StepTransitionInput:
    """Common input representation for verifying a single transition prev -> current."""

    step_number: int
    raw_input: str
    previous_step: str
    current_step: str
    context: MathematicalContext
    ocr_confidence: float = 1.0
    confirmed: bool = True
    needs_clarification: bool = False


@dataclass
class StepVerificationOutcome:
    """Common step-level outcome returned by any DomainVerifier."""

    step_number: int
    expression: str
    status: StepStatus
    evidence: list[str]
    error_category: ErrorCategory = "none"
    confidence: float = 1.0
    ocr_confidence: float = 1.0
    is_first_error: bool = False
    parsed_latex: Optional[str] = None
    explanation: str = ""
    difference_expr: Optional[str] = None
    unsupported_reason: Optional[str] = None
    uncertain_reason: Optional[str] = None

    def to_step_result(self) -> StepVerificationResult:
        return StepVerificationResult(
            step_number=self.step_number,
            expression=self.expression,
            parsed_latex=self.parsed_latex,
            status=self.status,
            is_first_error=self.is_first_error,
            error_category=self.error_category,
            ocr_confidence=self.ocr_confidence,
            verification_confidence=round(max(0.0, min(1.0, self.confidence)), 2),
            evidence=list(self.evidence),
            sympy_explanation=self.explanation,
            difference_expr=self.difference_expr,
        )


@dataclass
class DomainVerificationResult:
    """Common sequence-level result returned by any DomainVerifier."""

    verifier_id: str
    verifier_label: str
    domain_supported: bool
    all_steps_valid: bool
    is_complete_solution: bool
    first_incorrect_step: Optional[int]
    first_error_category: ErrorCategory
    step_outcomes: list[StepVerificationOutcome]
    coincidental_correctness: CoincidentalCorrectnessInfo
    summary: str
    uncertainty_note: Optional[str] = None


class DomainVerifier(ABC):
    """
    Domain-agnostic contract for mathematical reasoning verifiers.
    New mathematical domains register an implementation here without modifying
    the shared reasoning pipeline (Understand -> Investigate -> Probe -> Repair -> Transfer).
    """

    verifier_id: str = "base"
    verifier_label: str = "Base Verifier"
    supported_topics: tuple[str, ...] = ()

    @abstractmethod
    def can_handle(self, context: MathematicalContext) -> bool:
        """Return True only when this verifier genuinely supports and has been tested on the context."""

    @abstractmethod
    def verify_sequence(
        self,
        session_id: str,
        learner_id: str,
        context: MathematicalContext,
        steps: list[ConfirmedStepInput],
    ) -> DomainVerificationResult:
        """Verify an ordered sequence of student steps and return structured evidence + statuses."""

    @abstractmethod
    def verify_transition(self, transition: StepTransitionInput) -> StepVerificationOutcome:
        """Verify a single transition (previous_step -> current_step)."""

