import React from "react";
import { AlertCircle, Check, CheckCircle2, Plus, RotateCcw, ShieldCheck, Trash2 } from "lucide-react";
import { TopicName, VisionExtractionResult } from "../types/tutor";
import { ClayButton } from "./clay/ClayButton";
import { ClayCard } from "./clay/ClayCard";
import { ClayBadge } from "./clay/ClayBadge";

export interface EditableStep {
  step_number: number;
  raw_text: string;
  expression: string;
  confidence: number;
  needs_confirmation: boolean;
  confirmed: boolean;
  user_verified_transcript?: boolean;
  ocr_note?: string | null;
}

interface StepConfirmationPanelProps {
  extraction: VisionExtractionResult;
  questionText: string;
  questionExpression: string;
  topic: TopicName;
  targetVariable: string;
  steps: EditableStep[];
  questionImageUrl: string | null;
  solutionImageUrl: string | null;
  isVerifying: boolean;
  onChangeQuestionExpression: (value: string) => void;
  onChangeStepExpression: (index: number, value: string) => void;
  onToggleStepConfirmed: (index: number) => void;
  onConfirmAllSteps: () => void;
  onAddStep: () => void;
  onRemoveStep: (index: number) => void;
  onVerifyWithSymPy: () => void;
  onBackToUpload: () => void;
}

