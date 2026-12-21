<template>
	<div class="flex h-full flex-col px-6 pt-5 lg:px-8">
		<div class="mb-3 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Intake pipeline</h1>
				<p class="text-sm text-muted">Drag a card to move it. Engaged opens the matter automatically.</p>
			</div>
			<select v-model="area" class="input w-48" aria-label="Practice area">
				<option value="">All practice areas</option>
				<option v-for="p in store.lookups.practice_areas" :key="p">{{ p }}</option>
			</select>
		</div>
		<div class="tabs mb-4" role="tablist">
			<button v-for="t in TABS" :key="t.id" class="tab rounded-t-md transition-colors" :class="[{ 'tab-active': tab === t.id }, over === t.id ? 'bg-accent/10' : '']" role="tab" :aria-selected="tab === t.id" @click="tab = t.id" @dragover.prevent="over = t.id" @dragleave="over = ''" @drop="dropTab(t)">
				{{ t.label }}<span class="count">{{ count(t) }}</span>
			</button>
			<span class="ml-auto pb-2 text-sm text-muted">{{ fmtMoney(tabTotal) }} in view</span>
		</div>
		<div class="flex flex-1 gap-3 overflow-x-auto pb-4">
			<section v-for="col in columns" :key="col.name" class="flex w-80 shrink-0 flex-col rounded-xl p-2 transition-colors" :class="over === col.name ? 'bg-accent/10' : 'bg-bg'" :aria-label="col.name" @dragover.prevent="over = col.name" @dragleave="over === col.name && (over = '')" @drop="drop(col.name)">
				<header class="flex items-center gap-2 rounded-md border-t-[3px] px-3 py-2.5" :style="{ borderColor: hue(col), background: hue(col) + '1f' }">
					<span class="min-w-0 truncate text-sm font-semibold tracking-tight">{{ col.name }}</span>
					<span class="flex h-5 min-w-5 items-center justify-center rounded-full bg-surface px-1.5 text-xs font-semibold tabular-nums" :style="{ color: hue(col) }">{{ byStatus[col.name]?.length || 0 }}</span>
				</header>
				<div class="px-1 py-2.5"><span class="rounded-full bg-ink/[0.06] px-2.5 py-1 text-xs tabular-nums text-muted">sum {{ fmtMoney(total(col.name)) }}</span></div>
				<div class="flex-1 space-y-2 overflow-y-auto">
					<article v-for="d in byStatus[col.name] || []" :key="d.name" draggable="true" class="cursor-grab rounded-md border border-line bg-surface p-3 transition-all hover:shadow-md active:cursor-grabbing" :class="dragging?.name === d.name ? 'rotate-2 opacity-50' : ''" :style="{ borderLeft: `3px solid ${hue(col)}` }" @dragstart="dragging = d" @dragend="end" @click="$router.push(`/deal/${d.name}`)">
						<div class="flex items-center gap-2"><span class="min-w-0 flex-1 truncate text-sm font-medium">{{ d.lead_name || d.organization || d.name }}</span><Icon v-if="d.vl_legal_matter" name="briefcase" :size="13" class="text-good" title="Matter open" /></div>
						<dl class="mt-2.5 grid grid-cols-[6.5rem_1fr] items-center gap-y-2 text-sm">
							<dt class="text-muted">Practice area</dt><dd><Tag v-if="d.vl_practice_area" :label="d.vl_practice_area" /><span v-else class="text-muted">—</span></dd>
							<dt class="text-muted">Priority</dt><dd><span v-if="d.priority" class="inline-flex items-center gap-1.5 rounded px-1.5 py-0.5 text-xs font-medium" :class="PRIORITY[d.priority]"><span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ d.priority }}</span><span v-else class="text-muted">—</span></dd>
							<dt class="text-muted">Deal amount</dt><dd class="tabular-nums" :class="value(d) ? 'font-medium' : 'text-muted'">{{ value(d) ? fmtMoney(value(d)) : "Not set" }}</dd>
							<dt class="text-muted">Conflicts</dt><dd><Badge v-if="d.vl_conflict_status" :label="d.vl_conflict_status" /><span v-else class="text-muted">—</span></dd>
							<dt class="text-muted">Owner</dt><dd class="flex items-center gap-1.5"><template v-if="d.deal_owner"><Avatar :name="owner(d)" size="sm" /><span class="truncate text-xs text-muted">{{ owner(d) }}</span></template><span v-else class="text-muted">Unassigned</span></dd>
						</dl>
					</article>
					<div v-if="!(byStatus[col.name] || []).length" class="rounded-md border border-dashed border-muted/30 px-3 py-8 text-center text-xs text-muted">Drop a card here</div>
				</div>
			</section>
		</div>
		<Modal :open="!!lostFor" title="Why was this deal lost?" @close="lostFor = null">
			<input v-model="reason" class="input" placeholder="For example: chose another firm" aria-label="Reason" />
			<template #footer>
				<button class="btn" @click="lostFor = null">Cancel</button>
				<button class="btn-primary" :disabled="!reason.trim()" @click="confirmLost">Mark lost</button>
			</template>
		</Modal>
	</div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"
