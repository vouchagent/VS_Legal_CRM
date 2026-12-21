<template>
	<ul class="space-y-2" :aria-label="label">
		<li v-for="row in rows" :key="row.label" class="text-sm">
			<div class="mb-1 flex justify-between gap-2"><span class="font-medium">{{ row.label || "Unknown" }}</span><span class="tabular-nums text-muted">{{ row.display ?? row.value }}</span></div>
			<div class="h-2 rounded-full bg-bg"><div class="h-2 rounded-full bg-accent" :style="{ width: `${max ? (100 * row.value) / max : 0}%` }"></div></div>
		</li>
		<li v-if="!rows.length" class="text-sm text-muted">No data in this period.</li>
	</ul>
</template>

<script setup>
import { computed } from "vue"

const props = defineProps({ rows: Array, label: String })
const max = computed(() => Math.max(0, ...props.rows.map((r) => r.value)))
</script>
