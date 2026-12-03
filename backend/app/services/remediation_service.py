from __future__ import annotations

from dataclasses import dataclass

import sympy as sp

from ..models import (
    BridgeCheckResponse,
    BridgeQuestion,
    ConceptCard,
    ErrorCategory,
    RemediationResponse,
    TopicName,
)
from .math_verifier import parse_math_step


@dataclass(frozen=True)
class _BridgeQuestionSpec:
    id: str
    prompt: str
    hint: str
    placeholder: str
    expected_expression: str
    target_variable: str
    mode: str  # "expression" | "equation"


_CONCEPT_CARDS: dict[str, ConceptCard] = {
    "distribution_error": ConceptCard(
        title="The Distributive Property: Multiply Every Term Inside",
        misconception_category="distribution_error",
        rule_formula="a(b + c) = a·b + a·c   and   a(b − c) = a·b − a·c",
        explanation=(
            "A factor sitting outside parentheses multiplies EVERY term inside the brackets, "
            "including the second constant term and its sign."
        ),
        worked_micro_example="Example: 4(x − 3) = 4·x − 4·3 = 4x − 12  (not 4x − 3).",
        common_trap="Multiplying only the first variable term and copying the constant term unchanged.",
    ),
    "transposition_error": ConceptCard(
        title="Balancing Equations: Inverse Operations Across '='",
        misconception_category="transposition_error",
        rule_formula="If A + k = B, then A = B − k   |   If A − k = B, then A = B + k",
        explanation=(
            "Moving a term across the '=' sign is a shortcut for doing the opposite operation on BOTH sides. "
            "Every term that crosses '=' must flip its sign (+ ↔ −)."
        ),
        worked_micro_example="Example: 5x = 2x + 9  →  subtract 2x on both sides  →  5x − 2x = 9  →  3x = 9.",
        common_trap="Carrying a term to the other side while keeping its original sign.",
    ),
    "sign_error": ConceptCard(
        title="Tracking Negative Signs Carefully",
        misconception_category="sign_error",
        rule_formula="−(a − b) = −a + b   |   (−) × (+) = (−)   |   (−) × (−) = (+)",
        explanation=(
            "A minus sign belongs to the term immediately after it. When expanding or combining terms, "
            "carry each term's sign with it."
        ),
        worked_micro_example="Example: 2x − (x − 5) = 2x − x + 5 = x + 5.",
        common_trap="Dropping a minus sign on the second term or combining −a − b as a − b.",
    ),
    "arithmetic_error": ConceptCard(
        title="Checking Constant Arithmetic Step by Step",
        misconception_category="arithmetic_error",
        rule_formula="Keep variable terms separate; double-check signed integer arithmetic.",
        explanation=(
            "When your algebra setup is right, isolate the plain number calculation on a scratch line "
            "and check whether the signs add or cancel."
        ),
        worked_micro_example="Example: 8 + 12 = 20 and 20 ÷ 4 = 5 (verify by plugging x = 5 back in).",
        common_trap="Rushing mental addition/division after finishing the algebraic rearrangement.",
    ),
}

_BRIDGE_BANK: dict[str, list[_BridgeQuestionSpec]] = {
    "distribution_error": [
        _BridgeQuestionSpec(
            id="bridge-dist-1",
            prompt="Bridge 1: Expand 3(x − 4) completely (expression only).",
            hint="Multiply 3 by x, and also multiply 3 by −4.",
            placeholder="e.g. 3x - 12",
            expected_expression="3*x - 12",
            target_variable="x",
            mode="expression",
        ),
        _BridgeQuestionSpec(
            id="bridge-dist-2",
            prompt="Bridge 2: Expand 2(3x − 5) completely (expression only).",
            hint="Compute 2 × 3x and 2 × (−5).",
            placeholder="e.g. 6x - 10",
            expected_expression="6*x - 10",
            target_variable="x",
            mode="expression",
        ),
    ],
    "transposition_error": [
        _BridgeQuestionSpec(
            id="bridge-trans-1",
            prompt="Bridge 1: Starting from x − 7 = 5, move −7 across '='. What is x?",
            hint="Add 7 to BOTH sides: x = 5 + 7.",
            placeholder="e.g. x = 12",
            expected_expression="x = 12",
            target_variable="x",
            mode="equation",
        ),
        _BridgeQuestionSpec(
            id="bridge-trans-2",
            prompt="Bridge 2: Starting from 5x = 2x + 9, subtract 2x from both sides. Write the simplified equation.",
            hint="5x − 2x = 9 simplifies to 3x = 9.",
            placeholder="e.g. 3x = 9",
            expected_expression="3*x = 9",
            target_variable="x",
            mode="equation",
        ),
    ],
    "sign_error": [
        _BridgeQuestionSpec(
            id="bridge-sign-1",
            prompt="Bridge 1: Simplify 5 − (−3).",
            hint="Subtracting a negative adds: 5 + 3.",
            placeholder="e.g. 8",
            expected_expression="8",
            target_variable="x",
            mode="expression",
        ),
        _BridgeQuestionSpec(
            id="bridge-sign-2",
            prompt="Bridge 2: Expand −2(x − 4).",
            hint="Watch both signs: (−2)(x) and (−2)(−4).",
            placeholder="e.g. -2x + 8",
            expected_expression="-2*x + 8",
            target_variable="x",
            mode="expression",
        ),
    ],
    "arithmetic_error": [
        _BridgeQuestionSpec(
            id="bridge-arith-1",
            prompt="Bridge 1: Solve 4x = 20 for x.",
            hint="Divide both sides by 4.",
            placeholder="e.g. x = 5",
            expected_expression="x = 5",
            target_variable="x",
            mode="equation",
        ),
        _BridgeQuestionSpec(
            id="bridge-arith-2",
            prompt="Bridge 2: Solve 3x + 6 = 18 for x.",
            hint="Subtract 6 first, then divide by 3.",
            placeholder="e.g. x = 4",
            expected_expression="x = 4",
            target_variable="x",
            mode="equation",
        ),
    ],
}

