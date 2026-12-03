import React, { useState } from "react";
import { ArrowRight, Eye, Sparkles } from "lucide-react";
import { DemoScenarioId } from "../types/tutor";
import { ClayButton } from "./clay/ClayButton";
import { ClayBadge } from "./clay/ClayBadge";

interface LearnerDemoBarProps {
  geminiConfigured: boolean;
  loadingScenario: DemoScenarioId | null;
  activeScenario: DemoScenarioId | null;
  onLaunchDemo: (scenario: DemoScenarioId, useLiveVision: boolean) => void;
}

export const LearnerDemoBar: React.FC<LearnerDemoBarProps> = ({
  geminiConfigured,
  loadingScenario,
  activeScenario,
  onLaunchDemo,
}) => {
  const [useLiveVision, setUseLiveVision] = useState(false);

  return (
    <section
      aria-label="Neutral sample exercises"
      className="pt-[24px] mt-[8px] border-t border-clay-border flex flex-col gap-[14px]"
    >
      <div className="flex flex-wrap items-center justify-between gap-[10px]">
        <div>
          <h3 className="type-section-title text-clay-text">
            Or explore a sample exercise
          </h3>
          <p className="type-body-sm text-clay-textMuted mt-[2px]">
            Run neutral worked attempts through the real SymPy verifier, hypothesis probe, repair check, and transfer test.
          </p>
        </div>

        {geminiConfigured && (
          <label className="inline-flex items-center gap-[6px] type-label-sm text-clay-textMuted cursor-pointer select-none">
            <input
              type="checkbox"
              checked={useLiveVision}
              onChange={(e) => setUseLiveVision(e.target.checked)}
              className="w-4 h-4 accent-[#5FB5AB]"
            />
            <Eye className="w-3.5 h-3.5" />
            Run sample photos through live Gemini Vision
          </label>
        )}
      </div>

      {/* Sample 1: Signature Factored Quadratic */}
      <div
        className={[
          "rounded-clayLg bg-wash-purple/35 border-card px-[16px] py-[14px] flex flex-wrap items-center justify-between gap-[12px]",
          activeScenario === "signature_zero_product" ? "border-accent-purple" : "border-clay-border",
        ].join(" ")}
      >
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-[8px]">
            <span className="type-title-xs text-clay-text">
              Sample 1 · Factored Quadratic: (x − 2)(x + 3) = 6
            </span>
            <ClayBadge tone="purple">Probe → Repair → Transfer</ClayBadge>
          </div>
          <p className="type-body-sm text-clay-textMuted mt-[2px]">
            Non-zero RHS split, coincidental partial root (x = 3), Zero-Product Property probe, SymPy repair, and twin transfer.
          </p>
        </div>
        <ClayButton
          variant="accentPurple"
          pill
          loading={loadingScenario === "signature_zero_product"}
          icon={<Sparkles className="w-4 h-4" />}
          onClick={() => onLaunchDemo("signature_zero_product", useLiveVision)}
          className="shrink-0 !py-[8px] !px-[16px] !min-h-[40px] !text-[13px]"
        >
          Open Sample
        </ClayButton>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-[14px]">
        <div
          className={[
            "rounded-clayLg bg-clay-surface border-card px-[16px] py-[14px] flex items-center justify-between gap-[12px]",
            activeScenario === "quick_learner" ? "border-accent-tealDeep" : "border-clay-border",
          ].join(" ")}
        >
          <div className="min-w-0">
            <div className="type-title-xs text-clay-text">
              Sample 2 · Variables on Both Sides
            </div>
            <p className="type-body-sm text-clay-textMuted mt-[2px]">
              4x − 7 = 2x + 5 · Single sign transposition break with consistent follow-through.
            </p>
          </div>
          <ClayButton
            variant="secondary"
            pill
            loading={loadingScenario === "quick_learner"}
            icon={<ArrowRight className="w-4 h-4" />}
            onClick={() => onLaunchDemo("quick_learner", useLiveVision)}
            className="shrink-0 !py-[8px] !px-[14px] !min-h-[40px] !text-[13px]"
          >
            Open
          </ClayButton>
        </div>

        <div
          className={[
            "rounded-clayLg bg-clay-surface border-card px-[16px] py-[14px] flex items-center justify-between gap-[12px]",
            activeScenario === "confused_learner" ? "border-accent-coral" : "border-clay-border",
          ].join(" ")}
        >
          <div className="min-w-0">
            <div className="type-title-xs text-clay-text">
              Sample 3 · Distributive Property
            </div>
            <p className="type-body-sm text-clay-textMuted mt-[2px]">
              3(2x − 4) = 2x + 8 · Low-confidence OCR check (61%) + incomplete bracket expansion.
            </p>
          </div>
          <ClayButton
            variant="secondary"
            pill
            loading={loadingScenario === "confused_learner"}
            icon={<ArrowRight className="w-4 h-4" />}
            onClick={() => onLaunchDemo("confused_learner", useLiveVision)}
            className="shrink-0 !py-[8px] !px-[14px] !min-h-[40px] !text-[13px]"
          >
            Open
          </ClayButton>
        </div>
      </div>
    </section>
  );
};
