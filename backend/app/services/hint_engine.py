from __future__ import annotations

import re
from typing import Literal, Optional

import sympy as sp
from pydantic import BaseModel, Field

from ..config import settings
from ..models import (
    ErrorCategory,
    HintResponse,
    LearnerPersona,
    StepVerificationResult,
    VerificationReport,
)
from .math_verifier import parse_math_step


def _contains_answer_leak(text: str, question_expression: str, target_variable: str) -> bool:
    """
    Deterministic SymPy guard across L1, L2, and L3:
    Detects direct equation leaks ('x = -4') AND natural-language leaks
    ('x is 6', 'x equals -4', 'answer is 5', 'solution is 3', 'roots are -4 and 3').
    """
    try:
        parsed = parse_math_step(question_expression, target_variable)
        if not parsed.branches:
            return False
        var_sym = sp.Symbol(target_variable or "x")
        l, r = parsed.branches[0]
        sols = sp.solve(sp.simplify(l - r), var_sym)
    except Exception:
        return False

    if not sols:
        return False

    lower = text.lower().replace("−", "-").replace("–", "-")
    var_name = re.escape((target_variable or "x").lower())

    candidate_tokens: set[str] = set()
    for sol in sols:
        simp = sp.simplify(sol)
        candidate_tokens.add(str(simp))
        try:
            fval = float(simp.evalf())
            if fval.is_integer():
                candidate_tokens.add(str(int(fval)))
            else:
                candidate_tokens.add(f"{fval:g}")
        except Exception:
            pass

    for tok in candidate_tokens:
        esc = re.escape(tok)
        patterns = [
            rf"\b{var_name}\s*(?:==|=|is|equals|becomes|gives)\s*{esc}(?!\d)",
            rf"\b(?:answer|solution|value|root|result)(?:\s+for\s+{var_name})?\s*(?:is|equals|=|:)\s*{esc}(?!\d)",
            rf"\b(?:roots|solutions|answers)\s*(?:are|is|=|:)[^\n.]*?(?<![\d.]){esc}(?!\d)",
        ]
        if any(re.search(pat, lower) for pat in patterns):
            return True
    return False

LEVEL_TITLES: dict[int, str] = {
    1: "L1 · Gentle Nudge",
    2: "L2 · Focused Diagnostic",
    3: "L3 · Guided Step Scaffold",
}


class _GeminiHintPayload(BaseModel):
    hint_text: str = Field(description="Concise, encouraging pedagogical hint without giving away the final answer.")
    guiding_question: str = Field(description="One direct question prompting the student to inspect and fix the faulty step.")
    scaffold_prompt: Optional[str] = Field(
        default=None,
        description="Only for Level 3: a partial fill-in-the-blank structure for ONLY the faulty step, never the final roots/solution.",
    )


def _persona_adaptation_note(persona: LearnerPersona, level: int) -> str:
    if persona == "Quick Learner":
        return (
            "Adapted for Quick Learner: concise cue to spark self-correction."
            if level == 1
            else "Adapted for Quick Learner: crisp diagnostic pointer without extra hand-holding."
        )
    if persona == "Needs Scaffolding":
        return (
            "Adapted for Confused Learner: calm, bite-sized check focused on one operation at a time."
            if level < 3
            else "Adapted for Confused Learner: concrete step-by-step scaffold isolating only this single transformation."
        )
    return "Adapted for Steady Builder: balanced conceptual and procedural guidance."


