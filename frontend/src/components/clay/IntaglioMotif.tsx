import React from "react";

/* Engraved intaglio background motif per DESIGN.md:
   - Lighter than canvas (#FFF8F0), NO drop shadow, 1px hairline engraving,
   - pointer-events-none and aria-hidden so ornaments never interfere with copy or interaction. */
export const IntaglioMotif: React.FC = () => {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 overflow-hidden z-0 select-none"
    >
      <svg
        className="absolute -top-[40px] -right-[40px] w-[420px] h-[420px] opacity-80"
        viewBox="0 0 420 420"
        fill="none"
      >
        {/* Tilted structure rails (Grammar/Math motif tilted -0.28 rad = -16 deg) */}
        <g transform="rotate(-16 210 210)">
          <rect
            x="70"
            y="85"
            width="280"
            height="36"
            rx="18"
            fill="#FFFDF9"
            stroke="#F2EAE0"
            strokeWidth="1"
          />
          <rect
            x="110"
            y="148"
            width="240"
            height="36"
            rx="18"
            fill="#FFFDF9"
            stroke="#F2EAE0"
            strokeWidth="1"
          />
          <rect
            x="60"
            y="210"
            width="290"
            height="36"
            rx="18"
            fill="#FFFDF9"
            stroke="#F2EAE0"
            strokeWidth="1"
          />
        </g>
      </svg>

      <svg
        className="absolute bottom-[-50px] -left-[50px] w-[360px] h-[360px] opacity-80"
        viewBox="0 0 360 360"
        fill="none"
      >
        {/* Concentric resonance rings — lighter than cream canvas */}
        <circle cx="150" cy="210" r="130" fill="#FFFCF7" stroke="#F1E9DE" strokeWidth="1" />
        <circle cx="150" cy="210" r="90" fill="#FFFDF9" stroke="#F1E9DE" strokeWidth="1" />
        <circle cx="150" cy="210" r="50" fill="#FFFFFF" stroke="#F1E9DE" strokeWidth="1" />
      </svg>
    </div>
  );
};

