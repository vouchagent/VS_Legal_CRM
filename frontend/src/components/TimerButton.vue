<template>
	<button v-if="mine" class="btn border-accent/40 bg-accent/10 font-mono tabular-nums text-accent" title="Stop and log this time" @click="stopTimer(mine.name)"><Icon name="stop" :size="13" />{{ elapsed(mine) }}</button>
	<button v-else class="btn" @click="startTimer(doctype, name)"><Icon name="play" :size="13" />Start timer</button>
</template>

<script setup>
import { computed } from "vue"
import { elapsed, startTimer, stopTimer, timers } from "../timers"
import Icon from "./Icon.vue"

const props = defineProps({ doctype: String, name: String })
const mine = computed(() => timers.running.find((t) => t.reference_doctype === props.doctype && t.reference_name === props.name))
</script>
