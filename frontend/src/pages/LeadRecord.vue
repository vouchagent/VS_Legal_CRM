<template>
	<div v-if="r" class="page">
		<div class="hero flex flex-wrap items-center justify-between gap-4">
			<div class="flex min-w-0 items-center gap-4">
				<Avatar :name="lead.lead_name || lead.first_name" size="lg" />
				<div class="min-w-0">
					<h1 class="page-title truncate">{{ lead.lead_name || lead.first_name }}</h1>
					<div class="mt-1.5 flex flex-wrap items-center gap-1.5">
						<ScoreBadge :grade="lead.vl_lead_grade" />
						<Badge v-if="lead.vl_conflict_status" :label="lead.vl_conflict_status" />
						<Tag v-if="lead.vl_practice_area" :label="lead.vl_practice_area" />
						<Tag v-if="lead.source" :label="lead.source">via {{ lead.source }}</Tag>
						<Tag v-if="r.jurisdiction" :label="r.jurisdiction.name" />
						<Tag v-if="lead.status" :label="lead.status" />
					</div>
				</div>
			</div>
			<div class="flex flex-wrap gap-2">
				<TimerButton doctype="CRM Lead" :name="lead.name" />
				<button class="btn" @click="startEdit"><Icon name="edit" />Edit</button>
				<button class="btn" :disabled="!lead.email" :title="lead.email ? '' : 'Add an email address first'" @click="openMail"><Icon name="mail" />Email</button>
				<button class="btn" @click="tab = 'messages'"><Icon name="message" />Text or call</button>
				<RouterLink v-if="r.deal" :to="`/deal/${r.deal}`" class="btn-primary">Open deal</RouterLink>
				<button v-else class="btn-primary" :disabled="blocked" :title="blocked ? 'Clear the conflict check first' : ''" @click="convert">Qualify and create deal</button>
			</div>
		</div>
		<div class="mt-5"><StageStepper :stages="stages" :current="stage" /></div>

		<div class="mt-5 grid gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
			<div class="min-w-0">
				<div class="tabs" role="tablist">
					<button v-for="x in TABS" :key="x.id" role="tab" :aria-selected="tab === x.id" class="tab" :class="tab === x.id ? 'tab-active' : ''" @click="tab = x.id"><Icon :name="x.icon" :size="15" />{{ x.label }}<span v-if="x.id === 'files' && r.files.length" class="count">{{ r.files.length }}</span></button>
				</div>

				<div v-show="tab === 'overview'" class="space-y-4 pt-5">
					<Panel v-if="composing" title="New email">
						<template #actions><AiDraft v-model="mail.message" kind="email" doctype="CRM Lead" :name="lead.name" align="right" /></template>
						<form class="space-y-2" @submit.prevent="sendMail">
							<div class="text-xs text-muted">To {{ lead.email }}</div>
							<input v-model="mail.subject" class="input" placeholder="Subject" aria-label="Subject" required />
							<textarea v-model="mail.message" class="input" rows="8" placeholder="Write your message, or draft it with Claude" aria-label="Message" required></textarea>
							<div class="flex gap-2"><button class="btn-primary" :disabled="sending"><Icon name="send" :size="14" />Send email</button><button type="button" class="btn" @click="composing = false">Cancel</button></div>
						</form>
					</Panel>
					<ConflictPanel :conflict="r.conflict" doctype="CRM Lead" :name="lead.name" @changed="load" />
					<Panel title="Intake">
						<dl class="grid grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
							<div><dt class="label">Matter type</dt><dd>{{ lead.vl_matter_type || "—" }}</dd></div>
							<div><dt class="label">Practice area</dt><dd>{{ lead.vl_practice_area || "—" }}</dd></div>
							<div><dt class="label">Urgency</dt><dd><Badge v-if="lead.vl_urgency" :label="lead.vl_urgency" /><span v-else>—</span></dd></div>
							<div><dt class="label">Jurisdiction</dt><dd>{{ lead.vl_jurisdiction || "—" }}</dd></div>
							<div><dt class="label">Incident date</dt><dd>{{ lead.vl_incident_date ? fmtDate(lead.vl_incident_date) : "—" }}</dd></div>
							<div><dt class="label">Estimated value</dt><dd>{{ lead.vl_estimated_value ? fmtMoney(lead.vl_estimated_value) : "—" }}</dd></div>
							<div class="col-span-2 sm:col-span-3"><dt class="label">Other parties</dt><dd class="whitespace-pre-line">{{ lead.vl_adverse_parties || "—" }}</dd></div>
						</dl>
						<div v-if="lead.vl_intake_summary" class="mt-4 rounded-lg bg-bg p-3 text-sm">
							<div class="label">AI summary · review before relying on it</div>
							<p class="whitespace-pre-line">{{ lead.vl_intake_summary }}</p>
						</div>
						<details v-for="s in r.submissions" :key="s.name" class="mt-3 text-sm">
							<summary class="cursor-pointer text-muted">Answers from {{ s.template }} · {{ fmtDateTime(s.submitted_on) }}</summary>
							<dl class="mt-2 grid grid-cols-2 gap-2"><div v-for="(v, k) in parse(s.answers)" :key="k"><dt class="label">{{ k }}</dt><dd>{{ v }}</dd></div></dl>
						</details>
					</Panel>
					<Activity :items="r.activity" doctype="CRM Lead" :name="lead.name" @changed="load" />
				</div>

				<div v-if="tab === 'messages'" class="pt-5"><Conversation doctype="CRM Lead" :name="lead.name" @changed="load" /></div>

				<div v-if="tab === 'files'" class="space-y-6 pt-5">
					<div>
						<div class="mb-2 flex items-center justify-between"><h2 class="panel-t">Files</h2><label class="btn cursor-pointer"><Icon name="paperclip" />Add file<input type="file" class="sr-only" @change="attach" /></label></div>
						<ul v-if="r.files.length" class="divide-y divide-line rounded-xl border border-line">
							<li v-for="f in r.files" :key="f.name" class="flex items-center gap-3 px-3.5 py-2.5 text-sm"><Icon name="file" class="text-muted" /><a :href="f.file_url" target="_blank" rel="noopener" class="min-w-0 flex-1 truncate font-medium hover:underline">{{ f.file_name }}</a><span class="shrink-0 text-xs text-muted">{{ fmtDateTime(f.creation) }}</span></li>
						</ul>
						<Empty v-else icon="paperclip">No files yet. Add what the client sent: letters, contracts, reports.</Empty>
					</div>
					<div><h2 class="panel-t mb-2">Fact timeline</h2><FactTimeline :lead="lead.name" :saved="lead.vl_fact_timeline" /></div>
				</div>

				<div v-if="tab === 'payments'" class="pt-5"><PaymentsPanel doctype="CRM Lead" :name="lead.name" :email="lead.email" @changed="load" /></div>
			</div>

			<aside class="space-y-4">
				<section class="panel overflow-hidden">
					<div class="flex items-center gap-4 p-4">
						<ScoreRing :score="lead.vl_lead_score" :grade="lead.vl_lead_grade" :size="72" />
						<div class="min-w-0">
							<div class="eyebrow">Lead score</div>
							<div class="mt-0.5 font-semibold tracking-tight">{{ headline }}</div>
							<button class="mt-0.5 text-xs text-muted underline-offset-2 hover:text-fg hover:underline" @click="rescore">Recalculate</button>
						</div>
					</div>
					<details class="border-t border-line px-4 py-3" open>
						<summary class="eyebrow cursor-pointer">Why this score</summary>
						<ul class="mt-2.5 space-y-2.5">
							<li v-for="(x, i) in reasons" :key="i" class="text-sm">
								<div class="flex items-baseline justify-between gap-3"><span class="min-w-0">{{ x.why }}</span><span class="shrink-0 text-xs font-semibold tabular-nums" :class="x.points < 0 ? 'text-bad' : x.points ? 'text-good' : 'text-muted'">{{ x.points > 0 ? "+" : "" }}{{ x.points || "cap" }}</span></div>
								<div class="mt-1 h-1 overflow-hidden rounded-full bg-bg"><div class="h-full rounded-full" :class="x.points < 0 ? 'bg-bad' : 'bg-fg/70'" :style="{ width: Math.min(100, Math.abs(x.points) * 5) + '%' }"></div></div>
							</li>
							<li v-if="!reasons.length" class="text-sm text-muted">Not scored yet.</li>
						</ul>
						<p class="mt-3 text-xs text-muted">A priority for intake, not a decision about taking the matter.</p>
					</details>
				</section>

				<Panel title="Details">
					<template #actions><button class="btn-ghost h-7 text-xs" @click="startEdit">Edit</button></template>
					<dl class="props">
						<div><dt>Email</dt><dd><a v-if="lead.email" :href="`mailto:${lead.email}`" class="link">{{ lead.email }}</a><button v-else class="text-muted hover:text-fg" @click="startEdit">Add</button></dd></div>
						<div><dt>Phone</dt><dd><a v-if="lead.mobile_no" :href="`tel:${lead.mobile_no}`" class="link">{{ lead.mobile_no }}</a><button v-else class="text-muted hover:text-fg" @click="startEdit">Add</button></dd></div>
						<div><dt>Organization</dt><dd>{{ lead.organization || "—" }}</dd></div>
						<div><dt>Assigned to</dt><dd>{{ userName(lead.lead_owner) || "Nobody" }}</dd></div>
						<div><dt>Source</dt><dd>{{ lead.source || "—" }}</dd></div>
						<div v-if="lead.vl_utm_campaign || lead.vl_utm_source"><dt>Campaign</dt><dd>{{ [lead.vl_utm_source, lead.vl_utm_medium, lead.vl_utm_campaign].filter(Boolean).join(" · ") }}</dd></div>
						<div v-if="lead.vl_landing_page"><dt>From page</dt><dd class="break-all text-muted">{{ lead.vl_landing_page }}</dd></div>
						<div><dt>Received</dt><dd>{{ fmtDateTime(lead.creation) }}</dd></div>
					</dl>
				</Panel>

				<Panel v-if="r.jurisdiction" :title="`${r.jurisdiction.name} playbook`">
					<template #actions><Tag :label="r.jurisdiction.code" /></template>
					<p v-if="r.jurisdiction.outside_firm" class="mb-3 rounded-lg bg-warn/10 p-2.5 text-sm text-warn">{{ r.jurisdiction.name }} is not on your firm's list of states. Check who can take this, or refer it out.</p>
					<div class="eyebrow mb-2">Filing deadlines</div>
					<p v-if="!r.jurisdiction.incident_date" class="mb-2 rounded-lg bg-bg p-2.5 text-sm text-muted">Add the incident date to see the dates. <button class="link" @click="startEdit">Add it</button></p>
					<ul class="space-y-2">
						<li v-for="d in matching" :key="d.key" class="rounded-lg border border-line p-2.5 text-sm">
							<div class="flex items-baseline justify-between gap-2"><span class="font-medium">{{ d.label }}</span><span class="shrink-0 text-xs font-semibold tabular-nums">{{ d.period }}</span></div>
							<div v-if="d.due" class="mt-0.5 text-xs" :class="d.days_left <= 90 ? 'font-semibold text-bad' : 'text-muted'">{{ fmtDate(d.due) }} · {{ d.days_left < 0 ? `may have passed ${-d.days_left} days ago` : `${d.days_left} days left` }}</div>
							<div class="mt-0.5 text-xs text-muted">{{ d.citation }}<span v-if="d.note"> · {{ d.note }}</span></div>
						</li>
						<li v-if="!matching.length" class="text-sm text-muted">No deadline rule matches this practice area yet.</li>
					</ul>
					<details v-if="others.length" class="mt-2 text-sm"><summary class="cursor-pointer text-muted">{{ others.length }} other {{ r.jurisdiction.name }} deadlines</summary>
						<ul class="mt-2 space-y-2 text-muted"><li v-for="d in others" :key="d.key"><span class="text-fg">{{ d.label }}</span> · {{ d.period }}<span v-if="d.due"> · {{ fmtDate(d.due) }}</span><div class="text-xs">{{ d.citation }}<span v-if="d.note"> · {{ d.note }}</span></div></li></ul>
					</details>
					<div class="eyebrow mb-2 mt-4">Fee agreement</div>
					<ul class="space-y-2 text-sm"><li v-for="f in r.jurisdiction.fee_rules" :key="f.citation">{{ f.rule }} <span class="text-xs text-muted">{{ f.citation }}</span></li></ul>
					<details class="mt-3 text-sm"><summary class="cursor-pointer text-muted">Ask at intake</summary><ul class="mt-1 list-disc space-y-1 pl-5"><li v-for="q in r.jurisdiction.intake_prompts" :key="q">{{ q }}</li></ul></details>
					<p class="mt-3 text-xs text-muted">General rules for triage. Exceptions are common; an attorney must confirm every deadline.</p>
				</Panel>

				<Panel title="Consultations">
					<template #actions><a href="/book" target="_blank" rel="noopener" class="btn-ghost h-7 text-xs">Booking page</a></template>
					<ul class="space-y-2 text-sm">
						<li v-for="c in r.consultations" :key="c.name" class="flex justify-between"><span>{{ fmtDateTime(c.starts_at) }}</span><Badge :label="c.status" /></li>
						<li v-if="!r.consultations.length" class="text-muted">None booked.</li>
					</ul>
				</Panel>
			</aside>
		</div>
		<Modal :open="!!edit" title="Edit lead" wide @close="edit = null">
			<form v-if="edit" id="lead-edit" class="grid grid-cols-2 gap-3" @submit.prevent="saveEdit">
				<div><label class="label" for="le-first">First name *</label><input id="le-first" v-model="edit.first_name" class="input" required /></div>
				<div><label class="label" for="le-last">Last name</label><input id="le-last" v-model="edit.last_name" class="input" /></div>
				<div><label class="label" for="le-email">Email</label><input id="le-email" v-model="edit.email" type="email" class="input" /></div>
				<div><label class="label" for="le-phone">Phone</label><input id="le-phone" v-model="edit.mobile_no" class="input" /></div>
				<div><label class="label" for="le-org">Organization</label><input id="le-org" v-model="edit.organization" class="input" /></div>
				<div><label class="label" for="le-owner">Assigned to</label><select id="le-owner" v-model="edit.lead_owner" class="input"><option value="">Nobody</option><option v-for="u in r.options.users" :key="u.name" :value="u.name">{{ u.full_name }}</option></select></div>
				<div><label class="label" for="le-status">Status</label><select id="le-status" v-model="edit.status" class="input"><option v-for="s in r.options.statuses" :key="s">{{ s }}</option></select></div>
				<div><label class="label" for="le-source">Source</label><select id="le-source" v-model="edit.source" class="input"><option value="">Unknown</option><option v-for="s in r.options.sources" :key="s">{{ s }}</option></select></div>
				<div><label class="label" for="le-area">Practice area</label><select id="le-area" v-model="edit.vl_practice_area" class="input"><option value="">Not sure yet</option><option v-for="s in r.options.practice_areas" :key="s">{{ s }}</option></select></div>
				<div><label class="label" for="le-urg">Urgency</label><select id="le-urg" v-model="edit.vl_urgency" class="input"><option value="">Not set</option><option v-for="s in r.options.urgencies" :key="s">{{ s }}</option></select></div>
				<div><label class="label" for="le-type">Matter type</label><input id="le-type" v-model="edit.vl_matter_type" class="input" /></div>
				<div><label class="label" for="le-jur">Jurisdiction (state)</label><input id="le-jur" v-model="edit.vl_jurisdiction" class="input" list="le-states" /><datalist id="le-states"><option v-for="st in STATES" :key="st" :value="st" /></datalist></div>
				<div><label class="label" for="le-inc">Incident date</label><input id="le-inc" v-model="edit.vl_incident_date" type="date" class="input" /></div>
				<div><label class="label" for="le-val">Estimated value ($)</label><input id="le-val" v-model.number="edit.vl_estimated_value" type="number" min="0" class="input" /></div>
				<div class="col-span-2"><label class="label" for="le-adv">Other parties involved (one per line)</label><textarea id="le-adv" v-model="edit.vl_adverse_parties" class="input" rows="3"></textarea><p class="hint">Changing these runs the conflict check again.</p></div>
			</form>
			<template #footer><button class="btn" @click="edit = null">Cancel</button><button class="btn-primary" form="lead-edit" type="submit">Save</button></template>
		</Modal>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"
