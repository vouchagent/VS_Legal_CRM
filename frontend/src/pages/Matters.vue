<template>
	<div class="page">
		<div class="mb-4 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Matters</h1>
				<p class="text-sm text-muted">Engaged matters, mirrored from your practice-management system.</p>
			</div>
			<div class="flex gap-2">
				<input v-model="search" class="input w-64" placeholder="Filter by matter, client, number" aria-label="Filter matters" />
				<select v-model="status" class="input w-36" aria-label="Status">
					<option value="">All</option>
					<option>Open</option><option>Pending</option><option>Closed</option>
				</select>
			</div>
		</div>
		<div class="panel overflow-x-auto">
			<table class="w-full">
				<thead class="border-b border-line"><tr><th class="th">Matter</th><th class="th">Client</th><th class="th">Practice area</th><th class="th">Attorney</th><th class="th">Opened</th><th class="th">Status</th></tr></thead>
				<tbody>
					<tr v-for="m in pager.items.value" :key="m.name" class="table-row cursor-pointer" @click="$router.push(`/matter/${m.name}`)">
						<td class="td"><span class="font-medium">{{ m.matter_title }}</span> <span v-if="m.ethical_wall" class="text-xs text-warn" title="Ethical wall">walled</span><div class="text-xs text-muted">{{ m.matter_number || m.name }}</div></td>
						<td class="td">{{ m.client_name || "—" }}</td>
						<td class="td">{{ m.practice_area || "—" }}</td>
						<td class="td">{{ m.responsible_attorney || "—" }}</td>
						<td class="td text-muted">{{ fmtDate(m.open_date) }}</td>
						<td class="td"><Badge :label="m.status" /></td>
					</tr>
				</tbody>
			</table>
			<Empty v-if="loaded && !rows.length">No matters yet. They open automatically when a deal is engaged, or sync in from Clio, MyCase, Filevine or LawVu.</Empty>
		</div>
		<Pager :pager="pager" :sizes="[15, 30, 60]" />
	</div>
</template>

<script setup>
import Pager from "../components/Pager.vue"
import { usePager } from "../pager"
import { onMounted, ref, watch } from "vue"
import { W, call } from "../api"
import Badge from "../components/Badge.vue"
import Empty from "../components/Empty.vue"
import { fmtDate } from "../format"

const rows = ref([])
const pager = usePager(rows, 15)
const search = ref("")
const status = ref("Open")
const loaded = ref(false)
let t
async function load() {
	rows.value = await call(W("matters"), { search: search.value || null, status: status.value || null }, { get: true })
	loaded.value = true
}
watch([search, status], () => {
	clearTimeout(t)
	t = setTimeout(load, 200)
})
onMounted(load)
</script>
