from __future__ import annotations

import logging
import re
from typing import Callable, Optional

from ..models import (
    CurriculumEvidenceBundle,
    CurriculumEvidenceItem,
    ErrorCategory,
    StepVerificationResult,
    StepWiseGroundedExplanation,
    VerificationReport,
)
from ..rag.hybrid_retriever import retrieve_curriculum_evidence
from ..rag.schemas import CurriculumRetrievalResult, RetrievalHit

logger = logging.getLogger(__name__)

# Minimum semantic similarity required to present a chunk as supporting curriculum evidence.
MIN_DENSE_SCORE_HYBRID = 0.30
MIN_DENSE_SCORE_DENSE_ONLY = 0.42
EXCLUDED_EVIDENCE_CHUNK_TYPES = {"exercise"}

# Per-error concept signals used to reject tangentially related chunks (e.g. history paragraphs
# or unrelated word-problem setups) from being presented as supporting mathematical evidence.
_CONCEPT_SIGNALS_BY_ERROR: dict[str, tuple[str, ...]] = {
    "zero_product_misconception": (
        "equating each factor to zero",
        "linear factors",
        "factoris",
        "factoriz",
        "standard form",
        "ax^2 + bx + c = 0",
        "ax2 + bx+ c = 0",
    ),
    "factoring_error": (
        "factoris",
        "factoriz",
        "splitting the middle",
        "linear factors",
        "equating each factor to zero",
        "roots of the quadratic equation",
    ),
    "quadratic_formula_error": (
        "quadratic formula",
        "b^2 - 4ac",
        "discriminant",
        "nature of roots",
        "(-b ±",
    ),
    "default_quadratic": (
        "quadratic equation",
        "standard form",
        "factoris",
        "factoriz",
        "discriminant",
        "quadratic formula",
        "roots",
    ),
}

_QUADRATIC_TOPIC_SIGNALS = ("quadratic", "factored quadratic", "discriminant")
_QUADRATIC_ERROR_CATEGORIES: set[ErrorCategory] = {
    "zero_product_misconception",
    "factoring_error",
    "quadratic_formula_error",
}


def _looks_quadratic_context(report: VerificationReport) -> bool:
    topic_l = (report.topic or "").lower()
    if any(k in topic_l for k in _QUADRATIC_TOPIC_SIGNALS):
        return True
    if report.first_error_category in _QUADRATIC_ERROR_CATEGORIES:
        return True
    if report.verifier_id == "sympy-factored-quadratic":
        return True
    expr_l = (report.question_expression or "").lower()
    if re.search(r"\^2|\*\*2|\([^)]*[a-z][^)]*\)\s*\*?\s*\([^)]*[a-z][^)]*\)", expr_l):
        return True
    return False


def _resolve_curriculum_target(report: VerificationReport) -> tuple[str, int, str]:
    """Map the diagnosed StepWise topic/context to (board, class_level, chapter)."""
    if _looks_quadratic_context(report):
        return ("CBSE", 10, "Quadratic Equations")
    return ("CBSE", 10, "Linear Equations")


def _build_targeted_query(
    report: VerificationReport,
    faulty_step: StepVerificationResult,
    chapter: str,
) -> str:
    """
    Construct a focused mathematical retrieval query from the identified topic,
    error category, and faulty step context (never generic filler queries).
    """
    cat = faulty_step.error_category or report.first_error_category

    if chapter == "Quadratic Equations":
        if cat == "zero_product_misconception":
            return (
                "factorising quadratic equation ax^2 + bx + c = 0 into two linear factors "
                "and equating each factor to zero standard form"
            )
        if cat == "quadratic_formula_error":
            return (
                "quadratic formula roots (-b ± sqrt(b^2 - 4ac))/(2a) "
                "discriminant b^2 - 4ac >= 0 nature of roots"
            )
        if cat == "factoring_error":
            return (
                "solution of a quadratic equation by factorisation splitting the middle term "
                "equating each factor to zero"
            )
        return (
            f"standard form of a quadratic equation ax^2 + bx + c = 0 "
            f"solving quadratic equations roots ({report.topic})"
        )

    return f"{report.topic} {cat.replace('_', ' ')} solving equation algebraically"


