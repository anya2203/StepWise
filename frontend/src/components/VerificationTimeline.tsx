import React from "react";
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  GitBranch,
  HelpCircle,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { VerificationReport } from "../types/tutor";
import { ClayCard } from "./clay/ClayCard";
import { ClayBadge } from "./clay/ClayBadge";

interface VerificationTimelineProps {
  report: VerificationReport;
  repairVerified?: boolean;
  transferVerified?: boolean;
}

const ERROR_LABELS: Record<string, string> = {
  zero_product_misconception: "Zero-Product Property",
  sign_error: "Sign Error",
  distribution_error: "Distributive Property",
  transposition_error: "Transposition Error",
  factoring_error: "Factoring Error",
  arithmetic_error: "Arithmetic Slip",
  quadratic_formula_error: "Formula Substitution",
  algebraic_mismatch: "Algebraic Mismatch",
  incomplete_solution: "Incomplete Solution",
  parse_error: "Needs Clarification",
  ocr_misread: "OCR Clarification",
  unsupported_domain: "Unsupported Domain",
  insufficient_evidence: "Uncertain Evidence",
};

export const VerificationTimeline: React.FC<VerificationTimelineProps> = ({
  report,
  repairVerified = false,
  transferVerified = false,
}) => {
  const isSolved = (report.all_steps_valid && report.is_complete_solution) || transferVerified;
  const isRepairedOnly = !isSolved && repairVerified;
  const isUnsupported = !report.domain_supported || report.step_results.some((s) => s.status === "unsupported");
  const isUncertain = report.step_results.some((s) => s.status === "uncertain");
  const needsClarify =
    !isUnsupported &&
    !isUncertain &&
    !report.all_steps_valid &&
    report.first_incorrect_step === null &&
    report.step_results.some((s) => s.status === "needs_clarification");

  const railTone =
    isSolved || isRepairedOnly
      ? "success"
      : isUnsupported
      ? "coral"
      : isUncertain || needsClarify || report.all_steps_valid
      ? "gold"
      : "error";

  const bgWash =
    isSolved || isRepairedOnly
      ? "bg-wash-teal/55"
      : isUnsupported
      ? "bg-wash-coral/35"
      : isUncertain || needsClarify || report.all_steps_valid
      ? "bg-wash-gold/50"
      : "bg-wash-coral/35";

  const bannerHeadline = transferVerified
    ? "Reasoning repaired and transfer verified by SymPy."
    : isRepairedOnly
    ? "Correction verified by SymPy — complete the transfer question below."
    : report.summary;

  return (
    <section className="flex flex-col gap-[16px] animate-clay-rise">
      {/* Verification Summary Banner */}
      <ClayCard hero padding="hero" accentRail={railTone} className={bgWash}>
        <div className="flex flex-wrap items-start justify-between gap-[14px]">
          <div className="flex items-start gap-[12px] flex-1 min-w-[220px]">
            <div className="w-[40px] h-[40px] rounded-clayMd bg-clay-surface border-card border-clay-border flex items-center justify-center shrink-0">
              {(isSolved || isRepairedOnly) && <Sparkles className="w-5 h-5 text-[#2D7A56]" />}
              {isUnsupported && <Ban className="w-5 h-5 text-[#A34242]" />}
              {!isSolved && !isRepairedOnly && (isUncertain || needsClarify || report.all_steps_valid) && (
                <AlertTriangle className="w-5 h-5 text-accent-goldDark" />
              )}
              {!isSolved && !isRepairedOnly && !isUnsupported && !isUncertain && !needsClarify && !report.all_steps_valid && (
                <XCircle className="w-5 h-5 text-[#A34242]" />
              )}
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-[8px]">
                <span className="type-pill-badge text-clay-textMuted">
                  {report.sympy_verified_by}
                </span>
                <ClayBadge
                  tone={
                    isSolved || isRepairedOnly
                      ? "success"
                      : isUnsupported
                      ? "neutral"
                      : isUncertain || needsClarify || report.all_steps_valid
                      ? "gold"
                      : "error"
                  }
                >
                  {transferVerified
                    ? "Repaired & Transfer Verified"
                    : isRepairedOnly
                    ? "Correction Verified · Transfer Next"
                    : isSolved
                    ? "Verified Complete"
                    : isUnsupported
                    ? "Unsupported Domain"
                    : isUncertain
                    ? "Uncertain · Clarification Needed"
                    : needsClarify
                    ? "Needs Clarification"
                    : report.all_steps_valid
                    ? "Valid So Far"
                    : `First Break · Step ${report.first_incorrect_step}`}
                </ClayBadge>
              </div>
              <h2 className="type-h2 text-clay-text mt-[4px]">{bannerHeadline}</h2>
            </div>
          </div>

          {typeof report.updated_topic_mastery === "number" && (
            <div className="rounded-clayMd bg-clay-surface/90 border-card border-clay-border px-[14px] py-[8px] text-right shrink-0">
              <div className="type-caption-bold text-clay-textMuted">{report.topic}</div>
              <div className="flex items-baseline justify-end gap-[6px] mt-[2px]">
                <span className="type-stat-number text-clay-text">
                  {report.updated_topic_mastery}%
                </span>
                <span
                  className={`type-label-sm ${
                    report.mastery_delta >= 0 ? "text-[#2D7A56]" : "text-[#A34242]"
                  }`}
                >
                  {report.mastery_delta >= 0 ? `+${report.mastery_delta}` : report.mastery_delta}
                </span>
              </div>
            </div>
          )}
        </div>

        {/* Coincidental Answer Alert */}
        {report.coincidental_correctness?.detected && (
          <div className="mt-[14px] rounded-clayMd bg-clay-surface border-card border-accent-goldDeep px-[14px] py-[10px] flex items-start gap-[10px]">
            <AlertTriangle className="w-4 h-4 text-accent-goldDark shrink-0 mt-[3px]" />
            <div className="type-body-sm text-clay-text">
              <strong>Coincidental Answer Insight:</strong>{" "}
              {report.coincidental_correctness.explanation}
            </div>
          </div>
        )}
      </ClayCard>

      {/* Reconstructed Numbered Steps with Evidence */}
      <ClayCard padding="default" className="divide-y divide-clay-border">
        {report.step_results.map((step) => {
          const isVerified = step.status === "verified";
          const isBreak = step.status === "first_break";
          const isClarify = step.status === "needs_clarification";
          const isUncertainStep = step.status === "uncertain";
          const isUnsupportedStep = step.status === "unsupported";
          const isFollow = step.status === "consistent_follow_through";
          const isPending = step.status === "not_yet_evaluated";

          return (
            <div
              key={step.step_number}
              className={[
                "py-[14px] first:pt-[4px] last:pb-[4px] flex items-start gap-[12px]",
                isBreak
                  ? "bg-[#D98A8A]/12 -mx-[16px] px-[16px] border-l-accentBar border-l-accent-error"
                  : isClarify || isUncertainStep
                  ? "bg-wash-gold/65 -mx-[16px] px-[16px] border-l-accentBar border-l-accent-goldDeep"
                  : isUnsupportedStep
                  ? "bg-clay-surfaceAlt/60 -mx-[16px] px-[16px] border-l-accentBar border-l-clay-borderControl"
                  : isFollow
                  ? "bg-wash-teal/35 -mx-[16px] px-[16px] border-l-accentBar border-l-accent-tealDeep"
                  : "",
                isPending ? "opacity-70" : "",
              ].join(" ")}
            >
              <div className="mt-[2px] shrink-0">
                {isVerified && <CheckCircle2 className="w-5 h-5 text-[#2D7A56]" />}
                {isBreak && <XCircle className="w-5 h-5 text-[#A34242]" />}
                {isClarify && <HelpCircle className="w-5 h-5 text-accent-goldDark" />}
                {isUncertainStep && <ShieldAlert className="w-5 h-5 text-accent-goldDark" />}
                {isUnsupportedStep && <Ban className="w-5 h-5 text-clay-textMuted" />}
                {isFollow && <GitBranch className="w-5 h-5 text-[#3B847C]" />}
                {isPending && <Clock className="w-5 h-5 text-clay-textMuted" />}
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center justify-between gap-[8px]">
                  <div className="flex flex-wrap items-center gap-[8px]">
                    <span className="type-label-md text-clay-text">Step {step.step_number}</span>
                    {isVerified && <ClayBadge tone="success">Verified</ClayBadge>}
                    {isClarify && <ClayBadge tone="gold">Needs clarification</ClayBadge>}
                    {isUncertainStep && <ClayBadge tone="gold">Uncertain</ClayBadge>}
                    {isUnsupportedStep && <ClayBadge tone="neutral">Unsupported</ClayBadge>}
                    {isBreak && (
                      <ClayBadge tone="error">
                        First break · {ERROR_LABELS[step.error_category] || step.error_category}
                      </ClayBadge>
                    )}
                    {isFollow && <ClayBadge tone="teal">Consistent follow-through</ClayBadge>}
                    {isPending && <ClayBadge tone="neutral">Not yet evaluated</ClayBadge>}
                  </div>

                  {(isBreak || isUncertainStep || isVerified) && (
                    <span className="type-caption-bold text-clay-textMuted">
                      Verifier confidence: {Math.round((step.verification_confidence ?? 1) * 100)}%
                    </span>
                  )}
                </div>

                <div className="mt-[4px] font-mono text-[16px] font-bold text-clay-text break-all">
                  {step.expression}
                </div>
                <p className="type-body-sm text-clay-textMuted mt-[4px]">
                  {step.sympy_explanation}
                </p>

                {/* Structured Symbolic Evidence Block */}
                {step.evidence && step.evidence.length > 0 && (isBreak || isUncertainStep || isUnsupportedStep) && (
                  <div className="mt-[8px] rounded-clayMd bg-clay-surface/90 border-card border-clay-border px-[12px] py-[8px]">
                    <div className="type-caption-bold text-clay-textMuted uppercase mb-[4px]">
                      Verification Evidence
                    </div>
                    <ul className="list-disc list-inside space-y-[2px] type-body-sm text-clay-text">
                      {step.evidence.map((ev, idx) => (
                        <li key={idx}>{ev}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </ClayCard>
    </section>
  );
};
