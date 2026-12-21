<template>
	<div>
		<p v-if="t && !t.configured" class="mb-3 rounded-lg bg-bg p-3 text-sm text-muted">Texting is not connected yet. <RouterLink v-if="store.boot.is_manager" to="/settings" class="link">Add your Twilio details in Settings</RouterLink><span v-else>Ask a manager to add Twilio in Settings</span>. You can still log calls here.</p>
		<p v-if="t?.opted_out" class="mb-3 rounded-lg bg-warn/10 p-3 text-sm text-warn">This person replied STOP. They must text START before you can text them again.</p>
		<ol v-if="t?.items.length" class="mb-4 space-y-2.5">
			<li v-for="m in t.items" :key="m.name">
				<div v-if="m.channel === 'Call'" class="flex items-center justify-center gap-2 text-xs text-muted">
					<Icon name="phone" :size="13" />
					<span :class="m.status === 'missed' ? 'font-semibold text-bad' : ''">{{ m.status === "missed" ? "Missed call" : `${m.direction} call` }}<span v-if="m.duration_seconds"> · {{ dur(m.duration_seconds) }}</span></span>
					<span>· {{ fmtDateTime(m.occurred_on) }}</span>
					<Tag v-if="m.tracking_source" :label="m.tracking_source" />
					<span v-if="m.body" class="max-w-xs truncate">· {{ m.body }}</span>
				</div>
				<div v-else class="flex" :class="m.direction === 'Outbound' ? 'justify-end' : 'justify-start'">
					<div class="max-w-[75%]">
						<div class="whitespace-pre-line rounded-2xl px-3.5 py-2 text-sm" :class="m.direction === 'Outbound' ? 'rounded-br-md bg-ink text-surface' : 'rounded-bl-md bg-bg'">{{ m.body }}</div>
						<div class="mt-0.5 px-1 text-xs text-muted" :class="m.direction === 'Outbound' ? 'text-right' : ''">{{ fmtDateTime(m.occurred_on) }}<span v-if="m.status === 'auto-reply'"> · automatic reply</span><span v-if="m.tracking_source"> · {{ m.tracking_source }}</span></div>
					</div>
				</div>
			</li>
		</ol>
		<Empty v-else-if="t" icon="message">No texts or calls yet.</Empty>
		<form class="rounded-xl border border-line p-2 focus-within:border-fg/40" @submit.prevent="send">
			<textarea v-model="body" class="w-full resize-none bg-transparent px-1.5 py-1 text-sm outline-none placeholder:text-muted/70" rows="2" :placeholder="t?.number ? `Text ${t.number}` : 'Add a mobile number to text this person'" aria-label="Text message" :disabled="!canText" maxlength="1200"></textarea>
			<div class="flex items-center gap-2">
				<AiDraft v-model="body" kind="text" :doctype="doctype" :name="name" />
				<button type="button" class="btn-ghost text-xs" @click="logging = !logging"><Icon name="phone" :size="14" />Log a call</button>
				<span class="ml-auto text-xs text-muted">{{ body.length ? `${body.length}/1200` : "" }}</span>
				<button class="btn-primary" :disabled="!canText || !body.trim() || busy"><Icon name="send" :size="14" />Send text</button>
			</div>
		</form>
		<form v-if="logging" class="mt-3 grid gap-2 rounded-xl border border-line p-3 sm:grid-cols-4" @submit.prevent="logCall">
			<select v-model="call.direction" class="input" aria-label="Direction"><option>Outbound</option><option>Inbound</option></select>
			<input v-model.number="call.minutes" type="number" min="0" step="0.5" class="input" placeholder="Minutes" aria-label="Minutes" />
			<input v-model="call.note" class="input sm:col-span-2" placeholder="What was said (optional)" aria-label="Note" />
			<div class="sm:col-span-4"><button class="btn">Save call</button></div>
		</form>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { call as api } from "../api"
import { fmtDateTime } from "../format"
import { run, store } from "../store"
import Tag from "./Tag.vue"
import AiDraft from "./AiDraft.vue"
import Empty from "./Empty.vue"
import Icon from "./Icon.vue"

const props = defineProps({ doctype: String, name: String })
const emit = defineEmits(["changed"])
const M = (n) => `vouchstone_legalcrm.api.messaging.${n}`
const t = ref(null)
const body = ref("")
const busy = ref(false)
const logging = ref(false)
const call = ref({ direction: "Outbound", minutes: null, note: "" })
const canText = computed(() => !!t.value?.configured && !!t.value?.number && !t.value?.opted_out)
const dur = (s) => (s >= 60 ? `${Math.floor(s / 60)} min ${s % 60 ? (s % 60) + " s" : ""}`.trim() : `${s} s`)
const ref_ = () => ({ doctype: props.doctype, name: props.name })
async function send() {
	busy.value = true
	try {
		t.value = await run(() => api(M("send_text"), { ...ref_(), body: body.value }), "Text sent")
		body.value = ""
		emit("changed")
	} finally {
		busy.value = false
	}
}
async function logCall() {
	t.value = await run(() => api(M("log_call"), { ...ref_(), direction: call.value.direction, minutes: call.value.minutes || 0, note: call.value.note }), "Call logged")
	call.value = { direction: "Outbound", minutes: null, note: "" }
	logging.value = false
	emit("changed")
}
onMounted(async () => (t.value = await api(M("thread"), ref_(), { get: true })))
</script>
