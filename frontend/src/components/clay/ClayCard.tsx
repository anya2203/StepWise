import React from "react";

interface ClayCardProps extends React.HTMLAttributes<HTMLDivElement> {
  selected?: boolean;
  hero?: boolean;
  sunken?: boolean;
  accentRail?: "teal" | "purple" | "gold" | "coral" | "success" | "error";
  padding?: "default" | "compact" | "hero" | "none";
}

const RAIL_COLORS = {
  teal: "border-l-accentBar border-l-accent-tealDeep",
  purple: "border-l-accentBar border-l-accent-purple",
  gold: "border-l-accentBar border-l-accent-goldDeep",
  coral: "border-l-accentBar border-l-accent-coral",
  success: "border-l-accentBar border-l-accent-success",
  error: "border-l-accentBar border-l-accent-error",
};

const PADDING_MAP = {
  none: "p-0",
  compact: "p-[12px]",
  default: "p-[16px]",
  hero: "p-[24px]",
};

export const ClayCard: React.FC<ClayCardProps> = ({
  selected = false,
  hero = false,
  sunken = false,
  accentRail,
  padding = "default",
  className = "",
  children,
  ...rest
}) => {
  const surfaceClass = sunken
    ? "clay-well border-thick border-clay-borderControl"
    : "clay-raised";

  const borderAndShadow = sunken
    ? ""
    : selected
    ? "border-thick border-accent-tealDeep clay-shadow-control"
    : "border-thick border-clay-border clay-shadow-card";

  const radius = hero ? "rounded-clayXl" : "rounded-clayLg";

  return (
    <div
      className={[
        surfaceClass,
        borderAndShadow,
        radius,
        PADDING_MAP[padding],
        accentRail ? RAIL_COLORS[accentRail] : "",
        "transition-[box-shadow,border-color] duration-150 ease-clay",
        className,
      ].join(" ")}
      {...rest}
    >
      {children}
    </div>
  );
};

