<template>
	<div class="page">
		<div class="mb-5 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Reports</h1>
				<p class="text-sm text-muted">Intake performance for inquiries received since {{ fmtDate(d?.since) }}.</p>
			</div>
			<div class="flex items-center gap-1 rounded-lg border border-line bg-surface p-1" role="group" aria-label="Period">
				<button v-for="p in PERIODS" :key="p.days" class="rounded-md px-3 py-1 text-sm font-medium transition-colors" :class="days === p.days ? 'bg-accent text-white' : 'text-muted hover:text-fg'" :aria-pressed="days === p.days" @click="days = p.days">{{ p.label }}</button>
			</div>
		</div>
		<div v-if="!d" class="grid grid-cols-2 gap-3 lg:grid-cols-3">
			<div v-for="i in 6" :key="i" class="panel p-4"><div class="skeleton h-3 w-24"></div><div class="skeleton mt-3 h-7 w-16"></div><div class="skeleton mt-3 h-3 w-full"></div></div>
		</div>
		<template v-else>
			<div class="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-3">
				<div v-for="k in kpis" :key="k.label" class="panel p-4">
					<div class="flex items-center gap-2 text-xs font-medium text-muted"><span class="flex h-6 w-6 items-center justify-center rounded-md bg-accent/10 text-accent"><Icon :name="k.icon" :size="14" /></span>{{ k.label }}</div>
					<div class="mt-3 text-3xl font-semibold tracking-tight tabular-nums">
						<template v-if="k.value !== null && k.value !== undefined">{{ k.value }}<span class="ml-0.5 text-base font-medium text-muted">{{ k.unit }}</span></template>
						<span v-else class="text-muted">—</span>
					</div>
					<p class="mt-2 text-xs leading-relaxed text-muted">{{ k.value === null || k.value === undefined ? k.empty : k.definition }}</p>
				</div>
			</div>
			<div class="grid gap-4 lg:grid-cols-2">
				<Panel title="Intake funnel">
					<ol class="space-y-3">
						<li v-for="(s, i) in funnel" :key="s.stage">
							<div class="mb-1 flex items-baseline justify-between gap-2 text-sm">
								<span class="font-medium">{{ s.stage }}</span>
								<span class="tabular-nums"><span class="font-semibold">{{ s.count }}</span><span v-if="i > 0 && funnel[i - 1].count && s.count <= funnel[i - 1].count" class="text-muted"> · {{ Math.round((100 * s.count) / funnel[i - 1].count) }}% of previous step</span></span>
							</div>
							<div class="h-2.5 rounded-full bg-bg"><div class="h-2.5 rounded-full bg-accent" :style="{ width: `${(100 * s.count) / top}%`, opacity: 1 - i * 0.18 }"></div></div>
							<p class="mt-1 text-xs text-muted">{{ s.definition }}</p>
						</li>
					</ol>
				</Panel>
				<Panel title="Inquiries by source">
					<p class="mb-3 text-xs text-muted">Where inquiries came from, with how many became engaged clients and the fees on those deals.</p>
					<BarList :rows="d.sources.map((s) => ({ label: s.source, value: s.leads, display: `${s.leads} inquiries · ${s.engaged} engaged · ${money(s.fees)}` }))" label="Inquiries by source" />
				</Panel>
				<Panel title="Referrers by fees">
					<p class="mb-3 text-xs text-muted">Fees on engaged deals, grouped by the person or firm that referred the client.</p>
					<BarList :rows="d.referrers.map((r) => ({ label: r.referrer, value: r.fees, display: `${money(r.fees)} · ${r.engaged} engaged` }))" label="Referrers" />
				</Panel>
				<Panel title="Open matters by practice area">
					<p class="mb-3 text-xs text-muted">Matters open today. Not limited to the selected period.</p>
					<BarList :rows="d.matters_by_practice_area.map((r) => ({ label: r.practice_area, value: r.count }))" label="Open matters" />
				</Panel>
				<Panel title="Deadlines in the next 14 days" class="lg:col-span-2" flush>
					<table v-if="d.upcoming_deadlines.length" class="w-full">
						<thead class="border-b border-line"><tr><th class="th">Deadline</th><th class="th">Matter</th><th class="th">Type</th><th class="th text-right">Due</th></tr></thead>
						<tbody>
							<tr v-for="x in d.upcoming_deadlines" :key="x.name" class="table-row">
								<td class="td font-medium">{{ x.title }}</td>
								<td class="td"><RouterLink v-if="x.matter" :to="`/matter/${x.matter}`" class="link">{{ x.matter }}</RouterLink></td>
								<td class="td text-muted">{{ x.deadline_type }}</td>
								<td class="td text-right tabular-nums">{{ fmtDate(x.due_date) }}</td>
							</tr>
						</tbody>
					</table>
					<Empty v-else icon="calendar">Nothing due in the next two weeks.</Empty>
				</Panel>
			</div>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"
