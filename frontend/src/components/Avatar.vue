<template>
	<span class="inline-flex shrink-0 items-center justify-center rounded-full font-semibold" :class="[tone, size === 'sm' ? 'h-6 w-6 text-xs' : size === 'lg' ? 'grad-ring h-12 w-12 text-base' : 'h-8 w-8 text-xs']" aria-hidden="true">{{ initials(name) }}</span>
</template>

<script setup>
import { computed } from "vue"
import { initials } from "../format"

const props = defineProps({ name: String, size: String })
// Soft background + saturated text pairs; picked from the name so a person keeps their colour.
const TONES = [
	"bg-emerald-100 text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-300",
	"bg-sky-100 text-sky-800 dark:bg-sky-400/15 dark:text-sky-300",
	"bg-violet-100 text-violet-800 dark:bg-violet-400/15 dark:text-violet-300",
	"bg-amber-100 text-amber-800 dark:bg-amber-400/15 dark:text-amber-300",
	"bg-rose-100 text-rose-800 dark:bg-rose-400/15 dark:text-rose-300",
	"bg-teal-100 text-teal-800 dark:bg-teal-400/15 dark:text-teal-300",
]
const tone = computed(() => {
	let h = 0
	for (const ch of props.name || "") h = (h * 31 + ch.charCodeAt(0)) >>> 0
	return TONES[h % TONES.length]
})
</script>
