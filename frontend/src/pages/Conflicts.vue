<template>
	<div class="page">
		<h1 class="page-title">Conflict checks</h1>
		<p class="mb-4 text-sm text-muted">A check runs automatically on every new lead and deal. Possible conflicts need a person to review and sign off.</p>
		<div class="tabs mb-4" role="tablist">
			<button v-for="t in TABS" :key="t.key" role="tab" class="tab" :class="{ 'tab-active': tab === t.key }" :aria-selected="tab === t.key" @click="tab = t.key">{{ t.label }}<span class="count ml-1.5">{{ t.rows.length }}</span></button>
		</div>
		<div class="panel overflow-x-auto">
			<table class="w-full">
				<thead class="border-b border-line"><tr><th class="th">Check</th><th class="th">For</th><th class="th">Names searched</th><th class="th">Status</th><th class="th">Severity</th><th class="th">Run</th></tr></thead>
				<tbody>
					<tr v-for="c in pager.items.value" :key="c.name" class="table-row cursor-pointer" @click="$router.push(`/conflicts/${c.name}`)">
						<td class="td font-medium">{{ c.name }}</td>
						<td class="td">{{ c.reference_title || c.reference_name }}<div class="text-xs text-muted">{{ c.reference_doctype === "CRM Lead" ? "Lead" : "Deal" }} · {{ c.reference_name }}</div></td>
						<td class="td max-w-xs truncate">{{ [c.prospect_names, c.adverse_names].filter(Boolean).join(", ").replace(/\n/g, ", ") }}</td>
						<td class="td"><Badge :label="c.status" /></td>
						<td class="td"><Badge v-if="c.highest_severity" :label="c.highest_severity" /></td>
						<td class="td text-muted">{{ ago(c.run_on) }}</td>
					</tr>
				</tbody>
			</table>
			<Empty v-if="loaded && !shown.length">{{ tab === "review" ? "Nothing needs review." : "No checks yet." }}</Empty>
		</div>
		<Pager :pager="pager" :sizes="[15, 30, 60]" />
	</div>
</template>

<script setup>
import Pager from "../components/Pager.vue"
import { usePager } from "../pager"
import { computed, onMounted, ref, watch } from "vue"
import { W, call } from "../api"
import Badge from "../components/Badge.vue"
import Empty from "../components/Empty.vue"
import { ago } from "../format"

const rows = ref([])
const loaded = ref(false)
const tab = ref("review")
const review = computed(() => rows.value.filter((c) => c.status !== "Clear"))
const TABS = computed(() => [
	{ key: "review", label: "Needs review", rows: review.value },
	{ key: "all", label: "All open", rows: rows.value },
])
const shown = computed(() => (tab.value === "review" ? review.value : rows.value))
const pager = usePager(shown, 15)
watch(tab, () => (pager.page.value = 1))
onMounted(async () => {
	rows.value = await call(W("conflict_queue"), {}, { get: true })
	loaded.value = true
})
</script>
