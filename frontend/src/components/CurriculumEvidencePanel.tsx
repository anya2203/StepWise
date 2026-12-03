import React, { useState } from "react";
import {
  BookMarked,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Info,
  Sparkles,
} from "lucide-react";
import { CurriculumEvidenceBundle, CurriculumEvidenceItem } from "../types/tutor";
import { ClayCard } from "./clay/ClayCard";

interface CurriculumEvidencePanelProps {
  evidence: CurriculumEvidenceBundle | null | undefined;
}

const CHUNK_TYPE_LABELS: Record<string, string> = {
  definition: "Definition",
  theorem_or_property: "Rule / Property",
  rule_condition: "Condition / Scope",
  worked_example: "Worked Example",
  misconception_reference: "Misconception Note",
  exercise: "Exercise",
};

const MATCH_METHOD_LABELS: Record<CurriculumEvidenceItem["matched_by"], string> = {
  hybrid: "Hybrid (FAISS + BM25)",
  dense: "Semantic (FAISS)",
  bm25: "Keyword (BM25)",
};

const ExcerptCard: React.FC<{ item: CurriculumEvidenceItem; index: number }> = ({
  item,
  index,
}) => {
  const chunkTypeLabel = CHUNK_TYPE_LABELS[item.chunk_type] ?? item.chunk_type.replace(/_/g, " ");
  const matchLabel = MATCH_METHOD_LABELS[item.matched_by] ?? item.matched_by;

  return (
    <article
      data-testid={`direct-evidence-item-${index}`}
      className="rounded-clayMd bg-[#FEFCF9] border-card border-[#65B8A6]/45 border-l-[4px] border-l-[#65B8A6] p-[14px] flex flex-col gap-[10px]"
    >
      {/* Top provenance row */}
      <div className="flex flex-wrap items-center justify-between gap-[8px]">
        <div className="flex flex-wrap items-center gap-[6px]">
          <span className="inline-flex items-center gap-[5px] rounded-clayFull px-[10px] py-[3px] bg-[#65B8A6]/20 border border-[#65B8A6]/55 text-[#20243A] type-pill-badge">
            <BookMarked className="w-3 h-3 text-[#2B6F61]" />
            Direct {item.source_organisation} Excerpt
          </span>
          <span className="inline-flex items-center rounded-clayFull px-[9px] py-[3px] bg-[#20243A] text-[#FFF8F0] type-caption-bold">
            PDF p. {item.page_number}
          </span>
          <span className="inline-flex items-center rounded-clayFull px-[9px] py-[3px] bg-clay-surfaceAlt border border-clay-border text-clay-textMuted type-caption-bold">
            {chunkTypeLabel}
          </span>
        </div>

        <span
          className="type-caption-bold text-clay-textMuted"
          title={`RRF score ${item.retrieval_score.toFixed(4)}`}
        >
          {matchLabel} · RRF {item.retrieval_score.toFixed(4)}
        </span>
      </div>

      {/* Verbatim textbook / syllabus quotation */}
      <blockquote className="rounded-claySm bg-[#FFF8F0] border border-clay-border px-[12px] py-[10px] text-[13.5px] leading-[1.6] text-[#20243A] whitespace-pre-line font-normal">
        {item.evidence_text}
      </blockquote>

      {/* Structured bibliographic provenance */}
      <div className="flex flex-wrap items-center gap-x-[12px] gap-y-[4px] text-[11.5px] text-clay-textMuted">
        <span className="font-semibold text-[#20243A]">
          {item.source_organisation} — {item.source_title}
        </span>
        <span>
          {item.board} · Class {item.class_level}
        </span>
        <span>Chapter: {item.chapter}</span>
        <span>Topic: {item.topic}</span>
      </div>
    </article>
  );
};