import { call } from "../api"
import BarList from "../components/BarList.vue"
import Empty from "../components/Empty.vue"
import Icon from "../components/Icon.vue"
import Panel from "../components/Panel.vue"
import { fmtDate, money } from "../format"

// Minutes read badly past a couple of hours: 575.1 min is "9.6 h".
function speed(m) {
	if (m === null || m === undefined) return { value: m, unit: " min" }
	if (m >= 2880) return { value: Math.round(m / 144) / 10, unit: " days" }
	if (m >= 120) return { value: Math.round(m / 6) / 10, unit: " h" }
	return { value: m, unit: " min" }
}

const PERIODS = [
	{ days: 30, label: "30 days" },
	{ days: 90, label: "90 days" },
	{ days: 365, label: "12 months" },
]
// Each definition says exactly what the number counts; keep it in step with api/dashboard.py.
const FUNNEL_DEFINITIONS = {
	Inquiries: "Leads created in the period, from any source.",
	"Qualified (deals)": "Deals created in the period. A deal is created when a lead is qualified.",
	"Engagement sent": "Deals with an engagement letter drafted or sent.",
	Engaged: "Deals in an engaged (won) stage. Reaching it opens the matter.",
}
const d = ref(null)
const days = ref(90)
const funnel = computed(() => (d.value?.funnel || []).map((s) => ({ ...s, definition: FUNNEL_DEFINITIONS[s.stage] || "" })))
const top = computed(() => Math.max(1, ...funnel.value.map((s) => s.count)))
const kpis = computed(() => [
	{ label: "Inquiry to engaged", icon: "check", value: d.value.conversion_rate, unit: "%", definition: "Engaged deals divided by inquiries received in the period.", empty: "No inquiries in this period." },
	{ label: "Win rate", icon: "chart", value: d.value.win_rate, unit: "%", definition: "Engaged deals divided by all decided deals (engaged plus lost or declined).", empty: "No deal has been engaged or lost in this period yet." },
	{ label: "Speed to lead", icon: "phone", ...speed(d.value.speed_to_lead_minutes), definition: "Average time from an inquiry arriving to the first response, for inquiries that got one.", empty: "No inquiry in this period has a recorded first response yet." },
	{ label: "Consult show rate", icon: "calendar", value: d.value.consult_show_rate, unit: "%", definition: "Completed consultations divided by completed plus no-shows. Upcoming ones are not counted.", empty: "No consultation has been marked completed or no-show yet." },
	{ label: "Conflict turnaround", icon: "shield", value: d.value.conflict_turnaround_hours, unit: " h", definition: "Average hours from running a conflict check to its sign-off.", empty: "No conflict check has been signed off in this period yet." },
	{ label: "Open matters", icon: "briefcase", value: d.value.open_matters, unit: "", definition: `Matters open today. ${d.value.open_conflicts} conflict check${d.value.open_conflicts === 1 ? "" : "s"} waiting for review.`, empty: "" },
])
async function load() {
	d.value = await call("vouchstone_legalcrm.api.dashboard.metrics", { days: days.value }, { get: true })
}
watch(days, load)
onMounted(load)
</script>
