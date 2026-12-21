<template>
	<div class="page">
		<div class="mb-5 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Lead inbox</h1>
				<p class="text-sm text-muted">Every new inquiry, newest first. Call back within {{ sla }} minutes.</p>
			</div>
		</div>
		<div class="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
			<div v-for="k in stats" :key="k.label" class="stat">
				<span class="stat-icon" :class="k.tone"><Icon :name="k.icon" :size="18" /></span>
				<div>
					<div class="text-2xl font-semibold leading-none tabular-nums">{{ k.value }}</div>
					<div class="mt-1 text-xs text-muted">{{ k.label }}</div>
				</div>
			</div>
		</div>
		<div class="tabs mb-4" role="tablist">
			<button class="tab" :class="{ 'tab-active': view === 'review' }" role="tab" :aria-selected="view === 'review'" @click="view = 'review'">For review<span class="count">{{ view === "review" ? leads.length : store.counts.inbox }}</span></button>
			<button class="tab" :class="{ 'tab-active': view === 'ignored' }" role="tab" :aria-selected="view === 'ignored'" @click="view = 'ignored'">Ignored</button>
			<div class="ml-auto flex items-center gap-2 pb-2">
				<div class="relative w-64 max-w-full">
					<span class="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted"><Icon name="search" :size="14" /></span>
					<input v-model="search" class="input pl-8" placeholder="Filter by name, email, company" aria-label="Filter leads" />
				</div>
				<div class="flex rounded-lg border border-line p-0.5" role="group" aria-label="View">
					<button class="flex h-7 w-7 items-center justify-center rounded-md" :class="layout === 'cards' ? 'bg-ink/[0.08] text-fg' : 'text-muted'" aria-label="Cards" title="Review cards" @click="layout = 'cards'"><Icon name="grid" :size="14" /></button>
					<button class="flex h-7 w-7 items-center justify-center rounded-md" :class="layout === 'table' ? 'bg-ink/[0.08] text-fg' : 'text-muted'" aria-label="Table" title="Table" @click="layout = 'table'"><Icon name="list" :size="14" /></button>
				</div>
			</div>
		</div>
		<div v-if="layout === 'cards'" class="space-y-3">
			<article v-for="l in pager.items.value" :key="l.name" class="panel overflow-hidden">
				<div class="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
					<Avatar :name="l.lead_name || l.name" />
					<div class="min-w-0 flex-1">
						<RouterLink :to="`/lead/${l.name}`" class="text-base font-semibold tracking-tight hover:underline">{{ l.lead_name || l.name }}</RouterLink>
						<div class="truncate text-xs text-muted">{{ [l.email, l.mobile_no].filter(Boolean).join(" · ") }}</div>
					</div>
					<span class="tabular-nums text-sm font-semibold">{{ l.vl_lead_score ?? "" }}</span><ScoreBadge :grade="l.vl_lead_grade" />
					<template v-if="view === 'review'">
						<select class="input !w-auto" aria-label="Remove" :disabled="busy === l.name" @change="remove(l, $event)"><option value="">Remove…</option><option>Not a fit</option><option>Outside our area</option><option>Conflict</option><option>No response</option><option>Spam</option></select>
						<button class="btn-accent" :disabled="busy === l.name || ['Conflict', 'Possible Conflict'].includes(l.vl_conflict_status)" :title="['Conflict', 'Possible Conflict'].includes(l.vl_conflict_status) ? 'Clear the conflict check first' : 'Qualify and create a deal'" @click="accept(l)"><Icon name="check" :size="14" />Accept</button>
					</template>
					<button v-else class="btn" :disabled="busy === l.name" @click="restore(l)">Move back to review</button>
				</div>
				<div class="px-4 py-3">
					<div class="grad-soft flex flex-wrap items-center gap-1.5 rounded-lg px-2.5 py-1.5">
						<span class="mr-1 inline-flex items-center gap-1 text-xs font-semibold text-accent"><Icon name="sparkles" :size="13" />Screened</span>
						<span v-for="c in l.screen" :key="c.label" class="rounded-full px-2 py-0.5 text-xs font-medium" :class="CHIP[c.tone]">{{ c.label }}</span>
					</div>
					<p class="mt-2.5 line-clamp-3 text-sm leading-relaxed" :class="l.brief || l.vl_intake_summary ? '' : 'text-muted'">{{ l.brief?.summary || l.vl_intake_summary || "No description given yet." }}</p>
					<div v-if="l.brief" class="mt-2.5 space-y-1.5 rounded-lg border border-accent/15 p-2.5 text-sm">
						<div class="flex flex-wrap items-center gap-1.5">
							<span class="grad-text inline-flex items-center gap-1 text-xs font-semibold">Claude's read</span>
							<span v-if="l.brief.urgency" class="rounded-full px-2 py-0.5 text-xs font-medium" :class="CHIP[{ High: 'bad', Medium: 'warn', Low: 'muted' }[l.brief.urgency]]">{{ l.brief.urgency }} urgency<template v-if="l.brief.urgency_reason"> · {{ l.brief.urgency_reason }}</template></span>
							<span v-if="l.brief.practice_area && l.brief.practice_area !== l.vl_practice_area" class="text-xs text-muted">Suggests <Tag :label="l.brief.practice_area" /></span>
						</div>
						<div v-if="l.brief.next_step"><span class="text-muted">Next: </span>{{ l.brief.next_step }}</div>
						<div v-if="l.brief.missing?.length" class="text-muted">Ask for: {{ l.brief.missing.join(" · ") }}</div>
						<div v-if="l.brief.other_parties?.length" class="text-muted">Names for the conflict check: {{ l.brief.other_parties.join(", ") }}</div>
					</div>
					<div class="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs">
						<Tag v-if="l.vl_practice_area" :label="l.vl_practice_area" />
						<span v-if="l.vl_jurisdiction" class="text-muted">{{ l.vl_jurisdiction }}</span>
						<span class="text-muted">via {{ l.source || "unknown source" }}</span>
						<span :class="late(l) ? 'font-medium text-bad' : 'text-muted'">{{ ago(l.creation) }}<span v-if="late(l)"> · call now</span></span>
						<button v-if="store.boot.ai_enabled !== false && l.vl_intake_summary" class="grad-pill ml-auto" :disabled="busy === l.name" @click="screen(l)"><Icon name="sparkles" :size="13" class="text-accent" /><span class="grad-text">{{ busy === l.name ? "Reading…" : l.brief ? "Read again" : "Screen with Claude" }}</span></button>
						<RouterLink :to="`/lead/${l.name}`" class="link" :class="l.vl_intake_summary ? '' : 'ml-auto'">View details →</RouterLink>
					</div>
				</div>
			</article>
			<div v-if="!loading && !leads.length" class="panel"><Empty>{{ view === "ignored" ? "Nothing ignored." : "No open inquiries. New ones from intake forms, booking, calls and texts land here." }}</Empty></div>
		</div>
		<div v-else class="panel overflow-x-auto">
			<table class="w-full">
				<thead class="border-b border-line">
					<tr><th class="th rounded-tl-xl">Name</th><th class="th">Practice area</th><th class="th">Source</th><th class="th">Conflicts</th><th class="th"><button class="inline-flex items-center gap-1" :title="byScore ? 'Showing highest score first' : 'Sort by score'" @click="byScore = !byScore">Score<span aria-hidden="true">{{ byScore ? "↓" : "" }}</span></button></th><th class="th">Status</th><th class="th rounded-tr-xl">Received</th></tr>
				</thead>
				<tbody v-if="loading && !leads.length">
					<tr v-for="i in 5" :key="i" class="table-row"><td v-for="j in 7" :key="j" class="td"><div class="skeleton h-4" :class="j === 1 ? 'w-40' : 'w-20'"></div></td></tr>
				</tbody>
				<tbody v-else>
					<tr v-for="l in pager.items.value" :key="l.name" class="table-row cursor-pointer" @click="$router.push(`/lead/${l.name}`)">
						<td class="td">
							<div class="flex items-center gap-3">
								<Avatar :name="l.lead_name || l.name" />
								<div class="min-w-0">
									<RouterLink :to="`/lead/${l.name}`" class="font-medium hover:underline">{{ l.lead_name || l.name }}</RouterLink>
									<div class="truncate text-xs text-muted">{{ l.email || l.mobile_no }}</div>
								</div>
							</div>
						</td>
						<td class="td"><Tag v-if="l.vl_practice_area" :label="l.vl_practice_area" /><span v-else>—</span></td>
						<td class="td text-muted">{{ l.source || "—" }}</td>
						<td class="td"><Badge v-if="l.vl_conflict_status" :label="l.vl_conflict_status" /></td>
						<td class="td"><span class="mr-2 tabular-nums">{{ l.vl_lead_score ?? "—" }}</span><ScoreBadge :grade="l.vl_lead_grade" /></td>
						<td class="td"><Badge :label="l.status" kind="neutral" /></td>
						<td class="td whitespace-nowrap" :class="late(l) ? 'font-medium text-bad' : 'text-muted'">{{ ago(l.creation) }}<span v-if="late(l)"> · call now</span></td>
					</tr>
				</tbody>
			</table>
			<Empty v-if="!loading && !leads.length">No open inquiries. New ones from intake forms, booking and email land here.</Empty>
		</div>
		<Pager :pager="pager" />
	</div>
