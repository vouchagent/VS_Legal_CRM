<template>
	<div v-if="doc" class="page">
		<div class="mb-4 flex flex-wrap items-center justify-between gap-3">
			<div class="min-w-0">
				<div class="text-sm text-muted"><RouterLink to="/documents" class="link">Documents</RouterLink> / {{ doc.name }}<template v-if="doc.route"> · <RouterLink :to="doc.route" class="link">{{ doc.reference_name }}</RouterLink></template></div>
				<input v-model="edit.title" class="mt-1 w-full border-0 bg-transparent p-0 text-xl font-semibold tracking-tight focus:outline-none focus:ring-0" :disabled="!draft" aria-label="Document title" />
			</div>
			<div class="flex flex-wrap items-center gap-2">
				<Badge :label="doc.status" />
				<a class="btn" :href="previewUrl" target="_blank" rel="noopener">Preview PDF</a>
				<button v-if="draft" class="btn" :disabled="!dirty || saving" @click="save()">{{ saving ? "Saving…" : dirty ? "Save" : "Saved" }}</button>
				<button v-if="draft" class="btn-primary" :disabled="!edit.signer_email" @click="send">Send for signature</button>
				<button v-if="['Sent', 'Viewed'].includes(doc.status)" class="btn" @click="act('void', 'Voided')">Void</button>
				<button v-if="['Voided', 'Declined'].includes(doc.status)" class="btn" @click="act('reopen', 'Back to draft')">Edit again</button>
			</div>
		</div>
		<div class="grid gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
			<div class="panel">
				<div v-if="draft" class="flex flex-wrap items-center gap-1 border-b border-line px-3 py-2" role="toolbar" aria-label="Formatting">
					<button v-for="t in TOOLS" :key="t.label" type="button" class="btn-ghost px-2 py-1 text-sm" :class="t.cls" :title="t.title" :aria-label="t.title" @mousedown.prevent="format(t)">{{ t.label }}</button>
					<span class="mx-1 h-5 w-px bg-line"></span>
					<AiDraft v-model="edit.body" kind="document" :doctype="doc.reference_doctype" :name="doc.reference_name" @update:model-value="setBody" />
				</div>
				<div class="bg-bg p-4 sm:p-6">
					<div ref="page" class="letter mx-auto min-h-[60vh] max-w-[46rem] rounded bg-white p-8 text-black shadow-card focus:outline-none sm:p-12" :contenteditable="draft" role="textbox" aria-multiline="true" aria-label="Document text" @input="edit.body = page.innerHTML" @paste="pastePlain"></div>
				</div>
			</div>
			<div class="space-y-4">
				<Panel title="Signer">
					<div class="space-y-3">
						<div><label class="label" for="dg-name">Name</label><input id="dg-name" v-model="edit.signer_name" class="input" :disabled="!draft" /></div>
						<div><label class="label" for="dg-email">Email</label><input id="dg-email" v-model="edit.signer_email" type="email" class="input" :disabled="!draft" /></div>
						<p class="hint !mt-0">They get a link, read the document on any device, type their name and agree. No account or app needed.</p>
					</div>
				</Panel>
				<Panel v-if="doc.status !== 'Draft'" title="Signing">
					<ol class="space-y-2 text-sm">
						<li v-if="doc.sent_on"><span class="font-medium">Sent</span> <span class="text-muted">{{ fmtDateTime(doc.sent_on) }} to {{ doc.signer_email }}</span></li>
						<li v-if="doc.viewed_on"><span class="font-medium">Opened</span> <span class="text-muted">{{ fmtDateTime(doc.viewed_on) }}</span></li>
						<li v-if="doc.signed_on"><span class="font-medium">Signed</span> <span class="text-muted">{{ fmtDateTime(doc.signed_on) }} by {{ doc.signed_name }} · IP {{ doc.signed_ip }}</span></li>
						<li v-if="doc.status === 'Declined'"><span class="font-medium text-bad">Declined</span> <span class="text-muted">{{ doc.decline_reason }}</span></li>
					</ol>
					<div v-if="doc.sign_url" class="mt-3"><button class="btn" @click="copyLink">Copy signing link</button></div>
					<div v-if="doc.signed_pdf" class="mt-3 space-y-2">
						<a :href="doc.signed_pdf" class="btn" target="_blank" rel="noopener">Download signed PDF</a>
						<button class="btn" @click="check">Check integrity</button>
						<div v-if="integrity" class="rounded-lg border p-3 text-sm" :class="integrity.ok ? 'border-good/30 bg-good/10' : 'border-bad/30 bg-bad/10'">
							<div class="font-medium">{{ integrity.ok ? "The stored copy is the one that was signed" : "This copy does not match what was signed" }}</div>
							<ul class="mt-1 space-y-0.5 text-xs text-muted">
								<li>Fingerprint {{ integrity.matches_record ? "matches" : "does not match" }} the one recorded at signing</li>
								<li>{{ integrity.nothing_added_after_seal ? "Nothing was added after the seal" : "Content was added after the seal" }}</li>
								<li class="break-all font-mono">SHA-256 {{ integrity.sha256 }}</li>
							</ul>
						</div>
					</div>
				</Panel>
				<Panel title="Redacted copy">
					<p class="mb-2 text-xs text-muted">Download a copy with every paragraph, list or table that contains the text below removed before the PDF is made, so it cannot be recovered from the file. This document is not changed.</p>
					<input v-model="redact" class="input" placeholder="Text or pattern, e.g. Northwind" aria-label="Text to redact" />
					<div class="mt-2 flex flex-wrap gap-1.5"><button v-for="p in PRESETS" :key="p.label" type="button" class="chip text-xs" @click="redact = p.pattern">{{ p.label }}</button></div>
					<a class="btn mt-3" :class="{ 'pointer-events-none opacity-50': !redact.trim() }" :href="redactUrl" target="_blank" rel="noopener">Download redacted PDF</a>
				</Panel>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from "vue"
