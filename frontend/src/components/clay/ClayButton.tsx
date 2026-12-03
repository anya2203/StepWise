import React from "react";

export type ClayButtonVariant =
  | "primary"
  | "secondary"
  | "danger"
  | "ghost"
  | "accentPurple"
  | "accentGold"
  | "accentCoral"
  | "accentSuccess";

interface ClayButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ClayButtonVariant;
  pill?: boolean;
  loading?: boolean;
  icon?: React.ReactNode;
}

const VARIANT_CLASSES: Record<ClayButtonVariant, string> = {
  primary: "clay-band-teal border-thick border-clay-text clay-shadow-bold",
  accentPurple: "clay-band-purple border-thick border-clay-text clay-shadow-bold",
  accentGold: "clay-band-gold border-thick border-clay-text clay-shadow-bold",
  accentCoral: "clay-band-coral border-thick border-clay-text clay-shadow-bold",
  accentSuccess: "clay-band-success border-thick border-clay-text clay-shadow-bold",
  danger: "clay-band-error border-thick border-clay-text clay-shadow-control",
  secondary: "clay-raised text-clay-text border-thick border-clay-text clay-shadow-control",
  ghost: "bg-transparent text-clay-textMuted border-thick border-transparent shadow-none hover:bg-clay-surfaceAlt/60",
};

export const ClayButton: React.FC<ClayButtonProps> = ({
  variant = "primary",
  pill = false,
  loading = false,
  icon,
  disabled,
  className = "",
  children,
  type = "button",
  ...rest
}) => {
  const isDisabled = disabled || loading;

  const baseClasses = [
    "relative inline-flex items-center justify-center min-h-[44px] select-none type-button",
    pill ? "rounded-clayFull px-[24px] py-[10px]" : "rounded-clayLg px-[20px] py-[14px]",
    isDisabled
      ? "bg-clay-surfaceAlt text-clay-textFaint border-thick border-clay-border shadow-none opacity-60 cursor-not-allowed"
      : `${VARIANT_CLASSES[variant]} clay-pressable cursor-pointer`,
    className,
  ].join(" ");

  return (
    <button type={type} disabled={isDisabled} className={baseClasses} {...rest}>
      {/* Keep label laid out at opacity 0 during loading so width never jumps (DESIGN.md) */}
      <span
        className={`inline-flex items-center justify-center gap-[10px] ${
          loading ? "opacity-0" : "opacity-100"
        }`}
      >
        {icon && <span className="shrink-0 flex items-center">{icon}</span>}
        <span>{children}</span>
      </span>
      {loading && (
        <span
          aria-label="Loading"
          className="absolute inset-0 flex items-center justify-center"
        >
          <span className="h-[20px] w-[20px] rounded-full border-[2.5px] border-clay-inkAccent border-t-transparent animate-spin" />
        </span>
      )}
    </button>
  );
};

