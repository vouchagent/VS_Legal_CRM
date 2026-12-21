<template>
	<div>
		<div class="mb-3 flex flex-wrap items-center gap-2">
			<button class="btn" :disabled="busy" @click="build"><Icon name="sparkles" />{{ busy ? "Reading the files…" : t ? "Rebuild from files" : "Build timeline from files" }}</button>
			<span v-if="t" class="text-xs text-muted">{{ t.method === "Claude" ? "Drafted by Claude" : "Dated sentences found by rule" }} from {{ t.files.length }} source{{ t.files.length === 1 ? "" : "s" }} · {{ fmtDateTime(t.built_on) }} · check against the documents</span>
		</div>
		<p v-if="t?.skipped?.length" class="mb-3 text-xs text-muted">Could not read: {{ t.skipped.join(", ") }} (scans, images and Word files are not read yet).</p>
		<template v-if="t">
			<ol v-if="t.timeline.length" class="relative ml-1 space-y-3 border-l border-line pl-5">
				<li v-for="(e, i) in t.timeline" :key="i" class="relative">
					<span class="absolute -left-[1.6rem] top-1.5 h-2 w-2 rounded-full bg-fg ring-4 ring-surface" aria-hidden="true"></span>
					<div class="text-xs font-semibold tabular-nums">{{ fmtDate(e.date) }}</div>
					<div class="text-sm">{{ e.event }}</div>
					<div v-if="e.source" class="text-xs text-muted">{{ e.source }}</div>
				</li>
			</ol>
			<p v-else class="text-sm text-muted">No dated facts were found in the files.</p>
			<div v-if="t.parties.length || t.amounts.length" class="mt-4 grid gap-4 sm:grid-cols-2">
				<div v-if="t.parties.length"><div class="eyebrow mb-1.5">People and organizations</div><ul class="space-y-1 text-sm"><li v-for="x in t.parties" :key="x.name">{{ x.name }} <span class="text-muted">{{ x.role }}</span></li></ul></div>
				<div v-if="t.amounts.length"><div class="eyebrow mb-1.5">Amounts</div><ul class="space-y-1 text-sm"><li v-for="(x, i) in t.amounts" :key="i"><span class="font-medium tabular-nums">{{ x.amount }}</span> <span class="text-muted">{{ x.what }}</span></li></ul></div>
			</div>
			<div v-if="t.questions.length" class="mt-4"><div class="eyebrow mb-1.5">Worth asking</div><ul class="list-disc space-y-1 pl-5 text-sm"><li v-for="q in t.questions" :key="q">{{ q }}</li></ul></div>
		</template>
		<Empty v-else icon="list">Add the client's documents under Files, then build a dated timeline of what happened before the first consultation.</Empty>
	</div>
</template>

<script setup>
import { ref, watch } from "vue"
import { W, call } from "../api"
import { fmtDate, fmtDateTime } from "../format"
import { run } from "../store"
import Empty from "./Empty.vue"
import Icon from "./Icon.vue"

const props = defineProps({ lead: String, saved: String })
const parse = (s) => {
	try {
		return s ? JSON.parse(s) : null
	} catch (e) {
		return null
	}
}
const t = ref(parse(props.saved))
watch(() => props.saved, (s) => (t.value = parse(s)))
const busy = ref(false)
async function build() {
	busy.value = true
	try {
		t.value = await run(() => call(W("build_timeline"), { lead: props.lead }), "Timeline built")
	} finally {
		busy.value = false
	}
}
</script>
