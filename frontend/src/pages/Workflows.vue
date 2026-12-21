<template>
	<div class="page">
		<div class="mb-5 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Outreach workflows</h1>
				<p class="text-sm text-muted">Timed follow-ups in your own words. A workflow starts on its trigger and stops when the person replies, books, signs or unsubscribes.</p>
			</div>
			<button v-if="data?.can_edit" class="btn-primary" @click="open(blank())"><Icon name="plus" />New workflow</button>
		</div>
		<div v-if="data?.starters.length && data.can_edit" class="mb-5">
			<div class="eyebrow mb-2">Ready-made</div>
			<div class="flex flex-wrap gap-2">
				<button v-for="s in data.starters" :key="s.sequence_name" class="grad-pill !h-8" @click="open({ ...copy(s), enabled: 1 })"><Icon name="sparkles" :size="13" class="text-accent" /><span class="grad-text">{{ s.sequence_name }}</span></button>
			</div>
		</div>
		<div class="grid gap-4 lg:grid-cols-[22rem_minmax(0,1fr)]">
			<div class="space-y-2">
				<button v-for="w in data?.workflows || []" :key="w.name" class="panel block w-full p-3.5 text-left transition-shadow hover:shadow-md" :class="current?.name === w.name ? '!border-accent ring-2 ring-accent/15' : ''" @click="open(copy(w))">
					<div class="flex items-center gap-2">
						<span class="h-2 w-2 rounded-full" :class="w.enabled ? 'bg-good' : 'bg-muted/40'"></span>
						<span class="min-w-0 flex-1 truncate text-sm font-semibold">{{ w.sequence_name }}</span>
						<Tag :label="w.enabled ? 'On' : 'Off'" :color="w.enabled ? 'emerald' : 'slate'" />
					</div>
					<div class="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-muted"><Tag :label="w.trigger" /><span>{{ w.steps.length }} step{{ w.steps.length === 1 ? "" : "s" }} over {{ span(w) }} day{{ span(w) === 1 ? "" : "s" }}</span></div>
					<div class="mt-3 flex justify-around border-t border-line pt-3">
						<Ring :value="w.active" :total="people(w)" label="In progress" color="#4f6bf5" :size="52" />
						<Ring :value="w.completed" :total="people(w)" label="Finished" color="#16a34a" :size="52" />
						<Ring :value="w.stopped" :total="people(w)" label="Stopped early" color="#f59e0b" :size="52" />
					</div>
				</button>
				<div v-if="data && !data.workflows.length" class="panel"><Empty icon="send">No workflows yet. Start from a ready-made one above.</Empty></div>
			</div>

			<div v-if="current" class="rounded-2xl border border-line p-5" style="background: linear-gradient(160deg, rgb(250 240 190 / 0.35), rgb(244 200 215 / 0.3)), rgb(var(--surface))">
				<div class="mb-5 flex flex-wrap items-center gap-3">
					<input v-model="current.sequence_name" class="input max-w-sm !bg-surface text-base font-semibold" placeholder="Workflow name" aria-label="Workflow name" :disabled="!data.can_edit" />
					<select v-model="current.practice_area" class="input !w-auto !bg-surface" aria-label="Practice area" :disabled="!data.can_edit"><option value="">All practice areas</option><option v-for="p in store.lookups.practice_areas" :key="p">{{ p }}</option></select>
					<div class="ml-auto"><Toggle v-model="on" label="Running" /></div>
				</div>
				<div class="mx-auto flex max-w-md flex-col items-center">
					<div class="node">
						<span class="node-icon bg-teal-500"><Icon name="sparkles" :size="16" /></span>
						<div class="min-w-0 flex-1"><div class="text-xs text-muted">Starts when</div>
							<select v-model="current.trigger" class="w-full bg-transparent text-sm font-semibold outline-none" aria-label="Trigger" :disabled="!data.can_edit"><option v-for="t in data.triggers" :key="t" :value="t">{{ TRIGGER[t] || t }}</option></select>
						</div>
					</div>
					<template v-for="(s, i) in current.steps" :key="i">
						<div class="wire"></div>
						<div class="node !py-2">
							<span class="node-icon bg-amber-500"><Icon name="clock" :size="16" /></span>
							<div class="flex-1 text-sm"><span class="text-muted">Wait </span><input v-model.number="s.delay_days" type="number" min="0" max="365" class="w-12 rounded border border-line bg-surface px-1 text-center font-semibold" :aria-label="`Days before step ${i + 1}`" :disabled="!data.can_edit" /><span class="font-semibold"> day{{ s.delay_days === 1 ? "" : "s" }}</span><span v-if="!s.delay_days" class="text-muted"> (right away)</span></div>
						</div>
						<div class="wire"></div>
						<div class="node cursor-pointer" :class="editing === i ? '!border-accent ring-2 ring-accent/15' : ''" @click="editing = editing === i ? -1 : i">
							<span class="node-icon" :class="s.channel === 'SMS' ? 'bg-violet-500' : 'bg-blue-600'"><Icon :name="s.channel === 'SMS' ? 'message' : 'send'" :size="16" /></span>
							<div class="min-w-0 flex-1"><div class="text-xs text-muted">{{ s.channel === "SMS" ? "Text" : "Email" }} #{{ i + 1 }}</div><div class="truncate text-sm font-semibold">{{ s.subject || plain(s.message) || "Write the message" }}</div></div>
							<button v-if="data.can_edit && current.steps.length > 1" class="btn-ghost h-7 w-7 justify-center px-0" aria-label="Remove step" @click.stop="current.steps.splice(i, 1)"><Icon name="x" :size="14" /></button>
						</div>
						<div v-if="editing === i" class="mt-2 w-full space-y-2 rounded-xl border border-line bg-surface p-3">
							<div class="flex rounded-lg bg-bg p-0.5 text-xs font-medium" role="group" aria-label="Channel">
								<button v-for="c in ['Email', 'SMS']" :key="c" class="h-7 flex-1 rounded-md transition-colors" :class="s.channel === c ? 'grad text-white shadow' : 'text-muted'" :disabled="!data.can_edit" @click="s.channel = c">{{ c === "SMS" ? "Text" : "Email" }}</button>
							</div>
							<input v-if="s.channel === 'Email'" v-model="s.subject" class="input" placeholder="Subject" aria-label="Subject" :disabled="!data.can_edit" />
							<textarea v-model="s.message" class="input" rows="5" placeholder="Message" aria-label="Message" :disabled="!data.can_edit"></textarea>
							<AiDraft v-if="data.can_edit" v-model="s.message" :kind="s.channel === 'SMS' ? 'text' : 'email'" :label="s.message ? 'Rewrite with Claude' : 'Draft with Claude'" />
							<p class="hint !mt-0">Fills in for each person: <code v-pre>{{ first_name }}</code>, <code v-pre>{{ firm_name }}</code>, <code v-pre>{{ booking_url }}</code>.<span v-if="s.channel === 'SMS' && !data.texting" class="text-warn"> Texting is not connected yet, so text steps wait until Twilio is set up in Settings.</span></p>
						</div>
					</template>
					<template v-if="data.can_edit">
						<div class="wire"></div>
						<div class="flex gap-2">
							<button class="btn rounded-full" @click="add('Email')"><Icon name="send" :size="13" />Add email</button>
							<button class="btn rounded-full" @click="add('SMS')"><Icon name="message" :size="13" />Add text</button>
						</div>
					</template>
				</div>
				<div v-if="data.can_edit" class="mt-6 flex justify-end gap-2 border-t border-line/70 pt-4">
					<button class="btn" @click="current = null">Close</button>
					<button class="btn-primary" :disabled="saving" @click="save">Save workflow</button>
				</div>
			</div>
			<div v-else class="panel flex items-center justify-center p-10"><Empty icon="send">Pick a workflow to see its steps.</Empty></div>
		</div>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { call } from "../api"
