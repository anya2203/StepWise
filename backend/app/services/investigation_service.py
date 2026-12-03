from __future__ import annotations

import re
from typing import Optional

import sympy as sp

from ..models import (
    ConfirmedStepInput,
    DiagnosticProbe,
    ErrorCategory,
    InterventionPlan,
    InvestigationState,
    MisconceptionHypothesis,
    ProbeEvaluationResponse,
    ProbeOption,
    RepairStepResponse,
    StepVerificationResult,
    StudentProbeResponse,
    TwinCheckResponse,
    TwinProblem,
    VerificationReport,
)
from ..verifiers import MathematicalContext, VerifierRegistry, default_verifier_registry
from .math_verifier import parse_math_step


def _normalize_confidences(items: list[MisconceptionHypothesis]) -> list[MisconceptionHypothesis]:
    total = sum(h.confidence for h in items)
    if total <= 0:
        return items
    scaled = [h.model_copy(update={"confidence": round(h.confidence / total, 2)}) for h in items]
    scaled.sort(key=lambda h: h.confidence, reverse=True)
    return scaled


def generate_hypotheses(
    report: VerificationReport,
    faulty_step: StepVerificationResult,
) -> list[MisconceptionHypothesis]:
    """
    Deterministically generate ranked competing explanations for the first reasoning break.
    Never jumps to a single misconception from one wrong step — always includes slip & OCR alternatives.
    """
    cat = faulty_step.error_category
    ocr_conf = faulty_step.ocr_confidence
    ocr_weight = 0.36 if ocr_conf < 0.80 else (0.22 if ocr_conf < 0.90 else 0.12)
    evidence_summary = " | ".join(faulty_step.evidence[:2]) if faulty_step.evidence else faulty_step.sympy_explanation

    hypotheses: list[MisconceptionHypothesis] = []

    if cat == "zero_product_misconception":
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-zero-product",
                category="zero_product_misconception",
                kind="conceptual",
                title="Overgeneralised Zero-Product Property",
                description=(
                    "Treated a product equal to a non-zero number (A·B = k) as if each factor must equal k "
                    "(A = k or B = k), which only holds when k = 0."
                ),
                confidence=0.64,
                evidence=evidence_summary,
            )
        )
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-slip",
                category="careless_slip",
                kind="slip",
                title="Rushed Habit / Treated RHS as Zero",
                description="Knows the Zero-Product Property requires '= 0', but applied the pattern automatically without checking the right-hand side.",
                confidence=0.24,
                evidence="Single-step habit slip is common when factored brackets appear on the left.",
            )
        )
    elif cat == "distribution_error":
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-distribution",
                category="distribution_error",
                kind="conceptual",
                title="Incomplete Distributive Expansion",
                description="Multiplied the outside factor by only the first term inside parentheses, leaving the second term unchanged.",
                confidence=0.62,
                evidence=evidence_summary,
            )
        )
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-slip",
                category="careless_slip",
                kind="slip",
                title="Copying / Arithmetic Slip During Expansion",
                description="Knows the distributive law a(b + c) = ab + ac, but copied the constant term while focusing on the x term.",
                confidence=0.24,
                evidence="Variable coefficient was multiplied accurately.",
            )
        )
    elif cat == "transposition_error":
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-transposition",
                category="transposition_error",
                kind="conceptual",
                title="Transposing Without Inverse Operation",
                description="Moved a term across '=' without flipping its sign (forgetting to apply the same inverse operation to both sides).",
                confidence=0.60,
                evidence=evidence_summary,
            )
        )
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-slip",
                category="careless_slip",
                kind="slip",
                title="Quick Sign Slip While Rearranging",
                description="Understands equation balancing, but dropped a '+' or '−' sign while writing quickly.",
                confidence=0.26,
                evidence="Other terms in the step were rearranged accurately.",
            )
        )
    elif cat == "sign_error":
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-sign",
                category="sign_error",
                kind="procedural",
                title="Negative Sign Handling Error",
                description="Sign on one term flipped unexpectedly during subtraction or grouping.",
                confidence=0.58,
                evidence=evidence_summary,
            )
        )
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-slip",
                category="careless_slip",
                kind="slip",
                title="Copying Slip on '+' / '−'",
                description="Intended the right sign conceptually, but wrote the opposite sign on paper.",
                confidence=0.26,
                evidence="Only one sign differs from exact algebraic equivalence.",
            )
        )
    elif cat == "arithmetic_error":
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-arith",
                category="arithmetic_error",
                kind="slip",
                title="Mental Arithmetic Miscalculation",
                description="Algebraic method is sound, but constant addition, subtraction, or division slipped.",
                confidence=0.62,
                evidence=evidence_summary,
            )
        )
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-slip",
                category="careless_slip",
                kind="procedural",
                title="Incomplete Constant Combination",
                description="Combined constants inconsistently across sides.",
                confidence=0.22,
                evidence="Variable terms remain algebraically consistent.",
            )
        )
    else:
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-alg-mismatch",
                category="algebraic_mismatch",
                kind="procedural",
                title="Non-Equivalent Algebraic Move",
                description="An operation was applied asymmetrically across the equation, changing its solution set.",
                confidence=0.56,
                evidence=evidence_summary,
            )
        )
        hypotheses.append(
            MisconceptionHypothesis(
                id="hyp-slip",
                category="careless_slip",
                kind="slip",
                title="Transcription or Writing Slip",
                description="Skipped a mental step or dropped a term while rewriting the equation.",
                confidence=0.26,
                evidence="Multiple intermediate operations may have been combined at once.",
            )
        )

    hypotheses.append(
        MisconceptionHypothesis(
            id="hyp-ocr",
            category="ocr_misread",
            kind="ocr",
            title="Handwriting / OCR Misreading",
            description=(
                f"Step {faulty_step.step_number} (OCR confidence {round(ocr_conf * 100)}%) may have been misread "
                "from the photograph — never assume a maths mistake before checking."
            ),
            confidence=ocr_weight,
            evidence=f"OCR recognition confidence on Step {faulty_step.step_number} is {round(ocr_conf * 100)}%.",
        )
    )

    return _normalize_confidences(hypotheses)


