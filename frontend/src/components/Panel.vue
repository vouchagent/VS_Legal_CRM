<template>
	<section class="panel">
		<div class="panel-h">
			<h2 class="panel-t">{{ title }}</h2>
			<div class="flex items-center gap-2"><slot name="actions" /></div>
		</div>
		<div :class="flush ? '' : 'p-4'"><slot /></div>
	</section>
</template>

<script setup>
defineProps({ title: String, flush: Boolean })
</script>
