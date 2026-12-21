<template>
	<div class="page">
		<div class="mb-5 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Agent desk</h1>
				<p class="text-sm text-muted">The agent triages new inquiries, routes them, drafts replies and chases stalled work. You approve anything that reaches a client.</p>
			</div>
			<button class="btn" :disabled="checking" @click="checkNow"><Icon name="sparkles" />{{ checking ? "Checking…" : "Check now" }}</button>
		</div>
		<div v-if="data && !data.enabled" class="panel mb-4 p-4 text-sm">The agent is turned off. <RouterLink v-if="store.boot.is_manager" to="/settings" class="link">Turn it on in Settings</RouterLink><span v-else>Ask a manager to turn it on.</span></div>
		<div class="mb-4 grid gap-3 sm:grid-cols-3">
			<div class="stat"><div class="stat-icon"><Icon name="inbox" /></div><div><div class="text-2xl font-semibold tabular-nums">{{ data ? data.proposed.length : "–" }}</div><div class="text-xs text-muted">Waiting for your decision</div></div></div>
			<div class="stat"><div class="stat-icon"><Icon name="check" /></div><div><div class="text-2xl font-semibold tabular-nums">{{ data ? doneCount : "–" }}</div><div class="text-xs text-muted">Recently approved or applied</div></div></div>
			<div class="stat"><div class="stat-icon"><Icon name="users" /></div><div><div class="text-sm font-semibold">{{ data?.auto_assign ? "Assigns automatically" : "Asks before assigning" }}</div><div class="text-xs text-muted">Routing: practice-area owner first, then the lightest workload</div></div></div>
		</div>
		<div class="grid gap-4 lg:grid-cols-[minmax(0,1fr)_24rem]">
			<div class="space-y-3">
				<div v-if="!data" class="space-y-3"><div v-for="i in 3" :key="i" class="panel p-4"><div class="skeleton h-4 w-48"></div><div class="skeleton mt-3 h-16 w-full"></div></div></div>
				<div v-else-if="!data.proposed.length" class="panel"><Empty>Nothing is waiting. New inquiries, unsigned engagement letters and near deadlines appear here as the agent finds them.</Empty></div>
				<div v-if="data?.proposed.length" class="flex flex-wrap items-center gap-1">
					<button class="chip" :class="{ 'chip-active': !kind }" @click="kind = ''">All<span class="tabular-nums opacity-70">{{ data.proposed.length }}</span></button>
					<button v-for="k in kinds" :key="k.name" class="chip" :class="{ 'chip-active': kind === k.name }" @click="kind = k.name">{{ k.name }}<span class="tabular-nums opacity-70">{{ k.count }}</span></button>
				</div>
				<article v-for="a in pager.items.value" :key="a.name" class="panel p-4">
					<div class="flex items-start gap-3">
						<div class="stat-icon shrink-0"><Icon :name="ICONS[a.action_type] || 'sparkles'" /></div>
						<div class="min-w-0 flex-1">
							<div class="flex flex-wrap items-center gap-2">
								<RouterLink v-if="a.route" :to="a.route" class="font-medium hover:underline">{{ a.title }}</RouterLink><span v-else class="font-medium">{{ a.title }}</span>
								<Badge v-if="a.priority === 'High'" label="High" />
								<Tag :label="a.action_type" />
								<Tag v-if="a.source === 'AI'" label="Drafted by Claude" color="violet" />
							</div>
							<p class="mt-0.5 text-sm text-muted">{{ a.reason }}<span v-if="a.assign_to_name && a.action_type !== 'Assign'"> · for {{ a.assign_to_name }}</span> · {{ ago(a.creation) }}</p>
							<button v-if="a.message && !opened[a.name]" class="mt-2.5 flex w-full items-center gap-2 rounded-lg border border-line bg-bg/60 px-3 py-2 text-left text-sm transition-colors hover:border-accent/40" @click="opened[a.name] = true"><Icon name="mail" :size="14" class="text-muted" /><span class="min-w-0 flex-1 truncate"><span class="font-medium">{{ a.subject }}</span><span class="text-muted"> · {{ a.message.replace(/\s+/g, " ").slice(0, 110) }}</span></span><span class="shrink-0 text-xs font-medium text-accent">Review draft</span></button>
							<div v-if="a.message && opened[a.name]" class="mt-3 overflow-hidden rounded-xl border border-line bg-surface transition-shadow focus-within:border-fg/30 focus-within:ring-2 focus-within:ring-fg/5">
								<div class="flex items-center gap-3 border-b border-line px-3.5 py-2 text-sm">
									<span class="w-14 shrink-0 text-xs text-muted">To</span>
									<span class="inline-flex min-w-0 items-center gap-1.5 rounded-md bg-bg py-0.5 pl-0.5 pr-2"><Avatar :name="a.recipient" size="sm" /><span class="truncate">{{ a.recipient }}</span></span>
								</div>
								<div class="flex items-center gap-3 border-b border-line px-3.5 py-2 text-sm">
									<label class="w-14 shrink-0 text-xs text-muted" :for="`subj-${a.name}`">Subject</label>
									<input :id="`subj-${a.name}`" v-model="a.subject" class="min-w-0 flex-1 bg-transparent font-medium outline-none" />
								</div>
								<textarea v-model="a.message" v-autosize class="block w-full resize-none bg-transparent px-3.5 py-3 text-sm leading-relaxed outline-none" aria-label="Message" rows="4"></textarea>
								<div class="flex flex-wrap items-center gap-2 border-t border-line bg-bg/60 px-2.5 py-2">
									<AiDraft v-model="a.message" kind="email" :doctype="a.reference_doctype" :name="a.reference_name" label="Rewrite with Claude" />
									<span class="hidden text-xs text-muted xl:inline">{{ words(a.message) }} words · sent only when you approve</span>
									<div class="ml-auto flex gap-2">
										<button class="btn-ghost" @click="opened[a.name] = false">Collapse</button>
										<button class="btn-ghost" :disabled="busy === a.name" @click="decide(a, 'dismiss')">Dismiss</button>
										<button class="btn-primary" :disabled="busy === a.name || !a.message.trim()" @click="decide(a, 'approve')"><Icon name="send" :size="14" />Approve and send</button>
									</div>
								</div>
							</div>
							<div v-if="a.action_type === 'Assign'" class="mt-3 sm:w-64">
								<select v-model="a.assign_to" class="input" aria-label="Assign to"><option v-for="u in store.lookups.users" :key="u.name" :value="u.name">{{ u.full_name || u.name }}</option></select>
							</div>
							<div v-if="!a.message" class="mt-3 flex flex-wrap gap-2">
								<button class="btn-primary" :disabled="busy === a.name" @click="decide(a, 'approve')"><Icon name="check" />{{ approveLabel(a) }}</button>
								<button class="btn-ghost" :disabled="busy === a.name" @click="decide(a, 'dismiss')">Dismiss</button>
							</div>
						</div>
					</div>
				</article>
				<Pager :pager="pager" :sizes="[5, 10, 25]" />
			</div>
			<div class="space-y-4">
				<Panel title="Ask Claude">
					<div v-if="data && !data.ai" class="text-sm text-muted">Ask questions about your leads, matters, deadlines and intake numbers in plain English. <RouterLink v-if="store.boot.is_manager" to="/settings" class="link">Add an Anthropic API key in Settings</RouterLink><span v-else>A manager needs to add an Anthropic API key in Settings</span> to turn this on.</div>
					<template v-else>
						<div v-if="chat.length" ref="chatBox" class="mb-3 max-h-96 space-y-3 overflow-y-auto">
							<div v-for="(m, i) in chat" :key="i" :class="m.role === 'user' ? 'ml-6 rounded-lg bg-accent/10 px-3 py-2 text-sm' : 'text-sm'">
								<div class="whitespace-pre-line"><template v-for="(part, j) in linkify(m.text)" :key="j"><RouterLink v-if="part.to" :to="part.to" class="link">{{ part.text }}</RouterLink><template v-else>{{ part.text }}</template></template></div>
								<div v-if="m.steps?.length" class="mt-1 text-xs text-muted">Looked at: {{ m.steps.map((s) => TOOL_LABELS[s.tool] || s.tool).join(", ") }}</div>
							</div>
							<div v-if="asking" class="text-sm text-muted">Looking through your records…</div>
						</div>
						<div v-else class="mb-3 flex flex-wrap gap-1.5">
							<button v-for="q in EXAMPLES" :key="q" type="button" class="chip text-left" @click="askClaude(q)">{{ q }}</button>
						</div>
						<form class="flex gap-2" @submit.prevent="askClaude(question)">
							<input v-model="question" class="input" placeholder="Ask about your firm's work" aria-label="Question for Claude" :disabled="asking" />
							<button class="btn-primary" :disabled="asking || !question.trim()">Ask</button>
						</form>
						<p class="hint">Claude reads only what you can see, and cannot change records. Drafts it suggests land in the list on the left for approval.</p>
					</template>
				</Panel>
				<Panel title="Team workload">
					<p class="mb-3 text-xs text-muted">Open inquiries, deals and matters per person, and deadlines due within 7 days. New inquiries go to the lightest load unless a practice area has an owner.</p>
					<ul v-if="data?.workload.length" class="space-y-3">
						<li v-for="w in data.workload" :key="w.user">
							<div class="flex items-center justify-between text-sm"><span class="truncate font-medium">{{ w.full_name }}</span><span class="tabular-nums text-muted">{{ w.total }} open</span></div>
							<div class="mt-1 h-1.5 overflow-hidden rounded-full bg-line"><div class="h-full rounded-full bg-accent" :style="{ width: `${Math.max(4, (100 * w.total) / maxLoad)}%` }"></div></div>
							<div class="mt-1 text-xs text-muted">{{ w.leads }} inquiries · {{ w.deals }} deals · {{ w.matters }} matters<span v-if="w.deadlines" class="text-warn"> · {{ w.deadlines }} deadline{{ w.deadlines === 1 ? "" : "s" }} this week</span></div>
						</li>
					</ul>
					<p v-else class="text-sm text-muted">No open work is assigned to anyone yet.</p>
				</Panel>
				<Panel title="Recent activity">
					<ul v-if="data?.recent.length" class="space-y-2.5">
						<li v-for="a in data.recent" :key="a.name" class="text-sm">
							<RouterLink v-if="a.route" :to="a.route" class="hover:underline">{{ a.title }}</RouterLink><span v-else>{{ a.title }}</span>
							<div class="text-xs text-muted">{{ a.status === "Dismissed" ? "Dismissed" : a.automatic ? "Applied by the agent" : "Approved" }}<span v-if="a.decided_by"> by {{ a.decided_by }}</span> · {{ ago(a.decided_on || a.creation) }}</div>
						</li>
					</ul>
					<p v-else class="text-sm text-muted">Decisions you make appear here.</p>
				</Panel>
			</div>
		</div>
	</div>
