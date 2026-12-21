<template>
	<ol class="flex w-full overflow-hidden rounded-lg" aria-label="Stage">
		<li v-for="(s, i) in stages" :key="s" class="min-w-0 flex-1" :class="i ? '-ml-2' : ''">
			<button
				class="step flex h-8 w-full items-center justify-center gap-1.5 px-5 text-xs transition-colors"
				:class="[i === index ? 'grad font-semibold text-white' : i < index ? 'bg-accent/20 font-medium text-accent' : 'bg-ink/[0.06] text-muted', i === 0 ? 'step-first' : '', i === stages.length - 1 ? 'step-last' : '', clickable && i !== index ? 'hover:brightness-95' : '']"
				:aria-current="i === index ? 'step' : undefined"
				:disabled="!clickable"
				:title="s"
				@click="$emit('select', s)"
			>
				<Icon v-if="i < index" name="check" :size="13" /><span class="truncate">{{ s }}</span>
			</button>
		</li>
	</ol>
</template>

<script setup>
import { computed } from "vue"
import Icon from "./Icon.vue"

const props = defineProps({ stages: Array, current: String, clickable: Boolean })
defineEmits(["select"])
const index = computed(() => props.stages.indexOf(props.current))
</script>

<style scoped>
.step { clip-path: polygon(0 0, calc(100% - 10px) 0, 100% 50%, calc(100% - 10px) 100%, 0 100%, 10px 50%); }
.step-first { clip-path: polygon(0 0, calc(100% - 10px) 0, 100% 50%, calc(100% - 10px) 100%, 0 100%); }
.step-last { clip-path: polygon(0 0, 100% 0, 100% 100%, 0 100%, 10px 50%); }
</style>
