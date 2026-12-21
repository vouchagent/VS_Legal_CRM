import { reactive } from "vue"
import { call } from "./api"
import { setServerClock } from "./format"

function readBoot() {
	try {
		const el = document.getElementById("vouchstone-legalcrm-boot")
		const data = JSON.parse(el?.textContent || "")
		return data && typeof data === "object" ? data : null
	} catch (e) {
		return null
	}
}

export const store = reactive({
	boot: readBoot() || { firm_name: "Vouchstone LegalCRM", full_name: "", is_manager: false },
	lookups: { practice_areas: [], deal_statuses: [], lead_statuses: [], templates: [], intake_forms: [], users: [] },
	counts: { inbox: 0, conflicts: 0, matters: 0, agent: 0 },
	toasts: [],
	paletteOpen: false,
	newIntakeOpen: false,
	railOpen: localStorage.getItem("vouchstone-legalcrm-rail") !== "0",
	dark: localStorage.getItem("vouchstone-legalcrm-theme") === "dark",
})

export async function loadCounts() {
	try {
		store.counts = await call("vouchstone_legalcrm.api.workspace.nav_counts", {}, { get: true })
	} catch (e) {
		/* counts are decoration; never block the page */
	}
}

export async function loadBoot() {
	if (!store.boot.user) store.boot = await call("vouchstone_legalcrm.api.app.boot")
	setServerClock(store.boot.server_now)
	store.lookups = await call("vouchstone_legalcrm.api.workspace.lookups", {}, { get: true })
	loadCounts()
}

let toastId = 0
export function toast(message, kind = "info") {
	const id = ++toastId
	store.toasts.push({ id, message, kind })
	setTimeout(() => (store.toasts = store.toasts.filter((t) => t.id !== id)), kind === "error" ? 7000 : 3500)
}

export function setDark(value) {
	store.dark = value
	document.documentElement.classList.toggle("dark", value)
	try {
		localStorage.setItem("vouchstone-legalcrm-theme", value ? "dark" : "light")
	} catch (e) {
		/* storage may be unavailable */
	}
}

export async function run(fn, success) {
	try {
		const out = await fn()
		if (success) toast(success, "good")
		return out
	} catch (e) {
		toast(e.message || String(e), "error")
		throw e
	}
}
