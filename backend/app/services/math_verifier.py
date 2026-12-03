from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from ..models import (
    CoincidentalCorrectnessInfo,
    ConfirmedStepInput,
    ErrorCategory,
    StepVerificationResult,
    TopicName,
    VerificationReport,
)

TRANSFORMATIONS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)

ALLOWED_LOCALS: dict[str, object] = {
    "sqrt": sp.sqrt,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "cot": sp.cot,
    "sec": sp.sec,
    "csc": sp.csc,
    "pi": sp.pi,
    "abs": sp.Abs,
    "Abs": sp.Abs,
    "Rational": sp.Rational,
}


@dataclass
class ParsedStep:
    kind: str  # "equation_branches" | "expression" | "coeff_assignment" | "chained_equation"
    branches: list[tuple[sp.Expr, sp.Expr]]
    expr: Optional[sp.Expr] = None
    assignments: Optional[dict[str, sp.Expr]] = None
    chained_parts: Optional[list[sp.Expr]] = None
    latex_repr: Optional[str] = None
    raw_cleaned: str = ""


def _replace_latex_frac(text: str) -> str:
    pattern = re.compile(r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}")
    prev = None
    while prev != text:
        prev = text
        text = pattern.sub(r"((\1)/(\2))", text)
    return text


def _replace_latex_sqrt(text: str) -> str:
    pattern = re.compile(r"\\sqrt\s*\{([^{}]+)\}")
    prev = None
    while prev != text:
        prev = text
        text = pattern.sub(r"sqrt(\1)", text)
    text = re.sub(r"√\s*\(([^()]+)\)", r"sqrt(\1)", text)
    text = re.sub(r"√\s*([0-9a-zA-Z]+)", r"sqrt(\1)", text)
    return text


