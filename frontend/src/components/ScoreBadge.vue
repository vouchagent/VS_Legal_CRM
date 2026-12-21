<template>
	<span v-if="grade" class="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium" :class="tone"><span class="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true"></span>{{ grade }}</span>
</template>

<script setup>
import { computed } from "vue"

const props = defineProps({ grade: String })
const tone = computed(() => ({ Hot: "bg-bad/10 text-bad", Warm: "bg-warn/10 text-warn", Cold: "bg-bg text-muted" })[props.grade] || "bg-bg text-muted")
</script>