def _previous_verified_expression(report: VerificationReport, step_no: int) -> str:
    if step_no > 1:
        prior = next(
            (sr for sr in report.step_results if sr.step_number == step_no - 1),
            None,
        )
        if prior:
            return prior.expression
    return report.question_expression


def _extract_nonzero_rhs(expr: str, target_variable: str) -> str:
    try:
        parsed = parse_math_step(expr, target_variable)
        if len(parsed.branches) == 1:
            l, r = parsed.branches[0]
            if r.is_number and r != 0:
                return str(r)
            if l.is_number and l != 0:
                return str(l)
    except Exception:
        pass
    return "k"


def _counterexample_pair(k_str: str) -> str:
    try:
        val = int(k_str)
        abs_v = abs(val)
        for d in range(2, abs_v):
            if abs_v % d == 0:
                other = val // d
                if abs(other) != abs_v and abs(d) != abs_v:
                    return f"{d} × {other} = {val}"
        return f"2 × ({k_str}/2) = {k_str}"
    except Exception:
        return f"two other numbers multiplying to {k_str}"


def _extract_bracket_factor(expr: str) -> tuple[str, str]:
    """Return (bracket_snippet, outside_multiplier) from an expression like '5*(x - 2) = 15'."""
    match = re.search(r"(-?\d+)\s*\*?\s*\(([^()]+)\)", expr)
    if match:
        mult = match.group(1)
        inside = match.group(2).strip()
        return f"{mult}({inside})", mult
    return expr, "the outside factor"


def select_diagnostic_probe(
    report: VerificationReport,
    faulty_step: StepVerificationResult,
    top_hypothesis: MisconceptionHypothesis,
) -> DiagnosticProbe:
    cat = faulty_step.error_category
    step_no = faulty_step.step_number
    prev_expr = _previous_verified_expression(report, step_no)
    curr_expr = faulty_step.expression

    if cat == "zero_product_misconception":
        k_str = _extract_nonzero_rhs(prev_expr, report.target_variable)
        pair_ex = _counterexample_pair(k_str)
        return DiagnosticProbe(
            probe_id="probe-zero-product",
            target_hypothesis_id=top_hypothesis.id,
            step_number=step_no,
            question=f"Before we change Step {step_no}: if two numbers multiply to {k_str} (a × b = {k_str}), must one of those numbers equal {k_str}?",
            context_note=(
                f"Checking Step {step_no} from '{prev_expr}': testing whether the Zero-Product Property was extended to '= {k_str}', or if this was a quick rush/OCR read."
            ),
            options=[
                ProbeOption(
                    id="yes_must_equal_k",
                    label=f"Yes — from '{prev_expr}', splitting into '{curr_expr}' should work.",
                    subtext="This feels like the same rule as when the right-hand side is 0.",
                ),
                ProbeOption(
                    id="no_counterexample",
                    label=f"No — {pair_ex} works without either factor equalling {k_str}. I rushed and treated it like '= 0'.",
                    subtext="I know the Zero-Product Property only works when the product equals 0.",
                ),
                ProbeOption(
                    id="ocr_or_read_error",
                    label=f"Wait — I misread '= {k_str}' or my handwriting was read wrong.",
                    subtext="Let me check the photo and edit the transcript.",
                ),
            ],
        )

    if cat == "distribution_error":
        bracket_snippet, outside_mult = _extract_bracket_factor(prev_expr)
        return DiagnosticProbe(
            probe_id="probe-distribution",
            target_hypothesis_id=top_hypothesis.id,
            step_number=step_no,
            question=f"Quick check on Step {step_no}: when expanding {bracket_snippet}, which terms inside the parentheses get multiplied by {outside_mult}?",
            context_note=f"Comparing '{prev_expr}' → '{curr_expr}' to check whether the distributive rule needs review or if this was a quick slip.",
            options=[
                ProbeOption(
                    id="only_first_term",
                    label="Only the first term inside the brackets, while the constant term stays unchanged.",
                    subtext=f"That is why I wrote '{curr_expr}'.",
                ),
                ProbeOption(
                    id="both_terms",
                    label=f"Every term inside the brackets gets multiplied by {outside_mult} — I missed the second term while writing quickly.",
                    subtext="I know the distributive rule; I slipped on the constant term.",
                ),
                ProbeOption(
                    id="ocr_or_read_error",
                    label=f"The photo misread my Step {step_no} line ('{curr_expr}').",
                    subtext="Let me double-check the transcript against my handwritten photo.",
                ),
            ],
        )

    if cat == "transposition_error":
        return DiagnosticProbe(
            probe_id="probe-transposition",
            target_hypothesis_id=top_hypothesis.id,
            step_number=step_no,
            question=f"Quick check on Step {step_no}: when moving a term across '=' from '{prev_expr}' to '{curr_expr}', what should happen to its sign?",
            context_note="Testing whether balancing inverse operations needs review or if it was a quick sign slip.",
            options=[
                ProbeOption(
                    id="stays_same",
                    label="It keeps its same sign on the other side.",
                    subtext="Moving a term across '=' doesn't change + or −.",
                ),
                ProbeOption(
                    id="flips_sign",
                    label="Its sign flips (+ ↔ −) because we apply the inverse operation to both sides — I just slipped!",
                    subtext="I know the balancing rule; I wrote the sign too quickly.",
                ),
                ProbeOption(
                    id="ocr_or_read_error",
                    label=f"My '+' or '−' sign on Step {step_no} was misread by OCR.",
                    subtext="Let me check the photo transcript.",
                ),
            ],
        )

    return DiagnosticProbe(
        probe_id="probe-general",
        target_hypothesis_id=top_hypothesis.id,
        step_number=step_no,
        question=f"Looking at Step {step_no} ('{curr_expr}') from '{prev_expr}', which statement best describes what happened?",
        context_note="Pinpointing whether we should review the underlying rule, do a quick self-fix, or fix OCR.",
        options=[
            ProbeOption(
                id="unsure_rule",
                label="I wasn't sure which algebraic rule applies to this transition.",
                subtext="Show me the core rule and guide me through rewriting this line.",
            ),
            ProbeOption(
                id="quick_slip",
                label="I know the rule — I made a quick arithmetic or sign slip.",
                subtext="Let me rewrite this step directly and check it with SymPy.",
            ),
            ProbeOption(
                id="ocr_or_read_error",
                label="The recognised line doesn't match what I actually wrote.",
                subtext="Let me edit the transcript first.",
            ),
        ],
    )


