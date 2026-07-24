import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
    "./data/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        bg: "#0b0f17", // base — dark navy
        panel: "#10151f",
        panel2: "#161d2a",
        edge: "#222c3a",
        edgeStrong: "#2c3849",
        ink: "#e8eef7",
        muted: "#93a1b5",
        inkFaint: "#647689",
        accent: "#ffb020", // signature amber/phosphor
        accentStrong: "#ffc24d",
        accentInk: "#0b0f17", // text/ink that sits on an amber fill
        up: "#2bd888",
        down: "#ff5a70",
        uncertain: "#93a1b5",
        warn: "#ff8a4c",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(0,0,0,0.40)",
        pop: "0 8px 24px rgba(0,0,0,0.50)",
      },
      transitionTimingFunction: {
        standard: "cubic-bezier(.2,.6,.2,1)",
      },
      keyframes: {
        livepulse: {
          "0%,100%": { opacity: "1" },
          "50%": { opacity: "0.35" },
        },
        ticker: {
          "0%": { transform: "translateX(0)" },
          "100%": { transform: "translateX(-50%)" },
        },
        flash: {
          "0%": { backgroundColor: "rgba(255,176,32,0.14)" },
          "100%": { backgroundColor: "transparent" },
        },
        flashUp: {
          "0%": { backgroundColor: "rgba(43,216,136,0.22)" },
          "100%": { backgroundColor: "transparent" },
        },
        flashDown: {
          "0%": { backgroundColor: "rgba(255,90,112,0.22)" },
          "100%": { backgroundColor: "transparent" },
        },
        shimmer: {
          "100%": { transform: "translateX(100%)" },
        },
      },
      animation: {
        livepulse: "livepulse 1.4s ease-in-out infinite",
        ticker: "ticker 30s linear infinite",
        flash: "flash 600ms ease-out",
        flashUp: "flashUp 600ms ease-out",
        flashDown: "flashDown 600ms ease-out",
        shimmer: "shimmer 1.6s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};

export default config;
