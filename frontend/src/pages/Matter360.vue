<template>
	<div v-if="v" class="page">
		<div class="hero mb-4 flex flex-wrap items-center justify-between gap-3">
			<div class="flex min-w-0 items-center gap-4">
				<Avatar :name="m.client_name || m.matter_title" size="lg" />
				<div class="min-w-0">
					<h1 class="page-title truncate">{{ m.matter_title }}</h1>
					<div class="mt-1.5 flex flex-wrap items-center gap-1.5">
						<Badge :label="m.status" />
						<span v-if="m.ethical_wall" class="rounded-md bg-warn/10 px-1.5 py-0.5 text-xs font-medium text-warn">Ethical wall</span>
						<Tag v-for="x in [m.matter_number, m.client_name, m.practice_area, m.responsible_attorney].filter(Boolean)" :key="x" :label="x" />
					</div>
				</div>
			</div>
			<div class="flex flex-wrap items-center gap-2">
				<TimerButton doctype="Legal Matter" :name="m.name" />
				<div class="relative">
					<button class="btn" aria-haspopup="menu" :aria-expanded="menu" @click="menu = !menu">Open in…</button>
					<div v-if="menu" role="menu" class="absolute right-0 z-20 mt-1 max-h-80 w-64 overflow-y-auto rounded-lg border border-line bg-surface py-1 shadow-lg">
						<template v-for="group in linkGroups" :key="group.name">
							<div class="px-3 pt-2 text-xs font-medium uppercase tracking-wide text-muted">{{ group.name }}</div>
							<a v-for="l in group.items" :key="l.key" role="menuitem" :href="l.url" target="_blank" rel="noopener" class="block px-3 py-1.5 text-sm hover:bg-bg">{{ l.label }}</a>
						</template>
					</div>
				</div>
			</div>
		</div>

		<div class="grid gap-4 lg:grid-cols-3">
			<div class="space-y-4 lg:col-span-2">
				<Panel title="Documents" flush>
					<template #actions>
						<a v-if="m.document_folder_url" :href="m.document_folder_url" target="_blank" rel="noopener" class="btn">Open folder</a>
						<button v-if="m.document_folder_id" class="btn" @click="act('refresh_documents', 'Documents refreshed')">Refresh</button>
					</template>
					<table v-if="v.documents.length" class="w-full">
						<tbody>
							<tr v-for="d in v.documents" :key="d.name" class="table-row">
								<td class="td"><a :href="d.url" target="_blank" rel="noopener" class="link">{{ d.file_name }}</a></td>
								<td class="td text-muted">{{ d.provider }}</td>
								<td class="td text-right text-muted">{{ fmtDateTime(d.modified_on) }}</td>
							</tr>
						</tbody>
					</table>
					<Empty v-else>{{ m.document_account ? "No files in the matter folder yet." : "Connect Box or Dropbox to create a folder for every matter." }}</Empty>
				</Panel>

				<Panel title="Court dockets">
					<template #actions><button class="btn" @click="addingCase = !addingCase">Watch a docket</button></template>
					<form v-if="addingCase" class="mb-4 grid grid-cols-3 gap-2" @submit.prevent="addCase">
						<input v-model="caseForm.docket_number" class="input col-span-1" placeholder="Docket no. e.g. 1:26-cv-01234" required aria-label="Docket number" />
						<input v-model="caseForm.court" class="input" placeholder="Court ID e.g. nysd" aria-label="Court" />
						<button class="btn-primary">Find and watch</button>
					</form>
					<ul v-if="v.court_cases.length" class="mb-3 space-y-1 text-sm">
						<li v-for="c in v.court_cases" :key="c.name"><a :href="c.url" target="_blank" rel="noopener" class="link">{{ c.case_name }}</a> <span class="text-muted">{{ c.court }} · {{ c.docket_number }} · last filing {{ fmtDate(c.last_entry_date) || "—" }}</span></li>
					</ul>
					<ol v-if="v.docket_entries.length" class="space-y-2 border-l border-line pl-4 text-sm">
						<li v-for="e in v.docket_entries" :key="e.name">
							<div><span class="text-muted">#{{ e.entry_number }} · {{ fmtDate(e.date_filed) }}</span> {{ e.description }}</div>
							<a v-if="e.document_url" :href="e.document_url" target="_blank" rel="noopener" class="link text-xs">Document</a>
						</li>
					</ol>
					<p v-else-if="!v.court_cases.length" class="text-sm text-muted">Watch a federal docket through CourtListener; new filings appear here and create a review deadline.</p>
				</Panel>

				<Panel title="Client portal">
					<template #actions><button class="btn" @click="inviting = !inviting">Invite client</button></template>
					<form v-if="inviting" class="mb-4 grid grid-cols-3 gap-2" @submit.prevent="invite">
						<input v-model="inv.first_name" class="input" placeholder="First name" required aria-label="First name" />
						<input v-model="inv.email" type="email" class="input" placeholder="Email" required aria-label="Email" />
						<button class="btn-primary">Send invite</button>
					</form>
					<div class="max-h-72 space-y-2 overflow-y-auto">
						<div v-for="msg in [...v.messages].reverse()" :key="msg.name" class="max-w-[80%] rounded-lg px-3 py-2 text-sm" :class="msg.from_client ? 'bg-bg' : 'ml-auto bg-accent/15'">
							{{ msg.message }}
							<div class="text-xs text-muted">{{ msg.from_client ? "Client" : msg.sender }} · {{ fmtDateTime(msg.creation) }}</div>
						</div>
						<p v-if="!v.messages.length" class="text-sm text-muted">No messages yet. Invite the client and their messages appear here.</p>
					</div>
					<form class="mt-3 flex gap-2" @submit.prevent="reply">
						<input v-model="message" class="input" placeholder="Reply to the client" aria-label="Reply to the client" />
						<button class="btn" :disabled="!message.trim()">Send</button>
					</form>
					<div class="mt-1"><AiDraft v-model="message" kind="text" doctype="Legal Matter" :name="name" /></div>
				</Panel>
			</div>

			<div class="space-y-4">
				<Panel title="Payments"><PaymentsPanel doctype="Legal Matter" :name="m.name" :email="v?.client_email" /></Panel>
				<Panel title="Deadlines">
					<template #actions><button class="btn" @click="addingDeadline = !addingDeadline">Add</button></template>
					<form v-if="addingDeadline" class="mb-3 space-y-2" @submit.prevent="addDeadline">
						<input v-model="dl.title" class="input" placeholder="What is due" required aria-label="Deadline title" />
						<div class="flex gap-2">
							<input v-model="dl.due_date" type="date" class="input" required aria-label="Due date" />
							<select v-model="dl.deadline_type" class="input" aria-label="Type"><option>Court</option><option>Contract</option><option>Statute</option><option>Internal</option></select>
						</div>
						<button class="btn-primary w-full justify-center">Save deadline</button>
					</form>
					<ul class="space-y-2 text-sm">
						<li v-for="d in v.deadlines" :key="d.name" class="flex items-start justify-between gap-2">
							<span>{{ d.title }}<span class="block text-xs text-muted">{{ d.deadline_type }} · {{ d.source }}</span></span>
							<span class="whitespace-nowrap" :class="overdue(d) ? 'font-medium text-bad' : 'text-muted'">{{ fmtDate(d.due_date) }}</span>
						</li>
						<li v-if="!v.deadlines.length" class="text-muted">No deadlines.</li>
					</ul>
				</Panel>
				<Panel title="Parties">
					<ul class="space-y-1 text-sm">
						<li v-for="p in m.parties" :key="p.name" class="flex justify-between"><span>{{ p.party_name }}</span><span class="text-muted">{{ p.role }}</span></li>
						<li v-if="!m.parties.length" class="text-muted">No parties listed.</li>
					</ul>
				</Panel>
				<Panel title="Systems">
					<ul class="space-y-2 text-sm">
						<li><span class="label">Practice management</span>
							<a v-if="m.external_url" :href="m.external_url" target="_blank" rel="noopener" class="link">Open ({{ m.external_id }})</a>
							<span v-else-if="m.external_id">ID {{ m.external_id }}</span>
							<span v-else class="text-muted">{{ m.source_account ? "Not created yet" : "No system connected" }}</span>
						</li>
						<li><span class="label">Engagement</span>
							<span v-for="e in v.engagement_letters" :key="e.name"><Badge :label="e.status" /> <a v-if="e.signed_pdf" :href="e.signed_pdf" class="link">signed PDF</a></span>
							<span v-if="!v.engagement_letters.length" class="text-muted">—</span>
						</li>
						<li><span class="label">Conflict check</span>
							<RouterLink v-for="c in v.conflict_checks" :key="c.name" :to="`/conflicts/${c.name}`" class="link mr-2">{{ c.name }} ({{ c.status }})</RouterLink>
							<span v-if="!v.conflict_checks.length" class="text-muted">—</span>
						</li>
					</ul>
					<button v-if="(m.source_account && !m.external_id) || (m.document_account && !m.document_folder_id)" class="btn mt-3" @click="act('provision_matter', 'Sync started')">Retry sync to systems</button>
				</Panel>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue"
