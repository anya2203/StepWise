import React, { useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  Maximize2,
  Plus,
  RotateCcw,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import {
  BridgeCheckResponse,
  DemoScenarioId,
  HintResponse,
  ProbeEvaluationResponse,
  RemediationResponse,
  RepairStepResponse,
  TwinCheckResponse,
  VerificationReport,
  VisionExtractionResult,
} from "../types/tutor";
import { ClayButton } from "./clay/ClayButton";
import { ClayCard } from "./clay/ClayCard";
import { ClayBadge } from "./clay/ClayBadge";
import { EditableStep } from "./StepConfirmationPanel";
import { VerificationTimeline } from "./VerificationTimeline";
import { ThinkingInvestigationPanel } from "./ThinkingInvestigationPanel";
import { CurriculumEvidencePanel } from "./CurriculumEvidencePanel";
import { ProgressiveHintCoach } from "./ProgressiveHintCoach";

interface ReasoningWorkspaceProps {
  extraction: VisionExtractionResult;
  questionText: string;
  questionExpression: string;
  topic: string;
  targetVariable: string;
  steps: EditableStep[];
  questionImageUrl: string | null;
  solutionImageUrl: string | null;
  isVerifying: boolean;
  report: VerificationReport | null;
  probeEval: ProbeEvaluationResponse | null;
  repairResult: RepairStepResponse | null;
  twinResult: TwinCheckResponse | null;
  isSubmittingProbe: boolean;
  isCheckingRepair: boolean;
  isCheckingTwin: boolean;
  hints: HintResponse[];
  loadingHintLevel: 1 | 2 | 3 | null;
  remediation: RemediationResponse | null;
  bridgeResults: Record<string, BridgeCheckResponse>;
  checkingBridgeId: string | null;
  activeDemoScenario: DemoScenarioId | null;
  demoAttemptCount: number;
  isRetrying: boolean;
  onChangeQuestionExpression: (value: string) => void;
  onChangeStepExpression: (index: number, value: string) => void;
  onToggleStepConfirmed: (index: number) => void;
  onConfirmAllSteps: () => void;
  onAddStep: () => void;
  onRemoveStep: (index: number) => void;
  onVerifyWithSymPy: () => void;
  onSubmitProbe: (selectedOptionId?: string, freeText?: string) => void;
  onSubmitRepair: (rewrittenLines: string[]) => void;
  onSubmitTwin: (twinId: string, studentLines: string[]) => void;
  onRequestHint: (level: 1 | 2 | 3) => void;
  onCheckBridgeAnswer: (questionId: string, answer: string) => void;
  onDemoRetryStage: (stage: "second_misconception" | "corrected") => void;
  onUploadCorrectedSolutionPhoto: (file: File) => void;
  onStartNewProblem: () => void;
  onViewMastery: () => void;
}

export const ReasoningWorkspace: React.FC<ReasoningWorkspaceProps> = ({
  extraction,
  questionText,
  questionExpression,
  topic,
  targetVariable,
  steps,
  questionImageUrl,
  solutionImageUrl,
  isVerifying,
  report,
  probeEval,
  repairResult,
  twinResult,
  isSubmittingProbe,
  isCheckingRepair,
  isCheckingTwin,
  hints,
  loadingHintLevel,
  remediation,
  bridgeResults,
  checkingBridgeId,
  activeDemoScenario,
  demoAttemptCount,
  isRetrying,
  onChangeQuestionExpression,
  onChangeStepExpression,
  onToggleStepConfirmed,
  onConfirmAllSteps,
  onAddStep,
  onRemoveStep,
  onVerifyWithSymPy,
  onSubmitProbe,
  onSubmitRepair,
  onSubmitTwin,
  onRequestHint,
  onCheckBridgeAnswer,
  onDemoRetryStage,
  onUploadCorrectedSolutionPhoto,
  onStartNewProblem,
  onViewMastery,
}) => {
  const [hintsOpen, setHintsOpen] = useState(false);
  const [lightboxImage, setLightboxImage] = useState<{ url: string; label: string } | null>(null);
  const transcriptRef = useRef<HTMLDivElement | null>(null);

  const unconfirmedLowConf = steps.filter((s) => s.needs_confirmation && !s.confirmed);
  const canVerify =
    steps.length > 0 && unconfirmedLowConf.length === 0 && questionExpression.trim().length > 0;

  const focusTranscript = () => {
    transcriptRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const hasNonGradableState = Boolean(
    report &&
      (!report.domain_supported ||
        report.step_results.some(
          (s) => s.status === "unsupported" || s.status === "uncertain" || s.status === "needs_clarification"
        ))
  );

  const repairVerified = Boolean(repairResult?.is_valid || report?.investigation?.repair_verified);
  const transferVerified = Boolean(
    twinResult?.transfer_passed || report?.investigation?.transfer_verified
  );
  const probeAnswered = Boolean(probeEval || report?.investigation?.student_response);
  const showJourneyBar = Boolean(
    report && report.investigation && report.investigation.status !== "no_error" && !hasNonGradableState
  );

  const investigationResetKey = report
    ? `${report.session_id}-${report.verifier_id}-${report.first_incorrect_step ?? "ok"}-${report.step_results
        .map((s) => `${s.step_number}:${s.expression}:${s.status}`)
        .join("|")}`
    : "none";

  const journeyStages = [
    { id: "trace", label: "1. Trace", done: true, active: false },
    { id: "hypotheses", label: "2. Hypotheses", done: true, active: false },
    { id: "probe", label: "3. Probe", done: probeAnswered, active: !probeAnswered },
    { id: "repair", label: "4. Repair", done: repairVerified, active: probeAnswered && !repairVerified },
    { id: "transfer", label: "5. Transfer", done: transferVerified, active: repairVerified && !transferVerified },
  ];

  return (
    <div className="flex flex-col gap-[20px] animate-clay-rise">
      {/* Top bar of the unified investigation */}
      <div className="flex flex-wrap items-center justify-between gap-[12px]">
        <div>
          <span className="type-pill-badge text-clay-textMuted">
            Reasoning Investigation Workspace
          </span>
          <h2 className="type-h1 text-clay-text mt-[2px]">
            {report ? "Investigate, Probe & Repair" : "Confirm Transcript & Run Verification"}
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-[8px]">
          <ClayBadge tone="teal">{topic}</ClayBadge>
          <ClayBadge tone="neutral">
            {extraction.provider === "gemini" ? `OCR · ${extraction.model}` : "Sample Exercise"}
          </ClayBadge>
          <ClayButton
            variant="secondary"
            pill
            icon={<RotateCcw className="w-4 h-4" />}
            onClick={onStartNewProblem}
            className="!py-[6px] !px-[14px] !min-h-[38px] !text-[13px]"
          >
            New Photos
          </ClayButton>
        </div>
      </div>

      {(extraction.warnings.length > 0 ||
        extraction.is_out_of_scope ||
        extraction.readability_status === "unreadable") && (
        <div className="rounded-clayLg border-card border-accent-goldDeep bg-wash-gold px-[16px] py-[12px] flex items-start gap-[10px]">
          <AlertCircle className="w-5 h-5 text-accent-goldDark shrink-0 mt-[2px]" />
          <div className="type-body-sm text-clay-text flex flex-col gap-[4px]">
            {extraction.is_out_of_scope && (
              <p>
                <strong>Domain scope notice:</strong>{" "}
                {extraction.scope_note ||
                  "This problem may be outside StepWise's verified linear & factored-quadratic domains."}
              </p>
            )}
            {extraction.readability_status === "unreadable" && (
              <p>
                <strong>Handwriting recovery:</strong> Edit the OCR transcript on the left or upload a clearer photo — unclear scans are never graded as mistakes.
              </p>
            )}
            {extraction.warnings.map((w, idx) => (
              <p key={idx}>{w}</p>
            ))}
          </div>
        </div>
      )}

      {/* Two-Column Unified Workspace: Left = Photos + Inline Editable OCR Transcript; Right = Investigation Loop */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-[20px] items-start">
        {/* LEFT COLUMN (Sticky Reference: Original Question, Handwritten Attempt, Editable OCR Transcript) */}
        <div ref={transcriptRef} className="lg:col-span-5 lg:sticky lg:top-[20px] flex flex-col gap-[16px]">
          {/* Photos Reference Card */}
          {(questionImageUrl || solutionImageUrl) && (
            <ClayCard padding="default" className="flex flex-col gap-[12px]">
              <span className="type-section-title text-clay-text">Original Photos</span>
              <div className="grid grid-cols-2 lg:grid-cols-1 gap-[12px]">
                {questionImageUrl && (
                  <div className="flex flex-col gap-[6px]">
                    <div className="flex items-center justify-between">
                      <span className="type-label-sm text-clay-textMuted">Question Photo</span>
                      <button
                        type="button"
                        onClick={() =>
                          setLightboxImage({ url: questionImageUrl, label: "Original Maths Question" })
                        }
                        className="inline-flex items-center gap-[4px] type-caption-bold text-clay-text hover:underline cursor-pointer"
                      >
                        <Maximize2 className="w-3.5 h-3.5" />
                        Expand
                      </button>
                    </div>
                    <img
                      src={questionImageUrl}
                      alt="Original maths question"
                      className="w-full h-[130px] object-contain rounded-clayMd bg-clay-surfaceAlt/55 border-hairline border-clay-border"
                    />
                  </div>
                )}

                {solutionImageUrl && (
                  <div className="flex flex-col gap-[6px]">
                    <div className="flex items-center justify-between">
                      <span className="type-label-sm text-clay-textMuted">Handwritten Attempt</span>
                      <button
                        type="button"
                        onClick={() =>
                          setLightboxImage({ url: solutionImageUrl, label: "Handwritten Attempt" })
                        }
                        className="inline-flex items-center gap-[4px] type-caption-bold text-clay-text hover:underline cursor-pointer"
                      >
                        <Maximize2 className="w-3.5 h-3.5" />
                        Expand
                      </button>
                    </div>
                    <img
                      src={solutionImageUrl}
                      alt="Handwritten attempt"
                      className="w-full h-[150px] object-contain rounded-clayMd bg-clay-surfaceAlt/55 border-hairline border-clay-border"
                    />
                  </div>
                )}
              </div>
            </ClayCard>
          )}

          {/* Inline Editable OCR Transcript (Always accessible throughout investigation!) */}
          <ClayCard padding="default" className="flex flex-col gap-[14px]">
            <div className="flex flex-wrap items-center justify-between gap-[8px]">
              <div>
                <h3 className="type-title-xs text-clay-text">Editable OCR Transcript</h3>
                <p className="type-caption-bold text-clay-textMuted mt-[2px]">
                  Fix OCR misreads anytime and re-run verification.
                </p>
              </div>
              {unconfirmedLowConf.length > 0 && (
                <ClayButton
                  variant="accentGold"
                  pill
                  icon={<Check className="w-3.5 h-3.5" />}
                  onClick={onConfirmAllSteps}
                  className="!py-[6px] !px-[12px] !min-h-[34px] !text-[12px]"
                >
                  Confirm {unconfirmedLowConf.length}
                </ClayButton>
              )}
            </div>

            <div className="flex flex-col gap-[4px]">
              <label className="type-caption-bold text-clay-textMuted">
                Question Equation ({targetVariable})
              </label>
              <div className="clay-well clay-input-shell rounded-clayMd border-thick border-clay-borderControl px-[12px] py-[8px]">
                <input
                  type="text"
                  aria-label="Question equation expression"
                  value={questionExpression}
                  onChange={(e) => onChangeQuestionExpression(e.target.value)}
                  className="w-full bg-transparent text-clay-text font-mono text-[14px] font-semibold focus:outline-none"
                />
              </div>
              <p className="type-caption-bold text-clay-textMuted mt-[2px]">{questionText}</p>
            </div>

            <div className="flex flex-col gap-[8px]">
              {steps.map((step, idx) => {
                const isLow = step.needs_confirmation;
                const pct = Math.round(step.confidence * 100);
                return (
                  <div
                    key={idx}
                    className={[
                      "rounded-clayMd p-[10px] flex flex-col gap-[6px]",
                      isLow && !step.confirmed
                        ? "bg-wash-gold border-thick border-accent-goldDeep"
                        : "bg-clay-surfaceAlt/35 border-card border-clay-border",
                    ].join(" ")}
                  >
                    <div className="flex items-center justify-between gap-[6px]">
                      <div className="flex items-center gap-[6px]">
                        <span className="type-label-sm text-clay-text">Step {idx + 1}</span>
                        <ClayBadge tone={isLow ? (step.confirmed ? "success" : "gold") : "neutral"}>
                          {pct}% OCR
                        </ClayBadge>
                      </div>
                      <div className="flex items-center gap-[4px]">
                        {isLow && (
                          <button
                            type="button"
                            onClick={() => onToggleStepConfirmed(idx)}
                            className={[
                              "inline-flex items-center gap-[4px] rounded-clayFull px-[10px] py-[4px] min-h-[30px] border-card type-caption-bold clay-pressable cursor-pointer",
                              step.confirmed
                                ? "clay-band-success border-clay-text"
                                : "clay-band-gold border-clay-text",
                            ].join(" ")}
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            {step.confirmed ? "Confirmed" : "Confirm"}
                          </button>
                        )}
                        {steps.length > 1 && (
                          <button
                            type="button"
                            aria-label={`Remove step ${idx + 1}`}
                            onClick={() => onRemoveStep(idx)}
                            className="p-[4px] rounded-claySm text-clay-textMuted hover:bg-clay-surfaceAlt cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>

                    {step.ocr_note && (
                      <p className="type-caption-bold text-accent-goldDark">{step.ocr_note}</p>
                    )}

                    <div className="clay-well clay-input-shell rounded-clayMd border-card border-clay-borderControl px-[10px] py-[7px]">
                      <input
                        type="text"
                        aria-label={`Step ${idx + 1} expression`}
                        value={step.expression}
                        onChange={(e) => onChangeStepExpression(idx, e.target.value)}
                        className="w-full bg-transparent text-clay-text font-mono text-[14px] font-semibold focus:outline-none"
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-[8px] pt-[4px]">
              <button
                type="button"
                onClick={onAddStep}
                className="inline-flex items-center gap-[4px] rounded-clayFull px-[10px] py-[6px] type-label-sm text-clay-textMuted hover:bg-clay-surfaceAlt cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                Add line
              </button>

              <ClayButton
                variant="primary"
                pill
                loading={isVerifying}
                disabled={!canVerify}
                icon={<ShieldCheck className="w-4 h-4" />}
                onClick={onVerifyWithSymPy}
                className="!py-[8px] !px-[16px] !min-h-[40px] !text-[14px]"
              >
                {unconfirmedLowConf.length > 0
                  ? `Confirm ${unconfirmedLowConf.length} Line${unconfirmedLowConf.length > 1 ? "s" : ""} First`
                  : report
                  ? "Re-verify Transcript"
                  : "Verify Steps with SymPy"}
              </ClayButton>
            </div>
          </ClayCard>
        </div>

        {/* RIGHT COLUMN (Central Reasoning Investigation Flow) */}
        <div className="lg:col-span-7 flex flex-col gap-[20px]">
          {!report ? (
            <ClayCard hero padding="hero" className="bg-wash-teal/35 flex flex-col gap-[12px]">
              <span className="type-pill-badge text-clay-textMuted">Ready to Investigate</span>
              <h3 className="type-h2 text-clay-text">
                Check the transcript on the left, then run SymPy verification
              </h3>
              <p className="type-body-sm text-clay-textMuted">
                StepWise will trace each step independently, highlight the earliest reasoning break with
                symbolic evidence, rank competing hypotheses, and ask one targeted probe to help you
                repair the step yourself.
              </p>
              <div className="pt-[4px]">
                <ClayButton
                  variant="primary"
                  loading={isVerifying}
                  disabled={!canVerify}
                  icon={<ShieldCheck className="w-5 h-5" />}
                  onClick={onVerifyWithSymPy}
                >
                  {unconfirmedLowConf.length > 0
                    ? `Confirm ${unconfirmedLowConf.length} Flagged OCR Line${unconfirmedLowConf.length > 1 ? "s" : ""} First`
                    : "Run Thinking Trace & SymPy Verification"}
                </ClayButton>
              </div>
            </ClayCard>
          ) : (
            <>
              {/* Compact 5-stage reasoning progress indicator */}
              {showJourneyBar && (
                <div
                  aria-label="Reasoning investigation progress"
                  className="clay-tray rounded-clayLg border-card border-clay-border px-[10px] py-[8px] flex flex-wrap items-center gap-[6px]"
                >
                  {journeyStages.map((st, i) => (
                    <React.Fragment key={st.id}>
                      <span
                        className={[
                          "inline-flex items-center gap-[4px] rounded-clayFull px-[10px] py-[4px] type-caption-bold",
                          st.done
                            ? "bg-wash-teal text-clay-text border-hairline border-accent-success"
                            : st.active
                            ? "clay-band-purple border-hairline border-clay-text text-clay-inkAccent"
                            : "bg-clay-surface/70 text-clay-textMuted",
                        ].join(" ")}
                      >
                        {st.done && <CheckCircle2 className="w-3.5 h-3.5 text-[#2D7A56]" />}
                        {st.label}
                      </span>
                      {i < journeyStages.length - 1 && (
                        <span className="text-clay-textMuted text-[11px]" aria-hidden="true">
                          →
                        </span>
                      )}
                    </React.Fragment>
                  ))}
                </div>
              )}

              <VerificationTimeline
                report={report}
                repairVerified={repairVerified}
                transferVerified={transferVerified}
              />

              {report.investigation && (
                <ThinkingInvestigationPanel
                  key={investigationResetKey}
                  investigation={report.investigation}
                  probeEval={probeEval}
                  repairResult={repairResult}
                  twinResult={twinResult}
                  isSubmittingProbe={isSubmittingProbe}
                  isCheckingRepair={isCheckingRepair}
                  isCheckingTwin={isCheckingTwin}
                  onSubmitProbe={onSubmitProbe}
                  onSubmitRepair={onSubmitRepair}
                  onSubmitTwin={onSubmitTwin}
                  onFocusTranscript={focusTranscript}
                />
              )}

              <CurriculumEvidencePanel
                key={`evidence-${investigationResetKey}`}
                evidence={report.curriculum_evidence ?? report.investigation?.curriculum_evidence ?? null}
              />

              {/* Secondary, Collapsible Progressive Hints (hidden when domain unsupported or evidence uncertain/unclarified) */}
              {!hasNonGradableState && (
                <div className="rounded-clayLg bg-clay-surface border-card border-clay-border overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setHintsOpen((prev) => !prev)}
                    className="w-full px-[18px] py-[14px] flex items-center justify-between gap-[10px] text-left hover:bg-clay-surfaceAlt/40 cursor-pointer"
                  >
                    <div className="flex items-center gap-[8px]">
                      <HelpCircle className="w-4 h-4 text-clay-textMuted" />
                      <span className="type-label-md text-clay-text">
                        {report.all_steps_valid && report.is_complete_solution
                          ? "Next Actions & Mastery"
                          : "Optional Aid: Progressive Hints (L1–L3) & Photo Retry"}
                      </span>
                      {hints.length > 0 && (
                        <ClayBadge tone="purple">{hints.length} unlocked</ClayBadge>
                      )}
                    </div>
                    {hintsOpen ? (
                      <ChevronUp className="w-4 h-4 text-clay-textMuted" />
                    ) : (
                      <ChevronDown className="w-4 h-4 text-clay-textMuted" />
                    )}
                  </button>

                  {(hintsOpen || (report.all_steps_valid && report.is_complete_solution)) && (
                    <div className="px-[16px] pb-[16px] pt-[4px] border-t border-clay-border">
                      <ProgressiveHintCoach
                        report={report}
                        hints={hints}
                        loadingLevel={loadingHintLevel}
                        remediation={remediation}
                        bridgeResults={bridgeResults}
                        checkingBridgeId={checkingBridgeId}
                        activeDemoScenario={activeDemoScenario}
                        demoAttemptCount={demoAttemptCount}
                        isRetrying={isRetrying}
                        onRequestHint={onRequestHint}
                        onCheckBridgeAnswer={onCheckBridgeAnswer}
                        onDemoRetryStage={onDemoRetryStage}
                        onRetryEditSteps={focusTranscript}
                        onUploadCorrectedSolutionPhoto={onUploadCorrectedSolutionPhoto}
                        onStartNewProblem={onStartNewProblem}
                        onViewMastery={onViewMastery}
                      />
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {/* Photo Lightbox Modal for clear reading of handwriting */}
      {lightboxImage && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={lightboxImage.label}
          className="fixed inset-0 z-50 bg-black/55 flex items-center justify-center p-[20px]"
          onClick={() => setLightboxImage(null)}
        >
          <div
            className="bg-clay-surface rounded-clayXl border-thick border-clay-text p-[16px] max-w-3xl w-full flex flex-col gap-[12px]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <span className="type-title-xs text-clay-text">{lightboxImage.label}</span>
              <button
                type="button"
                onClick={() => setLightboxImage(null)}
                className="p-[6px] rounded-clayFull hover:bg-clay-surfaceAlt cursor-pointer"
                aria-label="Close expanded photo"
              >
                <X className="w-5 h-5 text-clay-text" />
              </button>
            </div>
            <img
              src={lightboxImage.url}
              alt={lightboxImage.label}
              className="w-full max-h-[75vh] object-contain rounded-clayLg bg-clay-surfaceAlt/50"
            />
          </div>
        </div>
      )}
    </div>
  );
};

