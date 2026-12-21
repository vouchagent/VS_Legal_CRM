<template>
	<span class="inline-flex max-w-full items-center gap-1 truncate rounded-md px-1.5 py-0.5 text-xs font-medium" :class="tone(label, color)"><slot>{{ label }}</slot></span>
</template>

<script setup>
import { tone } from "../colors"

defineProps({ label: String, color: String })
</script>
