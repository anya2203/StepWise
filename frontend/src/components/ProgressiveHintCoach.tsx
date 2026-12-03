import React, { useRef, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Lightbulb,
  RefreshCw,
  Sparkles,
  Upload,
} from "lucide-react";
import {
  BridgeCheckResponse,
  DemoScenarioId,
  HintResponse,
  RemediationResponse,
  VerificationReport,
} from "../types/tutor";
import { ClayButton } from "./clay/ClayButton";
import { ClayCard } from "./clay/ClayCard";
import { ClayBadge } from "./clay/ClayBadge";

interface ProgressiveHintCoachProps {
  report: VerificationReport;
  hints: HintResponse[];
  loadingLevel: 1 | 2 | 3 | null;
  remediation: RemediationResponse | null;
  bridgeResults: Record<string, BridgeCheckResponse>;
  checkingBridgeId: string | null;
  activeDemoScenario: DemoScenarioId | null;
  demoAttemptCount: number;
  isRetrying: boolean;
  onRequestHint: (level: 1 | 2 | 3) => void;
  onCheckBridgeAnswer: (questionId: string, answer: string) => void;
  onDemoRetryStage: (stage: "second_misconception" | "corrected") => void;
  onRetryEditSteps: () => void;
  onUploadCorrectedSolutionPhoto: (file: File) => void;
  onStartNewProblem: () => void;
  onViewMastery: () => void;
}