</template>

<script setup>
import Pager from "../components/Pager.vue"
import { usePager } from "../pager"
import { computed, nextTick, onMounted, reactive, ref } from "vue"
import { call } from "../api"
import Tag from "../components/Tag.vue"
import Badge from "../components/Badge.vue"
import Empty from "../components/Empty.vue"
import AiDraft from "../components/AiDraft.vue"
import Avatar from "../components/Avatar.vue"
import Icon from "../components/Icon.vue"
import Panel from "../components/Panel.vue"
import { ago } from "../format"
import { loadCounts, run, store, toast } from "../store"

const A = (name) => `vouchstone_legalcrm.api.agent.${name}`
const words = (text) => (text || "").trim().split(/\s+/).filter(Boolean).length
// Grow the message box with its text so the whole draft is readable without a scrollbar.
const fit = (el) => {
	el.style.height = "auto"
	el.style.height = `${el.scrollHeight}px`
}
const vAutosize = {
	mounted: (el) => {
		fit(el)
		el.addEventListener("input", () => fit(el))
	},
	updated: fit,
}
const ICONS = { Reply: "inbox", Assign: "users", "Follow up": "phone", Reminder: "clock", Review: "alert" }
const TOOL_LABELS = { search_records: "search", get_record: "a record", list_work: "open work", firm_metrics: "intake numbers", propose_action: "drafted an action" }
const EXAMPLES = ["Which inquiries has nobody answered?", "What deadlines are due this week?", "How is intake converting over the last 90 days?"]
const ROUTES = [[/\bCRM-LEAD-[\w-]+/, "lead"], [/\bCRM-DEAL-[\w-]+/, "deal"], [/\bMAT-[\w-]+/, "matter"], [/\bCC-[\w-]+/, "conflicts"]]

