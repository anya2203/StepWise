export type TopicName =
  | "One-step equations"
  | "Two-step equations"
  | "Variables on both sides"
  | "Distributive property"
  | "Factored quadratic equations";

export type ErrorCategory =
  | "none"
  | "zero_product_misconception"
  | "sign_error"
  | "distribution_error"
  | "transposition_error"
  | "factoring_error"
  | "arithmetic_error"
  | "quadratic_formula_error"
  | "algebraic_mismatch"
  | "incomplete_solution"
  | "parse_error"
  | "careless_slip"
  | "ocr_misread"
  | "unsupported_domain"
  | "insufficient_evidence";

export type StepStatus =
  | "verified"
  | "needs_clarification"
  | "first_break"
  | "consistent_follow_through"
  | "uncertain"
  | "unsupported"
  | "not_yet_evaluated";

export type LearnerPersona =
  | "Not assessed"
  | "Quick Learner"
  | "Steady Builder"
  | "Needs Scaffolding";

export type DemoScenarioId = "signature_zero_product" | "quick_learner" | "confused_learner";

export interface ExtractedStep {
  step_number: number;
  raw_text: string;
  normalized_expression: string;
  confidence: number;
  needs_confirmation: boolean;
  ocr_note?: string | null;
}

export interface VisionExtractionResult {
  question_text: string;
  question_expression: string;
  topic: TopicName;
  target_variable: string;
  question_confidence: number;
  steps: ExtractedStep[];
  provider: string;
  model: string;
  is_demo_worksheet: boolean;
  readability_status: "clear" | "partial" | "unreadable";
  is_out_of_scope: boolean;
  scope_note?: string | null;
  warnings: string[];
}

export interface SessionUploadResponse {
  session_id: string;
  learner_id: string;
  extraction: VisionExtractionResult;
  question_image_url?: string | null;
  solution_image_url?: string | null;
}

export interface ConfirmedStepInput {
  step_number: number;
  expression: string;
  confirmed: boolean;
  ocr_confidence?: number;
  needs_clarification?: boolean;
  user_verified_transcript?: boolean;
}

export interface StepVerificationResult {
  step_number: number;
  expression: string;
  parsed_latex?: string | null;
  status: StepStatus;
  is_first_error: boolean;
  error_category: ErrorCategory;
  ocr_confidence: number;
  verification_confidence: number;
  evidence: string[];
  sympy_explanation: string;
  expected_relation?: string | null;
  difference_expr?: string | null;
}

export interface CoincidentalCorrectnessInfo {
  detected: boolean;
  kind: "none" | "partial" | "full";
  matched_values: string[];
  missing_values: string[];
  extraneous_values: string[];
  explanation: string;
}

export interface MisconceptionHypothesis {
  id: string;
  category: ErrorCategory;
  kind: "conceptual" | "procedural" | "slip" | "ocr";
  title: string;
  description: string;
  confidence: number;
  evidence: string;
}

export interface ProbeOption {
  id: string;
  label: string;
  subtext?: string | null;
}

export interface StudentProbeResponse {
  selected_option_id?: string | null;
  selected_option_label?: string | null;
  free_text?: string | null;
}

export interface DiagnosticProbe {
  probe_id: string;
  target_hypothesis_id: string;
  step_number: number;
  question: string;
  context_note: string;
  options: ProbeOption[];
  allow_free_text: boolean;
}

export interface InterventionPlan {
  strategy: "concept_repair" | "light_self_repair" | "ocr_transcript_review" | "guided_scaffold";
  title: string;
  message: string;
  key_rule?: string | null;
  counterexample?: string | null;
  rewrite_instruction: string;
  rewrite_placeholder: string;
}

export interface ProbeEvaluationResponse {
  session_id: string;
  probe_id: string;
  student_response: StudentProbeResponse;
  rubric_verdict: string;
  updated_hypotheses: MisconceptionHypothesis[];
  top_hypothesis: MisconceptionHypothesis;
  intervention: InterventionPlan;
  phrasing_source: "gemini" | "deterministic_template";
}

export interface TwinProblem {
  twin_id: string;
  misconception_category: ErrorCategory;
  topic: TopicName;
  prompt: string;
  equation_expression: string;
  target_variable: string;
  guidance: string;
  placeholder: string;
}

export interface RepairStepResponse {
  session_id: string;
  is_valid: boolean;
  is_complete_solution: boolean;
  feedback: string;
  step_results: StepVerificationResult[];
  mastery_delta: number;
  updated_topic_mastery?: number | null;
  twin_problem?: TwinProblem | null;
}

export interface TwinCheckResponse {
  twin_id: string;
  transfer_passed: boolean;
  same_misconception_recurred: boolean;
  detected_category: ErrorCategory;
  feedback: string;
  step_results: StepVerificationResult[];
  mastery_bonus: number;
  updated_topic_mastery?: number | null;
}

export interface CurriculumEvidenceItem {
  chunk_id: string;
  evidence_text: string;
  source_title: string;
  source_organisation: string;
  board: string;
  class_level: number;
  chapter: string;
  topic: string;
  page_number: number;
  source_file: string;
  chunk_type: string;
  retrieval_score: number;
  dense_score?: number | null;
  bm25_score?: number | null;
  matched_by: "hybrid" | "dense" | "bm25";
  has_uncertain_formula?: boolean;
}

