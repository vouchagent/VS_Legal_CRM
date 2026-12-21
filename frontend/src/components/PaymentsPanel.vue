<template>
	<div>
		<ul v-if="p?.items.length" class="mb-4 divide-y divide-line rounded-xl border border-line">
			<li v-for="x in p.items" :key="x.name" class="flex flex-wrap items-center gap-x-3 gap-y-1 px-3.5 py-2.5 text-sm">
				<div class="min-w-[12rem] flex-1">
					<div class="font-medium">{{ fmtMoney2(x.amount) }} <span class="font-normal text-muted">· {{ x.purpose }}</span> <Tag v-if="x.trust" label="Trust" /></div>
					<div class="text-xs text-muted">{{ x.status === "Paid" ? `Paid ${fmtDateTime(x.paid_on)} by ${(x.method || "").toLowerCase()}` : `Requested ${fmtDateTime(x.requested_on)}` }}</div>
					<div v-if="x.payer_email" class="truncate text-xs text-muted">{{ x.payer_email }}</div>
				</div>
				<Badge :label="x.status" :kind="x.status === 'Requested' ? 'Pending' : x.status === 'Cancelled' ? 'neutral' : 'Paid'" />
				<template v-if="x.status === 'Requested'">
					<button class="btn-ghost text-xs" @click="copy(x.url)"><Icon name="copy" :size="14" />Copy link</button>
					<select class="input !w-auto !py-1 text-xs" aria-label="Record as paid" @change="markPaid(x, $event)"><option value="">Record as paid…</option><option>Check</option><option>Wire</option><option>Cash</option><option>Other</option></select>
					<button class="btn-ghost text-xs" @click="cancel(x)">Cancel</button>
				</template>
			</li>
		</ul>
		<Empty v-else-if="p && !open" icon="card">No payments requested yet.</Empty>
		<button v-if="!open" class="btn" @click="open = true"><Icon name="plus" />Request a payment</button>
		<form v-else class="grid gap-3 rounded-xl border border-line p-4 sm:grid-cols-2" @submit.prevent="request">
			<div><label class="label" :for="id + 'p'">For</label><select :id="id + 'p'" v-model="f.purpose" class="input"><option>Retainer</option><option>Consultation fee</option><option>Other</option></select></div>
			<div><label class="label" :for="id + 'a'">Amount ($)</label><input :id="id + 'a'" v-model.number="f.amount" type="number" min="1" step="0.01" class="input" required /></div>
			<div class="sm:col-span-2"><label class="label" :for="id + 'e'">Send the link to</label><input :id="id + 'e'" v-model="f.payer_email" type="email" class="input" placeholder="Client's email" /></div>
			<div class="sm:col-span-2"><label class="label" :for="id + 'n'">Note to the client (optional)</label><input :id="id + 'n'" v-model="f.note" class="input" maxlength="300" /></div>
			<label class="flex items-start gap-2 text-sm sm:col-span-2"><input v-model="f.trust" type="checkbox" class="mt-0.5" /><span>These are client funds (advance fees or costs) that belong in the trust account<span class="block text-xs text-muted">Card fees must not come out of client funds. Check that your card account pays out to the right bank account under your bar's rules.</span></span></label>
			<p class="text-xs text-muted sm:col-span-2">{{ p?.card ? "The client can pay by card on a secure page, or follow your check and wire instructions." : "Card payment is not connected, so the client will see your check and wire instructions. Add Stripe in Settings to take cards." }}</p>
			<div class="flex gap-2 sm:col-span-2"><button class="btn-primary" :disabled="busy">Send request</button><button type="button" class="btn" @click="open = false">Cancel</button></div>
		</form>
	</div>
</template>

<script setup>
import { onMounted, ref } from "vue"
import { call } from "../api"
import { fmtDateTime } from "../format"
import { run, toast } from "../store"
import Tag from "./Tag.vue"
import Badge from "./Badge.vue"
import Empty from "./Empty.vue"
import Icon from "./Icon.vue"

const props = defineProps({ doctype: String, name: String, email: String })
const emit = defineEmits(["changed"])
const P = (n) => `vouchstone_legalcrm.api.payments.${n}`
const id = `pay-${Math.random().toString(36).slice(2, 7)}-`
const p = ref(null)
const open = ref(false)
const busy = ref(false)
const blank = () => ({ purpose: "Retainer", amount: null, payer_email: props.email || "", note: "", trust: false })
const f = ref(blank())
const fmtMoney2 = (n) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(n || 0)
async function request() {
	busy.value = true
	try {
		p.value = await run(() => call(P("request"), { doctype: props.doctype, name: props.name, ...f.value, trust: f.value.trust ? 1 : 0 }), f.value.payer_email ? `Request sent to ${f.value.payer_email}` : "Request created")
		f.value = blank()
		open.value = false
		emit("changed")
	} finally {
		busy.value = false
	}
}
async function markPaid(x, e) {
	const method = e.target.value
	e.target.value = ""
	if (!method) return
	p.value = await run(() => call(P("mark_paid"), { payment: x.name, method }), "Recorded as paid")
	emit("changed")
}
async function cancel(x) {
	p.value = await run(() => call(P("cancel"), { payment: x.name }), "Request cancelled")
}
async function copy(url) {
	await navigator.clipboard.writeText(url)
	toast("Payment link copied")
}
onMounted(async () => (p.value = await call(P("for_record"), { doctype: props.doctype, name: props.name }, { get: true })))
</script>
