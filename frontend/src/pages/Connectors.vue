<template>
	<div class="page">
		<div class="mb-5 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Connectors</h1>
				<p class="text-sm text-muted">Connect the systems your firm already uses. Synced connectors keep matters, contacts, documents and signatures up to date; linked tools open from the matter page.</p>
			</div>
		</div>
		<div class="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
			<div v-for="k in stats" :key="k.label" class="stat">
				<span class="stat-icon" :class="k.tone"><Icon :name="k.icon" :size="18" /></span>
				<div>
					<div class="text-2xl font-semibold leading-none tabular-nums">{{ k.value }}</div>
					<div class="mt-1 text-xs text-muted">{{ k.label }}</div>
				</div>
			</div>
		</div>
		<div class="mb-4 flex flex-wrap items-center gap-2">
			<button class="chip" :class="{ 'chip-active': !category }" @click="category = ''">All</button>
			<button v-for="c in categories" :key="c" class="chip" :class="{ 'chip-active': category === c }" @click="category = c">{{ c }}</button>
			<label class="ml-2 flex items-center gap-2 text-sm text-muted"><input v-model="connectedOnly" type="checkbox" class="accent-[rgb(var(--accent))]" /> Connected only</label>
			<div class="relative ml-auto w-72 max-w-full">
				<span class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted"><Icon name="search" :size="14" /></span>
				<input v-model="search" class="input pl-8" placeholder="Search connectors" aria-label="Search connectors" />
			</div>
		</div>
		<div v-if="loading" class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
			<div v-for="i in 6" :key="i" class="panel p-4"><div class="skeleton h-10 w-10 rounded-lg"></div><div class="skeleton mt-3 h-4 w-32"></div><div class="skeleton mt-2 h-3 w-48"></div></div>
		</div>
		<template v-else>
			<section v-for="tier in tiers" :key="tier.id" class="mb-7">
				<div class="mb-3 flex items-baseline gap-2">
					<h2 class="text-sm font-semibold tracking-tight">{{ tier.title }}</h2>
					<span class="text-xs text-muted">{{ tier.help }} · {{ tier.items.length }}</span>
				</div>
				<div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
					<article v-for="c in tier.items" :key="c.key" class="panel flex flex-col p-4 transition-shadow hover:shadow-md" :class="isConnected(c) ? 'ring-1 ring-accent/40' : ''">
						<div class="flex items-start gap-3">
							<span class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl text-base font-bold text-white shadow-sm" :style="{ background: tile(c.key) }" aria-hidden="true">{{ initials(c.name) }}</span>
							<div class="min-w-0 flex-1">
								<div class="flex items-center gap-2">
									<h3 class="truncate text-sm font-semibold">{{ c.name }}</h3>
									<Badge v-if="c.accounts.length" :label="c.accounts[0].status" />
								</div>
								<Tag :label="c.category" class="mt-1" />
							</div>
						</div>
						<div class="mt-3 rounded-md px-2 py-1 text-xs font-medium" :class="isConnected(c) ? 'bg-good/10 text-good' : c.accounts.length ? 'bg-warn/10 text-warn' : STRIP[c.tier]">{{ isConnected(c) ? `Connected${c.accounts[0].connected_as ? " as " + c.accounts[0].connected_as : ""}${c.accounts[0].last_sync ? " · synced " + ago(c.accounts[0].last_sync) : ""}` : c.accounts.length ? "Set up, not connected yet" : c.tier === 1 ? "Two-way sync" : "Opens from a matter" }}</div>
						<p class="mt-2.5 text-xs leading-relaxed text-muted">{{ summary(c) }}</p>
						<div v-if="c.verification === 'partner'" class="mt-2 inline-flex items-center gap-1.5 self-start rounded-full bg-warn/10 px-2 py-0.5 text-xs font-medium text-warn" title="This vendor grants API access through its partner or customer program">
							<Icon name="alert" :size="12" />Needs vendor approval
						</div>
						<div class="mt-auto flex flex-wrap items-center gap-2 pt-4">
							<RouterLink v-for="a in c.accounts" :key="a.name" :to="`/connectors/${a.name}`" class="btn">{{ a.account_label }}</RouterLink>
							<button v-if="store.boot.is_manager" :class="c.accounts.length ? 'btn-ghost text-muted' : tier.id === 1 ? 'btn-primary' : 'btn'" :disabled="adding === c.key" @click="add(c)">
								<Icon name="plus" :size="14" />{{ c.accounts.length ? "Add another" : tier.id === 1 ? "Connect" : "Add link" }}
							</button>
							<a v-if="c.docs_url" :href="c.docs_url" target="_blank" rel="noopener" class="ml-auto text-xs text-muted hover:text-accent hover:underline">Docs</a>
						</div>
					</article>
				</div>
			</section>
			<Empty v-if="!tiers.length" icon="plug">No connectors match. Clear the search or the filters to see all {{ catalog.length }}.</Empty>
		</template>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { useRoute, useRouter } from "vue-router"
