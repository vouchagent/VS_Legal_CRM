<template>
	<aside class="hidden w-72 shrink-0 flex-col overflow-y-auto border-l border-line bg-surface xl:flex" aria-label="My day">
		<div class="flex items-center justify-between border-b border-line px-4 py-2">
			<span class="grad-text text-sm font-semibold">My day</span>
			<button class="btn-ghost h-7 w-7 justify-center px-0" aria-label="Hide My day" title="Hide (bring it back from the top bar)" @click="hide"><Icon name="chevron" :size="15" class="-rotate-90" /></button>
		</div>
		<section class="border-b border-line p-4">
			<div class="flex items-center justify-between">
				<button class="sec" :aria-expanded="open.timers" @click="toggle('timers')"><Icon name="chevron" :size="14" :class="open.timers ? '' : '-rotate-90'" />Timers<span v-if="timers.running.length" class="count">{{ timers.running.length }}</span></button>
				<button class="btn-ghost h-7 px-2 text-xs" title="Start a timer with no record" @click="startTimer()"><Icon name="plus" :size="13" />New</button>
			</div>
			<div v-show="open.timers" class="mt-2">
			<div v-for="t in timers.running" :key="t.name" class="mb-2 rounded-lg border border-accent/30 bg-accent/5 p-2.5">
				<component :is="recordRoute(t.reference_doctype, t.reference_name) ? 'RouterLink' : 'div'" :to="recordRoute(t.reference_doctype, t.reference_name)" class="block truncate text-xs font-medium" :class="t.reference_name ? 'text-accent hover:underline' : 'text-muted'">{{ t.reference_title || t.title || "General time" }}</component>
				<div class="mt-1 flex items-center gap-1.5">
					<span class="flex-1 font-mono text-xl font-semibold tabular-nums tracking-tight">{{ elapsed(t) }}</span>
					<button class="btn h-7 w-7 justify-center px-0 text-good" title="Stop and log" aria-label="Stop and log" @click="stopTimer(t.name)"><Icon name="check" :size="14" /></button>
					<button class="btn h-7 w-7 justify-center px-0 text-muted" title="Discard" aria-label="Discard timer" @click="discardTimer(t.name)"><Icon name="x" :size="14" /></button>
				</div>
			</div>
			<p v-if="!timers.running.length" class="text-xs text-muted">No timer running. Start one here or from a matter.</p>
			<RouterLink to="/time" class="mt-2 flex items-center justify-between text-xs text-muted hover:text-fg"><span>Logged today</span><span class="font-medium tabular-nums text-fg">{{ hm(timers.today) }}</span></RouterLink>
			</div>
		</section>
		<section class="border-b border-line p-4">
			<div class="flex items-center justify-between"><button class="sec" :aria-expanded="open.upcoming" @click="toggle('upcoming')"><Icon name="chevron" :size="14" :class="open.upcoming ? '' : '-rotate-90'" />Upcoming<span v-if="items.length" class="count">{{ items.length }}</span></button><RouterLink to="/tasks" class="text-xs text-muted hover:text-fg">Tasks</RouterLink></div>
			<div v-show="open.upcoming" class="mt-2">
			<p v-if="loaded && !days.length" class="text-xs text-muted">Nothing in the next two weeks.</p>
			<div v-for="d in days" :key="d.label" class="mb-3 last:mb-0">
				<div class="mb-1 text-xs font-semibold uppercase tracking-wider" :class="d.overdue ? 'text-bad' : 'text-muted'">{{ d.label }}</div>
				<component :is="recordRoute(e.doctype, e.name) ? 'RouterLink' : 'div'" v-for="(e, i) in more[d.label] ? d.items : d.items.slice(0, 4)" :key="i" :to="recordRoute(e.doctype, e.name)" class="flex gap-2 rounded-md px-1.5 py-1.5 hover:bg-bg">
					<span class="mt-1 h-2 w-2 shrink-0 rounded-full" :class="DOT[e.kind]" aria-hidden="true"></span>
					<span class="min-w-0 flex-1">
						<span class="block truncate text-sm">{{ e.title }}</span>
						<span class="block text-xs text-muted">{{ e.kind }}<template v-if="e.timed"> · {{ time(e.at) }}</template></span>
					</span>
				</component>
				<button v-if="d.items.length > 4" class="ml-1.5 mt-0.5 text-xs font-medium text-accent hover:underline" @click="more[d.label] = !more[d.label]">{{ more[d.label] ? "Show fewer" : `Show ${d.items.length - 4} more` }}</button>
			</div>
			</div>
		</section>
		<section class="p-4">
			<button class="sec" :aria-expanded="open.recent" @click="toggle('recent')"><Icon name="chevron" :size="14" :class="open.recent ? '' : '-rotate-90'" />Recent</button>
			<div v-show="open.recent" class="mt-2">
			<RouterLink v-for="r in recent" :key="r.doctype + r.name" :to="recordRoute(r.doctype, r.name)" class="flex items-center gap-2 rounded-md px-1.5 py-1.5 text-sm hover:bg-bg">
				<Icon :name="r.doctype === 'Legal Matter' ? 'briefcase' : r.doctype === 'CRM Deal' ? 'columns' : 'inbox'" :size="14" class="text-muted" /><span class="truncate">{{ r.title || r.name }}</span>
			</RouterLink>
			</div>
		</section>
	</aside>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from "vue"