def build_investigation(report: VerificationReport) -> InvestigationState:
    """
    Build the initial InvestigationState from a VerificationReport.
    Guarantees that unsupported or uncertain results NEVER fabricate misconception hypotheses.
    """
    if not report.domain_supported or any(sr.status == "unsupported" for sr in report.step_results):
        return InvestigationState(
            session_id=report.session_id,
            status="unsupported_domain",
            hypotheses=[],
            probe=None,
            clarification_note=report.uncertainty_note or report.summary,
        )

    if any(sr.status == "uncertain" for sr in report.step_results):
        return InvestigationState(
            session_id=report.session_id,
            status="uncertain_evidence",
            hypotheses=[],
            probe=None,
            clarification_note=report.uncertainty_note or report.summary,
        )

    if report.all_steps_valid:
        return InvestigationState(session_id=report.session_id, status="no_error")

    if any(sr.status == "needs_clarification" for sr in report.step_results) and report.first_incorrect_step is None:
        return InvestigationState(
            session_id=report.session_id,
            status="needs_clarification",
            hypotheses=[],
            probe=None,
            clarification_note="Clarify the flagged transcript line before running diagnostic investigation.",
        )

    faulty = next((sr for sr in report.step_results if sr.is_first_error), None)
    if faulty is None:
        return InvestigationState(session_id=report.session_id, status="no_error")

    hypotheses = generate_hypotheses(report, faulty)
    probe = select_diagnostic_probe(report, faulty, hypotheses[0])

    return InvestigationState(
        session_id=report.session_id,
        status="awaiting_probe",
        first_break_step=faulty.step_number,
        hypotheses=hypotheses,
        probe=probe,
    )


def _interpret_free_text(probe_id: str, free_text: str) -> str:
    txt = free_text.strip().lower()
    if any(w in txt for w in ("ocr", "misread", "photo", "read wrong", "typo")):
        return "ocr_or_read_error"
    if probe_id == "probe-zero-product":
        if any(w in txt for w in ("no", "2*3", "2 x 3", "2 and 3", "zero", "rushed", "expand")):
            return "no_counterexample"
        return "yes_must_equal_k"
    if probe_id == "probe-distribution":
        if any(w in txt for w in ("both", "every", "all", "forgot", "slip")):
            return "both_terms"
        return "only_first_term"
    if probe_id == "probe-transposition":
        if any(w in txt for w in ("flip", "opposite", "inverse", "change", "slip")):
            return "flips_sign"
        return "stays_same"
    if any(w in txt for w in ("slip", "rushed", "forgot", "know")):
        return "quick_slip"
    return "unsure_rule"


