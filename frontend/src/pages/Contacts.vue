<template>
	<div class="page">
		<div class="mb-4 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Contacts</h1>
				<p class="text-sm text-muted">Clients, counsel and other parties, including those synced from connected systems.</p>
			</div>
			<div class="flex items-center gap-2">
				<div class="relative w-64 max-w-full">
					<span class="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted"><Icon name="search" :size="14" /></span>
					<input v-model="search" class="input pl-8" placeholder="Name, email, company or phone" aria-label="Search contacts" />
				</div>
				<div class="flex rounded-lg border border-line p-0.5" role="group" aria-label="View">
					<button class="flex h-7 w-7 items-center justify-center rounded-md" :class="view === 'cards' ? 'bg-ink/[0.08] text-fg' : 'text-muted'" aria-label="Cards" title="Cards" @click="view = 'cards'"><Icon name="grid" :size="14" /></button>
					<button class="flex h-7 w-7 items-center justify-center rounded-md" :class="view === 'list' ? 'bg-ink/[0.08] text-fg' : 'text-muted'" aria-label="List" title="List" @click="view = 'list'"><Icon name="list" :size="14" /></button>
				</div>
				<button class="btn-primary" @click="edit()"><Icon name="plus" />New contact</button>
			</div>
		</div>
		<div class="mb-4 flex flex-wrap gap-1" role="group" aria-label="Filter by first letter">
			<button v-for="l in LETTERS" :key="l" class="h-7 min-w-7 rounded-full px-2 text-xs font-medium transition-colors" :class="letter === l ? 'bg-ink text-surface' : 'text-muted hover:bg-ink/[0.06] hover:text-fg'" @click="letter = l">{{ l || "All" }}</button>
		</div>
		<div v-if="view === 'cards'" class="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
			<article v-for="c in pager.items.value" :key="c.name" class="panel group relative flex gap-3.5 overflow-hidden p-4 transition-shadow hover:shadow-md">
				<span class="absolute inset-y-0 left-0 w-1" :style="{ background: `linear-gradient(180deg, ${bar(c)}, #7c5cf0)` }" aria-hidden="true"></span>
				<img v-if="c.image" :src="c.image" alt="" class="h-12 w-12 shrink-0 rounded-full object-cover" />
				<Avatar v-else :name="c.full_name || c.name" size="lg" />
				<div class="min-w-0 flex-1">
					<div class="flex items-start gap-2">
						<h2 class="min-w-0 flex-1 truncate text-sm font-semibold">{{ c.full_name || c.name }}</h2>
						<button class="btn-ghost -mr-1.5 -mt-1 h-7 w-7 justify-center px-0 opacity-0 transition-opacity focus:opacity-100 group-hover:opacity-100" :aria-label="`Edit ${c.full_name}`" @click="edit(c)"><Icon name="edit" :size="14" /></button>
					</div>
					<div v-if="c.company_name" class="truncate text-xs text-muted">{{ c.company_name }}</div>
					<div class="mt-2 space-y-1 text-sm">
						<a v-if="c.email_id" :href="`mailto:${c.email_id}`" class="flex items-center gap-2 text-accent hover:underline"><Icon name="mail" :size="13" class="text-muted" /><span class="truncate">{{ c.email_id }}</span></a>
						<a v-if="c.mobile_no || c.phone" :href="`tel:${c.mobile_no || c.phone}`" class="flex items-center gap-2 hover:underline"><Icon name="phone" :size="13" class="text-muted" />{{ c.mobile_no || c.phone }}</a>
						<div v-if="!c.email_id && !c.mobile_no && !c.phone" class="text-xs text-muted">No contact details yet</div>
					</div>
					<Tag v-if="c.vl_party_role" :label="c.vl_party_role" class="mt-2.5" />
				</div>
			</article>
		</div>
		<div v-else class="panel overflow-x-auto">
			<table class="w-full">
				<thead><tr><th class="th">Name</th><th class="th">Email</th><th class="th">Phone</th><th class="th">Company</th><th class="th">Role</th></tr></thead>
				<tbody>
					<tr v-for="c in pager.items.value" :key="c.name" class="table-row cursor-pointer" @click="edit(c)">
						<td class="td"><div class="flex items-center gap-3"><Avatar :name="c.full_name || c.name" /><span class="font-medium">{{ c.full_name || c.name }}</span></div></td>
						<td class="td">{{ c.email_id || "—" }}</td>
						<td class="td">{{ c.mobile_no || c.phone || "—" }}</td>
						<td class="td">{{ c.company_name || "—" }}</td>
						<td class="td"><Tag v-if="c.vl_party_role" :label="c.vl_party_role" /><span v-else>—</span></td>
					</tr>
				</tbody>
			</table>
		</div>
		<div v-if="loaded && !rows.length" class="panel mt-3"><Empty icon="users">No contacts {{ letter ? `starting with ${letter}` : search ? "match that search" : "yet" }}.</Empty></div>

		<Pager :pager="pager" :sizes="[12, 24, 48]" />

		<Modal :open="!!form" :title="form?.name ? 'Edit contact' : 'New contact'" @close="form = null">
			<form v-if="form" id="contact-form" class="grid gap-3 sm:grid-cols-2" @submit.prevent="save">
				<div><label class="label" for="c-fn">First name</label><input id="c-fn" v-model="form.first_name" class="input" required /></div>
				<div><label class="label" for="c-ln">Last name</label><input id="c-ln" v-model="form.last_name" class="input" /></div>
				<div><label class="label" for="c-em">Email</label><input id="c-em" v-model="form.email" type="email" class="input" /></div>
				<div><label class="label" for="c-ph">Phone</label><input id="c-ph" v-model="form.phone" class="input" /></div>
				<div><label class="label" for="c-co">Company</label><input id="c-co" v-model="form.company_name" class="input" /></div>
				<div><label class="label" for="c-ro">Role</label><select id="c-ro" v-model="form.role" class="input"><option value="">None</option><option v-for="r in ROLES" :key="r">{{ r }}</option></select></div>
			</form>
			<template #footer><button class="btn" @click="form = null">Cancel</button><button class="btn-primary" form="contact-form" :disabled="saving">Save</button></template>
		</Modal>
	</div>