def _is_relevant_supporting_hit(hit: RetrievalHit, error_category: ErrorCategory) -> bool:
    chunk = hit.chunk
    if chunk.chunk_type in EXCLUDED_EVIDENCE_CHUNK_TYPES:
        return False

    # Require substantive dense semantic match so coincidental BM25 token overlap alone cannot slip through.
    if hit.dense_score is None:
        return False
    if hit.matched_by == "hybrid":
        if hit.dense_score < MIN_DENSE_SCORE_HYBRID:
            return False
    elif hit.matched_by == "dense":
        if hit.dense_score < MIN_DENSE_SCORE_DENSE_ONLY:
            return False
    else:
        return False

    lower_content = chunk.content.lower()
    # Reject purely historical intro paragraphs as supporting mathematical rules
    if "babylonians" in lower_content or "sridharacharya" in lower_content:
        return False

    signals = _CONCEPT_SIGNALS_BY_ERROR.get(
        error_category,
        _CONCEPT_SIGNALS_BY_ERROR["default_quadratic"],
    )
    return any(sig in lower_content for sig in signals)


def _format_citation(item: CurriculumEvidenceItem) -> str:
    return f"{item.source_organisation} — {item.source_title} (PDF p. {item.page_number})"


def _build_stepwise_explanation(
    report: VerificationReport,
    faulty_step: StepVerificationResult,
    evidence_items: list[CurriculumEvidenceItem],
) -> StepWiseGroundedExplanation:
    """
    Build StepWise's pedagogical explanation/inference grounded in the retrieved verbatim
    evidence, explicitly separated from the direct excerpts and honest about scope limits.
    """
    cat = faulty_step.error_category or report.first_error_category
    primary = evidence_items[0]
    citation = _format_citation(primary)
    cited_ids = [item.chunk_id for item in evidence_items]

    if cat == "zero_product_misconception":
        return StepWiseGroundedExplanation(
            summary=(
                f"StepWise inference grounded in {citation}: the cited curriculum text states that "
                "after writing a quadratic equation in the form ax^2 + bx + c = 0 and factorising "
                "into two linear factors, the roots are found by equating each factor to zero."
            ),
            application_to_student_step=(
                f"On Step {faulty_step.step_number} ('{faulty_step.expression}'), SymPy detected that "
                f"factors from '{report.question_expression}' were split while the right-hand side was "
                "not zero. Rewriting the equation into standard form with RHS = 0 first is required "
                "before equating linear factors to zero."
            ),
            evidence_scope_note=(
                "Direct NCERT text supports equating each linear factor to zero when ax^2 + bx + c = 0; "
                "it does not explicitly name the 'Zero-Product Property' or print a non-zero RHS counterexample. "
                "The non-zero RHS diagnosis comes from SymPy verification and StepWise's inference."
            ),
            cited_chunk_ids=cited_ids,
        )

    if cat == "quadratic_formula_error":
        return StepWiseGroundedExplanation(
            summary=(
                f"StepWise inference grounded in {citation}: the cited curriculum text provides the "
                "quadratic formula and discriminant condition for ax^2 + bx + c = 0 (a ≠ 0)."
            ),
            application_to_student_step=(
                f"On Step {faulty_step.step_number} ('{faulty_step.expression}'), check how a, b, and c "
                f"from '{report.question_expression}' are substituted into the formula and verify "
                "whether b^2 - 4ac ≥ 0."
            ),
            evidence_scope_note=(
                "Step correctness is determined independently by SymPy; the cited excerpt provides "
                "the official CBSE/NCERT reference formula."
            ),
            cited_chunk_ids=cited_ids,
        )

    if cat == "factoring_error":
        return StepWiseGroundedExplanation(
            summary=(
                f"StepWise inference grounded in {citation}: the cited curriculum text demonstrates "
                "factorising ax^2 + bx + c = 0 into two linear factors and equating each factor to zero."
            ),
            application_to_student_step=(
                f"On Step {faulty_step.step_number} ('{faulty_step.expression}'), SymPy found a break "
                f"in equivalence from '{report.question_expression}'. Check that your factors multiply "
                "back to the original quadratic polynomial when set equal to 0."
            ),
            evidence_scope_note=(
                "Step correctness is determined independently by SymPy; the cited excerpt supports "
                "explaining the factorisation method."
            ),
            cited_chunk_ids=cited_ids,
        )

    return StepWiseGroundedExplanation(
        summary=(
            f"StepWise inference grounded in {citation}: the cited curriculum text states the "
            "standard form and solution conditions for quadratic equations."
        ),
        application_to_student_step=(
            f"On Step {faulty_step.step_number} ('{faulty_step.expression}'), SymPy identified an "
            f"algebraic break ({cat.replace('_', ' ')}). Use the cited standard-form rule to verify "
            "that each transformation preserves the equation's roots."
        ),
        evidence_scope_note=(
            "Step correctness is determined independently by SymPy; retrieved curriculum excerpts "
            "serve as supporting reference material."
        ),
        cited_chunk_ids=cited_ids,
    )


