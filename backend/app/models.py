from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator


TopicName = Literal[
    "One-step equations",
    "Two-step equations",
    "Variables on both sides",
    "Distributive property",
    "Factored quadratic equations",
]

ErrorCategory = Literal[
    "none",
    "zero_product_misconception",
    "sign_error",
    "distribution_error",
    "transposition_error",
    "factoring_error",
    "arithmetic_error",
    "quadratic_formula_error",
    "algebraic_mismatch",
    "incomplete_solution",
    "parse_error",
    "careless_slip",
    "ocr_misread",
    "unsupported_domain",
    "insufficient_evidence",
]

StepStatus = Literal[
    "verified",
    "needs_clarification",
    "first_break",
    "consistent_follow_through",
    "uncertain",
    "unsupported",
    "not_yet_evaluated",
]

LearnerPersona = Literal[
    "Not assessed",
    "Quick Learner",
    "Steady Builder",
    "Needs Scaffolding",
]

ReadabilityStatus = Literal["clear", "partial", "unreadable"]


class BoundingBox(BaseModel):
    """Normalized [ymin, xmin, ymax, xmax] region in 0..1000 image coordinates."""

    ymin: int = Field(..., ge=0, le=1000)
    xmin: int = Field(..., ge=0, le=1000)
    ymax: int = Field(..., ge=0, le=1000)
    xmax: int = Field(..., ge=0, le=1000)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _validate_box_geometry(self) -> "BoundingBox":
        if self.ymin >= self.ymax or self.xmin >= self.xmax:
            raise ValueError("Bounding box must satisfy ymin < ymax and xmin < xmax.")
        return self


class SessionImageAsset(BaseModel):
    """Metadata for a persisted session image (never exposes local filesystem paths)."""

    image_id: str
    role: Literal["question", "solution"]
    page_index: int = Field(default=0, ge=0)
    url: str
    mime_type: str = "image/png"
    width: Optional[int] = Field(default=None, ge=1)
    height: Optional[int] = Field(default=None, ge=1)


class ExtractedStep(BaseModel):
    step_number: int = Field(..., ge=1)
    raw_text: str = Field(..., min_length=1)
    normalized_expression: str = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)
    needs_confirmation: bool = False
    ocr_note: Optional[str] = None
    line_id: Optional[str] = None
    image_id: Optional[str] = None
    bboxes: list[BoundingBox] = Field(default_factory=list)


class VisionExtractionResult(BaseModel):
    question_text: str
    question_expression: str
    topic: TopicName = "Two-step equations"
    target_variable: str = "x"
    question_confidence: float = Field(..., ge=0.0, le=1.0)
    steps: list[ExtractedStep]
    provider: str = "gemini"
    model: str = "gemini-3.5-flash-lite"
    is_demo_worksheet: bool = False
    readability_status: ReadabilityStatus = "clear"
    is_out_of_scope: bool = False
    scope_note: Optional[str] = None
    warnings: list[str] = Field(default_factory=list)


class SessionUploadResponse(BaseModel):
    session_id: str
    learner_id: str
    extraction: VisionExtractionResult
    question_image_url: Optional[str] = None
    solution_image_url: Optional[str] = None
    images: list[SessionImageAsset] = Field(default_factory=list)


class ConfirmedStepInput(BaseModel):
    step_number: int = Field(..., ge=1)
    expression: str = Field(..., min_length=1)
    confirmed: bool = True
    ocr_confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    needs_clarification: bool = False
    user_verified_transcript: bool = False
    source_line_ids: list[str] = Field(default_factory=list)
    image_id: Optional[str] = None
    bboxes: list[BoundingBox] = Field(default_factory=list)


class VerifySessionRequest(BaseModel):
    learner_id: str = "student-default"
    question_text: str
    question_expression: str
    topic: str = "Two-step equations"
    target_variable: str = "x"
    steps: list[ConfirmedStepInput] = Field(..., min_length=1)
    is_retry: bool = False
    hints_used_so_far: int = Field(default=0, ge=0, le=3)
    is_out_of_scope: bool = False
    scope_note: Optional[str] = None


class StepVerificationResult(BaseModel):
    step_number: int
    expression: str
    parsed_latex: Optional[str] = None
    status: StepStatus
    is_first_error: bool = False
    error_category: ErrorCategory = "none"
    ocr_confidence: float = 1.0
    verification_confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)
    sympy_explanation: str
    expected_relation: Optional[str] = None
    difference_expr: Optional[str] = None
    source_line_ids: list[str] = Field(default_factory=list)
    image_id: Optional[str] = None
    bboxes: list[BoundingBox] = Field(default_factory=list)


class CoincidentalCorrectnessInfo(BaseModel):
    detected: bool = False
    kind: Literal["none", "partial", "full"] = "none"
    matched_values: list[str] = Field(default_factory=list)
    missing_values: list[str] = Field(default_factory=list)
    extraneous_values: list[str] = Field(default_factory=list)
    explanation: str = ""