import { call } from "../api"
import AiDraft from "../components/AiDraft.vue"
import Badge from "../components/Badge.vue"
import Panel from "../components/Panel.vue"
import { fmtDateTime } from "../format"
import { run, toast } from "../store"

const props = defineProps({ name: String })
const D = (name) => `vouchstone_legalcrm.api.documents.${name}`
const TOOLS = [
	{ label: "Title", title: "Title", block: "h1" },
	{ label: "Heading", title: "Heading", block: "h2" },
	{ label: "Text", title: "Normal text", block: "p" },
	{ label: "B", title: "Bold", cmd: "bold", cls: "font-bold" },
	{ label: "I", title: "Italic", cmd: "italic", cls: "italic" },
	{ label: "U", title: "Underline", cmd: "underline", cls: "underline" },
	{ label: "• List", title: "Bulleted list", cmd: "insertUnorderedList" },
	{ label: "1. List", title: "Numbered list", cmd: "insertOrderedList" },
]
const PRESETS = [
	{ label: "SSN", pattern: "\\d{3}-\\d{2}-\\d{4}" },
	{ label: "Email addresses", pattern: "[\\w.+-]+@[\\w-]+\\.[\\w.]+" },
	{ label: "Phone numbers", pattern: "\\+?\\d[\\d ().-]{8,}\\d" },
	{ label: "Dollar amounts", pattern: "\\$\\s?\\d[\\d,]*(\\.\\d+)?" },
]
const doc = ref(null)
const page = ref(null)
const saving = ref(false)
const saved = ref("")
const integrity = ref(null)
const redact = ref("")
const edit = reactive({ title: "", body: "", signer_name: "", signer_email: "" })
const draft = computed(() => doc.value?.status === "Draft")
const dirty = computed(() => JSON.stringify(edit) !== saved.value)
const previewUrl = computed(() => `/api/method/${D("preview")}?name=${encodeURIComponent(props.name)}`)
const redactUrl = computed(() => `/api/method/${D("redacted_copy")}?name=${encodeURIComponent(props.name)}&patterns=${encodeURIComponent(redact.value)}`)

async function apply(d) {
	doc.value = d
	Object.assign(edit, { title: d.title, body: d.body || "", signer_name: d.signer_name || "", signer_email: d.signer_email || "" })
	saved.value = JSON.stringify(edit)
	await nextTick()
	if (page.value) page.value.innerHTML = edit.body // sanitized on the server when saved
}
function setBody(html) {
	if (page.value) page.value.innerHTML = html
}
function format(t) {
	page.value.focus()
	if (t.block) document.execCommand("formatBlock", false, t.block)
	else document.execCommand(t.cmd)
	edit.body = page.value.innerHTML
}
function pastePlain(e) {
	// Pasted Word or web content brings styles the PDF engine does not use; keep the words.
	e.preventDefault()
	document.execCommand("insertText", false, (e.clipboardData || window.clipboardData).getData("text/plain"))
}
async function save(quiet) {
	if (!draft.value || !dirty.value) return
	saving.value = true
	try {
		await apply(await run(() => call(D("save"), { name: props.name, ...edit }), quiet ? undefined : "Saved"))
	} finally {
		saving.value = false
	}
}
async function send() {
	await save(true)
	await apply(await run(() => call(D("send"), { name: props.name }), `Sent to ${edit.signer_email}`))
}
async function act(method, message) {
	integrity.value = null
	await apply(await run(() => call(D(method), { name: props.name }), message))
}
async function check() {
	integrity.value = await run(() => call(D("integrity"), { doctype: "Legal Document", name: props.name }, { get: true }))
}
async function copyLink() {
	await navigator.clipboard.writeText(doc.value.sign_url)
	toast("Signing link copied")
}
function warn(e) {
	if (dirty.value && draft.value) e.preventDefault()
}
onMounted(async () => {
	await apply(await run(() => call(D("get"), { name: props.name }, { get: true })))
	window.addEventListener("beforeunload", warn)
})
onBeforeUnmount(() => window.removeEventListener("beforeunload", warn))
</script>