_ALL_BRIDGES_BY_ID: dict[str, _BridgeQuestionSpec] = {
    spec.id: spec for specs in _BRIDGE_BANK.values() for spec in specs
}


def build_remediation_pack(
    session_id: str,
    topic: TopicName,
    error_category: ErrorCategory,
) -> RemediationResponse:
    key = error_category if error_category in _CONCEPT_CARDS else (
        "distribution_error" if topic == "Distributive property" else "transposition_error"
    )
    card = _CONCEPT_CARDS[key]
    specs = _BRIDGE_BANK[key]
    return RemediationResponse(
        session_id=session_id,
        topic=topic,
        concept_card=card,
        bridge_questions=[
            BridgeQuestion(
                id=s.id,
                prompt=s.prompt,
                hint=s.hint,
                placeholder=s.placeholder,
            )
            for s in specs
        ],
    )


def verify_bridge_answer(question_id: str, student_answer: str) -> BridgeCheckResponse:
    """Independently verify a bridge warm-up answer using SymPy."""
    spec = _ALL_BRIDGES_BY_ID.get(question_id)
    if spec is None:
        return BridgeCheckResponse(
            question_id=question_id,
            is_correct=False,
            feedback="Unknown bridge question.",
        )

    try:
        expected_parsed = parse_math_step(spec.expected_expression, spec.target_variable)
        student_parsed = parse_math_step(student_answer, spec.target_variable)
    except Exception:
        return BridgeCheckResponse(
            question_id=question_id,
            is_correct=False,
            feedback="SymPy could not read that notation. Try plain algebra like '3x - 12' or 'x = 12'.",
        )

    if spec.mode == "expression":
        if student_parsed.kind == "expression" and student_parsed.expr is not None and expected_parsed.expr is not None:
            # Ensure the student actually expanded parentheses rather than copying the unexpanded prompt
            if "(" in student_answer and ")" in student_answer:
                return BridgeCheckResponse(
                    question_id=question_id,
                    is_correct=False,
                    feedback="Expand the parentheses completely so no brackets remain.",
                )
            if sp.simplify(sp.expand(student_parsed.expr - expected_parsed.expr)) == 0:
                return BridgeCheckResponse(
                    question_id=question_id,
                    is_correct=True,
                    feedback="SymPy verified! You applied the rule cleanly to every term.",
                    mastery_bonus=4,
                )
        return BridgeCheckResponse(
            question_id=question_id,
            is_correct=False,
            feedback=f"Not quite equivalent yet. Hint: {spec.hint}",
        )

    # Equation mode (allow either full equation like 'x = 12' or bare numeric answer '12' when expected is 'x = 12')
    var_sym = sp.Symbol(spec.target_variable)
    exp_l, exp_r = expected_parsed.branches[0]
    exp_sols = set(sp.solve(sp.simplify(exp_l - exp_r), var_sym))

    if student_parsed.branches:
        st_l, st_r = student_parsed.branches[0]
        st_sols = set(sp.solve(sp.simplify(st_l - st_r), var_sym))
        if st_sols == exp_sols and len(st_sols) > 0:
            return BridgeCheckResponse(
                question_id=question_id,
                is_correct=True,
                feedback="SymPy verified! Both sides are balanced accurately.",
                mastery_bonus=4,
            )
    elif student_parsed.kind == "expression" and student_parsed.expr is not None and exp_l == var_sym:
        if sp.simplify(student_parsed.expr - exp_r) == 0:
            return BridgeCheckResponse(
                question_id=question_id,
                is_correct=True,
                feedback="SymPy verified! That matches the balanced value of x.",
                mastery_bonus=4,
            )

    return BridgeCheckResponse(
        question_id=question_id,
        is_correct=False,
        feedback=f"Not balanced yet. Hint: {spec.hint}",
    )