def evaluate_probe_response(
    state: InvestigationState,
    report: VerificationReport,
    selected_option_id: Optional[str],
    free_text: Optional[str],
) -> ProbeEvaluationResponse:
    probe = state.probe
    if probe is None:
        raise ValueError("No active diagnostic probe on this session.")

    selected_opt = next((o for o in probe.options if o.id == selected_option_id), None)
    student_resp = StudentProbeResponse(
        selected_option_id=selected_opt.id if selected_opt else selected_option_id,
        selected_option_label=selected_opt.label if selected_opt else None,
        free_text=free_text.strip() if free_text and free_text.strip() else None,
    )

    choice = selected_option_id or _interpret_free_text(probe.probe_id, free_text or "")
    primary_cat = report.first_error_category

    updated: list[MisconceptionHypothesis] = []
    verdict = ""
    intervention: InterventionPlan

    if choice == "ocr_or_read_error":
        verdict = "OCR or reading mismatch reported — shifted focus to transcript verification without blaming the student."
        for h in state.hypotheses:
            mult = 5.5 if h.category == "ocr_misread" else 0.25
            updated.append(h.model_copy(update={"confidence": h.confidence * mult}))
        intervention = InterventionPlan(
            strategy="ocr_transcript_review",
            title="Let's double-check the transcript first",
            message=(
                "Never worry about an OCR or reading mismatch — edit the transcript on the left to match your photo, "
                "or rewrite the corrected step directly below."
            ),
            rewrite_instruction="Confirm or rewrite the intended line as written on paper:",
            rewrite_placeholder=report.question_expression,
        )
    elif choice in ("yes_must_equal_k", "only_first_term", "stays_same", "unsure_rule"):
        verdict = "Conceptual misconception confirmed by diagnostic probe — delivering targeted concept repair."
        for h in state.hypotheses:
            mult = 3.6 if h.kind in ("conceptual", "procedural") and h.category == primary_cat else 0.28
            updated.append(h.model_copy(update={"confidence": h.confidence * mult}))

        prev_expr = _previous_verified_expression(report, probe.step_number)
        if primary_cat == "zero_product_misconception":
            k_str = _extract_nonzero_rhs(prev_expr, report.target_variable)
            pair_ex = _counterexample_pair(k_str)
            coinc_note = (
                f" {report.coincidental_correctness.explanation}"
                if report.coincidental_correctness.detected
                else ""
            )
            intervention = InterventionPlan(
                strategy="concept_repair",
                title="Why Zero Is Special: The Zero-Product Property",
                message=(
                    f"When a × b = 0, at least one factor MUST be 0. "
                    f"When a × b = {k_str}, other pairs work ({pair_ex}) without either factor equalling {k_str}.{coinc_note}"
                ),
                key_rule="To use the Zero-Product Property, FIRST expand and move everything to one side so the right-hand side equals 0.",
                counterexample=f"Counterexample: {pair_ex}, yet neither factor equals {k_str}.",
                rewrite_instruction=f"Expand '{prev_expr}' and move {k_str} across to get '= 0' (you can write one or more lines):",
                rewrite_placeholder="Write your expanded '= 0' equation (one step per line)",
            )
        elif primary_cat == "distribution_error":
            bracket_snippet, outside_mult = _extract_bracket_factor(prev_expr)
            intervention = InterventionPlan(
                strategy="concept_repair",
                title="Distribute to Every Term Inside the Brackets",
                message=f"In '{prev_expr}', {outside_mult} outside the parentheses multiplies EVERY term inside {bracket_snippet} — both the variable term and the constant term with its sign.",
                key_rule="a(b + c) = a·b + a·c   and   a(b − c) = a·b − a·c",
                counterexample=f"Check {bracket_snippet}: make sure {outside_mult} multiplies every term inside the brackets.",
                rewrite_instruction=f"Rewrite Step {probe.step_number} after distributing {outside_mult} across every term in '{prev_expr}':",
                rewrite_placeholder="Write your corrected expanded equation",
            )
        elif primary_cat == "transposition_error":
            intervention = InterventionPlan(
                strategy="concept_repair",
                title="Keep Both Sides Balanced With Inverse Operations",
                message=f"Starting from '{prev_expr}', moving a term across '=' means doing the opposite operation on BOTH sides so equality holds.",
                key_rule="A − k = B  →  add k to both sides  →  A = B + k",
                counterexample="Every term that crosses '=' must flip its sign (+ ↔ −).",
                rewrite_instruction=f"Rewrite Step {probe.step_number} cleanly from '{prev_expr}' with balanced signs:",
                rewrite_placeholder="Write your balanced equation",
            )
        else:
            intervention = InterventionPlan(
                strategy="guided_scaffold",
                title="Repair One Algebraic Transformation at a Time",
                message=f"Apply one clean equivalent operation to both sides of '{prev_expr}' before moving on.",
                key_rule="Every line must preserve the exact same solution set as the line above it.",
                rewrite_instruction=f"Rewrite Step {probe.step_number} cleanly from '{prev_expr}':",
                rewrite_placeholder="Write your corrected step",
            )
    else:
        verdict = "Student demonstrated conceptual understanding on the probe — shifted confidence toward a quick slip."
        for h in state.hypotheses:
            mult = 4.2 if h.kind == "slip" else 0.35
            updated.append(h.model_copy(update={"confidence": h.confidence * mult}))

        prev_expr = _previous_verified_expression(report, probe.step_number)
        if primary_cat == "zero_product_misconception":
            k_str = _extract_nonzero_rhs(prev_expr, report.target_variable)
            pair_ex = _counterexample_pair(k_str)
            intervention = InterventionPlan(
                strategy="light_self_repair",
                title="You've Got the Rule — Now Make the Right Side Zero",
                message=(
                    f"Exactly right! Since {pair_ex} without either factor being {k_str}, you cannot split factors until the right-hand side is 0. "
                    f"Expand '{prev_expr}', subtract {k_str} from both sides, and factor the '= 0' equation."
                ),
                key_rule=f"Expand → move {k_str} across to get '= 0' → factor → solve.",
                rewrite_instruction=f"Write your repaired equation starting from '{prev_expr}' (one step per line):",
                rewrite_placeholder="Write your expanded '= 0' equation (one step per line)",
            )
        else:
            intervention = InterventionPlan(
                strategy="light_self_repair",
                title="Quick Self-Repair — You Already Know the Rule",
                message=f"Nice catch! Re-apply the rule carefully to '{prev_expr}' to rewrite Step {probe.step_number}, and SymPy will verify your fix.",
                rewrite_instruction=f"Rewrite Step {probe.step_number} from '{prev_expr}' (one step per line):",
                rewrite_placeholder="Write your corrected step",
            )

    normalized = _normalize_confidences(updated)
    return ProbeEvaluationResponse(
        session_id=report.session_id,
        probe_id=probe.probe_id,
        student_response=student_resp,
        rubric_verdict=verdict,
        updated_hypotheses=normalized,
        top_hypothesis=normalized[0],
        intervention=intervention,
        phrasing_source="deterministic_template",
    )