import TimerButton from "../components/TimerButton.vue"
import Tag from "../components/Tag.vue"
import AiDraft from "../components/AiDraft.vue"
import { W, call } from "../api"
import Avatar from "../components/Avatar.vue"
import Badge from "../components/Badge.vue"
import PaymentsPanel from "../components/PaymentsPanel.vue"
import Empty from "../components/Empty.vue"
import Panel from "../components/Panel.vue"
import { fmtDate, fmtDateTime } from "../format"
import { run, store } from "../store"

const props = defineProps({ name: String })
const v = ref(null)
const menu = ref(false)
const addingCase = ref(false)
const addingDeadline = ref(false)
const inviting = ref(false)
const message = ref("")
const caseForm = reactive({ docket_number: "", court: "" })
const dl = reactive({ title: "", due_date: "", deadline_type: "Court" })
const inv = reactive({ first_name: "", email: "" })
const m = computed(() => v.value?.matter || {})
const linkGroups = computed(() => {
	const groups = {}
	for (const l of v.value?.links || []) (groups[l.category] ||= []).push(l)
	return Object.entries(groups).map(([name, items]) => ({ name, items }))
})
const overdue = (d) => d.status === "Open" && new Date(d.due_date) < new Date(new Date().toDateString())
async function load() {
	v.value = await call(W("matter_360"), { matter: props.name }, { get: true })
}
async function act(method, msg) {
	await run(() => call(W(method), { matter: props.name }), msg)
	load()
}
async function addCase() {
	await run(() => call(W("add_court_case"), { matter: props.name, ...caseForm }), "Watching docket")
	addingCase.value = false
	load()
}
async function addDeadline() {
	await run(() => call(W("add_deadline"), { matter: props.name, ...dl }), "Deadline added")
	Object.assign(dl, { title: "", due_date: "" })
	addingDeadline.value = false
	load()
}
async function invite() {
	await run(() => call(W("invite_client"), { matter: props.name, ...inv }), "Invitation sent")
	inviting.value = false
}
async function reply() {
	await run(() => call(W("reply_to_client"), { matter: props.name, message: message.value }))
	message.value = ""
	load()
}
onMounted(load)
</script>
