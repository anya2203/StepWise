import React, { useState } from "react";
import {
  Ban,
  CheckCircle2,
  FlaskConical,
  Lightbulb,
  MessageSquareQuote,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import {
  InvestigationState,
  ProbeEvaluationResponse,
  RepairStepResponse,
  TwinCheckResponse,
} from "../types/tutor";
import { ClayButton } from "./clay/ClayButton";
import { ClayCard } from "./clay/ClayCard";
import { ClayBadge } from "./clay/ClayBadge";

interface ThinkingInvestigationPanelProps {
  investigation: InvestigationState;
  probeEval: ProbeEvaluationResponse | null;
  repairResult: RepairStepResponse | null;
  twinResult: TwinCheckResponse | null;
  isSubmittingProbe: boolean;
  isCheckingRepair: boolean;
  isCheckingTwin: boolean;
  onSubmitProbe: (selectedOptionId?: string, freeText?: string) => void;
  onSubmitRepair: (rewrittenLines: string[]) => void;
  onSubmitTwin: (twinId: string, studentLines: string[]) => void;
  onFocusTranscript: () => void;
}

const KIND_TONE = {
  conceptual: "purple",
  procedural: "gold",
  slip: "teal",
  ocr: "neutral",
} as const;

export const ThinkingInvestigationPanel: React.FC<ThinkingInvestigationPanelProps> = ({
  investigation,
  probeEval,
  repairResult,
  twinResult,
  isSubmittingProbe,
  isCheckingRepair,
  isCheckingTwin,
  onSubmitProbe,
  onSubmitRepair,
  onSubmitTwin,
  onFocusTranscript,
}) => {
  const [selectedOption, setSelectedOption] = useState<string>("");
  const [freeText, setFreeText] = useState<string>("");
  const [repairInput, setRepairInput] = useState<string>("");
  const [twinInput, setTwinInput] = useState<string>("");

  if (investigation.status === "no_error") {
    return null;
  }

  // Never fabricate misconceptions on unsupported, uncertain, or clarification-blocked verdicts
  if (investigation.status === "unsupported_domain") {
    return (
      <ClayCard hero padding="hero" className="bg-clay-surfaceAlt/50 flex flex-col gap-[12px] animate-clay-rise">
        <div className="flex items-center gap-[8px]">
          <Ban className="w-5 h-5 text-clay-textMuted" />
          <ClayBadge tone="neutral">Unsupported Mathematical Domain</ClayBadge>
        </div>
        <h3 className="type-h2 text-clay-text">
          Domain verification is not yet available for this problem
        </h3>
        <p className="type-body-sm text-clay-textMuted">
          {investigation.clarification_note ||
            "StepWise only diagnoses reasoning in verified domains (single-variable linear equations and tested factored-product quadratics). No misconception diagnosis was generated."}
        </p>
      </ClayCard>
    );
  }

  if (investigation.status === "uncertain_evidence" || investigation.status === "needs_clarification") {
    return (
      <ClayCard hero padding="hero" accentRail="gold" className="bg-wash-gold/45 flex flex-col gap-[12px] animate-clay-rise">
        <div className="flex items-center gap-[8px]">
          <ShieldAlert className="w-5 h-5 text-accent-goldDark" />
          <ClayBadge tone="gold">
            {investigation.status === "uncertain_evidence" ? "Uncertain Evidence" : "OCR Clarification"}
          </ClayBadge>
        </div>
        <h3 className="type-h2 text-clay-text">
          Clarify the transcript before diagnosing reasoning
        </h3>
        <p className="type-body-sm text-clay-text">
          {investigation.clarification_note ||
            "Evidence is insufficient to attribute this line to a mathematical misconception. StepWise never blames a student for an unclear scan or ambiguous symbol."}
        </p>
        <div>
          <ClayButton variant="accentGold" pill onClick={onFocusTranscript}>
            Review Editable Transcript
          </ClayButton>
        </div>
      </ClayCard>
    );
  }

  const hypotheses = probeEval?.updated_hypotheses ?? investigation.hypotheses;
  const studentResponse = probeEval?.student_response ?? investigation.student_response;
  const intervention = probeEval?.intervention ?? investigation.intervention;
  const twinProblem = repairResult?.twin_problem ?? investigation.twin_problem;
  const isTransferVerified = Boolean(twinResult?.transfer_passed || investigation.transfer_verified);

  const handleProbeSubmit = () => {
    if (!selectedOption && !freeText.trim()) return;
    onSubmitProbe(selectedOption || undefined, freeText.trim() || undefined);
  };

  const handleRepairSubmit = () => {
    const lines = repairInput
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    if (lines.length === 0) return;
    onSubmitRepair(lines);
  };

  const handleTwinSubmit = () => {
    if (!twinProblem) return;
    const lines = twinInput
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    if (lines.length === 0) return;
    onSubmitTwin(twinProblem.twin_id, lines);
  };

  return (
    <section className="flex flex-col gap-[20px] animate-clay-rise">
      {/* 1. Ranked Competing Misconception Hypotheses */}
      <ClayCard hero padding="hero" accentRail="purple" className="flex flex-col gap-[16px]">
        <div className="flex flex-wrap items-start justify-between gap-[10px]">
          <div className="flex items-start gap-[10px]">
            <FlaskConical className="w-5 h-5 text-clay-text shrink-0 mt-[3px]" />
            <div>
              <span className="type-pill-badge text-clay-textMuted">
                Hypothesis → Probe → Repair → Transfer
              </span>
              <h3 className="type-h2 text-clay-text mt-[2px]">
                Investigating Step {investigation.first_break_step}
              </h3>
            </div>
          </div>
          <ClayBadge tone={probeEval ? "success" : "purple"}>
            {probeEval ? "Hypotheses Updated" : "Competing Hypotheses"}
          </ClayBadge>
        </div>

        <div className="flex flex-col gap-[8px]">
          {hypotheses.map((h, idx) => {
            const pct = Math.round(h.confidence * 100);
            return (
              <div
                key={h.id}
                className={[
                  "rounded-clayLg p-[12px] border-card flex flex-col gap-[6px]",
                  idx === 0 ? "bg-wash-purple/40 border-accent-purple" : "bg-clay-surface border-clay-border",
                ].join(" ")}
              >
                <div className="flex flex-wrap items-center justify-between gap-[8px]">
                  <div className="flex items-center gap-[8px]">
                    <span className="type-title-xs text-clay-text">{h.title}</span>
                    <ClayBadge tone={KIND_TONE[h.kind]}>{h.kind}</ClayBadge>
                  </div>
                  <span className="type-label-md text-clay-text">{pct}%</span>
                </div>
                <div className="clay-well h-[8px] w-full rounded-clayFull overflow-hidden">
                  <div
                    className={`h-full rounded-clayFull transition-all duration-300 ${
                      idx === 0 ? "bg-accent-purple" : "bg-accent-teal"
                    }`}
                    style={{ width: `${Math.max(5, pct)}%` }}
                  />
                </div>
                <p className="type-body-sm text-clay-textMuted">{h.description}</p>
              </div>
            );
          })}
        </div>

        {/* 2. Targeted Diagnostic Probe (Before Submission) */}
        {investigation.probe && !studentResponse && (
          <div className="pt-[14px] border-t border-clay-border flex flex-col gap-[14px]">
            <div>
              <span className="type-pill-badge text-clay-textMuted">Diagnostic Probe</span>
              <h4 className="type-h2 text-clay-text mt-[4px]">{investigation.probe.question}</h4>
              <p className="type-body-sm text-clay-textMuted mt-[2px]">
                {investigation.probe.context_note}
              </p>
            </div>

            <div className="flex flex-col gap-[10px]">
              {investigation.probe.options.map((opt) => {
                const isSelected = selectedOption === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setSelectedOption(opt.id)}
                    className={[
                      "text-left rounded-clayLg px-[16px] py-[12px] border-thick clay-pressable cursor-pointer",
                      isSelected
                        ? "bg-[#E4D9F0] border-clay-text clay-shadow-bold-compact"
                        : "bg-clay-surface border-clay-border hover:border-clay-borderControl",
                    ].join(" ")}
                  >
                    <div className="type-label-md text-clay-text">{opt.label}</div>
                    {opt.subtext && (
                      <div className="type-body-sm text-clay-textMuted mt-[2px]">{opt.subtext}</div>
                    )}
                  </button>
                );
              })}
            </div>

            {investigation.probe.allow_free_text && (
              <div className="clay-well clay-input-shell rounded-clayLg border-thick border-clay-borderControl px-[14px] py-[10px]">
                <input
                  type="text"
                  value={freeText}
                  onChange={(e) => setFreeText(e.target.value)}
                  placeholder="Optional: explain your thinking in your own words"
                  className="w-full bg-transparent text-clay-text type-body-sm focus:outline-none placeholder:text-clay-textMuted/70"
                />
              </div>
            )}

            <div>
              <ClayButton
                variant="accentPurple"
                loading={isSubmittingProbe}
                disabled={!selectedOption && !freeText.trim()}
                icon={<Send className="w-4 h-4" />}
                onClick={handleProbeSubmit}
              >
                Submit Probe Response
              </ClayButton>
            </div>
          </div>
        )}

        {/* 3. Recorded Student Probe Response (Kept Visible in Investigation Timeline!) */}
        {studentResponse && (
          <div className="pt-[14px] border-t border-clay-border flex flex-col gap-[12px] animate-clay-rise">
            <div className="rounded-clayLg bg-clay-surfaceAlt/65 border-card border-clay-border px-[16px] py-[12px] flex flex-col gap-[6px]">
              <div className="flex items-center gap-[8px]">
                <MessageSquareQuote className="w-4 h-4 text-clay-textMuted shrink-0" />
                <span className="type-caption-bold text-clay-textMuted uppercase">
                  Your Diagnostic Probe Response
                </span>
              </div>
              {investigation.probe && (
                <p className="type-body-sm text-clay-textMuted">
                  Question: {investigation.probe.question}
                </p>
              )}
              {studentResponse.selected_option_label && (
                <p className="type-body-sm font-semibold text-clay-text">
                  Selected: &ldquo;{studentResponse.selected_option_label}&rdquo;
                </p>
              )}
              {studentResponse.free_text && (
                <p className="type-body-sm text-clay-text">
                  Note: &ldquo;{studentResponse.free_text}&rdquo;
                </p>
              )}
            </div>

            {(probeEval?.rubric_verdict || investigation.probe_answer_summary) && (
              <div className="rounded-clayMd bg-wash-teal/50 border-card border-accent-tealDeep/40 px-[14px] py-[10px] type-body-sm text-clay-text">
                <strong>Rubric Interpretation:</strong>{" "}
                {probeEval?.rubric_verdict ?? investigation.probe_answer_summary}
              </div>
            )}
          </div>
        )}

        {/* 4. Selected Intervention & Verified Step Correction */}
        {intervention && (
          <div className="pt-[12px] flex flex-col gap-[16px] animate-clay-rise">
            <div className="rounded-clayLg bg-clay-surface border-card border-clay-border p-[16px] flex flex-col gap-[8px]">
              <div className="flex items-center gap-[8px]">
                <Lightbulb className="w-4 h-4 text-accent-goldDark shrink-0" />
                <h4 className="type-title-xs text-clay-text">{intervention.title}</h4>
              </div>
              <p className="type-body-sm text-clay-text">{intervention.message}</p>
              {intervention.counterexample && (
                <p className="type-body-sm font-semibold text-accent-goldDark">
                  {intervention.counterexample}
                </p>
              )}
              {intervention.key_rule && (
                <div className="clay-well rounded-clayMd px-[12px] py-[8px] font-mono text-[14px] font-semibold text-clay-text">
                  {intervention.key_rule}
                </div>
              )}
            </div>

            <div className="flex flex-col gap-[10px]">
              <div className="flex items-center gap-[8px]">
                <Wrench className="w-4 h-4 text-clay-text" />
                <span className="type-section-title text-clay-text">
                  Verified Correction (SymPy Check)
                </span>
              </div>
              <p className="type-body-sm text-clay-textMuted">{intervention.rewrite_instruction}</p>

              <div className="clay-well clay-input-shell rounded-clayLg border-thick border-clay-borderControl px-[14px] py-[10px]">
                <textarea
                  rows={3}
                  value={repairInput}
                  onChange={(e) => setRepairInput(e.target.value)}
                  placeholder={intervention.rewrite_placeholder}
                  className="w-full bg-transparent text-clay-text font-mono text-[15px] font-semibold focus:outline-none resize-y placeholder:text-clay-textMuted/60"
                />
              </div>

              <div className="flex flex-wrap items-center gap-[10px]">
                <ClayButton
                  variant="primary"
                  loading={isCheckingRepair}
                  disabled={!repairInput.trim()}
                  icon={<ShieldCheck className="w-4 h-4" />}
                  onClick={handleRepairSubmit}
                >
                  Verify Correction with SymPy
                </ClayButton>
                {intervention.strategy === "ocr_transcript_review" && (
                  <ClayButton variant="accentGold" pill onClick={onFocusTranscript}>
                    Edit Transcript
                  </ClayButton>
                )}
              </div>

              {repairResult && (
                <div
                  className={[
                    "rounded-clayMd border-card px-[14px] py-[12px] type-body-sm",
                    repairResult.is_valid
                      ? "bg-wash-teal/65 border-accent-success text-clay-text"
                      : "bg-[#D98A8A]/15 border-accent-error text-clay-text",
                  ].join(" ")}
                >
                  <strong>{repairResult.is_valid ? "Verified Correction:" : "Not Valid Yet:"}</strong>{" "}
                  {repairResult.feedback}
                </div>
              )}
            </div>
          </div>
        )}
      </ClayCard>

      {/* 5. Misconception-Keyed Transfer Question (Twin Problem) */}
      {twinProblem && (
        <ClayCard
          hero
          padding="hero"
          accentRail={isTransferVerified ? "success" : "teal"}
          className="bg-wash-teal/35 flex flex-col gap-[14px] animate-clay-rise"
        >
          <div className="flex flex-wrap items-start justify-between gap-[10px]">
            <div>
              <span className="type-pill-badge text-clay-textMuted">
                Transfer Check · Misconception-Keyed Twin Problem
              </span>
              <h3 className="type-h2 text-clay-text mt-[4px]">{twinProblem.prompt}</h3>
            </div>
            <ClayBadge tone={isTransferVerified ? "success" : "teal"}>
              {isTransferVerified ? "Transfer Verified" : twinProblem.topic}
            </ClayBadge>
          </div>

          <p className="type-body-sm text-clay-textMuted">{twinProblem.guidance}</p>

          <div className="clay-well clay-input-shell rounded-clayLg border-thick border-clay-borderControl px-[14px] py-[10px]">
            <textarea
              rows={3}
              value={twinInput}
              onChange={(e) => setTwinInput(e.target.value)}
              placeholder={twinProblem.placeholder}
              className="w-full bg-transparent text-clay-text font-mono text-[15px] font-semibold focus:outline-none resize-y placeholder:text-clay-textMuted/60"
            />
          </div>

          <div>
            <ClayButton
              variant={isTransferVerified ? "accentSuccess" : "primary"}
              loading={isCheckingTwin}
              disabled={!twinInput.trim()}
              icon={
                isTransferVerified ? (
                  <CheckCircle2 className="w-4 h-4" />
                ) : (
                  <Sparkles className="w-4 h-4" />
                )
              }
              onClick={handleTwinSubmit}
            >
              {isTransferVerified ? "Transfer Verified" : "Verify Transfer Solution"}
            </ClayButton>
          </div>

          {twinResult ? (
            <div
              className={[
                "rounded-clayMd border-card px-[14px] py-[12px] type-body-sm",
                twinResult.transfer_passed
                  ? "bg-clay-surface border-accent-success text-clay-text"
                  : "bg-[#D98A8A]/15 border-accent-error text-clay-text",
              ].join(" ")}
            >
              {twinResult.feedback}
              {twinResult.mastery_bonus > 0 ? ` (+${twinResult.mastery_bonus}% transfer bonus)` : ""}
            </div>
          ) : (
            investigation.transfer_verified && (
              <div className="rounded-clayMd border-card px-[14px] py-[12px] type-body-sm bg-clay-surface border-accent-success text-clay-text">
                Transfer verified by SymPy! You completed this transfer check for this session.
              </div>
            )
          )}
        </ClayCard>
      )}
    </section>
  );
};
