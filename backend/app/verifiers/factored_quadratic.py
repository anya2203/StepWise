from __future__ import annotations

import sympy as sp

from ..models import CoincidentalCorrectnessInfo, ConfirmedStepInput
from ..services.math_verifier import parse_math_step, verify_solution_steps
from .base import (
    DomainVerificationResult,
    DomainVerifier,
    MathematicalContext,
    StepTransitionInput,
    StepVerificationOutcome,
)
from .linear_verifier import (
    _check_ambiguity_or_uncertainty,
    _extract_structured_evidence,
    _has_extra_variables,
    _has_unsupported_syntax,
)


class FactoredQuadraticVerifier(DomainVerifier):
    """
    DomainVerifier scoped strictly to the tested factored-product quadratic domain
    (e.g. (x - 2)(x + 3) = 6, standard quadratic expansion/factoring to '= 0', and real roots).
    Does NOT claim general quadratic or higher-degree polynomial support outside tested patterns.
    """

    verifier_id = "sympy-factored-quadratic-v1"
    verifier_label = "SymPy Factored-Quadratic Verifier"
    supported_topics = ("Factored quadratic equations",)

    def can_handle(self, context: MathematicalContext) -> bool:
        if context.is_out_of_scope:
            return False
        if _has_unsupported_syntax(context.question_expression):
            return False

        # Accept explicitly tagged Factored quadratic equations OR degree-2 factored-product equations (single variable only)
        try:
            parsed = parse_math_step(context.question_expression, context.target_variable)
            if _has_extra_variables(parsed, context.target_variable):
                return False
            if not parsed.branches:
                return False
            var_sym = sp.Symbol(context.target_variable or "x")
            l, r = parsed.branches[0]
            poly = sp.Poly(sp.expand(l - r), var_sym)
            if poly.degree() != 2:
                return False
            # Ensure real roots (do not falsely claim complex-root quadratic support)
            a, b, c = poly.all_coeffs()
            disc = sp.simplify(b**2 - 4 * a * c)
            if disc.is_number and disc < 0:
                return False
            return context.topic == "Factored quadratic equations" or "(" in context.question_expression
        except Exception:
            return False

    def verify_sequence(
        self,
        session_id: str,
        learner_id: str,
        context: MathematicalContext,
        steps: list[ConfirmedStepInput],
    ) -> DomainVerificationResult:
        raw_report = verify_solution_steps(
            session_id=session_id,
            learner_id=learner_id,
            question_expression=context.question_expression,
            topic="Factored quadratic equations",
            target_variable=context.target_variable,
            steps=steps,
        )

        outcomes: list[StepVerificationOutcome] = []
        prev_expr = context.question_expression
        uncertainty_note: str | None = None
        first_err = raw_report.first_incorrect_step
        first_cat = raw_report.first_error_category
        all_valid = raw_report.all_steps_valid
        is_complete = raw_report.is_complete_solution
        summary = raw_report.summary

        user_verified_map = {s.step_number: s.user_verified_transcript for s in steps}
        for idx, sr in enumerate(raw_report.step_results):
            is_uncertain, u_reason = _check_ambiguity_or_uncertainty(
                sr,
                prev_expr,
                context.target_variable,
                user_verified_transcript=user_verified_map.get(sr.step_number, False),
            )
            evidence = _extract_structured_evidence(sr, prev_expr, context.target_variable)

            if is_uncertain:
                uncertainty_note = u_reason
                first_err = None
                first_cat = "insufficient_evidence"
                all_valid = False
                is_complete = False
                summary = f"Evidence on Step {sr.step_number} is uncertain — clarify the notation before diagnosing a misconception."
                outcomes.append(
                    StepVerificationOutcome(
                        step_number=sr.step_number,
                        expression=sr.expression,
                        status="uncertain",
                        evidence=evidence + [u_reason],
                        error_category="insufficient_evidence",
                        confidence=0.35,
                        ocr_confidence=sr.ocr_confidence,
                        is_first_error=False,
                        parsed_latex=sr.parsed_latex,
                        explanation=u_reason,
                        uncertain_reason=u_reason,
                    )
                )
                for rem in raw_report.step_results[idx + 1 :]:
                    outcomes.append(
                        StepVerificationOutcome(
                            step_number=rem.step_number,
                            expression=rem.expression,
                            status="not_yet_evaluated",
                            evidence=["Waiting until earlier uncertain step is clarified."],
                            error_category="none",
                            confidence=1.0,
                            ocr_confidence=rem.ocr_confidence,
                            is_first_error=False,
                            parsed_latex=rem.parsed_latex,
                            explanation="Not yet evaluated — clarify the uncertain line above first.",
                        )
                    )
                break

            ver_conf = 0.98 if sr.status in ("verified", "first_break", "consistent_follow_through") else (
                0.30 if sr.status == "needs_clarification" else 1.0
            )
            outcomes.append(
                StepVerificationOutcome(
                    step_number=sr.step_number,
                    expression=sr.expression,
                    status=sr.status,
                    evidence=evidence,
                    error_category=sr.error_category,
                    confidence=ver_conf,
                    ocr_confidence=sr.ocr_confidence,
                    is_first_error=sr.is_first_error,
                    parsed_latex=sr.parsed_latex,
                    explanation=sr.sympy_explanation,
                    difference_expr=sr.difference_expr,
                )
            )
            prev_expr = sr.expression

        return DomainVerificationResult(
            verifier_id=self.verifier_id,
            verifier_label=self.verifier_label,
            domain_supported=True,
            all_steps_valid=all_valid,
            is_complete_solution=is_complete,
            first_incorrect_step=first_err,
            first_error_category=first_cat,
            step_outcomes=outcomes,
            coincidental_correctness=raw_report.coincidental_correctness if not uncertainty_note else CoincidentalCorrectnessInfo(),
            summary=summary,
            uncertainty_note=uncertainty_note,
        )

    def verify_transition(self, transition: StepTransitionInput) -> StepVerificationOutcome:
        ctx = MathematicalContext(
            topic="Factored quadratic equations",
            question_expression=transition.previous_step,
            target_variable=transition.context.target_variable,
        )
        res = self.verify_sequence(
            session_id="transition-check",
            learner_id="system",
            context=ctx,
            steps=[
                ConfirmedStepInput(
                    step_number=transition.step_number,
                    expression=transition.current_step,
                    confirmed=transition.confirmed,
                    ocr_confidence=transition.ocr_confidence,
                    needs_clarification=transition.needs_clarification,
                )
            ],
        )
        return res.step_outcomes[0]

