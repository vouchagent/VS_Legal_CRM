<template>
	<div class="relative shrink-0" :style="{ width: size + 'px', height: size + 'px' }" role="img" :aria-label="`Lead score ${score ?? 'not set'} out of 100`">
		<svg :width="size" :height="size" :viewBox="`0 0 ${size} ${size}`" class="-rotate-90">
			<circle :cx="size / 2" :cy="size / 2" :r="r" fill="none" class="stroke-line/70" :stroke-width="stroke" />
			<circle :cx="size / 2" :cy="size / 2" :r="r" fill="none" :class="tone" :stroke-width="stroke" stroke-linecap="round" :stroke-dasharray="c" :stroke-dashoffset="c - (c * Math.min(100, score || 0)) / 100" style="transition: stroke-dashoffset 0.6s cubic-bezier(0.2, 0.8, 0.2, 1)" />
		</svg>
		<div class="absolute inset-0 flex items-center justify-center font-semibold tabular-nums tracking-tight" :style="{ fontSize: size * 0.34 + 'px' }">{{ score ?? "–" }}</div>
	</div>
</template>

<script setup>
import { computed } from "vue"

const props = defineProps({ score: Number, grade: String, size: { type: Number, default: 72 } })
const stroke = computed(() => Math.max(3, props.size / 11))
const r = computed(() => (props.size - stroke.value) / 2)
const c = computed(() => 2 * Math.PI * r.value)
const tone = computed(() => ({ Hot: "stroke-bad", Warm: "stroke-warn" })[props.grade] || "stroke-muted/60")
</script>