def _template_hint(
    report: VerificationReport,
    faulty_step: StepVerificationResult,
    prev_expression: str,
    level: Literal[1, 2, 3],
    persona: LearnerPersona,
) -> HintResponse:
    step_no = faulty_step.step_number
    cat: ErrorCategory = faulty_step.error_category
    curr_expr = faulty_step.expression
    diff_note = faulty_step.difference_expr

    if cat == "zero_product_misconception":
        if level == 1:
            hint_text = (
                f"Pause at Step {step_no}. Setting each bracket separately equal to the right-hand side "
                "is a special rule that only works for ONE specific number on the right-hand side."
            )
            guiding_q = "Check the number on the right-hand side of the equation above — is it 0, or something else?"
            scaffold = None
        elif level == 2:
            hint_text = (
                f"In Step {step_no} ('{curr_expr}'), the Zero-Product Property was applied even though the product equals a non-zero number. "
                "Remember: 2 × 3 = 6 without either number being 6! You need '= 0' on one side before you can split factors."
            )
            guiding_q = f"What happens if you first expand the left side of '{prev_expression}' and move the right-hand constant across?"
            scaffold = None
        else:
            hint_text = (
                f"Let's repair ONLY Step {step_no}: expand the two brackets in '{prev_expression}', "
                "then subtract the right-hand constant from both sides so the equation equals 0."
            )
            guiding_q = "Write the expanded '= 0' equation first before factoring again."
            scaffold = f"Expand {prev_expression}  →  x² + ( ? )x + ( ? ) = right side  →  bring constant over to get '= 0'"

    elif cat == "sign_error":
        if level == 1:
            hint_text = (
                f"Look closely at the plus and minus signs in Step {step_no} compared with the line right above it."
            )
            guiding_q = f"If you reverse your move on Step {step_no}, does every term keep the exact same sign as '{prev_expression}'?"
            scaffold = None
        elif level == 2:
            hint_text = (
                f"In Step {step_no} ('{curr_expr}'), SymPy detected a sign flip on one term. "
                "Check each minus sign right before a term or bracket."
            )
            guiding_q = "Which term changed from '+' to '−' (or '−' to '+') unexpectedly?"
            scaffold = None
        else:
            hint_text = (
                f"Let's repair ONLY Step {step_no} from '{prev_expression}' by checking the sign on each term one by one."
            )
            guiding_q = f"Rewrite Step {step_no} with the corrected sign."
            scaffold = f"Start from {prev_expression}  →  verify each term's sign carefully"

    elif cat == "distribution_error":
        if level == 1:
            hint_text = (
                f"Pause at Step {step_no}. Whenever a number sits outside parentheses, it applies to EVERY term inside — not just the first one."
            )
            guiding_q = f"Look back at '{prev_expression}'. Did the outside multiplier reach every term inside the brackets?"
            scaffold = None
        elif level == 2:
            hint_text = (
                f"In Step {step_no} ('{curr_expr}'), the variable term was multiplied, but the constant term inside the parentheses was left unchanged"
                + (f" (creating a difference of {diff_note})." if diff_note else ".")
            )
            guiding_q = "Multiply the outside number by the FIRST term AND by the SECOND term inside the parentheses — what two terms do you get?"
            scaffold = None
        else:
            hint_text = (
                f"Let's expand ONLY the bracket in '{prev_expression}' using a(b + c) = a·b + a·c before solving the rest of the equation."
            )
            guiding_q = f"Fill in the missing second product to form the corrected Step {step_no}:"
            scaffold = f"From {prev_expression}:  (outside × first term) − (outside × second term) = right-hand side"

    elif cat == "transposition_error":
        if level == 1:
            hint_text = (
                f"Check how terms moved across the '=' sign between '{prev_expression}' and Step {step_no}. "
                "An equation stays balanced only when you perform the same inverse operation on both sides."
            )
            guiding_q = "Which term crossed the '=' sign without flipping its operation (+ ↔ −)?"
            scaffold = None
        elif level == 2:
            hint_text = (
                f"In Step {step_no} ('{curr_expr}'), a term moved to the opposite side while keeping its original sign"
                + (f" (SymPy mismatch: {diff_note})." if diff_note else ".")
            )
            guiding_q = "To cancel that term on its original side, should you add it or subtract it on BOTH sides?"
            scaffold = None
        else:
            hint_text = (
                f"Apply the balancing rule to '{prev_expression}' one term at a time, flipping the sign of every term that crosses '='."
            )
            guiding_q = f"Write just the balanced next line for Step {step_no}."
            scaffold = f"Start from {prev_expression}  →  add/subtract the same term on BOTH sides  →  combine like terms"

    elif cat == "arithmetic_error":
        if level == 1:
            hint_text = (
                f"Your algebraic structure in Step {step_no} is on the right track! Double-check the plain number calculation on this line."
            )
            guiding_q = f"Re-compute the constants from '{prev_expression}' — does your arithmetic match '{curr_expr}'?"
            scaffold = None
        elif level == 2:
            hint_text = (
                f"SymPy confirmed the variable terms are right, but the numeric constant in Step {step_no} is off"
                + (f" by {diff_note}." if diff_note else ".")
            )
            guiding_q = "Recalculate the constant arithmetic on this single line slowly."
            scaffold = None
        else:
            hint_text = f"Isolate just the numbers in '{prev_expression}' and compute them step by step."
            guiding_q = f"What is the corrected constant value for Step {step_no}?"
            scaffold = f"Keep variable terms from {prev_expression} unchanged → re-evaluate only the constant arithmetic"

    else:
        if level == 1:
            hint_text = (
                f"Look closely at the jump from '{prev_expression}' to Step {step_no} ('{curr_expr}'). "
                "One operation changed the solution set of the equation."
            )
            guiding_q = "What single operation did you intend between these two lines, and does it keep both sides equivalent?"
            scaffold = None
        elif level == 2:
            hint_text = (
                f"SymPy found that Step {step_no} ('{curr_expr}') is not equivalent to '{prev_expression}'. "
                f"{faulty_step.sympy_explanation}"
            )
            guiding_q = "Compare each term on both sides — which transformation broke equivalence?"
            scaffold = None
        else:
            hint_text = (
                f"Redo ONLY the transition from '{prev_expression}' using one legal algebraic move."
            )
            guiding_q = f"Write just the single corrected line for Step {step_no}."
            scaffold = f"Start cleanly from: {prev_expression}  →  apply ONE valid move"

    return HintResponse(
        session_id=report.session_id,
        step_number=step_no,
        level=level,
        level_title=LEVEL_TITLES[level],
        hint_text=hint_text,
        guiding_question=guiding_q,
        scaffold_prompt=scaffold,
        source="template_fallback",
        learner_adaptation_note=_persona_adaptation_note(persona, level),
        does_not_reveal_solution=True,
    )


