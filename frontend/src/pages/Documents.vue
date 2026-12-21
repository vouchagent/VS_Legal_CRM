<template>
	<div class="page">
		<div class="mb-5 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Documents</h1>
				<p class="text-sm text-muted">Write agreements and letters, send them for signature, and keep the sealed copy.</p>
			</div>
			<button class="btn-primary" @click="creating = true"><Icon name="plus" />New document</button>
		</div>
		<div class="panel overflow-x-auto">
			<table class="w-full">
				<thead class="border-b border-line"><tr><th class="th">Document</th><th class="th">Type</th><th class="th">Signer</th><th class="th">For</th><th class="th">Updated</th><th class="th">Status</th></tr></thead>
				<tbody>
					<tr v-for="d in pager.items.value" :key="d.name" class="table-row cursor-pointer" @click="$router.push(`/documents/${d.name}`)">
						<td class="td"><RouterLink :to="`/documents/${d.name}`" class="font-medium hover:underline">{{ d.title }}</RouterLink><div class="text-xs text-muted">{{ d.name }}</div></td>
						<td class="td">{{ d.document_type }}</td>
						<td class="td">{{ d.signer_name || "—" }}</td>
						<td class="td">{{ d.reference_title || d.reference_name || "—" }}<div v-if="d.reference_title" class="text-xs text-muted">{{ d.reference_name }}</div></td>
						<td class="td">{{ ago(d.modified) }}</td>
						<td class="td"><Badge :label="d.status" /></td>
					</tr>
				</tbody>
			</table>
			<Empty v-if="loaded && !rows.length">No documents yet. Start from a blank page or a starter such as a fee agreement.</Empty>
		</div>
		<Pager :pager="pager" :sizes="[15, 30, 60]" />
		<Modal :open="creating" title="New document" @close="creating = false">
			<form class="space-y-3" @submit.prevent="create">
				<div><label class="label" for="d-title">Title</label><input id="d-title" v-model="form.title" class="input" required placeholder="e.g. Fee agreement – Okafor" /></div>
				<div><label class="label" for="d-start">Start from</label><select id="d-start" v-model="form.starter" class="input"><option v-for="s in starters" :key="s">{{ s }}</option></select></div>
				<div class="flex justify-end gap-2"><button type="button" class="btn" @click="creating = false">Cancel</button><button class="btn-primary">Create</button></div>
			</form>
		</Modal>
	</div>
</template>

<script setup>
import Pager from "../components/Pager.vue"
import { usePager } from "../pager"
import { onMounted, reactive, ref } from "vue"
import { useRoute, useRouter } from "vue-router"
import { call } from "../api"
import Badge from "../components/Badge.vue"
import Empty from "../components/Empty.vue"
import Icon from "../components/Icon.vue"
import Modal from "../components/Modal.vue"
import { ago } from "../format"
import { run } from "../store"

const D = (name) => `vouchstone_legalcrm.api.documents.${name}`
const route = useRoute()
const router = useRouter()
const rows = ref([])
const pager = usePager(rows, 15)
const starters = ref(["Blank"])
const loaded = ref(false)
const creating = ref(!!route.query.new)
const form = reactive({ title: "", starter: "Blank" })
async function create() {
	const doc = await run(() => call(D("create"), { ...form, reference_doctype: route.query.doctype, reference_name: route.query.name }), "Document created")
	router.push(`/documents/${doc.name}`)
}
onMounted(async () => {
	const r = await run(() => call(D("documents"), {}, { get: true }))
	rows.value = r.documents
	starters.value = r.starters
	loaded.value = true
})
</script>
