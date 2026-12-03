/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        // Aura Coach — Clay · Light Intaglio Chrome (DESIGN.md)
        clay: {
          bg: "#FFF8F0",
          surface: "#FEFCF9",
          surfaceAlt: "#F5EDE3",
          border: "#E8DFD3",
          borderControl: "#807362",
          text: "#2D3047",
          textMuted: "#575964",
          textFaint: "#9B9DAB", // Disabled controls ONLY
          inkAccent: "#1E202F", // Intaglio band ink on pastel accents (5.52-9.89:1)
          shadow: "#D4C9BB",
          shadowBold: "#2D3047",
        },
        // Theme-invariant pastel accents (DESIGN.md)
        accent: {
          teal: "#7ECEC5",
          tealDeep: "#5FB5AB",
          purple: "#A78BCA",
          purpleDeep: "#8A6FB0",
          gold: "#E8C77B",
          goldDeep: "#D4AF5F",
          goldDark: "#9A7B3D", // Text color ONLY, never a fill
          coral: "#E8927C",
          success: "#7BC6A0",
          error: "#D98A8A",
        },
        // Intaglio Light Mode Washes (18% accent over cream)
        wash: {
          teal: "#E8F0E8",
          purple: "#EFE4E9",
          gold: "#FBEFDB",
          coral: "#FBE6DB",
        },
      },
      fontFamily: {
        display: ['"Fredoka"', "system-ui", "sans-serif"],
        label: ['"Nunito"', "system-ui", "sans-serif"],
        body: ['"Inter"', "system-ui", "sans-serif"],
      },
      borderRadius: {
        clayXs: "4px",
        claySm: "8px",
        clayMd: "12px",
        clayMdd: "14px",
        clayLgs: "16px",
        clayLg: "20px",
        clayXl: "28px",
        clayFull: "999px",
      },
      spacing: {
        gutter: "16px",
        cardPad: "16px",
        cardHero: "24px",
        sectionGap: "24px",
      },
      borderWidth: {
        hairline: "1px",
        card: "1.5px",
        thick: "2px",
        accentBar: "3px",
      },
      transitionTimingFunction: {
        clay: "cubic-bezier(0.4, 0, 0.2, 1)",
        springTap: "cubic-bezier(0.34, 1.45, 0.64, 1)",
      },
    },
  },
  plugins: [],
};

