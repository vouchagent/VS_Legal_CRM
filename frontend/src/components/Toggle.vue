<template>
	<label class="flex cursor-pointer items-center gap-3 text-sm">
		<button type="button" role="switch" :aria-checked="modelValue" :aria-label="label" class="relative h-5 w-9 shrink-0 rounded-full transition-colors" :class="modelValue ? 'bg-accent' : 'bg-line'" @click="$emit('update:modelValue', !modelValue)">
			<span class="absolute left-0.5 top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform" :class="modelValue ? 'translate-x-4' : ''"></span>
		</button>
		<span @click="$emit('update:modelValue', !modelValue)">{{ label }}</span>
	</label>
</template>

<script setup>
defineProps({ modelValue: Boolean, label: String })
defineEmits(["update:modelValue"])
</script>
