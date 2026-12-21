<template>
	<div class="flex items-center gap-2">
		<code class="flex-1 truncate rounded border border-line bg-bg px-2 py-1 text-xs">{{ text }}</code>
		<button type="button" class="btn px-2 py-1 text-xs" @click="copy">{{ done ? "Copied" : "Copy" }}</button>
	</div>
</template>

<script setup>
import { ref } from "vue"

const props = defineProps({ text: String })
const done = ref(false)
async function copy() {
	try {
		await navigator.clipboard.writeText(props.text)
		done.value = true
		setTimeout(() => (done.value = false), 1500)
	} catch (e) {
		/* clipboard can be blocked; the text is selectable */
	}
}
</script>