def _expressions_match(
    expr_a: Optional[str],
    expr_b: str,
    target_variable: str = "x",
) -> bool:
    """Return True if two equation strings are syntactically or algebraically identical."""
    if not expr_a or not expr_b:
        return False
    norm_a = re.sub(r"\s+", "", expr_a).replace("−", "-").replace("*", "")
    norm_b = re.sub(r"\s+", "", expr_b).replace("−", "-").replace("*", "")
    if norm_a == norm_b:
        return True
    try:
        var_sym = sp.Symbol(target_variable or "x")
        pa = parse_math_step(expr_a, target_variable)
        pb = parse_math_step(expr_b, target_variable)
        if len(pa.branches) == 1 and len(pb.branches) == 1:
            da = sp.expand(pa.branches[0][0] - pa.branches[0][1])
            db = sp.expand(pb.branches[0][0] - pb.branches[0][1])
            if sp.simplify(da - db) == 0 or sp.simplify(da + db) == 0:
                return True
            sa = set(sp.solve(da, var_sym))
            sb = set(sp.solve(db, var_sym))
            if sa and sa == sb and sp.Poly(da, var_sym).degree() == sp.Poly(db, var_sym).degree():
                # Distinguish different equations with same roots only if coefficients also match
                return sp.simplify(sp.expand(da / sp.Poly(da, var_sym).LC() - db / sp.Poly(db, var_sym).LC())) == 0
    except Exception:
        pass
    return False


def _select_distinct_twin(
    candidates: list[TwinProblem],
    original_expression: Optional[str],
    target_variable: str = "x",
) -> TwinProblem:
    """Pick the first candidate twin whose equation differs from original_expression."""
    for candidate in candidates:
        if not _expressions_match(original_expression, candidate.equation_expression, target_variable):
            return candidate
    return candidates[-1]


def _is_quadratic_context(topic: Optional[str], original_expression: Optional[str]) -> bool:
    if topic == "Factored quadratic equations":
        return True
    if not original_expression:
        return False
    try:
        parsed = parse_math_step(original_expression, "x")
        if parsed.branches:
            var_sym = sp.Symbol("x")
            l, r = parsed.branches[0]
            poly = sp.Poly(sp.expand(l - r), var_sym)
            return poly.degree() == 2
    except Exception:
        pass
    return False


