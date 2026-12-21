<template>
	<Panel title="Activity">
		<template #actions><AiDraft v-model="note" kind="note" :doctype="doctype" :name="name" align="right" /></template>
		<form class="mb-4 flex gap-2" @submit.prevent="add">
			<input v-model="note" class="input" placeholder="Add a note" aria-label="Add a note" />
			<button class="btn" :disabled="!note.trim()">Add</button>
		</form>
		<ol class="space-y-3 border-l border-line pl-4">
			<li v-for="(a, i) in items" :key="i" class="relative">
				<span class="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-surface" :class="DOT[a.kind] || 'bg-accent'" aria-hidden="true"></span>
				<div class="mb-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted"><span class="font-medium text-fg">{{ a.kind === "Comment" ? "Note" : a.kind }}</span><span>{{ fmtDateTime(a.at) }}</span><span v-if="a.by">{{ a.by }}</span></div>
				<div class="whitespace-pre-line text-sm" :class="{ 'line-clamp-3': long(a) && !open[i] }">{{ a.text }}</div>
				<button v-if="long(a)" class="mt-0.5 text-xs font-medium text-accent hover:underline" @click="open[i] = !open[i]">{{ open[i] ? "Show less" : "Show all" }}</button>
			</li>
			<li v-if="!items.length" class="text-sm text-muted">No activity yet.</li>
		</ol>
	</Panel>
</template>

<script setup>
import { reactive, ref } from "vue"
import { W, call } from "../api"
import { fmtDateTime } from "../format"
import { run } from "../store"
import AiDraft from "./AiDraft.vue"
import Panel from "./Panel.vue"

const props = defineProps({ items: Array, doctype: String, name: String })
const emit = defineEmits(["changed"])
const note = ref("")
const open = reactive({})
const DOT = { Email: "bg-sky-500", Task: "bg-amber-500", Note: "bg-violet-500", Call: "bg-emerald-500", Info: "bg-slate-400", Created: "bg-slate-400", Edit: "bg-slate-400" }
const long = (a) => (a.text || "").length > 220 || (a.text || "").split("\n").length > 3
async function add() {
	await run(() => call(W("add_note"), { doctype: props.doctype, name: props.name, content: note.value }), "Note added")
	note.value = ""
	emit("changed")
}
</script>