</template>

<script setup>
import Pager from "../components/Pager.vue"
import { usePager } from "../pager"
import { onMounted, ref, watch } from "vue"
import { useRoute } from "vue-router"
import { call } from "../api"
import Avatar from "../components/Avatar.vue"
import Empty from "../components/Empty.vue"
import Icon from "../components/Icon.vue"
import Modal from "../components/Modal.vue"
import Tag from "../components/Tag.vue"
import { hash } from "../colors"
import { run } from "../store"

const LETTERS = ["", ..."ABCDEFGHIJKLMNOPQRSTUVWXYZ", "0-9"]
const ROLES = ["Client", "Prospective client", "Adverse party", "Opposing counsel", "Co-counsel", "Witness", "Expert", "Related party"]
const BARS = ["#10b981", "#0ea5e9", "#8b5cf6", "#f59e0b", "#f43f5e", "#14b8a6"]
const bar = (c) => BARS[hash(c.vl_party_role || c.company_name || c.full_name) % BARS.length]
const rows = ref([])
const pager = usePager(rows, 12)
const search = ref(String(useRoute().query.q || ""))
const letter = ref("")
const view = ref(localStorage.getItem("vouchstone-contacts-view") || "cards")
const loaded = ref(false)
const form = ref(null)
const saving = ref(false)
let t
async function load() {
	rows.value = await call("vouchstone_legalcrm.api.workday.contacts", { search: search.value || undefined, letter: letter.value || undefined }, { get: true })
	loaded.value = true
}
function edit(c) {
	form.value = c ? { name: c.name, first_name: c.first_name || c.full_name, last_name: c.last_name || "", email: c.email_id || "", phone: c.mobile_no || c.phone || "", company_name: c.company_name || "", role: c.vl_party_role || "" } : { first_name: "", last_name: "", email: "", phone: "", company_name: "", role: "" }
}
async function save() {
	saving.value = true
	try {
		await run(() => call("vouchstone_legalcrm.api.workday.save_contact", form.value), "Contact saved")
		form.value = null
		load()
	} finally {
		saving.value = false
	}
}
watch(search, () => {
	clearTimeout(t)
	t = setTimeout(load, 200)
})
watch(letter, load)
watch([letter, search], () => (pager.page.value = 1))
watch(view, (v) => localStorage.setItem("vouchstone-contacts-view", v))
onMounted(load)
</script>