def get_twin_problem_for_misconception(
    category: ErrorCategory,
    topic: Optional[str] = None,
    original_expression: Optional[str] = None,
) -> TwinProblem:
    is_quadratic = _is_quadratic_context(topic, original_expression)
    preserved_category: ErrorCategory = category if category != "none" else "arithmetic_error"

    if category == "zero_product_misconception":
        return _select_distinct_twin(
            [
                TwinProblem(
                    twin_id="twin-zero-product",
                    misconception_category="zero_product_misconception",
                    topic="Factored quadratic equations",
                    prompt="Transfer Check: Solve (x − 1)(x + 2) = 4",
                    equation_expression="(x - 1)*(x + 2) = 4",
                    target_variable="x",
                    guidance=(
                        "Show your expanded '= 0' equation and final roots — one step per line. "
                        "Watch out for the exact same '= 4' trap."
                    ),
                    placeholder="x^2 + x - 6 = 0\n(x + 3)(x - 2) = 0\nx = -3, x = 2",
                ),
                TwinProblem(
                    twin_id="twin-zero-product-alt",
                    misconception_category="zero_product_misconception",
                    topic="Factored quadratic equations",
                    prompt="Transfer Check: Solve (x − 3)(x + 1) = 5",
                    equation_expression="(x - 3)*(x + 1) = 5",
                    target_variable="x",
                    guidance=(
                        "Expand first and move 5 across so the right-hand side is 0, then factor and solve."
                    ),
                    placeholder="x^2 - 2x - 8 = 0\n(x - 4)(x + 2) = 0\nx = 4, x = -2",
                ),
            ],
            original_expression,
        )

    if category == "factoring_error":
        return _select_distinct_twin(
            [
                TwinProblem(
                    twin_id="twin-quadratic-factoring",
                    misconception_category="factoring_error",
                    topic="Factored quadratic equations",
                    prompt="Transfer Check: Solve x² − 5x + 6 = 0 by factoring",
                    equation_expression="x^2 - 5*x + 6 = 0",
                    target_variable="x",
                    guidance=(
                        "Factor the quadratic carefully and check that your factors expand back to x² − 5x + 6 = 0 before solving for x."
                    ),
                    placeholder="(x - 2)(x - 3) = 0\nx = 2, x = 3",
                ),
                TwinProblem(
                    twin_id="twin-quadratic-factoring-alt",
                    misconception_category="factoring_error",
                    topic="Factored quadratic equations",
                    prompt="Transfer Check: Solve x² + x − 12 = 0 by factoring",
                    equation_expression="x^2 + x - 12 = 0",
                    target_variable="x",
                    guidance=(
                        "Find two factors whose product is −12 and sum is +1, then solve each factor equal to 0."
                    ),
                    placeholder="(x + 4)(x - 3) = 0\nx = -4, x = 3",
                ),
            ],
            original_expression,
        )

    if category == "quadratic_formula_error":
        return _select_distinct_twin(
            [
                TwinProblem(
                    twin_id="twin-quadratic-formula",
                    misconception_category="quadratic_formula_error",
                    topic="Factored quadratic equations",
                    prompt="Transfer Check: Solve 2x² − 5x + 2 = 0",
                    equation_expression="2*x^2 - 5*x + 2 = 0",
                    target_variable="x",
                    guidance=(
                        "Identify a, b, and c with their signs, compute b² − 4ac carefully (or factor), and write both roots."
                    ),
                    placeholder="(2x - 1)(x - 2) = 0\nx = 1/2, x = 2",
                ),
                TwinProblem(
                    twin_id="twin-quadratic-formula-alt",
                    misconception_category="quadratic_formula_error",
                    topic="Factored quadratic equations",
                    prompt="Transfer Check: Solve 2x² + 3x − 2 = 0",
                    equation_expression="2*x^2 + 3*x - 2 = 0",
                    target_variable="x",
                    guidance=(
                        "Check the signs of a = 2, b = 3, c = −2 when computing the discriminant and both roots."
                    ),
                    placeholder="(2x - 1)(x + 2) = 0\nx = 1/2, x = -2",
                ),
            ],
            original_expression,
        )

    if is_quadratic:
        if category == "distribution_error":
            return _select_distinct_twin(
                [
                    TwinProblem(
                        twin_id="twin-quadratic-distribution",
                        misconception_category="distribution_error",
                        topic="Factored quadratic equations",
                        prompt="Transfer Check: Solve (x − 2)(x + 4) = 7",
                        equation_expression="(x - 2)*(x + 4) = 7",
                        target_variable="x",
                        guidance=(
                            "Expand every pair of terms in (x − 2)(x + 4) carefully, move 7 across to get '= 0', then factor and solve."
                        ),
                        placeholder="x^2 + 2x - 8 = 7\nx^2 + 2x - 15 = 0\nx = -5, x = 3",
                    ),
                    TwinProblem(
                        twin_id="twin-quadratic-distribution-alt",
                        misconception_category="distribution_error",
                        topic="Factored quadratic equations",
                        prompt="Transfer Check: Solve (x − 1)(x + 5) = 7",
                        equation_expression="(x - 1)*(x + 5) = 7",
                        target_variable="x",
                        guidance=(
                            "Distribute both terms of (x − 1) across (x + 5), rearrange to '= 0', and solve for both roots."
                        ),
                        placeholder="x^2 + 4x - 5 = 7\nx^2 + 4x - 12 = 0\nx = -6, x = 2",
                    ),
                ],
                original_expression,
            )
        if category == "transposition_error":
            return _select_distinct_twin(
                [
                    TwinProblem(
                        twin_id="twin-quadratic-transposition",
                        misconception_category="transposition_error",
                        topic="Factored quadratic equations",
                        prompt="Transfer Check: Solve (x + 1)(x − 4) = 6",
                        equation_expression="(x + 1)*(x - 4) = 6",
                        target_variable="x",
                        guidance=(
                            "Expand the product, then subtract 6 from both sides so the sign flips cleanly when moving across '='."
                        ),
                        placeholder="x^2 - 3x - 4 = 6\nx^2 - 3x - 10 = 0\nx = 5, x = -2",
                    ),
                    TwinProblem(
                        twin_id="twin-quadratic-transposition-alt",
                        misconception_category="transposition_error",
                        topic="Factored quadratic equations",
                        prompt="Transfer Check: Solve (x − 2)(x + 5) = 8",
                        equation_expression="(x - 2)*(x + 5) = 8",
                        target_variable="x",
                        guidance=(
                            "Expand first and flip the sign of 8 when bringing it to the left-hand side to form '= 0'."
                        ),
                        placeholder="x^2 + 3x - 10 = 8\nx^2 + 3x - 18 = 0\nx = -6, x = 3",
                    ),
                ],
                original_expression,
            )
        if category == "sign_error":
            return _select_distinct_twin(
                [
                    TwinProblem(
                        twin_id="twin-quadratic-sign",
                        misconception_category="sign_error",
                        topic="Factored quadratic equations",
                        prompt="Transfer Check: Solve (x − 3)(x − 1) = 8",
                        equation_expression="(x - 3)*(x - 1) = 8",
                        target_variable="x",
                        guidance=(
                            "Watch the negative signs when expanding (x − 3)(x − 1) and subtracting 8 to form '= 0'."
                        ),
                        placeholder="x^2 - 4x + 3 = 8\nx^2 - 4x - 5 = 0\nx = 5, x = -1",
                    ),
                    TwinProblem(
                        twin_id="twin-quadratic-sign-alt",
                        misconception_category="sign_error",
                        topic="Factored quadratic equations",
                        prompt="Transfer Check: Solve (x − 4)(x − 2) = 3",
                        equation_expression="(x - 4)*(x - 2) = 3",
                        target_variable="x",
                        guidance=(
                            "Track each negative sign carefully during expansion, rearrangement to '= 0', and factoring."
                        ),
                        placeholder="x^2 - 6x + 8 = 3\nx^2 - 6x + 5 = 0\nx = 5, x = 1",
                    ),
                ],
                original_expression,
            )
        return _select_distinct_twin(
            [
                TwinProblem(
                    twin_id=f"twin-quadratic-{preserved_category}",
                    misconception_category=preserved_category,
                    topic="Factored quadratic equations",
                    prompt="Transfer Check: Solve (x − 2)(x + 4) = 7",
                    equation_expression="(x - 2)*(x + 4) = 7",
                    target_variable="x",
                    guidance=(
                        "Expand cleanly, move all terms to one side to get '= 0', factor, and write both roots."
                    ),
                    placeholder="x^2 + 2x - 15 = 0\n(x + 5)(x - 3) = 0\nx = -5, x = 3",
                ),
                TwinProblem(
                    twin_id=f"twin-quadratic-{preserved_category}-alt",
                    misconception_category=preserved_category,
                    topic="Factored quadratic equations",
                    prompt="Transfer Check: Solve (x + 2)(x − 3) = 6",
                    equation_expression="(x + 2)*(x - 3) = 6",
                    target_variable="x",
                    guidance=(
                        "Expand cleanly, subtract 6 from both sides to get '= 0', factor, and find both roots."
                    ),
                    placeholder="x^2 - x - 12 = 0\n(x - 4)(x + 3) = 0\nx = 4, x = -3",
                ),
            ],
            original_expression,
        )

    if category == "distribution_error":
        return _select_distinct_twin(
            [
                TwinProblem(
                    twin_id="twin-distribution",
                    misconception_category="distribution_error",
                    topic="Distributive property",
                    prompt="Transfer Check: Solve 2(3x − 5) = 2x + 6",
                    equation_expression="2*(3*x - 5) = 2*x + 6",
                    target_variable="x",
                    guidance="Expand the brackets completely first, then solve for x (one step per line).",
                    placeholder="6x - 10 = 2x + 6\n4x = 16\nx = 4",
                ),
                TwinProblem(
                    twin_id="twin-distribution-alt",
                    misconception_category="distribution_error",
                    topic="Distributive property",
                    prompt="Transfer Check: Solve 4(2x − 3) = 3x + 8",
                    equation_expression="4*(2*x - 3) = 3*x + 8",
                    target_variable="x",
                    guidance="Multiply 4 by every term inside the brackets before isolating x.",
                    placeholder="8x - 12 = 3x + 8\n5x = 20\nx = 4",
                ),
            ],
            original_expression,
        )
    if category == "transposition_error":
        return _select_distinct_twin(
            [
                TwinProblem(
                    twin_id="twin-transposition",
                    misconception_category="transposition_error",
                    topic="Variables on both sides",
                    prompt="Transfer Check: Solve 5x − 4 = 2x + 11",
                    equation_expression="5*x - 4 = 2*x + 11",
                    target_variable="x",
                    guidance="Move x terms to one side and constants to the other, flipping signs across '='.",
                    placeholder="5x - 2x = 11 + 4\n3x = 15\nx = 5",
                ),
                TwinProblem(
                    twin_id="twin-transposition-alt",
                    misconception_category="transposition_error",
                    topic="Variables on both sides",
                    prompt="Transfer Check: Solve 6x − 7 = 2x + 9",
                    equation_expression="6*x - 7 = 2*x + 9",
                    target_variable="x",
                    guidance="Use inverse operations to move variable and constant terms cleanly across '='.",
                    placeholder="6x - 2x = 9 + 7\n4x = 16\nx = 4",
                ),
            ],
            original_expression,
        )
    if category == "sign_error":
        return _select_distinct_twin(
            [
                TwinProblem(
                    twin_id="twin-sign",
                    misconception_category="sign_error",
                    topic="Two-step equations",
                    prompt="Transfer Check: Solve 7 − 2(x − 3) = 9",
                    equation_expression="7 - 2*(x - 3) = 9",
                    target_variable="x",
                    guidance="Track the negative sign carefully when expanding −2(x − 3).",
                    placeholder="7 - 2x + 6 = 9\n13 - 2x = 9\nx = 2",
                ),
                TwinProblem(
                    twin_id="twin-sign-alt",
                    misconception_category="sign_error",
                    topic="Two-step equations",
                    prompt="Transfer Check: Solve 10 − 3(x − 2) = 7",
                    equation_expression="10 - 3*(x - 2) = 7",
                    target_variable="x",
                    guidance="Keep careful track of the negative sign when expanding −3(x − 2).",
                    placeholder="10 - 3x + 6 = 7\n16 - 3x = 7\nx = 3",
                ),
            ],
            original_expression,
        )
    return _select_distinct_twin(
        [
            TwinProblem(
                twin_id="twin-linear-general",
                misconception_category=preserved_category,
                topic="Two-step equations",
                prompt="Transfer Check: Solve 3x + 8 = 23",
                equation_expression="3*x + 8 = 23",
                target_variable="x",
                guidance="Isolate x step by step and double-check your arithmetic.",
                placeholder="3x = 15\nx = 5",
            ),
            TwinProblem(
                twin_id="twin-linear-general-alt",
                misconception_category=preserved_category,
                topic="Two-step equations",
                prompt="Transfer Check: Solve 4x + 5 = 29",
                equation_expression="4*x + 5 = 29",
                target_variable="x",
                guidance="Isolate x step by step and double-check your arithmetic.",
                placeholder="4x = 24\nx = 6",
            ),
        ],
        original_expression,
    )


