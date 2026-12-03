from __future__ import annotations

import re
import sympy as sp

from ..models import (
    CoincidentalCorrectnessInfo,
    ConfirmedStepInput,
    StepVerificationResult,
)
from ..services.math_verifier import parse_math_step, verify_solution_steps
from .base import (
    DomainVerificationResult,
    DomainVerifier,
    MathematicalContext,
    StepTransitionInput,
    StepVerificationOutcome,
)

UNSUPPORTED_PATTERNS = re.compile(
    r"(?:\\int|∫|d/dx|\blim\b|\bsin\b|\bcos\b|\btan\b|\blog\b|\bln\b|<=|>=|<|>|\bmatrix\b)",
    flags=re.IGNORECASE,
)


def _has_unsupported_syntax(expr: str) -> bool:
    return bool(UNSUPPORTED_PATTERNS.search(expr or ""))


def _has_extra_variables(parsed, target_variable: str) -> bool:
    """Return True if an equation introduces free symbols beyond target_variable (e.g. x + y = 5)."""
    var_sym = sp.Symbol(target_variable or "x")
    all_syms: set[sp.Symbol] = set()
    if getattr(parsed, "branches", None):
        for l, r in parsed.branches:
            all_syms |= set(l.free_symbols) | set(r.free_symbols)
    elif getattr(parsed, "expr", None) is not None:
        all_syms |= set(parsed.expr.free_symbols)
    return len(all_syms - {var_sym}) > 0


def _extract_structured_evidence(
    step_res: StepVerificationResult,
    prev_expr: str,
    target_variable: str,
) -> list[str]:
    evidence: list[str] = []
    if step_res.status == "verified":
        evidence.append(f"Compared against prior anchor: {prev_expr}")
        if step_res.parsed_latex:
            evidence.append(f"SymPy parsed form: {step_res.parsed_latex}")
        evidence.append("Symbolic equivalence / solution-set invariance confirmed.")
    elif step_res.status == "first_break":
        evidence.append(f"Compared against prior verified line: {prev_expr}")
        if step_res.difference_expr:
            evidence.append(f"SymPy algebraic difference: {step_res.difference_expr}")
        evidence.append(f"Classified pattern: {step_res.error_category.replace('_', ' ')}")
        # Add solution-set comparison when solvable in target_variable
        try:
            var_sym = sp.Symbol(target_variable or "x")
            p_prev = parse_math_step(prev_expr, target_variable)
            p_curr = parse_math_step(step_res.expression, target_variable)
            if p_prev.branches and p_curr.branches:
                s_prev = sorted({str(s) for l, r in p_prev.branches for s in sp.solve(sp.simplify(l - r), var_sym)})
                s_curr = sorted({str(s) for l, r in p_curr.branches for s in sp.solve(sp.simplify(l - r), var_sym)})
                if s_prev and s_curr:
                    evidence.append(f"Solution set changed: {{{', '.join(s_prev)}}} -> {{{', '.join(s_curr)}}}")
        except Exception:
            pass
    elif step_res.status == "consistent_follow_through":
        evidence.append(f"Algebraically equivalent to your immediately preceding line: {prev_expr}")
    elif step_res.status == "needs_clarification":
        evidence.append(f"OCR confidence: {round(step_res.ocr_confidence * 100)}%")
        evidence.append("Transcript clarification required before grading reasoning.")
    else:
        evidence.append("Deferred until earlier line is clarified or repaired.")
    return evidence


def _check_ambiguity_or_uncertainty(
    step_res: StepVerificationResult,
    prev_expr: str,
    target_variable: str,
    user_verified_transcript: bool = False,
) -> tuple[bool, str]:
    """
    Detect cases where deterministic symbolic evidence is insufficient to assert a misconception:
    - Very low OCR confidence (< 0.55) on a line NOT explicitly verified by the student
    - Multi-variable ambiguity (unexpected extra free symbols introduced mid-step)
    """
    if step_res.status == "first_break":
        if step_res.ocr_confidence < 0.55 and not user_verified_transcript:
            return (
                True,
                f"OCR confidence on Step {step_res.step_number} is only {round(step_res.ocr_confidence * 100)}%, "
                "which is too low to treat this mismatch as a student misconception without clarification.",
            )
        try:
            p_prev = parse_math_step(prev_expr, target_variable)
            p_curr = parse_math_step(step_res.expression, target_variable)
            prev_syms = {s for l, r in p_prev.branches for s in (l.free_symbols | r.free_symbols)}
            curr_syms = {s for l, r in p_curr.branches for s in (l.free_symbols | r.free_symbols)}
            new_syms = curr_syms - prev_syms
            if len(new_syms) >= 1 and p_curr.kind != "coeff_assignment":
                names = ", ".join(sorted(str(s) for s in new_syms))
                return (
                    True,
                    f"Step {step_res.step_number} introduced unexpected symbol(s) ({names}) not present in the question — "
                    "likely an OCR letter/digit confusion or notation ambiguity.",
                )
        except Exception:
            pass
    return False, ""


class LinearEquationVerifier(DomainVerifier):
    """
    DomainVerifier for tested single-variable linear-equation skills:
    - One-step equations
    - Two-step equations
    - Variables on both sides
    - Distributive property

    Wraps the existing proven SymPy engine in math_verifier.py without rewriting it.
    """

    verifier_id = "sympy-linear-equations-v1"
    verifier_label = "SymPy Linear Equation Verifier"
    supported_topics = (
        "One-step equations",
        "Two-step equations",
        "Variables on both sides",
        "Distributive property",
    )

    def can_handle(self, context: MathematicalContext) -> bool:
        if context.is_out_of_scope:
            return False
        if context.topic not in self.supported_topics:
            return False
        if _has_unsupported_syntax(context.question_expression):
            return False
        # Verify the question expression is single-variable and degree <= 1
        try:
            parsed = parse_math_step(context.question_expression, context.target_variable)
            if _has_extra_variables(parsed, context.target_variable):
                return False
            if parsed.branches:
                var_sym = sp.Symbol(context.target_variable or "x")
                l, r = parsed.branches[0]
                poly = sp.Poly(sp.expand(l - r), var_sym)
                if poly.degree() > 1:
                    return False
        except Exception:
            # Let sequence verifier surface needs_clarification for malformed question notation
            return True
        return True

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
            topic=context.topic,  # type: ignore[arg-type]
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
                # Remaining steps become not_yet_evaluated once uncertainty blocks diagnosis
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
            topic=transition.context.topic,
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

