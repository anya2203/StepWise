from __future__ import annotations

from typing import Optional

from ..models import (
    BoundingBox,
    ConfirmedStepInput,
    ExtractedStep,
    StepVerificationResult,
    VerificationReport,
)
from ..verifiers import (
    DomainVerificationResult,
    MathematicalContext,
    VerifierRegistry,
    default_verifier_registry,
)
from .curriculum_evidence_service import retrieve_diagnosis_curriculum_evidence
from .investigation_service import build_investigation


def _attach_step_provenance(
    step_results: list[StepVerificationResult],
    confirmed_steps: list[ConfirmedStepInput],
    extracted_steps: Optional[list[ExtractedStep]] = None,
) -> list[StepVerificationResult]:
    """
    Carry visual OCR provenance (source_line_ids, image_id, bboxes) from confirmed
    inputs / persisted OCR lines onto SymPy verification results without touching
    any mathematical verification logic.

    Manually inserted steps (no source_line_ids and no explicit bboxes) never
    inherit another line's coordinates by positional step_number.
    """
    input_by_step = {s.step_number: s for s in confirmed_steps}
    extracted_by_line_id: dict[str, ExtractedStep] = {
        es.line_id: es for es in (extracted_steps or []) if es.line_id
    }

    enriched: list[StepVerificationResult] = []
    for sr in step_results:
        inp = input_by_step.get(sr.step_number)
        if inp is None:
            enriched.append(sr)
            continue

        source_line_ids = list(inp.source_line_ids)
        image_id = inp.image_id
        bboxes: list[BoundingBox] = list(inp.bboxes)

        if source_line_ids and not bboxes:
            seen: set[tuple[int, int, int, int]] = set()
            for lid in source_line_ids:
                src = extracted_by_line_id.get(lid)
                if src is None:
                    continue
                if image_id is None and src.image_id:
                    image_id = src.image_id
                for box in src.bboxes:
                    key = (box.ymin, box.xmin, box.ymax, box.xmax)
                    if key not in seen:
                        seen.add(key)
                        bboxes.append(box)
        elif source_line_ids and image_id is None:
            for lid in source_line_ids:
                src = extracted_by_line_id.get(lid)
                if src and src.image_id:
                    image_id = src.image_id
                    break

        enriched.append(
            sr.model_copy(
                update={
                    "source_line_ids": source_line_ids,
                    "image_id": image_id,
                    "bboxes": bboxes,
                }
            )
        )
    return enriched


def run_reasoning_verification(
    session_id: str,
    learner_id: str,
    context: MathematicalContext,
    steps: list[ConfirmedStepInput],
    registry: Optional[VerifierRegistry] = None,
    extracted_steps: Optional[list[ExtractedStep]] = None,
) -> tuple[VerificationReport, DomainVerificationResult]:
    """
    Domain-agnostic reasoning verification entry point:
    1. Resolve the registered DomainVerifier for the mathematical context (or UnsupportedDomainVerifier).
    2. Execute verification via the common DomainVerifier interface.
    3. Attach visual OCR provenance (line IDs, image ID, bboxes) without modifying SymPy verdicts.
    4. Build the InvestigationState (never fabricating misconceptions on unsupported/uncertain/clarification results).
    5. If a supported first incorrect step was identified, attach grounded curriculum evidence via the isolated RAG adapter.
    """
    active_registry = registry or default_verifier_registry
    verifier = active_registry.resolve(context)

    domain_result = verifier.verify_sequence(
        session_id=session_id,
        learner_id=learner_id,
        context=context,
        steps=steps,
    )

    step_results = _attach_step_provenance(
        [outcome.to_step_result() for outcome in domain_result.step_outcomes],
        confirmed_steps=steps,
        extracted_steps=extracted_steps,
    )

    report = VerificationReport(
        session_id=session_id,
        learner_id=learner_id,
        topic=context.topic,
        question_expression=context.question_expression,
        target_variable=context.target_variable,
        verifier_id=domain_result.verifier_id,
        domain_supported=domain_result.domain_supported,
        uncertainty_note=domain_result.uncertainty_note,
        all_steps_valid=domain_result.all_steps_valid,
        is_complete_solution=domain_result.is_complete_solution,
        first_incorrect_step=domain_result.first_incorrect_step,
        first_error_category=domain_result.first_error_category,
        step_results=step_results,
        coincidental_correctness=domain_result.coincidental_correctness,
        sympy_verified_by=domain_result.verifier_label,
        summary=domain_result.summary,
    )

    report.investigation = build_investigation(report)

    evidence = retrieve_diagnosis_curriculum_evidence(report)
    if evidence is not None:
        report.curriculum_evidence = evidence
        if report.investigation is not None:
            report.investigation.curriculum_evidence = evidence

    return report, domain_result

