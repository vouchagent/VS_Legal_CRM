<template>
	<div v-if="c" class="page !max-w-6xl">
		<div class="mb-4 flex flex-wrap items-start justify-between gap-3">
			<div>
				<h1 class="page-title">Conflict check {{ c.name }}</h1>
				<p class="text-sm text-muted">
					For <RouterLink :to="recordRoute" class="link">{{ c.reference_name }}</RouterLink> · run {{ fmtDateTime(c.run_on) }}
				</p>
			</div>
			<Badge :label="c.status" />
		</div>
		<div class="grid gap-4 lg:grid-cols-3">
			<div class="lg:col-span-2">
				<Panel title="Possible conflicts" flush>
					<div class="overflow-x-auto"><table class="w-full">
						<thead class="border-b border-line"><tr><th class="th">Searched</th><th class="th">Matched</th><th class="th">Role</th><th class="th">Match</th><th class="th">Severity</th><th class="th">Decision</th></tr></thead>
						<tbody>
							<tr v-for="h in c.hits" :key="h.name" class="table-row">
								<td class="td">{{ h.searched_name }}<div class="text-xs text-muted">{{ h.searched_role }}</div></td>
								<td class="td">
									<RouterLink v-if="appLink(h)" :to="appLink(h)" class="link">{{ h.matched_name }}</RouterLink>
									<a v-else-if="h.source && h.source.startsWith('http')" :href="h.source" target="_blank" rel="noopener" class="link">{{ h.matched_name }}</a>
									<span v-else>{{ h.matched_name }}</span>
									<div class="text-xs text-muted">{{ h.matched_doctype || h.source }}</div>
								</td>
								<td class="td">{{ h.matched_role }}</td>
								<td class="td">{{ h.match_type }} <span class="text-muted">{{ h.score ? Math.round(h.score) : "" }}</span></td>
								<td class="td"><Badge :label="h.severity" /></td>
								<td class="td">
									<select :value="h.disposition" class="input w-36 min-w-[9rem]" :disabled="c.docstatus !== 0" :aria-label="`Decision for ${h.matched_name}`" @change="dispose(h, $event.target.value)">
										<option v-for="d in ['Not reviewed', 'Not a conflict', 'Conflict', 'Waived']" :key="d">{{ d }}</option>
									</select>
								</td>
							</tr>
						</tbody>
					</table></div>
					<Empty v-if="!c.hits.length">No possible conflicts were found.</Empty>
				</Panel>
			</div>
			<Panel title="Sign-off">
				<div v-if="c.docstatus === 0" class="space-y-3">
					<p class="text-sm text-muted">Clearing needs every hit marked. Waiving needs the signed waiver uploaded below.</p>
					<textarea v-model="notes" class="input" rows="3" placeholder="Notes for the file" aria-label="Notes"></textarea>
					<div class="flex flex-wrap gap-2">
						<button class="btn-primary" :disabled="unreviewed > 0" @click="sign('Clear')">Clear</button>
						<button class="btn" @click="sign('Waived')">Waived</button>
						<button class="btn border-bad/40 text-bad" @click="sign('Conflict')">Conflict — decline</button>
					</div>
					<p v-if="unreviewed" class="text-xs text-warn">{{ unreviewed }} hit{{ unreviewed === 1 ? "" : "s" }} still to review.</p>
					<div class="rounded-lg border border-dashed border-line p-3">
						<div class="label">Signed waiver</div>
						<a v-if="c.waiver" :href="c.waiver" target="_blank" rel="noopener" class="link text-sm">View the attached waiver</a>
						<p v-else class="text-xs text-muted">None attached. PDF, image or Word, up to 25 MB.</p>
						<label class="btn mt-2 cursor-pointer">{{ uploading ? "Uploading…" : c.waiver ? "Replace waiver" : "Upload waiver" }}<input type="file" class="sr-only" accept=".pdf,.png,.jpg,.jpeg,.doc,.docx" :disabled="uploading" @change="uploadWaiver" /></label>
					</div>
				</div>
				<div v-else class="space-y-1 text-sm">
					<div>Signed off as <Badge :label="c.status" /></div>
					<div class="text-muted">by {{ c.cleared_by }} · {{ fmtDateTime(c.cleared_on) }}</div>
					<p v-if="c.notes" class="whitespace-pre-line">{{ c.notes }}</p>
				</div>
			</Panel>
		</div>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { W, call, upload } from "../api"
import Badge from "../components/Badge.vue"
import Empty from "../components/Empty.vue"
import Panel from "../components/Panel.vue"
import { fmtDateTime } from "../format"
import { run } from "../store"

const props = defineProps({ name: String })
const c = ref(null)
const notes = ref("")
const uploading = ref(false)
async function uploadWaiver(e) {
	const file = e.target.files[0]
	e.target.value = ""
	if (!file) return
	uploading.value = true
	try {
		c.value = await run(() => upload(W("attach_waiver"), { check: props.name }, file), "Waiver attached")
	} finally {
		uploading.value = false
	}
}
const unreviewed = computed(() => (c.value?.hits || []).filter((h) => h.disposition === "Not reviewed").length)
const recordRoute = computed(() => (c.value.reference_doctype === "CRM Lead" ? `/lead/${c.value.reference_name}` : `/deal/${c.value.reference_name}`))
const APP_ROUTES = { "CRM Lead": "lead", "CRM Deal": "deal", "Legal Matter": "matter" }
const appLink = (h) => (APP_ROUTES[h.matched_doctype] && h.matched_record ? `/${APP_ROUTES[h.matched_doctype]}/${h.matched_record}` : "")
async function load() {
	c.value = await call("frappe.client.get", { doctype: "Conflict Check", name: props.name }, { get: true })
}
// Decisions are saved one after another: two saves of the same document at once would
// make the second one fail with "modified after you have opened it".
let queue = Promise.resolve()
function dispose(hit, value) {
	hit.disposition = value
	queue = queue
		.then(() => run(() => call(W("set_disposition"), { check: props.name, row: hit.name, disposition: value })))
		.then((doc) => (c.value = doc))
		.catch(load)
	return queue
}
async function sign(decision) {
	await queue
	return signNow(decision)
}
async function signNow(decision) {
	c.value = await run(() => call(W("sign_off"), { check: props.name, decision, notes: notes.value }), `Signed off as ${decision}`)
}
onMounted(load)
</script>
