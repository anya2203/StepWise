import React from "react";

interface ClaySnackBarProps {
  message: string | null;
  tone?: "info" | "success" | "error";
  onDismiss: () => void;
}

const TONE_STYLES = {
  info: "border-accent-tealDeep bg-[#F0FAF8]",
  success: "border-accent-success bg-[#EFF8F3]",
  error: "border-accent-error bg-[#FCF2F2]",
};

export const ClaySnackBar: React.FC<ClaySnackBarProps> = ({
  message,
  tone = "info",
  onDismiss,
}) => {
  if (!message) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed bottom-[20px] right-[20px] z-50 max-w-md animate-clay-rise"
    >
      <div
        className={[
          "flex items-center justify-between gap-[12px] rounded-clayMd px-[14px] py-[12px]",
          "border-card clay-shadow-soft text-clay-text type-body-sm",
          TONE_STYLES[tone],
        ].join(" ")}
      >
        <span>{message}</span>
        <button
          type="button"
          onClick={onDismiss}
          className="shrink-0 rounded-claySm px-[8px] py-[4px] type-label-sm text-clay-textMuted hover:bg-clay-surfaceAlt cursor-pointer"
        >
          Dismiss
        </button>
      </div>
    </div>
  );
};

