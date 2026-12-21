// The server sends timestamps in the site's time zone without an offset. `skew` is the gap
// between the server's wall clock and this browser's, so "5m ago" is right in any time zone.
let skew = 0
// A bare date ("2026-02-10") is a calendar day, not midnight UTC: read it as local so it never shows a day early.
const parse = (value) => {
	const text = String(value).replace(" ", "T")
	return new Date(/^\d{4}-\d{2}-\d{2}$/.test(text) ? `${text}T00:00:00` : text)
}
export function setServerClock(serverNow) {
	const t = serverNow ? parse(serverNow).getTime() : NaN
	skew = Number.isNaN(t) ? 0 : t - Date.now()
}
export const serverMs = (value) => parse(value).getTime() - skew


export function fmtDate(value) {
	if (!value) return ""
	const d = parse(value)
	if (Number.isNaN(d.getTime())) return value
	return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: d.getFullYear() === new Date().getFullYear() ? undefined : "numeric" })
}

export function fmtDateTime(value) {
	if (!value) return ""
	const d = parse(value)
	if (Number.isNaN(d.getTime())) return value
	return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })
}

export function ago(value) {
	if (!value) return ""
	const mins = Math.round((Date.now() - serverMs(value)) / 60000)
	if (mins < 1) return "just now"
	if (mins < 60) return `${mins}m ago`
	const hours = Math.round(mins / 60)
	if (hours < 48) return `${hours}h ago`
	return `${Math.round(hours / 24)}d ago`
}

export function money(value) {
	if (value === null || value === undefined || value === "") return "—"
	return Number(value).toLocaleString(undefined, { style: "currency", currency: "USD", maximumFractionDigits: 0 })
}

export function initials(name) {
	return (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("")
}

export const fmtMoney = (n) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(n || 0)