import { W, call } from "../api"
import Avatar from "../components/Avatar.vue"
import Badge from "../components/Badge.vue"
import Icon from "../components/Icon.vue"
import Modal from "../components/Modal.vue"
import Tag from "../components/Tag.vue"
import { fmtMoney } from "../format"
import { run, store } from "../store"

const TABS = [
	{ id: "intake", label: "Intake", types: ["Open", "Ongoing", "On Hold"] },
	{ id: "hired", label: "Hired", types: ["Won"] },
	{ id: "lost", label: "Not hired", types: ["Lost"] },
]
const PRIORITY = { High: "bg-rose-100 text-rose-800 dark:bg-rose-400/15 dark:text-rose-300", Medium: "bg-amber-100 text-amber-900 dark:bg-amber-400/15 dark:text-amber-300", Low: "bg-slate-100 text-slate-700 dark:bg-slate-400/15 dark:text-slate-300" }
const owner = (d) => store.lookups.users.find((u) => u.name === d.deal_owner)?.full_name || d.deal_owner
const HUES = ["#3b82f6", "#f59e0b", "#f97316", "#8b5cf6", "#14b8a6", "#ec4899"]
const data = ref({ statuses: [], deals: [] })
const area = ref("")
const tab = ref("intake")
const over = ref("")
const dragging = ref(null)
const lostFor = ref(null)
const reason = ref("")
const inTab = (t, s) => t.types.includes(s.type) || (t.id === "intake" && !["Won", "Lost"].includes(s.type))
// The legal stages always show; generic sales stages only appear when a deal is sitting in one.
const LEGAL = ["Consultation scheduled", "Conflict check", "Engagement sent", "Engaged", "Declined"]
const columns = computed(() => data.value.statuses.filter((s) => inTab(TABS.find((t) => t.id === tab.value), s) && (LEGAL.includes(s.name) || byStatus.value[s.name]?.length)))
const hue = (col) => (col.type === "Won" ? "#16a34a" : col.type === "Lost" ? "#dc2626" : HUES[data.value.statuses.indexOf(col) % HUES.length])
const value = (d) => d.deal_value || d.expected_deal_value || 0
const total = (status) => (byStatus.value[status] || []).reduce((n, d) => n + value(d), 0)
const count = (t) => data.value.statuses.filter((s) => inTab(t, s)).reduce((n, s) => n + (byStatus.value[s.name]?.length || 0), 0)
const tabTotal = computed(() => columns.value.reduce((n, c) => n + total(c.name), 0))
function end() {
	dragging.value = null
	over.value = ""
}
function dropTab(t) {
	const target = data.value.statuses.find((s) => inTab(t, s) && LEGAL.includes(s.name))
	if (target) drop(target.name)
}
const byStatus = computed(() => {
	const out = {}
	for (const d of data.value.deals) (out[d.status] ||= []).push(d)
	return out
})
async function load() {
	data.value = await call(W("pipeline"), { practice_area: area.value || null }, { get: true })
}
async function move(deal, status, lost_reason) {
	await run(() => call(W("move_deal"), { deal: deal.name, status, lost_reason }), `Moved to ${status}`)
	await load()
}
function drop(status) {
	const d = dragging.value
	end()
	if (!d || d.status === status) return
	const type = data.value.statuses.find((s) => s.name === status)?.type
	if (type === "Lost") {
		lostFor.value = { deal: d, status }
		reason.value = ""
	} else move(d, status).catch(() => {})
}
function confirmLost() {
	const { deal, status } = lostFor.value
	lostFor.value = null
	move(deal, status, reason.value).catch(() => {})
}
watch(area, load)
onMounted(load)
</script>
