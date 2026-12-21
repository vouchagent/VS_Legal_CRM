<template>
	<Panel title="Conflict check">
		<template #actions>
			<Badge v-if="conflict" :label="conflict.status" />
			<button class="btn" @click="rerun">Run again</button>
		</template>
		<div v-if="!conflict" class="text-sm text-muted">Checking for conflicts…</div>
		<div v-else class="space-y-3">
			<p class="text-sm text-muted">
				Searched {{ names.length }} name{{ names.length === 1 ? "" : "s" }} · {{ conflict.hits.length }} possible hit{{ conflict.hits.length === 1 ? "" : "s" }}
				<span v-if="conflict.highest_severity"> · highest severity <Badge :label="conflict.highest_severity" /></span>
			</p>
			<ul v-if="conflict.hits.length" class="divide-y divide-line rounded border border-line">
				<li v-for="h in conflict.hits.slice(0, 5)" :key="h.name" class="flex items-center justify-between gap-2 px-3 py-2 text-sm">
					<span><span class="font-medium">{{ h.searched_name }}</span> matches <span class="font-medium">{{ h.matched_name }}</span> <span class="text-muted">({{ h.matched_role }} · {{ label(h.matched_doctype) }})</span></span>
					<Badge :label="h.severity" />
				</li>
			</ul>
			<div class="flex items-center gap-2">
				<RouterLink v-if="conflict.docstatus === 0" :to="`/conflicts/${conflict.name}`" :class="conflict.hits.length ? 'btn-primary' : 'btn'">{{ conflict.hits.length ? "Review and sign off" : "Sign off" }}</RouterLink>
				<span v-else class="text-sm text-muted">Signed off by {{ conflict.cleared_by }} · {{ fmtDateTime(conflict.cleared_on) }}</span>
			</div>
		</div>
	</Panel>
</template>

<script setup>
import { computed } from "vue"
import { W, call } from "../api"
import { fmtDateTime } from "../format"
import { run } from "../store"
import Badge from "./Badge.vue"
import Panel from "./Panel.vue"

const props = defineProps({ conflict: Object, doctype: String, name: String })
const emit = defineEmits(["changed"])
const label = (doctype) => ({ "CRM Lead": "lead", "CRM Deal": "deal", "CRM Organization": "organization", "Legal Matter": "matter", "Matter Party": "matter party" })[doctype] || String(doctype || "record").toLowerCase()
const names = computed(() => [props.conflict?.prospect_names, props.conflict?.adverse_names].join("\n").split("\n").filter(Boolean))
async function rerun() {
	await run(() => call(W("run_conflict_check"), { reference_doctype: props.doctype, reference_name: props.name }), "Conflict check updated")
	emit("changed")
}
</script>
