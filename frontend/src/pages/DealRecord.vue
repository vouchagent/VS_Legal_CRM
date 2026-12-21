<template>
	<div v-if="r" class="page">
		<div class="hero mb-4 flex flex-wrap items-center justify-between gap-3">
			<div class="flex min-w-0 items-center gap-4">
				<Avatar :name="deal.lead_name || deal.organization" size="lg" />
				<div class="min-w-0">
					<h1 class="page-title truncate">{{ deal.lead_name || deal.organization || deal.name }}</h1>
					<div class="mt-1.5 flex flex-wrap items-center gap-1.5">
						<Badge v-if="deal.vl_conflict_status" :label="deal.vl_conflict_status" />
						<Tag v-for="x in [deal.vl_practice_area, deal.organization, deal.email, deal.mobile_no].filter(Boolean)" :key="x" :label="x" />
					</div>
				</div>
			</div>
			<div class="flex gap-2">
				<RouterLink v-if="deal.vl_legal_matter" :to="`/matter/${deal.vl_legal_matter}`" class="btn-primary">Open matter</RouterLink>
			</div>
		</div>
		<div class="mb-6"><StageStepper :stages="stages" :current="deal.status" clickable @select="move" /></div>
		<div class="grid gap-4 lg:grid-cols-3">
			<div class="space-y-4 lg:col-span-2">
				<ConflictPanel :conflict="r.conflict" doctype="CRM Deal" :name="deal.name" @changed="load" />
				<Panel title="Engagement letter">
					<template #actions>
						<Badge v-if="letter" :label="letter.status" />
						<button v-if="letter && ['Sent', 'Viewed'].includes(letter.status)" class="btn" @click="refresh">Check status</button>
					</template>
					<div v-if="!letter" class="flex items-center justify-between gap-3">
						<p class="text-sm text-muted">Generate the fee agreement from a template, then send it for e-signature.</p>
						<button class="btn-primary" @click="create">Create letter</button>
					</div>
					<div v-else class="space-y-3">
						<dl v-if="!draft" class="grid gap-3 rounded-lg bg-ink/[0.03] p-3 text-sm sm:grid-cols-3">
							<div><dt class="label">Signer</dt><dd>{{ letter.signer_name }}<div class="text-xs text-muted">{{ letter.signer_email }}</div></dd></div>
							<div><dt class="label">Fees</dt><dd>{{ letter.fee_arrangement }}<div class="text-xs text-muted">{{ letter.fee_details }}</div></dd></div>
							<div><dt class="label">Sent with</dt><dd>{{ accounts.find((a) => a.name === letter.signature_account)?.account_label || "Built-in signing" }}</dd></div>
						</dl>
						<div v-else class="grid gap-3 sm:grid-cols-3">
							<div><label class="label" for="el-signer">Signer</label><input id="el-signer" v-model="edit.signer_name" class="input" :disabled="!draft" /></div>
							<div><label class="label" for="el-email">Signer email</label><input id="el-email" v-model="edit.signer_email" class="input" :disabled="!draft" /></div>
							<div>
								<label class="label" for="el-acct">Send with</label>
								<select id="el-acct" v-model="edit.signature_account" class="input" :disabled="!draft">
									<option value="">Built-in signing (email link)</option>
									<option v-for="a in accounts" :key="a.name" :value="a.name">{{ a.account_label }} ({{ a.connector }})</option>
								</select>
							</div>
							<div>
								<label class="label" for="el-fee">Fee arrangement</label>
								<select id="el-fee" v-model="edit.fee_arrangement" class="input" :disabled="!draft">
									<option v-for="f in ['Hourly', 'Flat fee', 'Contingency', 'Hybrid']" :key="f">{{ f }}</option>
								</select>
							</div>
							<div class="sm:col-span-2"><label class="label" for="el-details">Fee details</label><input id="el-details" v-model="edit.fee_details" class="input" :disabled="!draft" placeholder="e.g. $350/hour, $5,000 retainer" /></div>
						</div>
						<div class="letter max-h-96 overflow-y-auto rounded border border-line bg-white p-6 text-black" v-html="letter.body"></div>
						<div class="flex flex-wrap items-center gap-2">
							<template v-if="draft">
								<button class="btn" @click="save">Save and re-render</button>
								<button class="btn-accent" :disabled="!edit.signer_email || conflictOpen" @click="send">Send for signature</button>
								<span v-if="conflictOpen" class="text-sm text-warn">Clear the conflict check before sending.</span>
							</template>
							<span v-else class="text-sm text-muted">Sent {{ fmtDateTime(letter.sent_on) }}<span v-if="letter.signed_on"> · signed {{ fmtDateTime(letter.signed_on) }}</span></span>
							<span v-if="letter.viewed_on && !letter.signed_on" class="text-sm text-muted">· opened {{ fmtDateTime(letter.viewed_on) }}</span>
							<a v-if="letter.signed_pdf" :href="letter.signed_pdf" class="link text-sm" target="_blank" rel="noopener">Signed PDF</a>
							<RouterLink :to="`/documents?new=1&doctype=CRM%20Deal&name=${deal.name}`" class="link text-sm">New document for this deal</RouterLink>
							<a v-if="letter.external_url" :href="letter.external_url" target="_blank" rel="noopener" class="link text-sm">Open in provider</a>
						</div>
					</div>
				</Panel>
				<Panel title="Payments"><PaymentsPanel doctype="CRM Deal" :name="deal.name" :email="deal.email" @changed="load" /></Panel>
				<Panel title="Texts and calls"><Conversation doctype="CRM Deal" :name="deal.name" @changed="load" /></Panel>
				<Activity :items="r.activity" doctype="CRM Deal" :name="deal.name" @changed="load" />
			</div>
			<div class="space-y-4">
				<Panel title="Connected records">
					<ul class="space-y-2 text-sm">
						<li><span class="label">Lead</span><RouterLink v-if="deal.lead" :to="`/lead/${deal.lead}`" class="link">{{ deal.lead }}</RouterLink><span v-else>—</span></li>
						<li><span class="label">Matter</span><RouterLink v-if="deal.vl_legal_matter" :to="`/matter/${deal.vl_legal_matter}`" class="link">{{ deal.vl_legal_matter }}</RouterLink><span v-else class="text-muted">Opens when the deal is Engaged</span></li>
						<li><span class="label">Adverse parties</span><span class="whitespace-pre-line">{{ deal.vl_adverse_parties || "—" }}</span></li>
					</ul>
				</Panel>
				<Panel title="Consultations">
					<ul class="space-y-2 text-sm">
						<li v-for="c in r.consultations" :key="c.name" class="flex justify-between"><span>{{ fmtDateTime(c.starts_at) }}</span><Badge :label="c.status" /></li>
						<li v-if="!r.consultations.length" class="text-muted">None booked.</li>
					</ul>
				</Panel>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue"
