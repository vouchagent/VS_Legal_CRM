<template>
	<div class="page !max-w-4xl">
		<div class="mb-4 flex flex-wrap items-end justify-between gap-3">
			<div><h1 class="page-title">Tasks</h1><p class="text-sm text-muted">What needs doing, soonest first.</p></div>
			<div class="flex gap-1">
				<button class="chip" :class="{ 'chip-active': mine && !done }" @click="set(true, false)">Mine</button>
				<button class="chip" :class="{ 'chip-active': !mine && !done }" @click="set(false, false)">Everyone</button>
				<button class="chip" :class="{ 'chip-active': done }" @click="set(mine, true)">Done</button>
			</div>
		</div>
		<form class="panel mb-4 flex flex-wrap items-center gap-2 p-2.5" @submit.prevent="add">
			<Icon name="plus" class="ml-1.5 text-muted" />
			<input v-model="draft.title" class="min-w-40 flex-1 bg-transparent text-sm outline-none" placeholder="Add a task and press Enter" aria-label="New task" />
			<input v-model="draft.due_date" type="datetime-local" class="input !w-auto" aria-label="Due" />
			<select v-model="draft.priority" class="input !w-auto" aria-label="Priority"><option>Low</option><option>Medium</option><option>High</option></select>
			<button class="btn-primary" :disabled="!draft.title.trim()">Add</button>
		</form>
		<div class="panel">
			<div v-for="t in pager.items.value" :key="t.name" class="flex items-center gap-3 border-b border-line px-4 py-2.5 last:border-0">
				<button class="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border transition-colors" :class="t.status === 'Done' ? 'border-good bg-good text-white' : 'border-muted/50 text-transparent hover:border-good hover:text-good'" :aria-label="t.status === 'Done' ? 'Reopen' : 'Mark done'" @click="toggle(t)"><Icon name="check" :size="12" /></button>
				<div class="min-w-0 flex-1">
					<div class="truncate text-sm" :class="t.status === 'Done' ? 'text-muted line-through' : 'font-medium'">{{ t.title }}</div>
					<RouterLink v-if="recordRoute(t.reference_doctype, t.reference_docname)" :to="recordRoute(t.reference_doctype, t.reference_docname)" class="text-xs text-muted hover:text-accent hover:underline">{{ t.reference_docname }}</RouterLink>
				</div>
				<Tag v-if="t.priority === 'High'" label="High" color="rose" />
				<Tag v-else-if="t.priority === 'Low'" label="Low" color="slate" />
				<span v-if="t.due_date" class="w-32 text-right text-xs tabular-nums" :class="late(t) ? 'font-medium text-bad' : 'text-muted'">{{ fmtDateTime(t.due_date) }}</span>
				<Avatar v-if="!mine" :name="t.assigned_to" size="sm" :title="t.assigned_to" />
			</div>
			<Empty v-if="loaded && !rows.length" icon="check">{{ done ? "Nothing finished yet." : "Nothing to do. Enjoy it." }}</Empty>
		</div>
		<Pager :pager="pager" :sizes="[15, 30, 60]" />
	</div>
</template>

<script setup>
import Pager from "../components/Pager.vue"
import { usePager } from "../pager"
import { onMounted, ref } from "vue"
import { call } from "../api"
import Avatar from "../components/Avatar.vue"
import Empty from "../components/Empty.vue"
import Icon from "../components/Icon.vue"
import Tag from "../components/Tag.vue"
import { fmtDateTime, serverMs } from "../format"
import { run } from "../store"
import { recordRoute } from "../timers"

const M = (n) => `vouchstone_legalcrm.api.workday.${n}`
const rows = ref([])
const pager = usePager(rows, 15)
const mine = ref(true)
const done = ref(false)
const loaded = ref(false)
const draft = ref({ title: "", due_date: "", priority: "Medium" })
const late = (t) => t.status !== "Done" && serverMs(t.due_date) < Date.now()
async function load() {
	rows.value = await call(M("tasks"), { mine: mine.value ? 1 : 0, done: done.value ? 1 : 0 }, { get: true })
	loaded.value = true
}
function set(m, d) {
	mine.value = m
	done.value = d
	load()
}
async function add() {
	await run(() => call(M("add_task"), { title: draft.value.title, due_date: draft.value.due_date ? draft.value.due_date.replace("T", " ") + ":00" : undefined, priority: draft.value.priority }), "Task added")
	draft.value = { title: "", due_date: "", priority: "Medium" }
	load()
}
async function toggle(t) {
	await run(() => call(M("set_task_status"), { task: t.name, status: t.status === "Done" ? "Todo" : "Done" }))
	load()
}
onMounted(load)
</script>