export interface StepWiseGroundedExplanation {
  summary: string;
  application_to_student_step: string;
  evidence_scope_note?: string | null;
  cited_chunk_ids: string[];
  epistemic_label: "stepwise_inference_from_curriculum_evidence";
}

export interface CurriculumEvidenceBundle {
  status: "available" | "unavailable";
  query_used: string;
  target_board: string;
  target_class_level: number;
  target_chapter: string;
  direct_evidence: CurriculumEvidenceItem[];
  stepwise_explanation?: StepWiseGroundedExplanation | null;
  unavailable_reason?: string | null;
  determines_correctness: boolean;
}

export interface InvestigationState {
  session_id: string;
  status:
    | "no_error"
    | "needs_clarification"
    | "uncertain_evidence"
    | "unsupported_domain"
    | "awaiting_probe"
    | "probed_awaiting_repair"
    | "repaired_awaiting_twin"
    | "transfer_verified";
  first_break_step?: number | null;
  hypotheses: MisconceptionHypothesis[];
  probe?: DiagnosticProbe | null;
  student_response?: StudentProbeResponse | null;
  probe_answer_summary?: string | null;
  intervention?: InterventionPlan | null;
  twin_problem?: TwinProblem | null;
  repair_verified: boolean;
  transfer_verified: boolean;
  clarification_note?: string | null;
  curriculum_evidence?: CurriculumEvidenceBundle | null;
}

export interface VerificationReport {
  session_id: string;
  learner_id: string;
  topic: string;
  question_expression: string;
  target_variable: string;
  verifier_id: string;
  domain_supported: boolean;
  uncertainty_note?: string | null;
  all_steps_valid: boolean;
  is_complete_solution: boolean;
  first_incorrect_step?: number | null;
  first_error_category: ErrorCategory;
  step_results: StepVerificationResult[];
  coincidental_correctness: CoincidentalCorrectnessInfo;
  investigation?: InvestigationState | null;
  curriculum_evidence?: CurriculumEvidenceBundle | null;
  sympy_verified_by: string;
  summary: string;
  mastery_delta: number;
  updated_topic_mastery?: number | null;
  learner_persona: LearnerPersona;
  remediation_recommended: boolean;
}

export interface SessionDetailResponse {
  session_id: string;
  learner_id: string;
  extraction?: VisionExtractionResult | null;
  verification?: VerificationReport | null;
  investigation?: InvestigationState | null;
}

export interface HintResponse {
  session_id: string;
  step_number: number;
  level: 1 | 2 | 3;
  level_title: string;
  hint_text: string;
  guiding_question: string;
  scaffold_prompt?: string | null;
  source: "gemini" | "template_fallback";
  learner_adaptation_note: string;
  does_not_reveal_solution: boolean;
  unlock_remediation: boolean;
}

export interface ConceptCard {
  title: string;
  misconception_category: ErrorCategory;
  rule_formula: string;
  explanation: string;
  worked_micro_example: string;
  common_trap: string;
}

export interface BridgeQuestion {
  id: string;
  prompt: string;
  hint: string;
  placeholder: string;
}

export interface RemediationResponse {
  session_id: string;
  topic: string;
  concept_card: ConceptCard;
  bridge_questions: BridgeQuestion[];
}

export interface BridgeCheckResponse {
  question_id: string;
  is_correct: boolean;
  feedback: string;
  mastery_bonus: number;
  updated_topic_mastery?: number | null;
}

export interface TopicMasteryItem {
  topic: TopicName;
  mastery_score: number | null;
  attempts: number;
  solved_count: number;
  first_try_count: number;
  average_hints_used: number | null;
  status: "Not assessed" | "Needs Practice" | "Building" | "Proficient" | "Mastered";
}

export interface MisconceptionCount {
  category: ErrorCategory;
  label: string;
  count: number;
}

export interface SessionHistoryItem {
  session_id: string;
  topic: string;
  question_text: string;
  question_expression: string;
  all_steps_valid: boolean;
  is_complete_solution: boolean;
  first_incorrect_step?: number | null;
  first_error_category: ErrorCategory;
  max_hint_level: number;
  mastery_delta: number;
  created_at: string;
}

export interface LearnerProgressResponse {
  learner_id: string;
  display_name: string;
  persona: LearnerPersona;
  overall_mastery: number | null;
  total_sessions: number;
  solved_sessions: number;
  first_try_accuracy: number | null;
  average_hints_per_problem: number | null;
  recommendation: string;
  topics: TopicMasteryItem[];
  misconceptions: MisconceptionCount[];
  recent_sessions: SessionHistoryItem[];
}

export interface DemoScenarioInfo {
  id: DemoScenarioId;
  title: string;
  learner_id: string;
  learner_name: string;
  topic: TopicName;
  description: string;
  expected_flow: string;
}

export interface SystemStatusResponse {
  status: string;
  gemini_configured: boolean;
  vision_model: string;
  hint_model: string;
  sympy_version: string;
  low_confidence_threshold: number;
  timestamp: string;
}
