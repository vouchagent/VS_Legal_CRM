// Colour for tags and tiles. A label always gets the same colour, so people learn them.
export const TONES = {
	emerald: "bg-emerald-100 text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-300",
	sky: "bg-sky-100 text-sky-800 dark:bg-sky-400/15 dark:text-sky-300",
	violet: "bg-violet-100 text-violet-800 dark:bg-violet-400/15 dark:text-violet-300",
	amber: "bg-amber-100 text-amber-900 dark:bg-amber-400/15 dark:text-amber-300",
	rose: "bg-rose-100 text-rose-800 dark:bg-rose-400/15 dark:text-rose-300",
	teal: "bg-teal-100 text-teal-800 dark:bg-teal-400/15 dark:text-teal-300",
	indigo: "bg-indigo-100 text-indigo-800 dark:bg-indigo-400/15 dark:text-indigo-300",
	fuchsia: "bg-fuchsia-100 text-fuchsia-800 dark:bg-fuchsia-400/15 dark:text-fuchsia-300",
	orange: "bg-orange-100 text-orange-900 dark:bg-orange-400/15 dark:text-orange-300",
	lime: "bg-lime-100 text-lime-900 dark:bg-lime-400/15 dark:text-lime-300",
	slate: "bg-slate-100 text-slate-700 dark:bg-slate-400/15 dark:text-slate-300",
}
const NAMES = Object.keys(TONES).filter((n) => n !== "slate")
const FIXED = { "Personal Injury": "rose", "Family Law": "fuchsia", Immigration: "sky", "Employment": "amber", "Estate Planning": "teal", "Business": "indigo", "Criminal Defense": "orange", "Real Estate": "lime", Trust: "amber", Reply: "sky", Review: "violet", Assign: "teal", "Follow up": "amber", Reminder: "orange", Consultation: "violet", Deadline: "rose", Task: "sky" }
export function hash(text) {
	let h = 0
	for (const ch of String(text || "")) h = (h * 31 + ch.charCodeAt(0)) >>> 0
	return h
}
export const toneName = (label) => FIXED[label] || NAMES[hash(label) % NAMES.length]
export const tone = (label, name) => TONES[name || toneName(label)] || TONES.slate

// Solid tile colours for connector monograms (a colour cue, not the vendor's logo).
const TILES = { clio: "#0070E0", mycase: "#F26B21", filevine: "#00A0AF", lawvu: "#5B3FD6", docusign: "#4C00FF", signnow: "#1F7CF2", docuseal: "#2B2B2B", ironclad: "#0E8F6E", juro: "#7A4DFF", box: "#0061D5", dropbox: "#0061FE", courtlistener: "#B5362C" }
const SOLID = ["#0F766E", "#4F46E5", "#B45309", "#BE185D", "#0369A1", "#6D28D9", "#15803D", "#9F1239"]
export const tile = (key) => TILES[key] || SOLID[hash(key) % SOLID.length]
