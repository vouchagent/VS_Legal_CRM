<template>
	<div class="flex flex-col items-center gap-2 px-4 py-10 text-center text-sm text-muted">
		<span class="flex h-10 w-10 items-center justify-center rounded-xl bg-bg text-muted"><Icon :name="icon" :size="18" /></span>
		<div class="max-w-sm"><slot>Nothing here yet.</slot></div>
	</div>
</template>

<script setup>
import Icon from "./Icon.vue"

defineProps({ icon: { type: String, default: "inbox" } })
</script>
