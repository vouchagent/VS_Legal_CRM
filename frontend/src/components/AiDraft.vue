<template>
	<div class="relative inline-block">
		<button type="button" class="grad-pill" :aria-expanded="open" @click="open = !open"><Icon name="sparkles" :size="13" class="text-accent" /><span class="grad-text">{{ label }}</span></button>
		<div v-if="open" class="panel absolute z-30 mt-1 w-80 p-3 shadow-card" :class="align === 'right' ? 'right-0' : 'left-0'" @keydown.esc.stop="open = false">
			<label class="label" :for="id">What should Claude write?</label>
			<textarea :id="id" ref="box" v-model="instruction" class="input" rows="2" :placeholder="modelValue ? 'e.g. make it shorter and warmer' : 'e.g. ask for the police report and offer a call'" @keydown.meta.enter="go()" @keydown.ctrl.enter="go()"></textarea>
			<div class="mt-2 flex flex-wrap gap-1.5">
				<button v-for="q in quick" :key="q" type="button" class="chip text-xs" :disabled="busy" @click="go(q)">{{ q }}</button>
			</div>
			<div class="mt-3 flex items-center gap-2">
				<button type="button" class="btn-primary" :disabled="busy || (!instruction.trim() && !modelValue)" @click="go()">{{ busy ? "Writing…" : modelValue ? "Rewrite" : "Draft" }}</button>
				<button v-if="previous !== null" type="button" class="btn-ghost text-xs text-muted" @click="undo">Undo</button>
				<button type="button" class="btn-ghost ml-auto text-xs text-muted" @click="open = false">Close</button>
			</div>
			<p class="hint">A draft for you to edit. Nothing is sent until you send it.</p>
		</div>
	</div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"
import { call } from "../api"
import { run } from "../store"
import Icon from "./Icon.vue"

const props = defineProps({
	modelValue: { type: String, default: "" },
	kind: { type: String, default: "email" }, // email | text | note | document
	doctype: String,
	name: String,
	label: { type: String, default: "Draft with Claude" },
	align: { type: String, default: "left" },
})
const emit = defineEmits(["update:modelValue"])
const id = `ai-${Math.random().toString(36).slice(2, 8)}`
const open = ref(false)
const busy = ref(false)
const instruction = ref("")
const previous = ref(null)
const box = ref(null)
const quick = computed(() => (props.modelValue ? ["Shorter", "Warmer", "More formal", "Fix grammar"] : props.kind === "document" ? ["Fee agreement", "Records release authorization", "Conflict waiver"] : ["Confirm we received their inquiry", "Ask for missing details", "Follow up politely"]))
watch(open, async (v) => {
	if (v) {
		await nextTick()
		box.value?.focus()
	}
})
async function go(preset) {
	busy.value = true
	try {
		const r = await run(() => call("vouchstone_legalcrm.api.agent.draft", { kind: props.kind, instruction: preset || instruction.value, current: props.modelValue, reference_doctype: props.doctype, reference_name: props.name }))
		previous.value = props.modelValue
		emit("update:modelValue", r.text)
	} finally {
		busy.value = false
	}
}
function undo() {
	emit("update:modelValue", previous.value)
	previous.value = null
}
</script>