def normalize_math_text(raw: str) -> str:
    s = raw.strip()
    s = re.sub(r"^(?:step\s*\d+\s*[:.)-]?\s*)", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^(?:=>|⇒|∴|therefore|hence|so|thus|then)\s*[:,]?\s*", "", s, flags=re.IGNORECASE)
    s = s.replace("$", "").strip()
    s = s.replace("\\left", "").replace("\\right", "")
    s = s.replace("\\cdot", "*").replace("\\times", "*").replace("\\div", "/")
    s = s.replace("−", "-").replace("–", "-").replace("—", "-")
    s = s.replace("×", "*").replace("·", "*").replace("÷", "/")
    s = s.replace("²", "^2").replace("³", "^3").replace("⁴", "^4")
    s = _replace_latex_frac(s)
    s = _replace_latex_sqrt(s)
    s = s.replace("{", "(").replace("}", ")")
    s = s.replace("[", "(").replace("]", ")")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _safe_parse_expr(expr_text: str, target_var: str = "x") -> sp.Expr:
    cleaned = expr_text.strip()
    if not cleaned:
        raise ValueError("Empty mathematical expression")
    local_dict = dict(ALLOWED_LOCALS)
    for name in {target_var, "x", "y", "z", "n", "a", "b", "c", "d", "k", "m", "p", "q", "r", "t", "D"}:
        if name not in local_dict:
            local_dict[name] = sp.Symbol(name)
    return parse_expr(cleaned, local_dict=local_dict, transformations=TRANSFORMATIONS, evaluate=True)


def _expand_plus_minus(text: str) -> list[str]:
    norm = text.replace("\\pm", "±").replace("+-", "±").replace("-+", "±")
    if "±" not in norm:
        return [norm]
    return [norm.replace("±", "+"), norm.replace("±", "-")]


def parse_math_step(raw: str, target_var: str = "x") -> ParsedStep:
    cleaned = normalize_math_text(raw)
    if not cleaned:
        raise ValueError("Step expression is empty")

    # Reject obviously unreadable placeholder tokens so they route to needs_clarification
    if "?" in cleaned or "???" in cleaned or "[unreadable]" in cleaned.lower():
        raise ValueError("Expression contains unclear/ambiguous placeholder characters")

    # Coefficient assignments like "a = 2, b = -7, c = 3"
    if "," in cleaned and "=" in cleaned:
        comma_parts = [p.strip() for p in cleaned.split(",") if p.strip()]
        if all("=" in p for p in comma_parts):
            lhs_names = [p.split("=", 1)[0].strip() for p in comma_parts]
            if (
                len(set(lhs_names)) == len(lhs_names)
                and all(re.fullmatch(r"[a-zA-Z]", n) for n in lhs_names)
                and len(lhs_names) >= 2
            ):
                assignments: dict[str, sp.Expr] = {}
                for p in comma_parts:
                    left_s, right_s = p.split("=", 1)
                    assignments[left_s.strip()] = _safe_parse_expr(right_s, target_var)
                latex_parts = [f"{k} = {sp.latex(v)}" for k, v in assignments.items()]
                return ParsedStep(
                    kind="coeff_assignment",
                    branches=[],
                    assignments=assignments,
                    latex_repr=",\\; ".join(latex_parts),
                    raw_cleaned=cleaned,
                )

    # Shorthand multiple roots like "x = 2, 3" or "x = -4 or 3"
    short_multi = re.fullmatch(
        rf"({re.escape(target_var)})\s*=\s*([^,=]+?)(?:\s*(?:,|or|and)\s*([^,=]+))+",
        cleaned,
        flags=re.IGNORECASE,
    )
    if short_multi and cleaned.count("=") == 1 and "±" not in cleaned and "\\pm" not in cleaned:
        lhs_var, rhs_all = cleaned.split("=", 1)
        rhs_tokens = [
            tok.strip()
            for tok in re.split(r"\s*(?:,|\bor\b|\band\b)\s*", rhs_all, flags=re.IGNORECASE)
            if tok.strip()
        ]
        if len(rhs_tokens) >= 2:
            branches: list[tuple[sp.Expr, sp.Expr]] = []
            lhs_expr = _safe_parse_expr(lhs_var, target_var)
            for tok in rhs_tokens:
                branches.append((lhs_expr, _safe_parse_expr(tok, target_var)))
            latex_repr = " \\text{ or } ".join(f"{sp.latex(l)} = {sp.latex(r)}" for l, r in branches)
            return ParsedStep(
                kind="equation_branches",
                branches=branches,
                latex_repr=latex_repr,
                raw_cleaned=cleaned,
            )

    # Multi-branch equations separated by "or", "and", ";", ","
    split_candidates = [
        p.strip()
        for p in re.split(r"\s*(?:\bor\b|\band\b|;|,)\s*", cleaned, flags=re.IGNORECASE)
        if p.strip()
    ]
    if len(split_candidates) >= 2 and all("=" in part for part in split_candidates):
        branches = []
        for part in split_candidates:
            for expanded in _expand_plus_minus(part):
                left_s, right_s = expanded.split("=", 1)
                branches.append((_safe_parse_expr(left_s, target_var), _safe_parse_expr(right_s, target_var)))
        latex_repr = " \\text{ or } ".join(f"{sp.latex(l)} = {sp.latex(r)}" for l, r in branches)
        return ParsedStep(
            kind="equation_branches",
            branches=branches,
            latex_repr=latex_repr,
            raw_cleaned=cleaned,
        )

    # Chained equalities
    if cleaned.count("=") >= 2 and "±" not in cleaned and "\\pm" not in cleaned:
        parts = [p.strip() for p in cleaned.split("=") if p.strip()]
        parsed_parts = [_safe_parse_expr(p, target_var) for p in parts]
        latex_repr = " = ".join(sp.latex(p) for p in parsed_parts)
        return ParsedStep(
            kind="chained_equation",
            branches=[(parsed_parts[0], parsed_parts[-1])],
            chained_parts=parsed_parts,
            latex_repr=latex_repr,
            raw_cleaned=cleaned,
        )

    # Single equation (possibly with ±)
    if "=" in cleaned:
        expanded_list = _expand_plus_minus(cleaned)
        branches = []
        for eq_str in expanded_list:
            left_s, right_s = eq_str.split("=", 1)
            branches.append((_safe_parse_expr(left_s, target_var), _safe_parse_expr(right_s, target_var)))
        if len(branches) == 1:
            l, r = branches[0]
            latex_repr = f"{sp.latex(l)} = {sp.latex(r)}"
        else:
            latex_repr = " \\text{ or } ".join(f"{sp.latex(l)} = {sp.latex(r)}" for l, r in branches)
        return ParsedStep(
            kind="equation_branches",
            branches=branches,
            latex_repr=latex_repr,
            raw_cleaned=cleaned,
        )

    expr = _safe_parse_expr(cleaned, target_var)
    return ParsedStep(
        kind="expression",
        branches=[],
        expr=expr,
        latex_repr=sp.latex(expr),
        raw_cleaned=cleaned,
    )


def _solve_branches(branches: list[tuple[sp.Expr, sp.Expr]], var_sym: sp.Symbol) -> Optional[set[sp.Expr]]:
    sols: set[sp.Expr] = set()
    for lhs, rhs in branches:
        diff = sp.simplify(lhs - rhs)
        if diff == 0:
            return None
        try:
            branch_sols = sp.solve(diff, var_sym)
        except Exception:
            return None
        if isinstance(branch_sols, dict):
            if var_sym in branch_sols:
                sols.add(sp.simplify(branch_sols[var_sym]))
        elif isinstance(branch_sols, (list, tuple, set)):
            for s in branch_sols:
                sols.add(sp.simplify(s))
    return sols


def _solution_sets_equal(set_a: set[sp.Expr], set_b: set[sp.Expr]) -> bool:
    if len(set_a) != len(set_b):
        return False
    remaining = list(set_b)
    for a in set_a:
        matched_idx = None
        for idx, b in enumerate(remaining):
            try:
                if sp.simplify(a - b) == 0:
                    matched_idx = idx
                    break
            except Exception:
                if a == b:
                    matched_idx = idx
                    break
        if matched_idx is None:
            return False
        remaining.pop(matched_idx)
    return True


def _equations_algebraically_equivalent(
    lhs1: sp.Expr, rhs1: sp.Expr, lhs2: sp.Expr, rhs2: sp.Expr, var_sym: sp.Symbol
) -> bool:
    d1 = sp.expand(lhs1 - rhs1)
    d2 = sp.expand(lhs2 - rhs2)

    if sp.simplify(d1 - d2) == 0 or sp.simplify(d1 + d2) == 0:
        return True

    if d2 == 0 and d1 != 0:
        return False
    if d1 == 0 and d2 != 0:
        return False

    if d2 != 0:
        try:
            ratio = sp.simplify(d1 / d2)
            if ratio.is_number and ratio != 0 and ratio.is_finite:
                return True
        except Exception:
            pass

    sol1 = _solve_branches([(lhs1, rhs1)], var_sym)
    sol2 = _solve_branches([(lhs2, rhs2)], var_sym)
    if sol1 is not None and sol2 is not None and len(sol1) > 0:
        return _solution_sets_equal(sol1, sol2)

    return False


def _steps_equivalent(prev_step: ParsedStep, curr_step: ParsedStep, var_sym: sp.Symbol) -> bool:
    """Check whether curr_step is a mathematically equivalent transformation of prev_step."""
    if prev_step.kind == "expression" and curr_step.kind == "expression":
        if prev_step.expr is None or curr_step.expr is None:
            return False
        return sp.simplify(sp.expand(prev_step.expr - curr_step.expr)) == 0

    if prev_step.branches and curr_step.branches:
        if len(prev_step.branches) == 1 and len(curr_step.branches) == 1:
            l1, r1 = prev_step.branches[0]
            l2, r2 = curr_step.branches[0]
            return _equations_algebraically_equivalent(l1, r1, l2, r2, var_sym)
        sol_prev = _solve_branches(prev_step.branches, var_sym)
        sol_curr = _solve_branches(curr_step.branches, var_sym)
        return (
            sol_prev is not None
            and sol_curr is not None
            and len(sol_prev) > 0
            and _solution_sets_equal(sol_prev, sol_curr)
        )
    return False


def _is_zero_product_overgeneralization(
    prev_step: ParsedStep,
    curr_step: ParsedStep,
    var_sym: sp.Symbol,
) -> Optional[str]:
    """
    Detect setting factors of A*B = k (where k != 0) directly equal to k:
    e.g., (x - 2)(x + 3) = 6  ->  x - 2 = 6 OR x + 3 = 6.
    """
    if len(prev_step.branches) != 1 or len(curr_step.branches) < 2:
        return None

    l1, r1 = prev_step.branches[0]
    for prod_side, const_side in [(l1, r1), (r1, l1)]:
        if const_side.is_number and const_side != 0:
            # Extract variable-dependent multiplicative factors (either directly in Mul or via factor())
            var_factors: list[sp.Expr] = []
            if isinstance(prod_side, sp.Mul):
                var_factors = [a for a in prod_side.args if var_sym in a.free_symbols]
            if len(var_factors) < 2:
                factored = sp.factor(prod_side)
                if isinstance(factored, sp.Mul):
                    var_factors = [a for a in factored.args if var_sym in a.free_symbols]
            if len(var_factors) >= 2:
                # Check if student set each factor equal to const_side (k)
                matched = 0
                for fl, fr in curr_step.branches:
                    for vf in var_factors:
                        if _equations_algebraically_equivalent(vf, const_side, fl, fr, var_sym):
                            matched += 1
                            break
                if matched >= 2:
                    return (
                        f"You set each factor equal to {const_side}, as if the Zero-Product Property applied. "
                        f"When a product equals {const_side} (not 0), neither factor has to equal {const_side}."
                    )
    return None


def _detect_error_category(
    prev_step: ParsedStep,
    curr_step: ParsedStep,
    var_sym: sp.Symbol,
    raw_prev: str,
    raw_curr: str,
) -> tuple[ErrorCategory, str, Optional[str]]:
    """Deterministically classify why curr_step fails equivalence to prev_step."""
    # 0. Zero-Product Property overgeneralization: (x - 2)(x + 3) = 6 -> x - 2 = 6 OR x + 3 = 6
    zpp_msg = _is_zero_product_overgeneralization(prev_step, curr_step, var_sym)
    if zpp_msg:
        return ("zero_product_misconception", zpp_msg, None)

    if len(prev_step.branches) == 1 and len(curr_step.branches) == 1:
        l1, r1 = prev_step.branches[0]
        l2, r2 = curr_step.branches[0]
        d1 = sp.expand(l1 - r1)
        d2 = sp.expand(l2 - r2)
        delta = sp.simplify(d2 - d1)
        delta_neg = sp.simplify(d2 + d1)

        # 1a. Direct transposition check
        for prev_side in (l1, r1):
            for pt in sp.Add.make_args(sp.expand(prev_side)):
                if pt != 0 and (sp.simplify(delta - 2 * pt) == 0 or sp.simplify(delta + 2 * pt) == 0):
                    return (
                        "transposition_error",
                        f"When moving term '{pt}' across the '=' sign, its sign did not flip (SymPy difference: {delta}).",
                        str(delta),
                    )

        # 1b. Single-term sign flip check
        for side_idx, (side_expr, other_expr) in enumerate([(l2, r2), (r2, l2)]):
            terms = sp.Add.make_args(side_expr)
            if len(terms) >= 2:
                for term in terms:
                    flipped_side = side_expr - 2 * term
                    test_l, test_r = (flipped_side, other_expr) if side_idx == 0 else (other_expr, flipped_side)
                    if _equations_algebraically_equivalent(l1, r1, test_l, test_r, var_sym):
                        prev_terms_other = sp.Add.make_args(r1 if side_idx == 0 else l1)
                        moved_from_other = any(
                            sp.simplify(term - pt) == 0 or sp.simplify(term + pt) == 0
                            for pt in prev_terms_other
                        )
                        if moved_from_other and "(" not in raw_curr:
                            return (
                                "transposition_error",
                                f"When moving term '{term}' across the '=' sign, its sign did not flip (SymPy difference: {delta}).",
                                str(delta),
                            )
                        return (
                            "sign_error",
                            f"Sign mismatch on term '{term}'. Flipping its sign restores exact equivalence (mismatch: {delta}).",
                            str(delta),
                        )

        # 2. Distributive property error
        if "(" in raw_prev:
            for prev_side, prev_other, curr_side, curr_other in [
                (l1, r1, l2, r2),
                (r1, l1, r2, l2),
            ]:
                for node in sp.preorder_traversal(prev_side):
                    if isinstance(node, sp.Mul):
                        num_factors = [a for a in node.args if a.is_number]
                        add_factors = [a for a in node.args if isinstance(a, sp.Add)]
                        if num_factors and add_factors:
                            k = sp.Mul(*num_factors)
                            add_terms = list(add_factors[0].args)
                            if len(add_terms) >= 2:
                                for keep_idx in range(len(add_terms)):
                                    wrong_dist = k * add_terms[keep_idx] + sum(
                                        t for j, t in enumerate(add_terms) if j != keep_idx
                                    )
                                    candidate_side = prev_side.subs(node, wrong_dist)
                                    if sp.simplify(sp.expand(candidate_side - curr_side)) == 0 and sp.simplify(
                                        sp.expand(prev_other - curr_other)
                                    ) == 0:
                                        return (
                                            "distribution_error",
                                            f"Incomplete distribution of {node}: the outside factor {k} was not multiplied with every term inside the parentheses (mismatch: {delta}).",
                                            str(delta),
                                        )

        # 3. Pure constant/arithmetic error
        if (delta.is_number and delta != 0) or (delta_neg.is_number and delta_neg != 0):
            chosen_delta = delta if delta.is_number else delta_neg
            if "(" in raw_prev and "(" not in raw_curr:
                return (
                    "distribution_error",
                    f"After expanding the parentheses from the previous step, the constant term is off by {chosen_delta}.",
                    str(chosen_delta),
                )
            return (
                "arithmetic_error",
                f"The variable terms match, but the constant value differs by {chosen_delta} from the previous step.",
                str(chosen_delta),
            )

        if "(" in raw_curr and ")" in raw_curr:
            return (
                "factoring_error",
                f"Expanding this factored step gives {sp.expand(l2)} = {sp.expand(r2)}, which does not match the previous equation (difference: {delta}).",
                str(delta),
            )

        return (
            "algebraic_mismatch",
            f"This equation is not algebraically equivalent to the previous step (SymPy difference: {delta}).",
            str(delta),
        )

    if "sqrt" in raw_curr or "±" in raw_curr or "\\pm" in raw_curr:
        return (
            "quadratic_formula_error",
            "The quadratic formula substitution or root calculation does not match the solution set of the previous equation.",
            None,
        )

    return (
        "algebraic_mismatch",
        "The solution set of this step does not match the solution set of the previous step.",
        None,
    )


def _extract_isolated_values(parsed: ParsedStep, var_sym: sp.Symbol) -> Optional[set[sp.Expr]]:
    """If every branch isolates var_sym = constant, return the set of constant values."""
    if not parsed.branches:
        return None
    vals: set[sp.Expr] = set()
    for lhs, rhs in parsed.branches:
        if lhs == var_sym and var_sym not in rhs.free_symbols:
            vals.add(sp.simplify(rhs))
        elif rhs == var_sym and var_sym not in lhs.free_symbols:
            vals.add(sp.simplify(lhs))
        else:
            return None
    return vals if vals else None


def _check_solution_completeness(
    question_parsed: ParsedStep,
    last_step: ParsedStep,
    var_sym: sp.Symbol,
) -> bool:
    if question_parsed.kind == "expression":
        if last_step.kind == "expression" and last_step.expr is not None:
            return sp.simplify(question_parsed.expr - last_step.expr) == 0
        return False

    if not question_parsed.branches:
        return False
    q_sols = _solve_branches(question_parsed.branches, var_sym)
    if q_sols is None or len(q_sols) == 0:
        return False

    isolated_vals = _extract_isolated_values(last_step, var_sym)
    if isolated_vals is None:
        return False
    return _solution_sets_equal(q_sols, isolated_vals)


def _detect_coincidental_correctness(
    question_parsed: ParsedStep,
    last_parsed: Optional[ParsedStep],
    var_sym: sp.Symbol,
) -> CoincidentalCorrectnessInfo:
    """
    Detect when a student reaches a partially or fully correct final answer
    DESPITE an invalid intermediate reasoning step (e.g. x = 8 OR x = 3 for (x-2)(x+3)=6,
    where x = 3 coincidentally satisfies the equation while x = 8 does not and x = -4 was missed).
    """
    if not question_parsed.branches or last_parsed is None:
        return CoincidentalCorrectnessInfo()

    true_sols = _solve_branches(question_parsed.branches, var_sym)
    student_vals = _extract_isolated_values(last_parsed, var_sym)
    if not true_sols or not student_vals:
        return CoincidentalCorrectnessInfo()

    matched: list[sp.Expr] = []
    extraneous: list[sp.Expr] = []
    for sv in student_vals:
        if any(sp.simplify(sv - tv) == 0 for tv in true_sols):
            matched.append(sv)
        else:
            extraneous.append(sv)

    missing: list[sp.Expr] = [
        tv for tv in true_sols if not any(sp.simplify(sv - tv) == 0 for sv in student_vals)
    ]

    if not matched:
        return CoincidentalCorrectnessInfo()

    matched_s = sorted([str(v) for v in matched])
    missing_s = sorted([str(v) for v in missing])
    extraneous_s = sorted([str(v) for v in extraneous])

    if not missing and not extraneous:
        return CoincidentalCorrectnessInfo(
            detected=True,
            kind="full",
            matched_values=matched_s,
            missing_values=[],
            extraneous_values=[],
            explanation=(
                f"Your final value(s) ({', '.join(f'{var_sym} = {v}' for v in matched_s)}) happen to match "
                "the true solution, even though an earlier transformation was invalid — checking the method prevents traps on new problems."
            ),
        )

    parts = [
        f"Partly correct by coincidence: {', '.join(f'{var_sym} = {v}' for v in matched_s)} satisfies the original equation"
    ]
    if extraneous_s:
        parts.append(f"but {', '.join(f'{var_sym} = {v}' for v in extraneous_s)} does not")
    if missing_s:
        parts.append(f"and another valid solution was missed")
    explanation = ", ".join(parts) + "."

    return CoincidentalCorrectnessInfo(
        detected=True,
        kind="partial",
        matched_values=matched_s,
        missing_values=missing_s,
        extraneous_values=extraneous_s,
        explanation=explanation,
    )


def _verify_coeff_assignment(
    question_parsed: ParsedStep,
    curr_step: ParsedStep,
    var_sym: sp.Symbol,
) -> tuple[bool, str]:
    if not question_parsed.branches or not curr_step.assignments:
        return False, "Could not compare coefficient assignments against the question."
    lhs, rhs = question_parsed.branches[0]
    poly_expr = sp.expand(lhs - rhs)
    try:
        poly = sp.Poly(poly_expr, var_sym)
    except Exception:
        return False, "Question is not a polynomial in the target variable."
    if poly.degree() != 2:
        return False, f"Expected a quadratic polynomial (degree 2), got degree {poly.degree()}."

    a_true, b_true, c_true = poly.all_coeffs()
    expected_pos = {"a": a_true, "b": b_true, "c": c_true}
    expected_neg = {"a": -a_true, "b": -b_true, "c": -c_true}

    provided = curr_step.assignments
    if all(k in provided for k in ("a", "b", "c")):
        match_pos = all(sp.simplify(provided[k] - expected_pos[k]) == 0 for k in ("a", "b", "c"))
        match_neg = all(sp.simplify(provided[k] - expected_neg[k]) == 0 for k in ("a", "b", "c"))
        if match_pos or match_neg:
            return True, "SymPy verified quadratic coefficients a, b, and c match standard form."
        return (
            False,
            f"Coefficient mismatch for {sp.expand(lhs - rhs)} = 0: expected a = {a_true}, b = {b_true}, c = {c_true}.",
        )
    return True, "Parameter assignments recorded."


def _verify_chained_equation(
    curr_step: ParsedStep,
    coeff_context: dict[str, sp.Expr],
) -> tuple[bool, ErrorCategory, str]:
    parts = curr_step.chained_parts or []
    if len(parts) < 2:
        return False, "parse_error", "Chained equation has fewer than two parts."
    start_idx = 1 if (parts[0].is_Symbol and len(parts) >= 3) else 0
    sub_map = {sp.Symbol(k): v for k, v in coeff_context.items()}

    for idx in range(start_idx, len(parts) - 1):
        p1 = parts[idx].subs(sub_map) if sub_map else parts[idx]
        p2 = parts[idx + 1].subs(sub_map) if sub_map else parts[idx + 1]
        diff = sp.simplify(p1 - p2)
        if diff != 0:
            category: ErrorCategory = "arithmetic_error" if diff.is_number else "sign_error"
            return (
                False,
                category,
                f"Mismatch in evaluation chain between '{parts[idx]}' and '{parts[idx + 1]}' (difference: {diff}).",
            )
    return True, "none", "SymPy verified every equality in this evaluation chain."


def verify_solution_steps(
    session_id: str,
    learner_id: str,
    question_expression: str,
    topic: TopicName,
    target_variable: str,
    steps: list[ConfirmedStepInput],
) -> VerificationReport:
    """
    Independently verify every mathematical transformation using SymPy and build the Thinking Trace:
    - verified
    - needs_clarification (never blames student for OCR / notation ambiguity)
    - first_break
    - consistent_follow_through (valid deduction from student's own earlier broken line)
    - not_yet_evaluated
    """
    var_sym = sp.Symbol(target_variable or "x")

    try:
        question_parsed = parse_math_step(question_expression, target_variable)
    except Exception as exc:
        step_results = [
            StepVerificationResult(
                step_number=s.step_number,
                expression=s.expression,
                status="needs_clarification" if i == 0 else "not_yet_evaluated",
                is_first_error=False,
                error_category="parse_error" if i == 0 else "none",
                ocr_confidence=s.ocr_confidence,
                sympy_explanation=(
                    f"The question notation needs clarification before checking ({exc}). "
                    "Edit the question transcript — this is a reading issue, not a maths mistake."
                    if i == 0
                    else "Waiting until the question expression is clarified."
                ),
            )
            for i, s in enumerate(steps)
        ]
        return VerificationReport(
            session_id=session_id,
            learner_id=learner_id,
            topic=topic,
            question_expression=question_expression,
            target_variable=target_variable,
            all_steps_valid=False,
            is_complete_solution=False,
            first_incorrect_step=None,
            first_error_category="parse_error",
            step_results=step_results,
            summary="The question expression needs quick clarification before SymPy can verify your steps.",
        )

    step_results: list[StepVerificationResult] = []
    first_incorrect_step: Optional[int] = None
    first_error_category: ErrorCategory = "none"
    clarification_blocked = False

    prev_valid_step: ParsedStep = question_parsed
    prev_raw: str = question_expression
    prev_student_parsed: Optional[ParsedStep] = question_parsed
    last_parsed_step: Optional[ParsedStep] = None
    coeff_context: dict[str, sp.Expr] = {}

    for step in steps:
        # If an unclarified line blocked evaluation earlier, mark downstream as not_yet_evaluated
        if clarification_blocked:
            step_results.append(
                StepVerificationResult(
                    step_number=step.step_number,
                    expression=step.expression,
                    status="not_yet_evaluated",
                    is_first_error=False,
                    error_category="none",
                    ocr_confidence=step.ocr_confidence,
                    sympy_explanation="Not yet evaluated — clarify the flagged transcription above first.",
                )
            )
            continue

        # If a step was explicitly marked unconfirmed / needing clarification, never blame the student
        if step.needs_clarification and not step.confirmed:
            clarification_blocked = True
            step_results.append(
                StepVerificationResult(
                    step_number=step.step_number,
                    expression=step.expression,
                    status="needs_clarification",
                    is_first_error=False,
                    error_category="ocr_misread",
                    ocr_confidence=step.ocr_confidence,
                    sympy_explanation="Low recognition confidence — please confirm or edit this line so we never grade an OCR typo.",
                )
            )
            continue

        # After first_break, check whether subsequent steps are CONSISTENT FOLLOW-THROUGH
        if first_incorrect_step is not None:
            try:
                curr_after = parse_math_step(step.expression, target_variable)
                last_parsed_step = curr_after
                if prev_student_parsed is not None and _steps_equivalent(prev_student_parsed, curr_after, var_sym):
                    step_results.append(
                        StepVerificationResult(
                            step_number=step.step_number,
                            expression=step.expression,
                            parsed_latex=curr_after.latex_repr,
                            status="consistent_follow_through",
                            is_first_error=False,
                            error_category="none",
                            ocr_confidence=step.ocr_confidence,
                            sympy_explanation=(
                                f"Consistent follow-through from your Step {step.step_number - 1} — "
                                f"your algebra here is sound, so fixing Step {first_incorrect_step} will fix the rest."
                            ),
                        )
                    )
                    prev_student_parsed = curr_after
                else:
                    step_results.append(
                        StepVerificationResult(
                            step_number=step.step_number,
                            expression=step.expression,
                            parsed_latex=curr_after.latex_repr,
                            status="not_yet_evaluated",
                            is_first_error=False,
                            error_category="none",
                            ocr_confidence=step.ocr_confidence,
                            sympy_explanation=(
                                f"Paused until Step {first_incorrect_step} is repaired."
                            ),
                        )
                    )
                    prev_student_parsed = curr_after
            except Exception:
                step_results.append(
                    StepVerificationResult(
                        step_number=step.step_number,
                        expression=step.expression,
                        status="not_yet_evaluated",
                        is_first_error=False,
                        error_category="none",
                        ocr_confidence=step.ocr_confidence,
                        sympy_explanation=f"Paused until Step {first_incorrect_step} is repaired.",
                    )
                )
                prev_student_parsed = None
            continue

        # Normal evaluation before any break
        try:
            curr_parsed = parse_math_step(step.expression, target_variable)
            last_parsed_step = curr_parsed
        except Exception as exc:
            clarification_blocked = True
            first_error_category = "parse_error"
            step_results.append(
                StepVerificationResult(
                    step_number=step.step_number,
                    expression=step.expression,
                    status="needs_clarification",
                    is_first_error=False,
                    error_category="parse_error",
                    ocr_confidence=step.ocr_confidence,
                    sympy_explanation=(
                        f"This line is ambiguous or unreadable to SymPy ({exc}). "
                        "Clarify the notation in the transcript — we won't mark it wrong until it's clear."
                    ),
                )
            )
            continue

        is_valid = False
        err_cat: ErrorCategory = "none"
        explanation = ""
        diff_expr: Optional[str] = None

        if curr_parsed.kind == "coeff_assignment":
            is_valid, explanation = _verify_coeff_assignment(question_parsed, curr_parsed, var_sym)
            if is_valid and curr_parsed.assignments:
                coeff_context.update(curr_parsed.assignments)
            else:
                err_cat = "sign_error"
        elif curr_parsed.kind == "chained_equation":
            is_valid, err_cat, explanation = _verify_chained_equation(curr_parsed, coeff_context)
            if is_valid and curr_parsed.chained_parts and curr_parsed.chained_parts[0].is_Symbol:
                coeff_context[str(curr_parsed.chained_parts[0])] = curr_parsed.chained_parts[-1]
        elif prev_valid_step.kind == "expression" and curr_parsed.kind == "expression":
            assert prev_valid_step.expr is not None and curr_parsed.expr is not None
            diff = sp.simplify(sp.expand(prev_valid_step.expr - curr_parsed.expr))
            if diff == 0:
                is_valid = True
                explanation = "SymPy verified exact symbolic equivalence to the previous expression."
            else:
                err_cat = "arithmetic_error" if diff.is_number else "algebraic_mismatch"
                explanation = f"Expression differs from the previous step by {diff}."
                diff_expr = str(diff)
        elif prev_valid_step.branches and curr_parsed.branches:
            if _steps_equivalent(prev_valid_step, curr_parsed, var_sym):
                is_valid = True
                explanation = "SymPy verified this transformation preserves the exact solution set."
            else:
                err_cat, explanation, diff_expr = _detect_error_category(
                    prev_valid_step, curr_parsed, var_sym, prev_raw, step.expression
                )
        else:
            err_cat = "algebraic_mismatch"
            explanation = "Step format does not match the equation structure of the previous line."

        if is_valid:
            step_results.append(
                StepVerificationResult(
                    step_number=step.step_number,
                    expression=step.expression,
                    parsed_latex=curr_parsed.latex_repr,
                    status="verified",
                    is_first_error=False,
                    error_category="none",
                    ocr_confidence=step.ocr_confidence,
                    sympy_explanation=explanation,
                )
            )
            if curr_parsed.kind not in ("coeff_assignment", "chained_equation"):
                prev_valid_step = curr_parsed
                prev_raw = step.expression
                prev_student_parsed = curr_parsed
        else:
            first_incorrect_step = step.step_number
            first_error_category = err_cat
            prev_student_parsed = curr_parsed
            step_results.append(
                StepVerificationResult(
                    step_number=step.step_number,
                    expression=step.expression,
                    parsed_latex=curr_parsed.latex_repr,
                    status="first_break",
                    is_first_error=True,
                    error_category=err_cat,
                    ocr_confidence=step.ocr_confidence,
                    sympy_explanation=explanation,
                    difference_expr=diff_expr,
                )
            )

    all_steps_valid = first_incorrect_step is None and not clarification_blocked
    is_complete = False
    if all_steps_valid and steps:
        is_complete = _check_solution_completeness(question_parsed, prev_valid_step, var_sym)

    coincidental = CoincidentalCorrectnessInfo()
    if first_incorrect_step is not None:
        coincidental = _detect_coincidental_correctness(question_parsed, last_parsed_step, var_sym)

    if clarification_blocked:
        summary = "One or more lines need quick transcript clarification before SymPy finishes checking."
    elif all_steps_valid and is_complete:
        summary = f"Every step is verified by SymPy and your solution for {target_variable} is complete."
    elif all_steps_valid and not is_complete:
        summary = f"All written steps are mathematically valid, though {target_variable} is not isolated yet."
    else:
        summary = f"First reasoning break found at Step {first_incorrect_step}."
        if coincidental.detected:
            summary += f" {coincidental.explanation}"

    return VerificationReport(
        session_id=session_id,
        learner_id=learner_id,
        topic=topic,
        question_expression=question_expression,
        target_variable=target_variable,
        all_steps_valid=all_steps_valid,
        is_complete_solution=is_complete,
        first_incorrect_step=first_incorrect_step,
        first_error_category=first_error_category,
        step_results=step_results,
        coincidental_correctness=coincidental,
        summary=summary,
    )
