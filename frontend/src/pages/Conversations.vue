<template>
	<div class="page !max-w-5xl">
		<div class="mb-4 flex flex-wrap items-end justify-between gap-3">
			<div><h1 class="page-title">Conversations</h1><p class="text-sm text-muted">Every text and call thread in one place. Answer the ones waiting on you first.</p></div>
			<div class="flex rounded-lg bg-bg p-0.5 text-xs font-medium" role="group" aria-label="Filter">
				<button v-for="f in FILTERS" :key="f.id" class="h-7 rounded-md px-3 transition-colors" :class="filter === f.id ? 'grad text-white shadow' : 'text-muted hover:text-fg'" @click="filter = f.id">{{ f.label }}<span class="ml-1.5 tabular-nums opacity-80">{{ f.count() }}</span></button>
			</div>
		</div>
		<div class="panel">
			<component :is="c.name ? 'RouterLink' : 'div'" v-for="c in pager.items.value" :key="(c.name || c.number) + c.at" :to="c.name ? `${recordRoute(c.doctype, c.name)}?tab=messages` : undefined" class="flex items-center gap-3.5 border-b border-line px-4 py-3 transition-colors last:border-0 hover:bg-bg">
				<span class="relative shrink-0">
					<Avatar :name="c.title" size="lg" />
					<span class="absolute -bottom-0.5 -right-0.5 flex h-5 w-5 items-center justify-center rounded-full border-2 border-surface text-white" :class="c.channel === 'Call' ? 'bg-emerald-500' : 'bg-blue-500'"><Icon :name="c.channel === 'Call' ? 'phone' : 'message'" :size="10" /></span>
				</span>
				<span class="min-w-0 flex-1">
					<span class="block truncate text-sm font-semibold">{{ c.title }}<span v-if="c.count > 1" class="ml-2 rounded-full bg-accent/10 px-1.5 text-xs font-medium text-accent">{{ c.count }}</span></span>
					<span class="block truncate text-sm text-muted">{{ fmtDateTime(c.at) }} · {{ c.direction === "Outbound" ? "You: " : "" }}{{ c.preview }}</span>
				</span>
				<span class="inline-flex shrink-0 items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium" :class="c.needs_reply ? 'bg-rose-100 text-rose-800 dark:bg-rose-400/15 dark:text-rose-300' : 'bg-green-100 text-green-800 dark:bg-green-400/15 dark:text-green-300'"><span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ c.needs_reply ? "Needs reply" : "Replied" }}</span>
				<span class="hidden w-44 shrink-0 justify-end sm:flex">
					<span v-if="c.name" class="grad inline-flex max-w-full items-center gap-1.5 rounded-full py-0.5 pl-0.5 pr-3 text-xs font-medium text-white"><Avatar :name="c.title" size="sm" /><span class="truncate">{{ c.doctype === "CRM Deal" ? "Deal" : "Lead" }} · {{ c.title }}</span></span>
					<span v-else class="text-xs text-muted">Not linked</span>
				</span>
			</component>
			<Empty v-if="loaded && !shown.length" icon="message">{{ rows.length ? "Nothing waiting on you." : "No texts or calls yet. They appear here once your Twilio number is connected, or when you log a call." }}</Empty>
		</div>
		<Pager :pager="pager" :sizes="[15, 30, 60]" />
	</div>
</template>

<script setup>
import Pager from "../components/Pager.vue"
import { usePager } from "../pager"
import { computed, onMounted, ref } from "vue"
import { call } from "../api"
import Avatar from "../components/Avatar.vue"
import Empty from "../components/Empty.vue"
import Icon from "../components/Icon.vue"
import { fmtDateTime } from "../format"
import { recordRoute } from "../timers"

const rows = ref([])
const loaded = ref(false)
const filter = ref("all")
const FILTERS = [
	{ id: "all", label: "All", count: () => rows.value.length },
	{ id: "waiting", label: "Needs reply", count: () => rows.value.filter((c) => c.needs_reply).length },
	{ id: "replied", label: "Replied", count: () => rows.value.filter((c) => !c.needs_reply).length },
]
const shown = computed(() => rows.value.filter((c) => filter.value === "all" || (filter.value === "waiting") === c.needs_reply))
const pager = usePager(shown, 15)
onMounted(async () => {
	rows.value = await call("vouchstone_legalcrm.api.messaging.conversations", {}, { get: true }).finally(() => (loaded.value = true))
})
</script>