export const StepConfirmationPanel: React.FC<StepConfirmationPanelProps> = ({
  extraction,
  questionText,
  questionExpression,
  topic,
  targetVariable,
  steps,
  questionImageUrl,
  solutionImageUrl,
  isVerifying,
  onChangeQuestionExpression,
  onChangeStepExpression,
  onToggleStepConfirmed,
  onConfirmAllSteps,
  onAddStep,
  onRemoveStep,
  onVerifyWithSymPy,
  onBackToUpload,
}) => {
  const unconfirmedLowConf = steps.filter((s) => s.needs_confirmation && !s.confirmed);
  const canVerify =
    steps.length > 0 && unconfirmedLowConf.length === 0 && questionExpression.trim().length > 0;

  return (
    <section className="flex flex-col gap-[20px] animate-clay-rise">
      <div className="flex flex-wrap items-end justify-between gap-[12px]">
        <div>
          <span className="type-pill-badge text-clay-textMuted">Step 2 · Confirm Extracted Steps</span>
          <h2 className="type-h1 text-clay-text mt-[4px]">
            Review your recognised steps before SymPy verifies them
          </h2>
        </div>
        <div className="flex items-center gap-[8px]">
          <ClayBadge tone="teal">{topic}</ClayBadge>
          <ClayBadge tone="neutral">
            {extraction.provider === "gemini" ? "Gemini Vision" : "Demo Worksheet"}
          </ClayBadge>
        </div>
      </div>

      {(extraction.warnings.length > 0 || extraction.is_out_of_scope || extraction.readability_status === "unreadable") && (
        <div className="rounded-clayLg border-card border-accent-goldDeep bg-wash-gold px-[16px] py-[12px] flex items-start gap-[10px]">
          <AlertCircle className="w-5 h-5 text-accent-goldDark shrink-0 mt-[2px]" />
          <div className="type-body-sm text-clay-text flex flex-col gap-[4px]">
            {extraction.is_out_of_scope && (
              <p>
                <strong>Out-of-scope notice:</strong>{" "}
                {extraction.scope_note ||
                  "StepWise is currently tested on linear equations and factored-product quadratics."}
              </p>
            )}
            {extraction.readability_status === "unreadable" && (
              <p>
                <strong>Unreadable handwriting recovery:</strong> Upload a brighter photo or edit the transcript lines directly below — we never penalise unclear scans.
              </p>
            )}
            {extraction.warnings.map((w, idx) => (
              <p key={idx}>{w}</p>
            ))}
          </div>
        </div>
      )}

      {/* Clean side-by-side photo thumbnails (no heavy card nesting) */}
      {(questionImageUrl || solutionImageUrl) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-[16px]">
          {questionImageUrl && (
            <div className="rounded-clayLg bg-clay-surface border-card border-clay-border p-[12px] flex flex-col gap-[8px]">
              <div className="flex items-center justify-between">
                <span className="type-label-md text-clay-text">Photo 1 · Question</span>
                <span className="type-caption-bold text-clay-textMuted">
                  {Math.round(extraction.question_confidence * 100)}% confidence
                </span>
              </div>
              <img
                src={questionImageUrl}
                alt="Uploaded maths question"
                className="w-full h-[170px] object-contain rounded-clayMd bg-clay-surfaceAlt/50"
              />
            </div>
          )}
          {solutionImageUrl && (
            <div className="rounded-clayLg bg-clay-surface border-card border-clay-border p-[12px] flex flex-col gap-[8px]">
              <div className="flex items-center justify-between">
                <span className="type-label-md text-clay-text">Photo 2 · Handwritten Working</span>
                <span className="type-caption-bold text-clay-textMuted">
                  {steps.length} lines extracted
                </span>
              </div>
              <img
                src={solutionImageUrl}
                alt="Uploaded handwritten attempt"
                className="w-full h-[170px] object-contain rounded-clayMd bg-clay-surfaceAlt/50"
              />
            </div>
          )}
        </div>
      )}

      {/* Single unified ClayCard for question + steps */}
      <ClayCard padding="hero" className="flex flex-col gap-[20px]">
        <div className="flex flex-col gap-[8px]">
          <div className="flex flex-wrap items-center justify-between gap-[8px]">
            <span className="type-section-title text-clay-text">Recognised Question</span>
            <span className="type-caption-bold text-clay-textMuted">
              Solving for <strong className="text-clay-text">{targetVariable}</strong>
            </span>
          </div>
          <p className="type-body-sm text-clay-textMuted">{questionText}</p>
          <div className="clay-well clay-input-shell rounded-clayLg border-thick border-clay-borderControl px-[16px] py-[10px]">
            <input
              type="text"
              aria-label="Recognised question expression"
              value={questionExpression}
              onChange={(e) => onChangeQuestionExpression(e.target.value)}
              className="w-full bg-transparent text-clay-text font-mono text-[16px] font-semibold focus:outline-none"
            />
          </div>
        </div>

        <div className="border-t border-clay-border pt-[18px] flex flex-col gap-[12px]">
          <div className="flex flex-wrap items-center justify-between gap-[10px]">
            <div>
              <h3 className="type-h2 text-clay-text">Handwritten Steps</h3>
              <p className="type-body-sm text-clay-textMuted">
                Fix only OCR typos — keep your actual algebraic steps so SymPy can diagnose them accurately.
              </p>
            </div>
            {unconfirmedLowConf.length > 0 && (
              <ClayButton
                variant="accentGold"
                pill
                icon={<Check className="w-4 h-4" />}
                onClick={onConfirmAllSteps}
                className="!py-[8px] !px-[16px] !min-h-[40px] !text-[13px]"
              >
                Confirm {unconfirmedLowConf.length} Flagged Line{unconfirmedLowConf.length > 1 ? "s" : ""}
              </ClayButton>
            )}
          </div>

          <div className="flex flex-col gap-[10px]">
            {steps.map((step, idx) => {
              const isLow = step.needs_confirmation;
              const pct = Math.round(step.confidence * 100);
              return (
                <div
                  key={idx}
                  className={[
                    "rounded-clayLg p-[12px] flex flex-col gap-[8px]",
                    isLow && !step.confirmed
                      ? "bg-wash-gold border-thick border-accent-goldDeep border-l-accentBar"
                      : "bg-clay-surfaceAlt/35 border-card border-clay-border",
                  ].join(" ")}
                >
                  <div className="flex flex-wrap items-center justify-between gap-[8px]">
                    <div className="flex items-center gap-[8px]">
                      <span className="type-label-md text-clay-text">Step {idx + 1}</span>
                      <ClayBadge tone={isLow ? (step.confirmed ? "success" : "gold") : "neutral"}>
                        {pct}% OCR
                        {isLow ? (step.confirmed ? " · Confirmed" : " · Check Line") : ""}
                      </ClayBadge>
                    </div>

                    <div className="flex items-center gap-[8px]">
                      {isLow && (
                        <button
                          type="button"
                          onClick={() => onToggleStepConfirmed(idx)}
                          className={[
                            "inline-flex items-center gap-[6px] rounded-clayFull px-[12px] py-[6px] min-h-[36px] border-thick type-label-sm clay-pressable cursor-pointer",
                            step.confirmed
                              ? "clay-band-success border-clay-text clay-shadow-bold-compact"
                              : "clay-band-gold border-clay-text clay-shadow-bold-compact",
                          ].join(" ")}
                        >
                          <CheckCircle2 className="w-4 h-4" />
                          {step.confirmed ? "Confirmed" : "Matches Photo"}
                        </button>
                      )}
                      {steps.length > 1 && (
                        <button
                          type="button"
                          aria-label={`Remove step ${idx + 1}`}
                          onClick={() => onRemoveStep(idx)}
                          className="p-[6px] rounded-claySm text-clay-textMuted hover:bg-clay-surfaceAlt cursor-pointer"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </div>

                  {step.ocr_note && (
                    <p className="type-body-sm text-accent-goldDark font-medium">
                      {step.ocr_note}
                    </p>
                  )}

                  <div className="clay-well clay-input-shell rounded-clayLg border-thick border-clay-borderControl px-[14px] py-[10px]">
                    <input
                      type="text"
                      aria-label={`Step ${idx + 1} mathematical expression`}
                      value={step.expression}
                      onChange={(e) => onChangeStepExpression(idx, e.target.value)}
                      className="w-full bg-transparent text-clay-text font-mono text-[16px] font-semibold focus:outline-none"
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-[12px] pt-[6px]">
          <div className="flex items-center gap-[8px]">
            <ClayButton
              variant="secondary"
              pill
              icon={<RotateCcw className="w-4 h-4" />}
              onClick={onBackToUpload}
            >
              Change Photos
            </ClayButton>
            <ClayButton
              variant="ghost"
              pill
              icon={<Plus className="w-4 h-4" />}
              onClick={onAddStep}
            >
              Add Line
            </ClayButton>
          </div>

          <ClayButton
            variant="primary"
            loading={isVerifying}
            disabled={!canVerify}
            icon={<ShieldCheck className="w-5 h-5" />}
            onClick={onVerifyWithSymPy}
          >
            {unconfirmedLowConf.length > 0
              ? `Confirm ${unconfirmedLowConf.length} Flagged Line${unconfirmedLowConf.length > 1 ? "s" : ""} First`
              : "Verify Steps with SymPy"}
          </ClayButton>
        </div>
      </ClayCard>
    </section>
  );
};