const data = ref(null)
const kind = ref("")
const opened = reactive({})
const kinds = computed(() => Object.entries((data.value?.proposed || []).reduce((n, a) => ((n[a.action_type] = (n[a.action_type] || 0) + 1), n), {})).map(([name, count]) => ({ name, count })))
const filtered = computed(() => (data.value?.proposed || []).filter((a) => !kind.value || a.action_type === kind.value))
const pager = usePager(filtered, 5)
const busy = ref("")
const checking = ref(false)
const chat = ref([])
const question = ref("")
const asking = ref(false)
const chatBox = ref(null)
const doneCount = computed(() => data.value.recent.filter((a) => a.status === "Done").length)
const maxLoad = computed(() => Math.max(1, ...data.value.workload.map((w) => w.total)))
const approveLabel = (a) => (a.message ? "Approve and send" : a.action_type === "Assign" ? "Assign" : "Mark done")

// Record ids in Claude's answer become links into the app.
function linkify(text) {
	const pattern = /\b(?:CRM-LEAD|CRM-DEAL|MAT|CC)-[\w-]+/g
	const parts = []
	let last = 0
	for (const m of String(text || "").matchAll(pattern)) {
		if (m.index > last) parts.push({ text: text.slice(last, m.index) })
		const kind = ROUTES.find(([re]) => re.test(m[0]))[1]
		parts.push({ text: m[0], to: `/${kind}/${m[0]}` })
		last = m.index + m[0].length
	}
	if (last < text.length) parts.push({ text: text.slice(last) })
	return parts
}
async function load() {
	data.value = await run(() => call(A("feed"), {}, { get: true }))
	loadCounts()
}
async function decide(a, decision) {
	busy.value = a.name
	try {
		await run(() => call(A("decide"), { action: a.name, decision, subject: a.subject, message: a.message, assign_to: a.assign_to }), decision === "dismiss" ? "Dismissed" : a.message ? `Sent to ${a.recipient}` : "Done")
		await load()
	} finally {
		busy.value = ""
	}
}
async function checkNow() {
	checking.value = true
	try {
		const r = await run(() => call(A("run_now")))
		toast(r.created ? `${r.created} new suggestion${r.created === 1 ? "" : "s"}` : "Nothing new")
		await load()
	} finally {
		checking.value = false
	}
}
async function askClaude(q) {
	q = (q || "").trim()
	if (!q || asking.value) return
	const history = chat.value.map((m) => ({ role: m.role, text: m.text }))
	chat.value.push({ role: "user", text: q })
	question.value = ""
	asking.value = true
	try {
		const r = await run(() => call(A("ask"), { question: q, history }))
		chat.value.push({ role: "assistant", text: r.answer, steps: r.steps })
		if (r.proposals.length) await load()
	} catch (e) {
		chat.value.pop()
		question.value = q
	} finally {
		asking.value = false
		await nextTick()
		if (chatBox.value) chatBox.value.scrollTop = chatBox.value.scrollHeight
	}
}
onMounted(load)
</script>