</template>

<script setup>
import Pager from "../components/Pager.vue"
import { usePager } from "../pager"
import { computed, onMounted, ref, watch } from "vue"
import { useRouter } from "vue-router"
import { W, call } from "../api"
import Avatar from "../components/Avatar.vue"
import Badge from "../components/Badge.vue"
import Empty from "../components/Empty.vue"
import Icon from "../components/Icon.vue"
import ScoreBadge from "../components/ScoreBadge.vue"
import Tag from "../components/Tag.vue"
import { ago, serverMs } from "../format"
import { run, store } from "../store"

const leads = ref([])
const search = ref("")
const status = ref("")
const view = ref("review")
const layout = ref(localStorage.getItem("vl-inbox-layout") || "cards")
const busy = ref("")
const router = useRouter()
const CHIP = { good: "bg-lime-100 text-lime-900 dark:bg-lime-400/15 dark:text-lime-300", warn: "bg-orange-100 text-orange-900 dark:bg-orange-400/15 dark:text-orange-300", bad: "bg-rose-100 text-rose-800 dark:bg-rose-400/15 dark:text-rose-300", muted: "bg-slate-100 text-slate-700 dark:bg-slate-400/15 dark:text-slate-300" }
const loading = ref(true)
const byScore = ref(localStorage.getItem("vl-inbox-score") === "1")
const rows = computed(() => (byScore.value ? [...leads.value].sort((a, b) => (b.vl_lead_score || 0) - (a.vl_lead_score || 0)) : leads.value))
const pager = usePager(rows, 10)
watch(byScore, (on) => localStorage.setItem("vl-inbox-score", on ? "1" : "0"))
const sla = computed(() => store.boot.speed_to_lead_minutes || 15)
const age = (l) => Date.now() - serverMs(l.creation)
const late = (l) => !l.first_responded_on && age(l) > sla.value * 60000 && age(l) < 7 * 864e5
const stats = computed(() => [
	{ label: "Open inquiries", value: store.counts.inbox, icon: "inbox" },
	{ label: "Waiting for a call back", value: leads.value.filter(late).length, icon: "phone", tone: leads.value.some(late) ? "!bg-bad/10 !text-bad" : "" },
	{ label: "Conflict checks to review", value: store.counts.conflicts, icon: "shield", tone: store.counts.conflicts ? "!bg-warn/10 !text-warn" : "" },
	{ label: "Open matters", value: store.counts.matters, icon: "briefcase" },
])
let t
async function load() {
	loading.value = true
	leads.value = await call(W("inbox"), { search: search.value || null, status: status.value || null, view: view.value }, { get: true }).finally(() => (loading.value = false))
}
watch(layout, (v) => localStorage.setItem("vl-inbox-layout", v))
async function act(l, fn, message) {
	busy.value = l.name
	try {
		return await run(fn, message)
	} finally {
		busy.value = ""
	}
}
async function remove(l, event) {
	const reason = event.target.value
	event.target.value = ""
	if (!reason) return
	await act(l, () => call(W("set_lead_status"), { lead: l.name, status: reason === "Spam" ? "Junk" : "Unqualified", reason }), `Removed: ${reason}`)
	load()
}
async function screen(l) {
	l.brief = await act(l, () => call(W("screen_lead"), { lead: l.name }), "Claude has read the inquiry")
}
async function restore(l) {
	await act(l, () => call(W("set_lead_status"), { lead: l.name, status: "New" }), "Back in review")
	load()
}
async function accept(l) {
	const deal = await act(l, () => call(W("convert_lead"), { lead: l.name }), "Accepted. Deal created")
	if (deal) router.push(`/deal/${deal}`)
}
watch([search, status, view], () => {
	clearTimeout(t)
	t = setTimeout(load, 200)
})
onMounted(load)
</script>
