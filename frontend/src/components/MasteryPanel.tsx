import React from "react";
import { Award, CheckCircle2, RefreshCw } from "lucide-react";
import { LearnerProgressResponse } from "../types/tutor";
import { ClayCard } from "./clay/ClayCard";
import { ClayBadge } from "./clay/ClayBadge";
import { ClayButton } from "./clay/ClayButton";

interface MasteryPanelProps {
  progress: LearnerProgressResponse | null;
  loading: boolean;
  onRefresh: () => void;
  onReturnToTutor: () => void;
}

const PERSONA_TONE = {
  "Not assessed": "neutral",
  "Quick Learner": "teal",
  "Steady Builder": "purple",
  "Needs Scaffolding": "coral",
} as const;

export const MasteryPanel: React.FC<MasteryPanelProps> = ({
  progress,
  loading,
  onRefresh,
  onReturnToTutor,
}) => {
  if (!progress) {
    return (
      <ClayCard className="flex items-center justify-between gap-[12px]">
        <span className="type-body-sm text-clay-textMuted">Loading learner mastery…</span>
        <ClayButton variant="secondary" pill loading={loading} onClick={onRefresh}>
          Refresh
        </ClayButton>
      </ClayCard>
    );
  }

  return (
    <section className="flex flex-col gap-[24px] animate-clay-rise">
      <div className="flex flex-wrap items-end justify-between gap-[12px]">
        <div>
          <span className="type-pill-badge text-clay-textMuted">Linear Equations Mastery</span>
          <h2 className="type-h1 text-clay-text mt-[4px]">{progress.display_name}</h2>
        </div>

        <div className="flex items-center gap-[8px]">
          <ClayBadge tone={PERSONA_TONE[progress.persona]}>{progress.persona}</ClayBadge>
          <ClayButton
            variant="secondary"
            pill
            loading={loading}
            icon={<RefreshCw className="w-4 h-4" />}
            onClick={onRefresh}
            className="!py-[8px] !px-[14px] !min-h-[40px] !text-[13px]"
          >
            Refresh
          </ClayButton>
          <ClayButton
            variant="primary"
            pill
            onClick={onReturnToTutor}
            className="!py-[8px] !px-[16px] !min-h-[40px] !text-[13px]"
          >
            Back to Tutor
          </ClayButton>
        </div>
      </div>

      {/* Honest Summary Metrics — never fabricate percentages before assessment */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-[14px]">
        <ClayCard padding="default">
          <div className="type-caption-bold text-clay-textMuted uppercase">Overall Mastery</div>
          <div className="type-stat-number text-clay-text mt-[8px]">
            {progress.overall_mastery !== null ? `${progress.overall_mastery}%` : "Not assessed"}
          </div>
        </ClayCard>

        <ClayCard padding="default">
          <div className="type-caption-bold text-clay-textMuted uppercase">Solved Problems</div>
          <div className="type-stat-number text-clay-text mt-[8px]">
            {progress.solved_sessions} / {progress.total_sessions}
          </div>
        </ClayCard>

        <ClayCard padding="default">
          <div className="type-caption-bold text-clay-textMuted uppercase">Avg Hint Depth</div>
          <div className="type-stat-number text-clay-text mt-[8px]">
            {progress.average_hints_per_problem !== null
              ? `L${progress.average_hints_per_problem.toFixed(1)}`
              : "—"}
          </div>
        </ClayCard>

        <ClayCard padding="default">
          <div className="type-caption-bold text-clay-textMuted uppercase">First-Try Accuracy</div>
          <div className="type-stat-number text-clay-text mt-[8px]">
            {progress.first_try_accuracy !== null ? `${progress.first_try_accuracy}%` : "—"}
          </div>
        </ClayCard>
      </div>

      {/* Next Step Guidance */}
      <div className="rounded-clayLg bg-wash-teal/55 border-card border-accent-tealDeep/40 px-[18px] py-[14px]">
        <span className="type-caption-bold text-clay-textMuted uppercase">Tutor Next Step</span>
        <p className="type-body-sm text-clay-text mt-[4px]">{progress.recommendation}</p>
      </div>

      {/* 4 Supported Linear-Equation Skills */}
      <ClayCard padding="hero" className="flex flex-col gap-[16px]">
        <div className="flex items-center gap-[8px]">
          <Award className="w-5 h-5 text-clay-text" />
          <h3 className="type-h2 text-clay-text">Linear Equation Skills</h3>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-[18px]">
          {progress.topics.map((t) => {
            const assessed = t.attempts > 0 && t.mastery_score !== null;
            const barColor =
              !assessed
                ? "bg-transparent"
                : t.mastery_score! >= 80
                  ? "bg-accent-success"
                  : t.mastery_score! >= 55
                    ? "bg-accent-teal"
                    : "bg-accent-coral";

            return (
              <div key={t.topic} className="flex flex-col gap-[8px]">
                <div className="flex items-center justify-between gap-[8px]">
                  <span className="type-title-xs text-clay-text">{t.topic}</span>
                  <ClayBadge
                    tone={
                      !assessed
                        ? "neutral"
                        : t.status === "Mastered"
                          ? "success"
                          : t.status === "Proficient"
                            ? "teal"
                            : t.status === "Building"
                              ? "gold"
                              : "coral"
                    }
                  >
                    {assessed ? `${t.mastery_score}% · ${t.status}` : "Not assessed"}
                  </ClayBadge>
                </div>

                {/* Sunken shadowless track; completely empty when unassessed */}
                <div className="clay-well h-[10px] w-full rounded-clayFull overflow-hidden">
                  {assessed && (
                    <div
                      className={`h-full rounded-clayFull ${barColor} transition-all duration-300`}
                      style={{ width: `${Math.max(8, t.mastery_score!)}%` }}
                    />
                  )}
                </div>

                <div className="flex items-center justify-between type-caption-bold text-clay-textMuted">
                  <span>
                    {assessed
                      ? `${t.solved_count} solved · ${t.attempts} ${t.attempts === 1 ? "attempt" : "attempts"}`
                      : "No verified attempts yet"}
                  </span>
                  {assessed && t.average_hints_used !== null && (
                    <span>Avg hints: L{t.average_hints_used.toFixed(1)}</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </ClayCard>

      {/* Misconceptions & Session History */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-[18px]">
        <ClayCard padding="hero" className="flex flex-col gap-[12px]">
          <h3 className="type-h2 text-clay-text">Recorded Misconceptions</h3>
          {progress.misconceptions.length === 0 ? (
            <p className="type-body-sm text-clay-textMuted">
              None recorded yet. SymPy logs specific error patterns whenever a verified step has a mistake.
            </p>
          ) : (
            <div className="flex flex-wrap gap-[8px]">
              {progress.misconceptions.map((m) => (
                <ClayBadge key={m.category} tone="coral">
                  {m.label} · {m.count}×
                </ClayBadge>
              ))}
            </div>
          )}
        </ClayCard>

        <ClayCard padding="hero" className="flex flex-col gap-[12px]">
          <h3 className="type-h2 text-clay-text">Verified Sessions</h3>
          {progress.recent_sessions.length === 0 ? (
            <p className="type-body-sm text-clay-textMuted">
              No verified sessions yet. Upload photos or open a sample exercise to see verified progress here.
            </p>
          ) : (
            <div className="divide-y divide-clay-border">
              {progress.recent_sessions.map((s) => (
                <div
                  key={s.session_id}
                  className="py-[10px] first:pt-0 last:pb-0 flex items-center justify-between gap-[10px]"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-[6px]">
                      <CheckCircle2
                        className={`w-4 h-4 shrink-0 ${s.all_steps_valid && s.is_complete_solution
                            ? "text-[#2D7A56]"
                            : "text-[#A34242]"
                          }`}
                      />
                      <span className="type-label-md text-clay-text truncate">
                        {s.question_expression}
                      </span>
                    </div>
                    <div className="type-caption-bold text-clay-textMuted mt-[2px]">
                      {s.topic} · Max hint: L{s.max_hint_level}
                    </div>
                  </div>
                  <ClayBadge tone={s.mastery_delta >= 0 ? "success" : "error"}>
                    {s.mastery_delta >= 0 ? `+${s.mastery_delta}` : s.mastery_delta}
                  </ClayBadge>
                </div>
              ))}
            </div>
          )}
        </ClayCard>
      </div>
    </section>
  );
};
