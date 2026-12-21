/** @type {import('tailwindcss').Config} */
export default {
	content: ["./index.html", "./src/**/*.{vue,js}"],
	darkMode: "class",
	theme: {
		extend: {
			fontFamily: { sans: ['"Inter Variable"', "Inter", "ui-sans-serif", "system-ui", "sans-serif"], mono: ['"JetBrains Mono Variable"', "JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"] },
			colors: {
				ink: "rgb(var(--ink) / <alpha-value>)",
				accent: "rgb(var(--accent) / <alpha-value>)",
				bg: "rgb(var(--bg) / <alpha-value>)",
				surface: "rgb(var(--surface) / <alpha-value>)",
				line: "rgb(var(--line) / <alpha-value>)",
				fg: "rgb(var(--fg) / <alpha-value>)",
				muted: "rgb(var(--muted) / <alpha-value>)",
				good: "rgb(var(--good) / <alpha-value>)",
				warn: "rgb(var(--warn) / <alpha-value>)",
				bad: "rgb(var(--bad) / <alpha-value>)",
			},
			borderRadius: { DEFAULT: "8px" },
			boxShadow: { card: "0 8px 28px -8px rgb(0 0 0 / 0.16)" },
			fontSize: { xs: ["12px", "16px"], sm: ["13px", "18px"], base: ["14px", "20px"], lg: ["15px", "22px"], xl: ["18px", "24px"], "2xl": ["22px", "28px"] },
		},
	},
	plugins: [],
}
