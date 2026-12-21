<template>
	<header class="flex h-12 shrink-0 items-center gap-3 border-b border-line bg-surface px-4 lg:px-6">
		<RouterLink to="/inbox" class="font-semibold tracking-tight md:hidden">LegalCRM</RouterLink>
		<nav class="hidden min-w-0 items-center gap-1.5 text-sm md:flex" aria-label="Breadcrumb">
			<span class="text-muted">{{ here.group }}</span>
			<span class="text-muted/50">/</span>
			<RouterLink :to="here.to" class="font-medium hover:underline">{{ here.label }}</RouterLink>
			<template v-if="$route.params.name"><span class="text-muted/50">/</span><span class="truncate text-muted">{{ $route.params.name }}</span></template>
		</nav>
		<div class="ml-auto flex items-center gap-2">
			<button class="btn md:hidden" aria-label="Search" @click="store.paletteOpen = true"><Icon name="search" /></button>
			<RouterLink v-if="timers.running.length" to="/time" class="btn border-accent/40 bg-accent/10 font-mono tabular-nums text-accent" title="Running timer"><span class="h-1.5 w-1.5 animate-pulse rounded-full bg-accent"></span>{{ elapsed(timers.running[0]) }}</RouterLink>
			<button class="btn hidden w-8 justify-center px-0 xl:inline-flex" :class="store.railOpen ? 'bg-ink/[0.06]' : ''" :aria-pressed="store.railOpen" aria-label="My day" title="My day: timers, upcoming, recent" @click="toggleRail"><Icon name="panel" /></button>
			<button class="btn-primary" @click="store.newIntakeOpen = true"><Icon name="plus" />New intake</button>
		</div>
	</header>
</template>

<script setup>
import { computed } from "vue"
import { useRoute } from "vue-router"
import { store } from "../store"
import { elapsed, timers } from "../timers"
import Icon from "./Icon.vue"

const route = useRoute()
const MAP = {
	agent: ["Assistant", "Agent desk", "/agent"],
	inbox: ["Intake", "Lead inbox", "/inbox"],
	lead: ["Intake", "Lead inbox", "/inbox"],
	pipeline: ["Intake", "Pipeline", "/pipeline"],
	deal: ["Intake", "Pipeline", "/pipeline"],
	conversations: ["Intake", "Conversations", "/conversations"],
	workflows: ["Intake", "Workflows", "/workflows"],
	conflicts: ["Intake", "Conflict checks", "/conflicts"],
	matters: ["Work", "Matters", "/matters"],
	matter: ["Work", "Matters", "/matters"],
	documents: ["Work", "Documents", "/documents"],
	contacts: ["Work", "Contacts", "/contacts"],
	tasks: ["Work", "Tasks", "/tasks"],
	time: ["Work", "Time", "/time"],
	reports: ["Firm", "Reports", "/reports"],
	connectors: ["Firm", "Connectors", "/connectors"],
	settings: ["Firm", "Settings", "/settings"],
}
function toggleRail() {
	store.railOpen = !store.railOpen
	localStorage.setItem("vouchstone-legalcrm-rail", store.railOpen ? "1" : "0")
}
const here = computed(() => {
	const [group, label, to] = MAP[route.path.split("/")[1]] || MAP.inbox
	return { group, label, to }
})
</script>