_TWINS_BY_ID: dict[str, TwinProblem] = {
    t.twin_id: t
    for t in [
        get_twin_problem_for_misconception("zero_product_misconception"),
        get_twin_problem_for_misconception("zero_product_misconception", original_expression="(x - 1)*(x + 2) = 4"),
        get_twin_problem_for_misconception("factoring_error", topic="Factored quadratic equations"),
        get_twin_problem_for_misconception(
            "factoring_error", topic="Factored quadratic equations", original_expression="x^2 - 5*x + 6 = 0"
        ),
        get_twin_problem_for_misconception("quadratic_formula_error", topic="Factored quadratic equations"),
        get_twin_problem_for_misconception(
            "quadratic_formula_error",
            topic="Factored quadratic equations",
            original_expression="2*x^2 - 5*x + 2 = 0",
        ),
        get_twin_problem_for_misconception("distribution_error", topic="Factored quadratic equations"),
        get_twin_problem_for_misconception("transposition_error", topic="Factored quadratic equations"),
        get_twin_problem_for_misconception("sign_error", topic="Factored quadratic equations"),
        get_twin_problem_for_misconception("algebraic_mismatch", topic="Factored quadratic equations"),
        get_twin_problem_for_misconception("arithmetic_error", topic="Factored quadratic equations"),
        get_twin_problem_for_misconception("distribution_error"),
        get_twin_problem_for_misconception("transposition_error"),
        get_twin_problem_for_misconception("sign_error"),
        get_twin_problem_for_misconception("arithmetic_error"),
    ]
}