export const ProgressiveHintCoach: React.FC<ProgressiveHintCoachProps> = ({
  report,
  hints,
  loadingLevel,
  remediation,
  bridgeResults,
  checkingBridgeId,
  activeDemoScenario,
  demoAttemptCount,
  isRetrying,
  onRequestHint,
  onCheckBridgeAnswer,
  onDemoRetryStage,
  onRetryEditSteps,
  onUploadCorrectedSolutionPhoto,
  onStartNewProblem,
  onViewMastery,
}) => {
  const retryPhotoInputRef = useRef<HTMLInputElement | null>(null);
  const [bridgeDrafts, setBridgeDrafts] = useState<Record<string, string>>({});

  const isSolved = report.all_steps_valid && report.is_complete_solution;
  const maxUnlocked = hints.reduce((acc, h) => Math.max(acc, h.level), 0);

  if (isSolved) {
    return (
      <ClayCard hero padding="hero" accentRail="success" className="bg-wash-teal/55 flex flex-col gap-[14px] animate-clay-rise">
        <div className="flex items-center gap-[10px]">
          <CheckCircle2 className="w-6 h-6 text-[#2D7A56]" />
          <h3 className="type-h2 text-clay-text">Great work — every step verified!</h3>
        </div>
        <p className="type-body-sm text-clay-text">
          SymPy independently verified all algebraic transformations and confirmed the solution for{" "}
          <strong>{report.target_variable}</strong>. Your <strong>{report.topic}</strong> mastery is now{" "}
          <strong>{report.updated_topic_mastery ?? "—"}%</strong>.
        </p>
        <div className="flex flex-wrap gap-[10px] pt-[4px]">
          <ClayButton variant="primary" onClick={onViewMastery}>
            View Mastery Progress
          </ClayButton>
          <ClayButton variant="secondary" onClick={onStartNewProblem}>
            Check Another Problem
          </ClayButton>
        </div>
      </ClayCard>
    );
  }

  return (
    <div className="flex flex-col gap-[20px] animate-clay-rise">
      {/* Progressive Hints Card */}
      <ClayCard hero padding="hero" accentRail="purple" className="flex flex-col gap-[16px]">
        <div className="flex flex-wrap items-start justify-between gap-[10px]">
          <div>
            <span className="type-pill-badge text-clay-textMuted">
              Progressive Hints · Guided Without Spoiling
            </span>
            <h3 className="type-h2 text-clay-text mt-[4px]">
              {report.first_incorrect_step
                ? `Work through Step ${report.first_incorrect_step}`
                : "Finish isolating the variable"}
            </h3>
          </div>
          <ClayBadge tone="purple">{report.learner_persona}</ClayBadge>
        </div>

        {/* L1 -> L2 -> L3 Progression Buttons */}
        <div className="flex flex-wrap items-center gap-[10px]">
          <ClayButton
            variant="accentPurple"
            pill
            loading={loadingLevel === 1}
            disabled={maxUnlocked >= 1}
            icon={<Lightbulb className="w-4 h-4" />}
            onClick={() => onRequestHint(1)}
          >
            {maxUnlocked >= 1 ? "L1 · Shown" : "L1 · Gentle Nudge"}
          </ClayButton>

          <ClayButton
            variant="accentGold"
            pill
            loading={loadingLevel === 2}
            disabled={maxUnlocked < 1 || maxUnlocked >= 2}
            icon={<Sparkles className="w-4 h-4" />}
            onClick={() => onRequestHint(2)}
          >
            {maxUnlocked >= 2 ? "L2 · Shown" : "L2 · Sharper Clue"}
          </ClayButton>

          <ClayButton
            variant="accentCoral"
            pill
            loading={loadingLevel === 3}
            disabled={maxUnlocked < 2 || maxUnlocked >= 3}
            icon={<ArrowRight className="w-4 h-4" />}
            onClick={() => onRequestHint(3)}
          >
            {maxUnlocked >= 3 ? "L3 · Shown" : "L3 · Step Scaffold"}
          </ClayButton>
        </div>

        {hints.length === 0 ? (
          <div className="clay-well rounded-clayLg px-[16px] py-[14px] type-body-sm text-clay-textMuted">
            Try fixing Step {report.first_incorrect_step ?? report.step_results.length} first, or tap{" "}
            <strong className="text-clay-text">L1 · Gentle Nudge</strong> to start progressive guidance.
          </div>
        ) : (
          <div className="flex flex-col gap-[12px]">
            {hints.map((hint) => {
              const railClass =
                hint.level === 1
                  ? "border-l-accent-purple bg-wash-purple/55"
                  : hint.level === 2
                  ? "border-l-accent-goldDeep bg-wash-gold/60"
                  : "border-l-accent-coral bg-wash-coral/55";
              return (
                <div
                  key={hint.level}
                  className={`rounded-clayLg border-card border-clay-border border-l-accentBar ${railClass} p-[16px] flex flex-col gap-[8px] animate-clay-rise`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-[8px]">
                    <span className="type-title-xs text-clay-text">{hint.level_title}</span>
                    <span className="type-caption-bold text-clay-textMuted">
                      {hint.source === "gemini" ? "Gemini Tutor" : "SymPy Template Tutor"}
                    </span>
                  </div>
                  <p className="type-body-md text-clay-text">{hint.hint_text}</p>
                  <p className="type-body-sm font-medium text-clay-text">
                    Check: {hint.guiding_question}
                  </p>
                  {hint.scaffold_prompt && (
                    <div className="clay-well rounded-clayMd px-[14px] py-[10px] font-mono text-[14px] font-semibold text-clay-text">
                      {hint.scaffold_prompt}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* Retry / Next Attempt Actions */}
        <div className="pt-[12px] border-t border-clay-border flex flex-wrap items-center gap-[10px]">
          <input
            ref={retryPhotoInputRef}
            type="file"
            accept="image/*"
            className="sr-only"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUploadCorrectedSolutionPhoto(f);
            }}
          />

          {activeDemoScenario === "signature_zero_product" && (
            <ClayButton
              variant="accentSuccess"
              loading={isRetrying}
              icon={<Upload className="w-4 h-4" />}
              onClick={() => onDemoRetryStage("corrected")}
            >
              Load Sample Repaired Working
            </ClayButton>
          )}

          {activeDemoScenario === "quick_learner" && (
            <ClayButton
              variant="accentSuccess"
              loading={isRetrying}
              icon={<Upload className="w-4 h-4" />}
              onClick={() => onDemoRetryStage("corrected")}
            >
              Load Sample Repaired Working
            </ClayButton>
          )}

          {activeDemoScenario === "confused_learner" && (
            <>
              {demoAttemptCount === 1 && (
                <ClayButton
                  variant="accentGold"
                  loading={isRetrying}
                  icon={<Upload className="w-4 h-4" />}
                  onClick={() => onDemoRetryStage("second_misconception")}
                >
                  Load Follow-Up Attempt (Second Slip)
                </ClayButton>
              )}
              <ClayButton
                variant="accentSuccess"
                loading={isRetrying}
                icon={<Upload className="w-4 h-4" />}
                onClick={() => onDemoRetryStage("corrected")}
              >
                Load Sample Repaired Working
              </ClayButton>
            </>
          )}

          {!activeDemoScenario && (
            <ClayButton
              variant="primary"
              loading={isRetrying}
              icon={<Upload className="w-4 h-4" />}
              onClick={() => retryPhotoInputRef.current?.click()}
            >
              Upload Revised Solution Photo
            </ClayButton>
          )}

          <ClayButton
            variant="secondary"
            icon={<RefreshCw className="w-4 h-4" />}
            onClick={onRetryEditSteps}
          >
            Edit &amp; Re-verify Steps
          </ClayButton>
        </div>
      </ClayCard>

      {/* Concept Card & SymPy-Verified Bridge Questions (unlocked at L3 or repeated misconceptions) */}
      {remediation && (
        <ClayCard hero padding="hero" accentRail="gold" className="bg-wash-gold/35 flex flex-col gap-[18px] animate-clay-rise">
          <div className="flex flex-wrap items-start justify-between gap-[10px]">
            <div className="flex items-start gap-[10px]">
              <BookOpen className="w-5 h-5 text-accent-goldDark shrink-0 mt-[3px]" />
              <div>
                <span className="type-pill-badge text-clay-textMuted">
                  Concept Card &amp; Bridge Practice
                </span>
                <h3 className="type-h2 text-clay-text mt-[2px]">
                  {remediation.concept_card.title}
                </h3>
              </div>
            </div>
            <ClayBadge tone="gold">{remediation.topic}</ClayBadge>
          </div>

          <div className="rounded-clayLg bg-clay-surface border-card border-clay-border p-[16px] flex flex-col gap-[8px]">
            <div className="font-mono text-[15px] font-bold text-clay-text">
              {remediation.concept_card.rule_formula}
            </div>
            <p className="type-body-sm text-clay-text">
              {remediation.concept_card.explanation}
            </p>
            <p className="type-body-sm text-clay-textMuted">
              <strong className="text-clay-text">Worked check:</strong>{" "}
              {remediation.concept_card.worked_micro_example}
            </p>
            <p className="type-body-sm text-accent-goldDark">
              <strong>Watch out for:</strong> {remediation.concept_card.common_trap}
            </p>
          </div>

          {/* Interactive Bridge Questions Verified by SymPy */}
          <div className="flex flex-col gap-[12px]">
            <div>
              <h4 className="type-section-title text-clay-text">
                Quick Bridge Questions (SymPy-Checked)
              </h4>
              <p className="type-body-sm text-clay-textMuted">
                Build confidence on two short warm-ups before retrying your main equation.
              </p>
            </div>

            {remediation.bridge_questions.map((bq) => {
              const result = bridgeResults[bq.id];
              const value = bridgeDrafts[bq.id] ?? "";
              return (
                <div
                  key={bq.id}
                  className="rounded-clayLg bg-clay-surface border-card border-clay-border p-[14px] flex flex-col gap-[10px]"
                >
                  <p className="type-label-md text-clay-text">{bq.prompt}</p>
                  <div className="flex flex-col sm:flex-row gap-[10px]">
                    <div className="clay-well clay-input-shell flex-1 rounded-clayLg border-thick border-clay-borderControl px-[14px] py-[10px]">
                      <input
                        type="text"
                        value={value}
                        placeholder={bq.placeholder}
                        onChange={(e) =>
                          setBridgeDrafts((prev) => ({ ...prev, [bq.id]: e.target.value }))
                        }
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && value.trim()) {
                            onCheckBridgeAnswer(bq.id, value.trim());
                          }
                        }}
                        className="w-full bg-transparent text-clay-text font-mono text-[15px] font-semibold focus:outline-none placeholder:text-clay-textMuted/60"
                      />
                    </div>
                    <ClayButton
                      variant={result?.is_correct ? "accentSuccess" : "primary"}
                      pill
                      loading={checkingBridgeId === bq.id}
                      disabled={!value.trim()}
                      onClick={() => onCheckBridgeAnswer(bq.id, value.trim())}
                      className="sm:shrink-0 !py-[8px] !px-[18px]"
                    >
                      {result?.is_correct ? "Verified" : "Check with SymPy"}
                    </ClayButton>
                  </div>
                  {result && (
                    <p
                      className={`type-body-sm font-medium ${
                        result.is_correct ? "text-[#2D7A56]" : "text-[#A34242]"
                      }`}
                    >
                      {result.feedback}
                      {result.mastery_bonus > 0 ? ` (+${result.mastery_bonus}% mastery)` : ""}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </ClayCard>
      )}
    </div>
  );
};