import AiDraft from "../components/AiDraft.vue"
import Empty from "../components/Empty.vue"
import Icon from "../components/Icon.vue"
import Ring from "../components/Ring.vue"
import Tag from "../components/Tag.vue"
import Toggle from "../components/Toggle.vue"
import { run, store } from "../store"

const M = (n) => `vouchstone_legalcrm.api.workflows.${n}`
const TRIGGER = { "Lead created": "A new inquiry arrives", "Engagement unsigned": "An engagement letter is sent", "Consultation no-show": "A consultation is missed", "Matter closed": "A matter is closed" }
const data = ref(null)
const current = ref(null)
const editing = ref(-1)
const saving = ref(false)
const copy = (w) => JSON.parse(JSON.stringify({ ...w, practice_area: w.practice_area || "" }))
const blank = () => ({ sequence_name: "", trigger: "Lead created", practice_area: "", enabled: 0, steps: [{ delay_days: 0, channel: "Email", subject: "", message: "" }] })
const span = (w) => w.steps.reduce((n, s) => n + (s.delay_days || 0), 0)
const people = (w) => w.active + w.completed + w.stopped
const plain = (html) => String(html || "").replace(/<[^>]+>/g, " ").trim().slice(0, 60)
const on = computed({ get: () => !!current.value?.enabled, set: (v) => (current.value.enabled = v ? 1 : 0) })
function open(w) {
	current.value = w
	editing.value = w.name ? -1 : 0
}
function add(channel) {
	current.value.steps.push({ delay_days: 2, channel, subject: "", message: "" })
	editing.value = current.value.steps.length - 1
}
async function load() {
	data.value = await call(M("overview"), {}, { get: true })
}
async function save() {
	saving.value = true
	try {
		const name = await run(() => call(M("save"), { workflow: current.value }), "Workflow saved")
		await load()
		open(copy(data.value.workflows.find((w) => w.name === name)))
	} finally {
		saving.value = false
	}
}
onMounted(load)
</script>

<style scoped>
.node { @apply flex w-full items-center gap-3 rounded-xl border border-line bg-surface px-3.5 py-3 shadow-sm transition-shadow; }
.node-icon { @apply flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white; }
.wire { @apply h-6 w-0 border-l-2 border-dashed border-muted/40; }
</style>
