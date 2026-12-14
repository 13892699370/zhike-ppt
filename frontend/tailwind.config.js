/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eef2ff",
          100: "#e0e7ff",
          200: "#c7d2fe",
          300: "#a5b4fc",
          400: "#818cf8",
          500: "#6366f1",
          600: "#4f46e5",
          700: "#4338ca",
          800: "#3730a3",
          900: "#312e81"
        },
        ink: {
          950: "#0a0c13",
          900: "#0f172a",
          700: "#334155",
          500: "#64748b",
          400: "#94a3b8",
          300: "#cbd5e1",
          200: "#e2e8f0",
          100: "#f1f5f9",
          50: "#f8fafc"
        }
      },
      fontFamily: {
        sans: [
          "var(--font-inter)", "Inter", "-apple-system", "BlinkMacSystemFont", "Segoe UI",
          "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC", "sans-serif"
        ],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"]
      },
      borderRadius: {
        xl: "0.875rem",
        "2xl": "1.125rem",
        "3xl": "1.5rem",
        "4xl": "1.75rem"
      },
      boxShadow: {
        xs: "0 1px 2px 0 rgba(24, 24, 27, 0.05)",
        sm: "0 1px 3px 0 rgba(24, 24, 27, 0.06), 0 1px 2px -1px rgba(24, 24, 27, 0.05)",
        md: "0 4px 16px -6px rgba(24, 24, 27, 0.10), 0 2px 4px -2px rgba(24, 24, 27, 0.05)",
        lg: "0 16px 40px -12px rgba(24, 24, 27, 0.16), 0 4px 10px -4px rgba(24, 24, 27, 0.06)",
        ring: "0 0 0 3px rgba(99, 102, 241, 0.22)",
        soft: "0 4px 24px -6px rgba(79, 70, 229, 0.12)",
        card: "0 8px 40px -12px rgba(24, 24, 27, 0.14)",
        glass: "0 1px 0 0 rgba(255, 255, 255, 0.65) inset, 0 12px 32px -16px rgba(24, 24, 27, 0.18)",
        lift: "0 2px 6px -2px rgba(24, 24, 27, 0.06), 0 18px 44px -18px rgba(24, 24, 27, 0.18)",
        glow: "0 10px 28px -12px rgba(79, 70, 229, 0.55)",
        modal: "0 24px 80px -24px rgba(24, 24, 27, 0.35)"
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(14px)" },
          "100%": { opacity: "1", transform: "translateY(0)" }
        },
        "fade-in": {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" }
        },
        "fade-out": {
          "0%": { opacity: "1" },
          "100%": { opacity: "0" }
        },
        "scale-in": {
          "0%": { opacity: "0", transform: "scale(0.96) translateY(8px)" },
          "100%": { opacity: "1", transform: "scale(1) translateY(0)" }
        },
        "scale-out": {
          "0%": { opacity: "1", transform: "scale(1) translateY(0)" },
          "100%": { opacity: "0", transform: "scale(0.97) translateY(6px)" }
        },
        "slide-fade": {
          "0%": { opacity: "0", transform: "translateX(10px)" },
          "100%": { opacity: "1", transform: "translateX(0)" }
        },
        "menu-in": {
          "0%": { opacity: "0", transform: "translateY(-4px) scale(0.98)" },
          "100%": { opacity: "1", transform: "translateY(0) scale(1)" }
        },
        shimmer: {
          "0%": { backgroundPosition: "-400px 0" },
          "100%": { backgroundPosition: "400px 0" }
        },
        "pulse-ring": {
          "0%": { boxShadow: "0 0 0 0 rgba(99, 102, 241, 0.35)" },
          "100%": { boxShadow: "0 0 0 10px rgba(99, 102, 241, 0)" }
        }
      },
      animation: {
        "fade-up": "fade-up 0.55s cubic-bezier(0.22, 1, 0.36, 1) both",
        "fade-in": "fade-in 0.2s ease-out both",
        "fade-out": "fade-out 0.16s ease-in both",
        "scale-in": "scale-in 0.22s cubic-bezier(0.22, 1, 0.36, 1) both",
        "scale-out": "scale-out 0.16s ease-in both",
        "slide-fade": "slide-fade 0.24s cubic-bezier(0.22, 1, 0.36, 1) both",
        "menu-in": "menu-in 0.14s ease-out both",
        shimmer: "shimmer 1.6s linear infinite",
        "pulse-ring": "pulse-ring 1.6s ease-out infinite"
      }
    }
  },
  plugins: []
};