def retrieve_diagnosis_curriculum_evidence(
    report: VerificationReport,
    *,
    retriever_fn: Callable[..., CurriculumRetrievalResult] = retrieve_curriculum_evidence,
    top_k: int = 3,
) -> Optional[CurriculumEvidenceBundle]:
    """
    Isolated RAG adapter invoked strictly AFTER SymPy identifies a supported domain
    and a concrete first incorrect step (`first_break`).

    Guarantees:
      - Never triggers on valid solutions, unsupported domains, uncertain steps, or OCR clarification stops.
      - Never modifies SymPy's verdict or fabricates citations.
      - Rejects irrelevant / low-relevance chunks and returns an explicit `unavailable` state.
      - Catches all RAG exceptions cleanly so the diagnosis pipeline never breaks.
    """
    if not report.domain_supported or report.all_steps_valid or report.first_incorrect_step is None:
        return None

    faulty_step = next(
        (sr for sr in report.step_results if sr.is_first_error and sr.status == "first_break"),
        None,
    )
    if faulty_step is None:
        return None

    board, class_level, chapter = _resolve_curriculum_target(report)
    query = _build_targeted_query(report, faulty_step, chapter)

    try:
        retrieval = retriever_fn(
            query=query,
            board=board,
            class_level=class_level,
            chapter=chapter,
            top_k=max(top_k, 5),
        )
    except Exception as exc:
        logger.warning("Curriculum RAG retrieval failed gracefully: %s: %s", type(exc).__name__, exc)
        return CurriculumEvidenceBundle(
            status="unavailable",
            query_used=query,
            target_board=board,
            target_class_level=class_level,
            target_chapter=chapter,
            direct_evidence=[],
            stepwise_explanation=None,
            unavailable_reason=(
                "Curriculum retrieval service encountered an internal error; "
                "SymPy verification and diagnostic probing remain unaffected."
            ),
            determines_correctness=False,
        )

    if not retrieval.results:
        reason = (
            retrieval.warnings[0]
            if retrieval.warnings
            else f"No indexed curriculum evidence found for {board} Class {class_level} — {chapter}."
        )
        return CurriculumEvidenceBundle(
            status="unavailable",
            query_used=query,
            target_board=board,
            target_class_level=class_level,
            target_chapter=chapter,
            direct_evidence=[],
            stepwise_explanation=None,
            unavailable_reason=reason,
            determines_correctness=False,
        )

    error_cat = faulty_step.error_category or report.first_error_category
    filtered_hits = [
        hit for hit in retrieval.results if _is_relevant_supporting_hit(hit, error_cat)
    ][:top_k]

    if not filtered_hits:
        return CurriculumEvidenceBundle(
            status="unavailable",
            query_used=query,
            target_board=board,
            target_class_level=class_level,
            target_chapter=chapter,
            direct_evidence=[],
            stepwise_explanation=None,
            unavailable_reason=(
                f"Retrieved chunks for {board} Class {class_level} — {chapter} did not meet "
                "relevance criteria for this error; no supporting citation was attached."
            ),
            determines_correctness=False,
        )

    evidence_items = [
        CurriculumEvidenceItem(
            chunk_id=hit.chunk.chunk_id,
            evidence_text=hit.chunk.content,
            source_title=hit.chunk.source_title,
            source_organisation=hit.chunk.source_organisation,
            board=hit.chunk.board,
            class_level=hit.chunk.class_level,
            chapter=hit.chunk.chapter,
            topic=hit.chunk.topic,
            page_number=hit.chunk.page_number,
            source_file=hit.chunk.source_file,
            chunk_type=hit.chunk.chunk_type,
            retrieval_score=hit.rrf_score,
            dense_score=hit.dense_score,
            bm25_score=hit.bm25_score,
            matched_by=hit.matched_by,
            has_uncertain_formula=hit.chunk.has_uncertain_formula,
        )
        for hit in filtered_hits
    ]

    explanation = _build_stepwise_explanation(report, faulty_step, evidence_items)

    return CurriculumEvidenceBundle(
        status="available",
        query_used=query,
        target_board=board,
        target_class_level=class_level,
        target_chapter=chapter,
        direct_evidence=evidence_items,
        stepwise_explanation=explanation,
        unavailable_reason=None,
        determines_correctness=False,
    )