import { useRoute } from "vue-router"
import { call } from "../api"
import { fmtDate, serverMs } from "../format"
import { store } from "../store"
import { discardTimer, elapsed, hm, loadTimers, recordRoute, startTimer, stopTimer, timers } from "../timers"
import Icon from "./Icon.vue"

const DOT = { Consultation: "bg-violet-500", Deadline: "bg-rose-500", Task: "bg-sky-500" }
const KEY = "vouchstone-legalcrm-rail-sections"
const open = reactive({ timers: true, upcoming: true, recent: true, ...JSON.parse(localStorage.getItem(KEY) || "{}") })
const more = reactive({})
function toggle(k) {
	open[k] = !open[k]
	localStorage.setItem(KEY, JSON.stringify(open))
}
function hide() {
	store.railOpen = false
	localStorage.setItem("vouchstone-legalcrm-rail", "0")
}
const items = ref([])
const recent = ref([])
const loaded = ref(false)
const time = (v) => new Date(String(v).replace(" ", "T")).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
const dayKey = (v) => String(v).slice(0, 10)
const days = computed(() => {
	const today = new Date(Date.now() + (serverMs("2000-01-01 00:00:00") - new Date("2000-01-01T00:00:00").getTime()) * -1)
	const key = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`
	const out = []
	const late = items.value.filter((e) => e.overdue)
	if (late.length) out.push({ label: "Overdue", overdue: true, items: late })
	for (const e of items.value.filter((x) => !x.overdue)) {
		const k = dayKey(e.at)
		const label = k === key ? "Today" : fmtDate(k)
		const last = out[out.length - 1]
		if (last && last.label === label) last.items.push(e)
		else out.push({ label, items: [e] })
	}
	return out
})
async function load() {
	loadTimers()
	try {
		;[items.value, recent.value] = await Promise.all([call("vouchstone_legalcrm.api.workday.agenda", {}, { get: true }), call("vouchstone_legalcrm.api.workday.recent", {}, { get: true })])
	} catch (e) {
		/* the rail is a convenience; pages work without it */
	}
	loaded.value = true
}
// useRoute() only works during setup; calling it inside the watcher returned undefined on later runs.
const route = useRoute()
watch(() => route.fullPath, load)
onMounted(load)
</script>

<style scoped>
.sec { @apply flex items-center gap-1.5 text-sm font-semibold tracking-tight; }
.sec :deep(svg) { @apply text-muted transition-transform; }
</style>
