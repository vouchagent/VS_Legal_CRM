// The signed-in person's running timers, shared by the top bar, the day rail and record pages.
import { reactive } from "vue"
import { call } from "./api"
import { serverMs } from "./format"
import { run } from "./store"

const M = (name) => `vouchstone_legalcrm.api.workday.${name}`
export const timers = reactive({ running: [], today: 0, tick: Date.now() })
setInterval(() => (timers.tick = Date.now()), 1000)

function apply(state) {
	if (!state) return
	timers.running = state.running
	timers.today = state.today_minutes
}
export const loadTimers = () => call(M("timers"), {}, { get: true }).then(apply).catch(() => {})
export const startTimer = (reference_doctype, reference_name, description) => run(() => call(M("start_timer"), { reference_doctype, reference_name, description }), "Timer started").then(apply)
export const stopTimer = (entry) => run(() => call(M("stop_timer"), { entry }), "Time logged").then(apply)
export const discardTimer = (entry) => run(() => call(M("discard_timer"), { entry }), "Timer discarded").then(apply)

export function elapsed(entry) {
	const s = Math.max(0, Math.floor((timers.tick - serverMs(entry.started_on)) / 1000))
	const p = (n) => String(n).padStart(2, "0")
	return `${p(Math.floor(s / 3600))}:${p(Math.floor((s % 3600) / 60))}:${p(s % 60)}`
}
export const hm = (minutes) => `${Math.floor((minutes || 0) / 60)}h ${String((minutes || 0) % 60).padStart(2, "0")}m`
export const recordRoute = (doctype, name) => (!doctype || !name ? null : doctype === "Legal Matter" ? `/matter/${name}` : doctype === "CRM Deal" ? `/deal/${name}` : `/lead/${name}`)