import { call } from "../api"
import Badge from "../components/Badge.vue"
import Empty from "../components/Empty.vue"
import Icon from "../components/Icon.vue"
import Tag from "../components/Tag.vue"
import { tile } from "../colors"
import { ago, initials } from "../format"
import { run, store, toast } from "../store"

const router = useRouter()
const route = useRoute()
const catalog = ref([])
const loading = ref(true)
const search = ref("")
const category = ref("")
const connectedOnly = ref(false)
const adding = ref("")

const TIERS = [
	{ id: 1, title: "Synced", help: "Two-way sync, webhooks and write-back" },
	{ id: 2, title: "Linked tools", help: "Open from the matter page" },
	{ id: 3, title: "Legal AI and research", help: "Deep links from the matter page" },
]
const CAPABILITY_TEXT = { contacts: "contacts", matters: "matters", push: "write-back", webhooks: "live updates", signature: "e-signature", documents: "documents", court: "court dockets", link: "quick link" }
const STRIP = { 1: "bg-sky-100 text-sky-800 dark:bg-sky-400/15 dark:text-sky-300", 2: "bg-amber-100 text-amber-900 dark:bg-amber-400/15 dark:text-amber-300", 3: "bg-violet-100 text-violet-800 dark:bg-violet-400/15 dark:text-violet-300" }
const TONES = ["bg-emerald-100 text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-300", "bg-sky-100 text-sky-800 dark:bg-sky-400/15 dark:text-sky-300", "bg-violet-100 text-violet-800 dark:bg-violet-400/15 dark:text-violet-300", "bg-amber-100 text-amber-800 dark:bg-amber-400/15 dark:text-amber-300", "bg-rose-100 text-rose-800 dark:bg-rose-400/15 dark:text-rose-300"]

const isConnected = (c) => c.accounts.some((a) => a.status === "Connected")
const categories = computed(() => [...new Set(catalog.value.map((c) => c.category))].sort())
const tone = (c) => TONES[Math.max(0, categories.value.indexOf(c.category)) % TONES.length]
function summary(c) {
	if (c.summary) return c.summary + (c.tier === 1 ? "" : " Opens from a matter in one click.")
	const caps = c.capabilities.map((k) => CAPABILITY_TEXT[k] || k).filter((v, i, all) => all.indexOf(v) === i)
	if (c.tier !== 1) return "Opens the matching workspace from a matter in one click."
	return `Syncs ${caps.join(", ")}. Sign-in: ${c.auth_type}.`
}
const visible = computed(() => {
	const q = search.value.trim().toLowerCase()
	return catalog.value.filter((c) => (!category.value || c.category === category.value) && (!connectedOnly.value || isConnected(c)) && (!q || `${c.name} ${c.category}`.toLowerCase().includes(q)))
})
const tiers = computed(() => TIERS.map((t) => ({ ...t, items: visible.value.filter((c) => c.tier === t.id) })).filter((t) => t.items.length))
const stats = computed(() => {
	const accounts = catalog.value.flatMap((c) => c.accounts)
	const errors = accounts.filter((a) => ["Error", "Failed"].includes(a.status)).length
	return [
		{ label: "Connected accounts", value: accounts.filter((a) => a.status === "Connected").length, icon: "check" },
		{ label: "Set up, not connected yet", value: accounts.filter((a) => a.status !== "Connected" && !["Error", "Failed"].includes(a.status)).length, icon: "clock" },
		{ label: "Need attention", value: errors, icon: "alert", tone: errors ? "!bg-bad/10 !text-bad" : "" },
		{ label: "Available connectors", value: catalog.value.length, icon: "plug" },
	]
})
async function add(c) {
	adding.value = c.key
	try {
		const acct = await run(() => call("vouchstone_legalcrm.api.connectors.create_account", { connector: c.key }))
		router.push(`/connectors/${acct.name}`)
	} finally {
		adding.value = ""
	}
}
onMounted(async () => {
	if (route.query.connected) toast(`Connected ${route.query.connected}`, "good")
	if (route.query.error) toast(route.query.error, "error")
	catalog.value = await call("vouchstone_legalcrm.api.connectors.catalog", {}, { get: true }).finally(() => (loading.value = false))
})
</script>