def _generate_gemini_hint(
    report: VerificationReport,
    faulty_step: StepVerificationResult,
    prev_expression: str,
    level: Literal[1, 2, 3],
    persona: LearnerPersona,
) -> Optional[HintResponse]:
    if not settings.has_gemini_key:
        return None
    try:
        from google import genai
    except ImportError:
        return None

    level_rules = {
        1: (
            "LEVEL 1 (Gentle Conceptual Nudge): Give a brief 1-2 sentence conceptual nudge pointing to the rule to check "
            "at the highlighted step. NEVER reveal the corrected equation or any final numeric roots/answers."
        ),
        2: (
            "LEVEL 2 (Targeted Diagnostic): Name the exact kind of mistake SymPy detected and zoom in on the specific part "
            "of the highlighted step that broke equivalence. Ask one focused diagnostic question. NEVER reveal the final answer."
        ),
        3: (
            "LEVEL 3 (Scaffolded Single-Step Prompt): Provide a partial fill-in-the-blank scaffold ONLY for fixing this single "
            "incorrect step (using '?' blanks). STILL DO NOT reveal the final solved value of the variable."
        ),
    }

    prompt = f"""You are StepWise, a warm, encouraging mathematics tutor.
SymPy has ALREADY independently verified the student's work. Trust SymPy's verdict 100% — use AI ONLY to phrase verified facts pedagogically.

Context:
- Topic: {report.topic}
- Original Equation: {report.question_expression}
- Target Variable: {report.target_variable}
- Previous Verified Line: {prev_expression}
- First Reasoning Break (Step {faulty_step.step_number}): {faulty_step.expression}
- SymPy Error Category: {faulty_step.error_category}
- SymPy Diagnostic: {faulty_step.sympy_explanation}
- Learner Profile: {persona}

Pedagogical Instructions:
- {level_rules[level]}
- STRICT RULE: NEVER reveal the complete solution or final roots/answer.
Return valid JSON matching the schema.
"""

    client = genai.Client(api_key=settings.gemini_api_key.strip())
    models = [settings.gemini_hint_model, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    seen: list[str] = []
    for m in models:
        if not m or m in seen:
            continue
        seen.append(m)
        try:
            interaction = client.interactions.create(
                model=m,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": _GeminiHintPayload.model_json_schema(),
                },
                timeout=12.0,
            )
            raw = interaction.output_text or ""
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
            payload = _GeminiHintPayload.model_validate_json(raw)
            return HintResponse(
                session_id=report.session_id,
                step_number=faulty_step.step_number,
                level=level,
                level_title=LEVEL_TITLES[level],
                hint_text=payload.hint_text,
                guiding_question=payload.guiding_question,
                scaffold_prompt=payload.scaffold_prompt if level == 3 else None,
                source="gemini",
                learner_adaptation_note=_persona_adaptation_note(persona, level),
                does_not_reveal_solution=True,
            )
        except Exception:
            continue
    return None


