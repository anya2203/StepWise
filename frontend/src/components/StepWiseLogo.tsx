import React from "react";

interface StepWiseLogoProps {
  variant?: "horizontal" | "symbol";
  className?: string;
}

export const StepWiseSymbol: React.FC<{ className?: string }> = ({
  className = "h-[34px] w-auto",
}) => (
  <svg
    viewBox="0 0 112 88"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
    className={className}
  >
    {/* Square-root / checkmark geometric radical */}
    <path
      d="M8 46 H17.5 C19.8 46 21.8 47.4 22.6 49.6 L29.2 66.2 L47.6 17.8 C49.1 13.8 52.9 11.2 57.2 11.2 H102.5 C105.4 11.2 107.1 14.4 105.5 16.8 L103.2 20.1 C102.3 21.4 100.8 22.2 99.2 22.2 H57.8 C56.1 22.2 54.6 23.3 54 24.9 L33.8 78.2 C32.6 81.3 28.1 81.3 26.9 78.2 L16.2 53.5 H8 C5.8 53.5 4 51.7 4 49.5 C4 47.6 5.8 46 8 46 Z"
      fill="#20243A"
    />
    {/* Block 1: bottom-left complementary blue */}
    <path
      d="M40.5 76 L46.6 60.5 C47.3 58.7 49 57.5 51 57.5 H66.5 C69.3 57.5 71.5 59.7 71.5 62.5 V71 C71.5 73.8 69.3 76 66.5 76 H40.5 Z"
      fill="#3B6BE6"
    />
    {/* Block 2: middle lavender */}
    <path
      d="M57 53.5 V47.5 C57 44.5 59.5 42 62.5 42 H80.5 C83.5 42 86 44.5 86 47.5 V71.5 C86 74 84 76 81.5 76 H75.5 V62 C75.5 57.3 71.7 53.5 67 53.5 H57 Z"
      fill="#9B87F5"
    />
    {/* Block 3: top-right mint teal */}
    <path
      d="M73 38 V32.5 C73 29.5 75.5 27 78.5 27 H96.5 C99.5 27 102 29.5 102 32.5 V70.5 C102 73.5 99.5 76 96.5 76 H90 V47 C90 42 86 38 81 38 H73 Z"
      fill="#65B8A6"
    />
  </svg>
);

export const StepWiseLogo: React.FC<StepWiseLogoProps> = ({
  variant = "horizontal",
  className = "",
}) => {
  if (variant === "symbol") {
    return (
      <span className={`inline-flex items-center ${className}`} aria-label="StepWise">
        <StepWiseSymbol className="h-[34px] w-auto shrink-0" />
      </span>
    );
  }

  return (
    <span className={`inline-flex items-center gap-[8px] select-none ${className}`}>
      <StepWiseSymbol className="h-[32px] sm:h-[36px] w-auto shrink-0" />
      <span
        className="font-bold tracking-[-0.02em] leading-none text-[22px] sm:text-[26px]"
        style={{ fontFamily: "'Fredoka', 'Nunito', system-ui, sans-serif" }}
      >
        <span className="text-[#20243A]">Step</span>
        <span className="text-[#3B6BE6]">W</span>
        <span className="relative inline-block text-[#3B6BE6]">
          ı
          <span
            aria-hidden="true"
            className="absolute left-1/2 -translate-x-1/2 top-[0.06em] w-[0.24em] h-[0.24em] rounded-full bg-[#65B8A6]"
          />
        </span>
        <span className="text-[#3B6BE6]">se</span>
      </span>
    </span>
  );
};

