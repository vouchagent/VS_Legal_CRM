<template>
	<div class="page !max-w-4xl">
		<div class="mb-4 flex flex-wrap items-end justify-between gap-3">
			<div><h1 class="page-title">Time</h1><p class="text-sm text-muted">Your timers and logged time for the last 30 days.</p></div>
			<button class="btn-primary" @click="startTimer()"><Icon name="play" :size="13" />Start timer</button>
		</div>
		<div class="mb-4 grid grid-cols-3 gap-3">
			<div class="stat"><div><div class="text-2xl font-semibold tabular-nums leading-none">{{ hm(timers.today) }}</div><div class="mt-1 text-xs text-muted">Today</div></div></div>
			<div class="stat"><div><div class="text-2xl font-semibold tabular-nums leading-none">{{ hm(total) }}</div><div class="mt-1 text-xs text-muted">Last 30 days</div></div></div>
			<div class="stat"><div><div class="text-2xl font-semibold tabular-nums leading-none">{{ hm(billable) }}</div><div class="mt-1 text-xs text-muted">Billable</div></div></div>
		</div>
		<div v-for="t in timers.running" :key="t.name" class="mb-3 flex items-center gap-3 rounded-xl border border-accent/30 bg-accent/5 px-4 py-3">
			<span class="h-2 w-2 animate-pulse rounded-full bg-accent"></span>
			<span class="min-w-0 flex-1 truncate text-sm font-medium">{{ t.reference_title || t.title || "General time" }}</span>
			<span class="font-mono text-lg font-semibold tabular-nums">{{ elapsed(t) }}</span>
			<button class="btn" @click="stop(t)"><Icon name="check" :size="14" />Stop and log</button>
			<button class="btn-ghost" @click="discardTimer(t.name)">Discard</button>
		</div>
		<form class="panel mb-4 flex flex-wrap items-center gap-2 p-2.5" @submit.prevent="add">
			<input v-model="draft.description" class="min-w-40 flex-1 bg-transparent px-1.5 text-sm outline-none" placeholder="Log time by hand: what did you do?" aria-label="Description" />
			<input v-model.number="draft.minutes" type="number" min="1" max="1440" class="input !w-24" placeholder="Minutes" aria-label="Minutes" />
			<input v-model="draft.entry_date" type="date" class="input !w-auto" aria-label="Date" />
			<button class="btn-primary" :disabled="!draft.minutes">Log</button>
		</form>
		<div class="panel overflow-x-auto">
			<table class="w-full">
				<thead><tr><th class="th">Date</th><th class="th">For</th><th class="th">Description</th><th class="th text-right">Time</th></tr></thead>
				<tbody>
					<tr v-for="e in rows" :key="e.name" class="table-row">
						<td class="td whitespace-nowrap text-muted">{{ fmtDate(e.entry_date) }}</td>
						<td class="td"><RouterLink v-if="e.reference_name" :to="recordRoute(e.reference_doctype, e.reference_name)" class="link">{{ e.reference_title || e.reference_name }}</RouterLink><span v-else class="text-muted">General</span></td>
						<td class="td">{{ e.title || "—" }}</td>
						<td class="td whitespace-nowrap text-right tabular-nums">{{ hm(e.minutes) }} <Tag v-if="e.billable" label="Billable" color="emerald" class="ml-1.5" /></td>
					</tr>
				</tbody>
			</table>
			<Empty v-if="loaded && !rows.length" icon="clock">No time logged yet. Start a timer from a matter, or log it by hand above.</Empty>
		</div>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { call } from "../api"
import Empty from "../components/Empty.vue"
import Icon from "../components/Icon.vue"
import Tag from "../components/Tag.vue"
import { fmtDate } from "../format"
import { run } from "../store"
import { discardTimer, elapsed, hm, loadTimers, recordRoute, startTimer, stopTimer, timers } from "../timers"

const rows = ref([])
const loaded = ref(false)
const draft = ref({ description: "", minutes: null, entry_date: "" })
const total = computed(() => rows.value.reduce((n, e) => n + (e.minutes || 0), 0))
const billable = computed(() => rows.value.filter((e) => e.billable).reduce((n, e) => n + (e.minutes || 0), 0))
async function load() {
	rows.value = await call("vouchstone_legalcrm.api.workday.time_entries", {}, { get: true })
	loaded.value = true
}
async function stop(t) {
	await stopTimer(t.name)
	load()
}
async function add() {
	await run(() => call("vouchstone_legalcrm.api.workday.log_time", { minutes: draft.value.minutes, description: draft.value.description, entry_date: draft.value.entry_date || undefined, billable: 0 }), "Time logged")
	draft.value = { description: "", minutes: null, entry_date: "" }
	loadTimers()
	load()
}
onMounted(() => {
	loadTimers()
	load()
})
</script>
