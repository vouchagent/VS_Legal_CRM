<template>
	<Teleport to="body">
		<Transition name="fade">
			<div v-if="open" class="fixed inset-0 z-40 flex items-start justify-center bg-ink/40 p-4 pt-[6vh] backdrop-blur-sm" @mousedown.self="$emit('close')">
				<div ref="dialog" role="dialog" aria-modal="true" :aria-label="title" tabindex="-1" class="flex max-h-[85vh] w-full flex-col rounded-xl border border-line bg-surface shadow-2xl outline-none" :class="wide ? 'max-w-3xl' : 'max-w-lg'">
					<div class="panel-h">
						<h2 class="text-base font-semibold tracking-tight">{{ title }}</h2>
						<button class="btn-ghost h-8 w-8 justify-center px-0 text-muted" aria-label="Close" @click="$emit('close')"><Icon name="x" /></button>
					</div>
					<div class="min-h-0 overflow-y-auto p-4"><slot /></div>
					<div v-if="$slots.footer" class="flex justify-end gap-2 rounded-b-xl border-t border-line bg-bg/60 px-4 py-3"><slot name="footer" /></div>
				</div>
			</div>
		</Transition>
	</Teleport>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from "vue"
import Icon from "./Icon.vue"

const props = defineProps({ open: Boolean, title: String, wide: Boolean })
const emit = defineEmits(["close"])
const dialog = ref(null)
let opener = null

// Escape closes the dialog wherever focus is; focus moves in on open and back on close.
function onKey(e) {
	if (e.key === "Escape") {
		e.stopPropagation()
		emit("close")
	}
}
watch(
	() => props.open,
	async (isOpen) => {
		if (isOpen) {
			opener = document.activeElement
			window.addEventListener("keydown", onKey, true)
			await nextTick()
			const first = dialog.value?.querySelector("input, select, textarea")
			;(first || dialog.value)?.focus()
		} else {
			window.removeEventListener("keydown", onKey, true)
			opener?.focus?.()
		}
	},
)
onBeforeUnmount(() => window.removeEventListener("keydown", onKey, true))
</script>
