<template>
	<nav v-if="pager.total.value > Math.min(...sizes)" class="mt-3 flex flex-wrap items-center gap-3 text-sm text-muted" aria-label="Pages">
		<span class="tabular-nums">{{ from }}–{{ to }} of {{ pager.total.value }}</span>
		<label class="flex items-center gap-1.5">Show<select v-model.number="pager.per.value" class="input !h-7 !w-auto !py-0" aria-label="Per page"><option v-for="n in sizes" :key="n" :value="n">{{ n }}</option></select></label>
		<div class="ml-auto flex items-center gap-1">
			<button class="btn h-7 px-2" :disabled="pager.page.value === 1" @click="go(pager.page.value - 1)">Previous</button>
			<template v-for="(n, i) in numbers" :key="i">
				<span v-if="n === 0" class="px-1">…</span>
				<button v-else class="h-7 min-w-7 rounded-lg px-2 text-xs font-medium tabular-nums transition-colors" :class="n === pager.page.value ? 'grad text-white' : 'hover:bg-ink/[0.06] hover:text-fg'" :aria-current="n === pager.page.value ? 'page' : undefined" @click="go(n)">{{ n }}</button>
			</template>
			<button class="btn h-7 px-2" :disabled="pager.page.value === pager.pages.value" @click="go(pager.page.value + 1)">Next</button>
		</div>
	</nav>
</template>

<script setup>
import { computed } from "vue"

const props = defineProps({ pager: Object, sizes: { type: Array, default: () => [10, 25, 50] } })
const from = computed(() => (props.pager.page.value - 1) * props.pager.per.value + 1)
const to = computed(() => Math.min(props.pager.total.value, props.pager.page.value * props.pager.per.value))
// 1 … 4 5 6 … 12
const numbers = computed(() => {
	const last = props.pager.pages.value
	const here = props.pager.page.value
	const keep = [...new Set([1, last, here - 1, here, here + 1])].filter((n) => n >= 1 && n <= last).sort((a, b) => a - b)
	const out = []
	for (const n of keep) {
		if (out.length && n - out[out.length - 1] > 1) out.push(0)
		out.push(n)
	}
	return out
})
function go(n) {
	props.pager.page.value = n
	document.querySelector("main")?.scrollTo({ top: 0, behavior: "smooth" })
}
</script>
