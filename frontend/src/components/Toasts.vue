<template>
	<div class="pointer-events-none fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2" aria-live="polite">
		<TransitionGroup name="fade">
			<div v-for="t in store.toasts" :key="t.id" class="pointer-events-auto flex items-start gap-2.5 rounded-lg border border-line bg-surface px-4 py-3 text-sm shadow-lg">
				<span class="mt-0.5" :class="t.kind === 'error' ? 'text-bad' : t.kind === 'good' ? 'text-good' : 'text-muted'"><Icon :name="t.kind === 'error' ? 'alert' : 'check'" /></span>
				<span>{{ t.message }}</span>
			</div>
		</TransitionGroup>
	</div>
</template>

<script setup>
import { store } from "../store"
import Icon from "./Icon.vue"
</script>