import { W, call } from "../api"
import Tag from "../components/Tag.vue"
import Activity from "../components/Activity.vue"
import Avatar from "../components/Avatar.vue"
import Conversation from "../components/Conversation.vue"
import PaymentsPanel from "../components/PaymentsPanel.vue"
import Badge from "../components/Badge.vue"
import ConflictPanel from "../components/ConflictPanel.vue"
import Panel from "../components/Panel.vue"
import StageStepper from "../components/StageStepper.vue"
import { fmtDateTime } from "../format"
import { run, store } from "../store"

const props = defineProps({ name: String })
const r = ref(null)
const accounts = ref([])
const edit = reactive({})
const deal = computed(() => r.value?.deal || {})
const letter = computed(() => r.value?.engagement_letter)
const draft = computed(() => letter.value?.status === "Draft" || ["Declined", "Voided"].includes(letter.value?.status))
const conflictOpen = computed(() => ["Pending", "Possible Conflict", "Conflict"].includes(deal.value.vl_conflict_status))
const legalStages = ["Consultation scheduled", "Conflict check", "Engagement sent", "Engaged"]
// A deal just accepted sits in an earlier stage; show it so the path always marks where the deal is.
const stages = computed(() => (!deal.value.status || legalStages.includes(deal.value.status) ? legalStages : [deal.value.status, ...legalStages]))
async function load() {
	r.value = await call(W("deal_record"), { deal: props.name }, { get: true })
	if (letter.value) Object.assign(edit, { signer_name: letter.value.signer_name, signer_email: letter.value.signer_email, signature_account: letter.value.signature_account || "", fee_arrangement: letter.value.fee_arrangement, fee_details: letter.value.fee_details || "" })
}
async function move(status) {
	if (status === deal.value.status) return
	await run(() => call(W("move_deal"), { deal: props.name, status }), `Moved to ${status}`)
	load()
}
async function create() {
	await run(() => call(W("create_engagement"), { deal: props.name }), "Letter created")
	load()
}
async function save() {
	await run(() => call(W("update_engagement"), { letter: letter.value.name, ...edit }), "Saved")
	load()
}
async function send() {
	await call(W("update_engagement"), { letter: letter.value.name, ...edit })
	await run(() => call(W("send_engagement"), { letter: letter.value.name }), "Sent for signature")
	load()
}
async function refresh() {
	await run(() => call(W("refresh_engagement"), { letter: letter.value.name }), "Status updated")
	load()
}
onMounted(async () => {
	load()
	// The record must show even if the list of signing services cannot be read.
	accounts.value = await call(W("signature_accounts"), {}, { get: true }).catch(() => [])
})
</script>