class MisconceptionHypothesis(BaseModel):
    id: str
    category: ErrorCategory
    kind: Literal["conceptual", "procedural", "slip", "ocr"]
    title: str
    description: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence: str


class ProbeOption(BaseModel):
    id: str
    label: str
    subtext: Optional[str] = None


class StudentProbeResponse(BaseModel):
    selected_option_id: Optional[str] = None
    selected_option_label: Optional[str] = None
    free_text: Optional[str] = None


class DiagnosticProbe(BaseModel):
    probe_id: str
    target_hypothesis_id: str
    step_number: int
    question: str
    context_note: str
    options: list[ProbeOption]
    allow_free_text: bool = True


class ProbeSubmissionRequest(BaseModel):
    learner_id: str = "student-default"
    selected_option_id: Optional[str] = None
    free_text: Optional[str] = None


class InterventionPlan(BaseModel):
    strategy: Literal[
        "concept_repair",
        "light_self_repair",
        "ocr_transcript_review",
        "guided_scaffold",
    ]
    title: str
    message: str
    key_rule: Optional[str] = None
    counterexample: Optional[str] = None
    rewrite_instruction: str
    rewrite_placeholder: str


class ProbeEvaluationResponse(BaseModel):
    session_id: str
    probe_id: str
    student_response: StudentProbeResponse
    rubric_verdict: str
    updated_hypotheses: list[MisconceptionHypothesis]
    top_hypothesis: MisconceptionHypothesis
    intervention: InterventionPlan
    phrasing_source: Literal["gemini", "deterministic_template"] = "deterministic_template"


class RepairStepRequest(BaseModel):
    learner_id: str = "student-default"
    rewritten_steps: list[str] = Field(..., min_length=1)


class TwinProblem(BaseModel):
    twin_id: str
    misconception_category: ErrorCategory
    topic: TopicName
    prompt: str
    equation_expression: str
    target_variable: str = "x"
    guidance: str
    placeholder: str


class RepairStepResponse(BaseModel):
    session_id: str
    is_valid: bool
    is_complete_solution: bool
    feedback: str
    step_results: list[StepVerificationResult]
    mastery_delta: int = 0
    updated_topic_mastery: Optional[int] = None
    twin_problem: Optional[TwinProblem] = None


class TwinCheckRequest(BaseModel):
    learner_id: str = "student-default"
    twin_id: str
    student_steps: list[str] = Field(..., min_length=1)


class TwinCheckResponse(BaseModel):
    twin_id: str
    transfer_passed: bool
    same_misconception_recurred: bool = False
    detected_category: ErrorCategory = "none"
    feedback: str
    step_results: list[StepVerificationResult] = Field(default_factory=list)
    mastery_bonus: int = 0
    updated_topic_mastery: Optional[int] = None


class CurriculumEvidenceItem(BaseModel):
    """Direct verbatim curriculum excerpt retrieved from official indexed PDFs."""

    chunk_id: str
    evidence_text: str
    source_title: str
    source_organisation: str
    board: str
    class_level: int
    chapter: str
    topic: str
    page_number: int = Field(..., ge=1)
    source_file: str
    chunk_type: str
    retrieval_score: float
    dense_score: Optional[float] = None
    bm25_score: Optional[float] = None
    matched_by: Literal["hybrid", "dense", "bm25"]
    has_uncertain_formula: bool = False


class StepWiseGroundedExplanation(BaseModel):
    """StepWise's explanation/inference connecting direct curriculum evidence to the student's break."""

    summary: str
    application_to_student_step: str
    evidence_scope_note: Optional[str] = None
    cited_chunk_ids: list[str] = Field(default_factory=list)
    epistemic_label: Literal["stepwise_inference_from_curriculum_evidence"] = (
        "stepwise_inference_from_curriculum_evidence"
    )


class CurriculumEvidenceBundle(BaseModel):
    """
    Curriculum evidence attached to a diagnosis strictly after SymPy identifies the first break.
    Distinguishes direct verbatim curriculum excerpts from StepWise's inference and never
    determines step correctness.
    """

    status: Literal["available", "unavailable"]
    query_used: str
    target_board: str = "CBSE"
    target_class_level: int = 10
    target_chapter: str
    direct_evidence: list[CurriculumEvidenceItem] = Field(default_factory=list)
    stepwise_explanation: Optional[StepWiseGroundedExplanation] = None
    unavailable_reason: Optional[str] = None
    determines_correctness: bool = False


class InvestigationState(BaseModel):
    session_id: str
    status: Literal[
        "no_error",
        "needs_clarification",
        "uncertain_evidence",
        "unsupported_domain",
        "awaiting_probe",
        "probed_awaiting_repair",
        "repaired_awaiting_twin",
        "transfer_verified",
    ]
    first_break_step: Optional[int] = None
    hypotheses: list[MisconceptionHypothesis] = Field(default_factory=list)
    probe: Optional[DiagnosticProbe] = None
    student_response: Optional[StudentProbeResponse] = None
    probe_answer_summary: Optional[str] = None
    intervention: Optional[InterventionPlan] = None
    twin_problem: Optional[TwinProblem] = None
    repair_verified: bool = False
    transfer_verified: bool = False
    clarification_note: Optional[str] = None
    curriculum_evidence: Optional[CurriculumEvidenceBundle] = None