export const CurriculumEvidencePanel: React.FC<CurriculumEvidencePanelProps> = ({ evidence }) => {
  const [showAllExcerpts, setShowAllExcerpts] = useState(false);

  // If curriculum_evidence is null/undefined (e.g. valid solution or unsupported/uncertain state), render nothing.
  if (!evidence) {
    return null;
  }

  // Unavailable state: subtle academic reference notice without fake citations or clutter.
  if (evidence.status === "unavailable" || evidence.direct_evidence.length === 0) {
    return (
      <section
        aria-label="Curriculum Evidence"
        data-testid="curriculum-evidence-unavailable"
        className="rounded-clayLg bg-clay-surface border-card border-clay-border px-[16px] py-[12px] flex items-start gap-[10px] animate-clay-rise"
      >
        <BookOpen className="w-4 h-4 text-clay-textMuted shrink-0 mt-[2px]" />
        <div className="flex flex-col gap-[2px]">
          <div className="flex flex-wrap items-center gap-[8px]">
            <span className="type-label-md text-[#20243A]">
              No relevant curriculum evidence available for this step.
            </span>
            <span className="type-caption-bold text-clay-textMuted">
              {evidence.target_board} Class {evidence.target_class_level} · {evidence.target_chapter}
            </span>
          </div>
          {evidence.unavailable_reason && (
            <p className="type-caption-bold text-clay-textMuted font-normal">
              {evidence.unavailable_reason}
            </p>
          )}
        </div>
      </section>
    );
  }

  const primaryExcerpt = evidence.direct_evidence[0];
  const extraExcerpts = evidence.direct_evidence.slice(1);
  const explanation = evidence.stepwise_explanation;

  return (
    <section
      aria-label="Curriculum Evidence"
      data-testid="curriculum-evidence-panel"
      className="animate-clay-rise"
    >
      <ClayCard padding="default" className="flex flex-col gap-[14px] border-[#20243A]/20">
        {/* Panel Header */}
        <div className="flex flex-wrap items-start justify-between gap-[10px]">
          <div className="flex items-start gap-[10px]">
            <span className="w-[34px] h-[34px] rounded-clayMd bg-[#20243A] text-[#FFF8F0] flex items-center justify-center shrink-0 mt-[1px]">
              <BookOpen className="w-4 h-4" />
            </span>
            <div>
              <span className="type-pill-badge text-clay-textMuted">
                Curriculum Reference · {evidence.target_board} Class {evidence.target_class_level} ·{" "}
                {evidence.target_chapter}
              </span>
              <h3 className="type-title-xs text-[#20243A] mt-[2px]">
                Curriculum Evidence
              </h3>
            </div>
          </div>

          <span className="inline-flex items-center rounded-clayFull px-[10px] py-[4px] bg-clay-surfaceAlt border border-clay-border text-clay-textMuted type-caption-bold">
            Reference only · SymPy verifies correctness
          </span>
        </div>

        {/* A. Direct Curriculum Evidence (Verbatim PDF Excerpts) */}
        <div className="flex flex-col gap-[10px]">
          <div className="flex items-center justify-between gap-[8px]">
            <span className="type-caption-bold uppercase tracking-wide text-[#2B6F61]">
              A. Direct Curriculum Evidence (Verbatim Source)
            </span>
            <span className="type-caption-bold text-clay-textMuted">
              {evidence.direct_evidence.length} retrieved excerpt
              {evidence.direct_evidence.length === 1 ? "" : "s"}
            </span>
          </div>

          <ExcerptCard item={primaryExcerpt} index={0} />

          {extraExcerpts.length > 0 && (
            <div className="flex flex-col gap-[10px]">
              <button
                type="button"
                onClick={() => setShowAllExcerpts((prev) => !prev)}
                className="self-start inline-flex items-center gap-[6px] rounded-clayFull px-[12px] py-[5px] bg-clay-surfaceAlt/80 hover:bg-clay-surfaceAlt border border-clay-border text-[#20243A] type-caption-bold cursor-pointer"
              >
                {showAllExcerpts ? (
                  <>
                    <ChevronUp className="w-3.5 h-3.5" />
                    Hide {extraExcerpts.length} additional excerpt
                    {extraExcerpts.length === 1 ? "" : "s"}
                  </>
                ) : (
                  <>
                    <ChevronDown className="w-3.5 h-3.5" />
                    Show {extraExcerpts.length} more supporting excerpt
                    {extraExcerpts.length === 1 ? "" : "s"}
                  </>
                )}
              </button>

              {showAllExcerpts &&
                extraExcerpts.map((item, idx) => (
                  <ExcerptCard key={item.chunk_id} item={item} index={idx + 1} />
                ))}
            </div>
          )}
        </div>

        {/* B. StepWise Interpretation (Visually distinct Lavender academic callout) */}
        {explanation && (
          <div
            data-testid="stepwise-interpretation-block"
            className="rounded-clayMd bg-[#9B87F5]/[0.10] border-card border-[#9B87F5]/55 border-l-[4px] border-l-[#9B87F5] p-[14px] flex flex-col gap-[8px]"
          >
            <div className="flex flex-wrap items-center justify-between gap-[8px]">
              <span className="inline-flex items-center gap-[5px] rounded-clayFull px-[10px] py-[3px] bg-[#9B87F5]/25 border border-[#9B87F5]/60 text-[#20243A] type-pill-badge">
                <Sparkles className="w-3 h-3 text-[#5C45B8]" />
                B. StepWise Interpretation (Inference · Not a Direct Quotation)
              </span>
            </div>

            <p className="type-body-sm text-[#20243A]">{explanation.summary}</p>

            <div className="rounded-claySm bg-[#FEFCF9]/90 border border-[#9B87F5]/30 px-[12px] py-[9px]">
              <p className="type-body-sm text-[#20243A]">
                <strong className="font-semibold text-[#20243A]">Applied to your step:</strong>{" "}
                {explanation.application_to_student_step}
              </p>
            </div>

            {explanation.evidence_scope_note && (
              <div className="flex items-start gap-[6px] pt-[2px] text-[12px] leading-[1.45] text-clay-textMuted">
                <Info className="w-3.5 h-3.5 text-[#5C45B8] shrink-0 mt-[2px]" />
                <p>
                  <strong className="text-[#20243A]">Evidence scope:</strong>{" "}
                  {explanation.evidence_scope_note}
                </p>
              </div>
            )}
          </div>
        )}
      </ClayCard>
    </section>
  );
};

