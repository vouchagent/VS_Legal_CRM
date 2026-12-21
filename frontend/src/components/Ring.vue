<template>
	<div class="flex flex-col items-center gap-1.5">
		<div class="relative" :style="{ width: size + 'px', height: size + 'px' }">
			<svg :width="size" :height="size" viewBox="0 0 36 36" class="-rotate-90" aria-hidden="true">
				<circle cx="18" cy="18" r="15" fill="none" stroke-width="4" :stroke="color" opacity="0.16" />
				<circle cx="18" cy="18" r="15" fill="none" stroke-width="4" stroke-linecap="round" :stroke="color" :stroke-dasharray="`${(pct / 100) * 94.25} 94.25`" />
			</svg>
			<span class="absolute inset-0 flex items-center justify-center text-base font-semibold tabular-nums">{{ value }}</span>
		</div>
		<div class="text-xs text-muted">{{ label }}</div>
	</div>
</template>

<script setup>
import { computed } from "vue"

const props = defineProps({ value: Number, total: Number, label: String, color: { type: String, default: "#7c5cf0" }, size: { type: Number, default: 64 } })
const pct = computed(() => (props.total ? Math.round((props.value / props.total) * 100) : 0))
</script>