def verify_repaired_steps(
    session_id: str,
    learner_id: str,
    report: VerificationReport,
    rewritten_steps: list[str],
    registry: Optional[VerifierRegistry] = None,
) -> RepairStepResponse:
    """Independently verify student's rewritten step(s) through the shared VerifierRegistry."""
    cleaned_lines = [line.strip() for line in rewritten_steps if line.strip()]
    if not cleaned_lines:
        return RepairStepResponse(
            session_id=session_id,
            is_valid=False,
            is_complete_solution=False,
            feedback="Please write at least one repaired algebraic step.",
            step_results=[],
        )

    break_no = report.first_incorrect_step or 1
    anchor_expr = report.question_expression
    if break_no > 1:
        prior = next(
            (s for s in report.step_results if s.step_number == break_no - 1 and s.status == "verified"),
            None,
        )
        if prior:
            anchor_expr = prior.expression

    confirmed_inputs = [
        ConfirmedStepInput(step_number=break_no + idx, expression=expr, confirmed=True)
        for idx, expr in enumerate(cleaned_lines)
    ]

    active_registry = registry or default_verifier_registry
    ctx = MathematicalContext(
        topic=report.topic,
        question_expression=anchor_expr,
        target_variable=report.target_variable,
    )
    verifier = active_registry.resolve(ctx)
    repair_res = verifier.verify_sequence(session_id, learner_id, ctx, confirmed_inputs)
    step_results = [o.to_step_result() for o in repair_res.step_outcomes]

    if not repair_res.all_steps_valid:
        first_bad = next(
            (s for s in step_results if s.is_first_error or s.status in ("needs_clarification", "uncertain", "unsupported")),
            None,
        )
        msg = first_bad.sympy_explanation if first_bad else repair_res.summary
        return RepairStepResponse(
            session_id=session_id,
            is_valid=False,
            is_complete_solution=False,
            feedback=f"Not repaired yet: {msg}",
            step_results=step_results,
        )

    if len(cleaned_lines) == 1:
        try:
            a_parsed = parse_math_step(anchor_expr, report.target_variable)
            c_parsed = parse_math_step(cleaned_lines[0], report.target_variable)
            if a_parsed.raw_cleaned.replace(" ", "") == c_parsed.raw_cleaned.replace(" ", ""):
                return RepairStepResponse(
                    session_id=session_id,
                    is_valid=False,
                    is_complete_solution=False,
                    feedback="That line is identical to the previous step — apply the repaired transformation (for example, expand or move terms).",
                    step_results=step_results,
                )
        except Exception:
            pass

    twin = get_twin_problem_for_misconception(
        report.first_error_category,
        topic=report.topic,
        original_expression=report.question_expression,
    )
    feedback = (
        "SymPy verified your repaired steps and final solution! "
        "Now try this twin problem to test whether the concept transfers."
        if repair_res.is_complete_solution
        else "SymPy verified your repaired equation — the reasoning break is fixed! "
        "Now test your repair on this misconception-keyed twin problem."
    )

    return RepairStepResponse(
        session_id=session_id,
        is_valid=True,
        is_complete_solution=repair_res.is_complete_solution,
        feedback=feedback,
        step_results=step_results,
        twin_problem=twin,
    )


def verify_twin_transfer(
    session_id: str,
    learner_id: str,
    twin_id: str,
    student_steps: list[str],
    registry: Optional[VerifierRegistry] = None,
    twin_problem: Optional[TwinProblem] = None,
) -> TwinCheckResponse:
    twin = twin_problem if twin_problem is not None else _TWINS_BY_ID.get(twin_id)
    if twin is None:
        return TwinCheckResponse(
            twin_id=twin_id,
            transfer_passed=False,
            feedback="Unknown twin transfer problem.",
        )

    cleaned = [s.strip() for s in student_steps if s.strip()]
    if not cleaned:
        return TwinCheckResponse(
            twin_id=twin_id,
            transfer_passed=False,
            feedback="Enter your steps (or final solution) for the twin problem.",
        )

    confirmed = [
        ConfirmedStepInput(step_number=idx + 1, expression=line, confirmed=True)
        for idx, line in enumerate(cleaned)
    ]

    active_registry = registry or default_verifier_registry
    ctx = MathematicalContext(
        topic=twin.topic,
        question_expression=twin.equation_expression,
        target_variable=twin.target_variable,
    )
    verifier = active_registry.resolve(ctx)
    rep = verifier.verify_sequence(f"{session_id}-twin", learner_id, ctx, confirmed)
    step_results = [o.to_step_result() for o in rep.step_outcomes]

    if rep.all_steps_valid and rep.is_complete_solution:
        return TwinCheckResponse(
            twin_id=twin_id,
            transfer_passed=True,
            same_misconception_recurred=False,
            detected_category="none",
            feedback="Transfer verified by SymPy! You avoided the original trap and solved the twin problem cleanly.",
            step_results=step_results,
            mastery_bonus=8,
        )

    if rep.all_steps_valid and not rep.is_complete_solution:
        return TwinCheckResponse(
            twin_id=twin_id,
            transfer_passed=False,
            same_misconception_recurred=False,
            detected_category="incomplete_solution",
            feedback=f"Good setup — every line so far is valid! Add one last line isolating {twin.target_variable} to complete the transfer check.",
            step_results=step_results,
        )

    recurred = rep.first_error_category == twin.misconception_category
    first_bad = next(
        (s for s in step_results if s.is_first_error or s.status in ("needs_clarification", "uncertain")),
        None,
    )
    detail = first_bad.sympy_explanation if first_bad else rep.summary
    prefix = (
        "Careful — the same misconception appeared again on this twin problem! "
        if recurred
        else "Check your step on this twin problem: "
    )
    return TwinCheckResponse(
        twin_id=twin_id,
        transfer_passed=False,
        same_misconception_recurred=recurred,
        detected_category=rep.first_error_category,
        feedback=prefix + detail,
        step_results=step_results,
    )
