import React from "react";

interface ClayChipProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  selected?: boolean;
  tone?: "teal" | "purple" | "gold" | "coral";
  icon?: React.ReactNode;
}

/* DESIGN.md TopicChip: selected keeps its classic accent colour + pressed clayBold drop,
   NEVER sinks into a tray; label uses clay.text (never ink-on-accent white). */
const SELECTED_TONE = {
  teal: "bg-[#D4EEEB] border-clay-text clay-shadow-bold-compact",
  purple: "bg-[#E4D9F0] border-clay-text clay-shadow-bold-compact",
  gold: "bg-[#F6E8C6] border-clay-text clay-shadow-bold-compact",
  coral: "bg-[#F6D9D0] border-clay-text clay-shadow-bold-compact",
};

const IDLE_TONE = {
  teal: "bg-[#7ECEC5]/10 border-clay-border hover:border-clay-borderControl",
  purple: "bg-[#A78BCA]/10 border-clay-border hover:border-clay-borderControl",
  gold: "bg-[#E8C77B]/15 border-clay-border hover:border-clay-borderControl",
  coral: "bg-[#E8927C]/10 border-clay-border hover:border-clay-borderControl",
};

export const ClayChip: React.FC<ClayChipProps> = ({
  selected = false,
  tone = "teal",
  icon,
  className = "",
  children,
  type = "button",
  ...rest
}) => {
  return (
    <button
      type={type}
      className={[
        "inline-flex items-center gap-[8px] rounded-clayFull px-[16px] py-[10px] min-h-[44px]",
        "border-thick type-label-md text-clay-text clay-pressable cursor-pointer",
        selected ? SELECTED_TONE[tone] : IDLE_TONE[tone],
        className,
      ].join(" ")}
      {...rest}
    >
      {icon && <span className="shrink-0 flex items-center">{icon}</span>}
      <span>{children}</span>
    </button>
  );
};

