import React from "react";

export type ClayBadgeTone = "teal" | "purple" | "gold" | "coral" | "success" | "error" | "neutral";

interface ClayBadgeProps {
  tone?: ClayBadgeTone;
  children: React.ReactNode;
  className?: string;
}

/* Flat in every skin per DESIGN.md: alpha 0.10 fill, 1.5px outline at 0.30, dark readable ink */
const TONE_MAP: Record<ClayBadgeTone, string> = {
  teal: "bg-[#7ECEC5]/20 border-[#5FB5AB]/55 text-clay-text",
  purple: "bg-[#A78BCA]/20 border-[#8A6FB0]/55 text-clay-text",
  gold: "bg-[#E8C77B]/25 border-[#D4AF5F]/65 text-clay-text",
  coral: "bg-[#E8927C]/20 border-[#E8927C]/60 text-clay-text",
  success: "bg-[#7BC6A0]/20 border-[#7BC6A0]/60 text-clay-text",
  error: "bg-[#D98A8A]/20 border-[#D98A8A]/65 text-clay-text",
  neutral: "bg-clay-surfaceAlt border-clay-border text-clay-textMuted",
};

export const ClayBadge: React.FC<ClayBadgeProps> = ({
  tone = "teal",
  children,
  className = "",
}) => {
  return (
    <span
      className={[
        "inline-flex items-center gap-[6px] rounded-clayFull px-[12px] py-[4px] border-card type-label-sm",
        TONE_MAP[tone],
        className,
      ].join(" ")}
    >
      {children}
    </span>
  );
};