def generate_progressive_hint(
    report: VerificationReport,
    level: Literal[1, 2, 3],
    persona: LearnerPersona,
) -> HintResponse:
    if report.first_incorrect_step is None:
        last_step = report.step_results[-1]
        if level == 1:
            hint_text = "Every step you wrote is mathematically sound! You're one step away from stating the final value."
            guiding_q = f"How can you isolate '{report.target_variable}' cleanly from '{last_step.expression}'?"
            scaffold = None
        elif level == 2:
            hint_text = (
                f"Look at your last verified line '{last_step.expression}'. "
                "If it is a product equal to zero, set each factor equal to zero; if it is linear, isolate the variable."
            )
            guiding_q = f"What equation(s) do you get when you solve '{last_step.expression}' for {report.target_variable}?"
            scaffold = None
        else:
            hint_text = "Take your last verified line and isolate the variable on the left side with coefficient 1."
            guiding_q = f"Write the final line as {report.target_variable} = ?"
            scaffold = f"From {last_step.expression}  →  {report.target_variable} = ?"

        return HintResponse(
            session_id=report.session_id,
            step_number=last_step.step_number,
            level=level,
            level_title=LEVEL_TITLES[level],
            hint_text=hint_text,
            guiding_question=guiding_q,
            scaffold_prompt=scaffold,
            source="template_fallback",
            learner_adaptation_note=_persona_adaptation_note(persona, level),
            does_not_reveal_solution=True,
        )

    faulty_idx = next(
        (i for i, sr in enumerate(report.step_results) if sr.step_number == report.first_incorrect_step),
        0,
    )
    faulty_step = report.step_results[faulty_idx]
    prev_expression = (
        report.step_results[faulty_idx - 1].expression
        if faulty_idx > 0
        else report.question_expression
    )

    gemini_hint = _generate_gemini_hint(report, faulty_step, prev_expression, level, persona)
    if gemini_hint is not None:
        combined = f"{gemini_hint.hint_text} {gemini_hint.guiding_question} {gemini_hint.scaffold_prompt or ''}"
        if _contains_answer_leak(combined, report.question_expression, report.target_variable):
            # Reject leaky LLM phrasing across ALL hint levels (L1, L2, L3) and return safe template
            return _template_hint(report, faulty_step, prev_expression, level, persona)
        return gemini_hint

    return _template_hint(report, faulty_step, prev_expression, level, persona)