import { useRouter } from "vue-router"
import { W, call, upload } from "../api"
import TimerButton from "../components/TimerButton.vue"
import Tag from "../components/Tag.vue"
import Activity from "../components/Activity.vue"
import Conversation from "../components/Conversation.vue"
import FactTimeline from "../components/FactTimeline.vue"
import PaymentsPanel from "../components/PaymentsPanel.vue"
import Avatar from "../components/Avatar.vue"
import ScoreRing from "../components/ScoreRing.vue"
import AiDraft from "../components/AiDraft.vue"
import Icon from "../components/Icon.vue"
import Modal from "../components/Modal.vue"
import ScoreBadge from "../components/ScoreBadge.vue"
import Badge from "../components/Badge.vue"
import ConflictPanel from "../components/ConflictPanel.vue"
import Panel from "../components/Panel.vue"
import StageStepper from "../components/StageStepper.vue"
import { fmtDate, fmtDateTime, fmtMoney } from "../format"
import { run, store } from "../store"

const props = defineProps({ name: String })
const router = useRouter()
const r = ref(null)
const lead = computed(() => r.value?.lead || {})
const stages = ["Inquiry", "Conflict check", "Consultation", "Qualified"]
const stage = computed(() => {
	if (r.value?.deal) return "Qualified"
	if (r.value?.consultations?.length) return "Consultation"
	if (lead.value.vl_conflict_status) return "Conflict check"
	return "Inquiry"
})
const blocked = computed(() => ["Possible Conflict", "Conflict"].includes(lead.value.vl_conflict_status))
const parse = (s) => {
	try {
		return JSON.parse(s)
	} catch (e) {
		return {}
	}
}
// The conflict check runs in a background job right after a lead is created, so look
// again for a short while until it shows up.
let tries = 0
let timer
async function load() {
	r.value = await call(W("lead_record"), { lead: props.name }, { get: true })
	const waiting = !r.value.conflict || r.value.conflict.status === "Pending"
	if (waiting && tries++ < 8) timer = setTimeout(load, 1500)
}
onBeforeUnmount(() => clearTimeout(timer))
async function convert() {
	const deal = await run(() => call(W("convert_lead"), { lead: props.name }), "Deal created")
	router.push(`/deal/${deal}`)
}
const reasons = computed(() => parse(lead.value.vl_score_reasons || "[]"))
const headline = computed(() => ({ Hot: "Call first", Warm: "Worth a prompt call", Cold: "Low priority for now" })[lead.value.vl_lead_grade] || "Not scored yet")
const matching = computed(() => (r.value?.jurisdiction?.deadlines || []).filter((d) => d.applies))
const others = computed(() => (r.value?.jurisdiction?.deadlines || []).filter((d) => !d.applies))
const userName = (u) => r.value?.options.users.find((x) => x.name === u)?.full_name || u
const EDIT = ["first_name", "last_name", "email", "mobile_no", "organization", "lead_owner", "status", "source", "vl_practice_area", "vl_urgency", "vl_matter_type", "vl_jurisdiction", "vl_incident_date", "vl_estimated_value", "vl_adverse_parties"]
const STATES = ["California", "New York", "Texas", "Florida", "Illinois"]
const edit = ref(null)
function startEdit() {
	edit.value = Object.fromEntries(EDIT.map((k) => [k, lead.value[k] ?? ""]))
}
async function saveEdit() {
	await run(() => call(W("update_lead"), { lead: props.name, values: edit.value }), "Lead saved")
	edit.value = null
	tries = 0
	load()
}
async function rescore() {
	await run(() => call(W("rescore_lead"), { lead: props.name }), "Score updated")
	load()
}
const TABS = [
	{ id: "overview", label: "Overview", icon: "grid" },
	{ id: "messages", label: "Texts and calls", icon: "message" },
	{ id: "files", label: "Files and timeline", icon: "paperclip" },
	{ id: "payments", label: "Payments", icon: "card" },
]
const tab = ref(["messages", "files", "payments"].includes(new URLSearchParams(location.search).get("tab")) ? new URLSearchParams(location.search).get("tab") : "overview")
function openMail() {
	tab.value = "overview"
	composing.value = true
}
const composing = ref(false)
const sending = ref(false)
const mail = ref({ subject: "", message: "" })
async function sendMail() {
	sending.value = true
	try {
		await run(() => call(W("send_email"), { doctype: "CRM Lead", name: props.name, ...mail.value }), `Email sent to ${lead.value.email}`)
		mail.value = { subject: "", message: "" }
		composing.value = false
		load()
	} finally {
		sending.value = false
	}
}
async function attach(e) {
	const file = e.target.files[0]
	e.target.value = ""
	if (!file) return
	r.value.files = await run(() => upload(W("attach_file"), { doctype: "CRM Lead", name: props.name }, file), "File added")
}
onMounted(load)
</script>