class VerificationReport(BaseModel):
    session_id: str
    learner_id: str
    topic: str
    question_expression: str
    target_variable: str
    verifier_id: str = "sympy-algebra"
    domain_supported: bool = True
    uncertainty_note: Optional[str] = None
    all_steps_valid: bool
    is_complete_solution: bool
    first_incorrect_step: Optional[int] = None
    first_error_category: ErrorCategory = "none"
    step_results: list[StepVerificationResult]
    coincidental_correctness: CoincidentalCorrectnessInfo = Field(
        default_factory=CoincidentalCorrectnessInfo
    )
    investigation: Optional[InvestigationState] = None
    curriculum_evidence: Optional[CurriculumEvidenceBundle] = None
    sympy_verified_by: str = "SymPy Symbolic Engine"
    summary: str
    mastery_delta: int = 0
    updated_topic_mastery: Optional[int] = None
    learner_persona: LearnerPersona = "Steady Builder"
    remediation_recommended: bool = False


class SessionDetailResponse(BaseModel):
    session_id: str
    learner_id: str
    extraction: Optional[VisionExtractionResult] = None
    verification: Optional[VerificationReport] = None
    investigation: Optional[InvestigationState] = None
    question_image_url: Optional[str] = None
    solution_image_url: Optional[str] = None
    images: list[SessionImageAsset] = Field(default_factory=list)


class HintRequest(BaseModel):
    session_id: str
    learner_id: str = "student-default"
    level: Literal[1, 2, 3]


class HintResponse(BaseModel):
    session_id: str
    step_number: int
    level: Literal[1, 2, 3]
    level_title: str
    hint_text: str
    guiding_question: str
    scaffold_prompt: Optional[str] = None
    source: Literal["gemini", "template_fallback"]
    learner_adaptation_note: str
    does_not_reveal_solution: bool = True
    unlock_remediation: bool = False


class ConceptCard(BaseModel):
    title: str
    misconception_category: ErrorCategory
    rule_formula: str
    explanation: str
    worked_micro_example: str
    common_trap: str


class BridgeQuestion(BaseModel):
    id: str
    prompt: str
    hint: str
    placeholder: str


class RemediationResponse(BaseModel):
    session_id: str
    topic: str
    concept_card: ConceptCard
    bridge_questions: list[BridgeQuestion]


class BridgeCheckRequest(BaseModel):
    learner_id: str = "student-default"
    question_id: str
    answer: str = Field(..., min_length=1)


class BridgeCheckResponse(BaseModel):
    question_id: str
    is_correct: bool
    feedback: str
    mastery_bonus: int = 0
    updated_topic_mastery: Optional[int] = None


class TopicMasteryItem(BaseModel):
    topic: TopicName
    mastery_score: Optional[int] = Field(default=None, ge=0, le=100)
    attempts: int
    solved_count: int
    first_try_count: int
    average_hints_used: Optional[float] = None
    status: Literal["Not assessed", "Needs Practice", "Building", "Proficient", "Mastered"]


class MisconceptionCount(BaseModel):
    category: ErrorCategory
    label: str
    count: int


class SessionHistoryItem(BaseModel):
    session_id: str
    topic: str
    question_text: str
    question_expression: str
    all_steps_valid: bool
    is_complete_solution: bool
    first_incorrect_step: Optional[int]
    first_error_category: ErrorCategory
    max_hint_level: int
    mastery_delta: int
    created_at: str


class LearnerProgressResponse(BaseModel):
    learner_id: str
    display_name: str
    persona: LearnerPersona
    overall_mastery: Optional[int] = None
    total_sessions: int
    solved_sessions: int
    first_try_accuracy: Optional[int] = None
    average_hints_per_problem: Optional[float] = None
    recommendation: str
    topics: list[TopicMasteryItem]
    misconceptions: list[MisconceptionCount]
    recent_sessions: list[SessionHistoryItem]


DemoScenarioId = Literal["signature_zero_product", "quick_learner", "confused_learner"]


class DemoScenarioInfo(BaseModel):
    id: DemoScenarioId
    title: str
    learner_id: str
    learner_name: str
    topic: TopicName
    description: str
    expected_flow: str


class DemoStartRequest(BaseModel):
    scenario: DemoScenarioId
    use_live_vision: bool = False


class DemoRetryRequest(BaseModel):
    session_id: str
    scenario: DemoScenarioId
    attempt_stage: Literal["second_misconception", "corrected"] = "corrected"


class SystemStatusResponse(BaseModel):
    status: str = "ok"
    gemini_configured: bool
    vision_model: str
    hint_model: str
    sympy_version: str
    low_confidence_threshold: float
    timestamp: datetime
