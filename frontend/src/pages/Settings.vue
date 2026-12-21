<template>
	<div class="page !max-w-4xl">
		<div class="mb-5 flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="page-title">Settings</h1>
				<p class="text-sm text-muted">Firm details and how intake, conflict checks and booking behave.</p>
			</div>
			<button class="btn-primary" :disabled="!v || saving || !dirty" @click="save"><Icon name="check" />{{ saving ? "Saving…" : dirty ? "Save changes" : "Saved" }}</button>
		</div>
		<div v-if="!v" class="space-y-4"><div v-for="i in 3" :key="i" class="panel p-4"><div class="skeleton h-4 w-32"></div><div class="skeleton mt-4 h-9 w-full"></div></div></div>
		<form v-else class="space-y-4" @submit.prevent="save">
			<Panel title="Firm">
				<div class="grid gap-4 sm:grid-cols-2">
					<div><label class="label" for="s-firm">Firm name</label><input id="s-firm" v-model="v.firm_name" class="input" required /><p class="hint">Shown in the sidebar, on public pages and in engagement letters.</p></div>
					<div><label class="label" for="s-email">Firm email</label><input id="s-email" v-model="v.firm_email" type="email" class="input" /></div>
					<div>
						<label class="label" for="s-color">Brand colour</label>
						<div class="flex items-center gap-2"><input id="s-color" v-model="v.brand_color" type="color" class="h-9 w-12 cursor-pointer rounded-lg border border-line bg-surface p-1" /><input v-model="v.brand_color" class="input font-mono" aria-label="Brand colour hex" /></div>
						<p class="hint">Header and buttons on the intake form, booking page and client portal.</p>
					</div>
				</div>
			</Panel>
			<Panel title="Team">
				<ul class="divide-y divide-line">
					<li v-for="u in team" :key="u.name" class="flex items-center gap-3 py-2.5 first:pt-0">
						<Avatar :name="u.full_name || u.name" />
						<div class="min-w-0 flex-1"><div class="truncate text-sm font-medium">{{ u.full_name || u.name }}</div><div class="truncate text-xs text-muted">{{ u.name }}</div></div>
						<Badge :label="u.enabled ? u.role : 'Disabled'" kind="neutral" />
						<button type="button" class="btn-ghost px-2 py-1 text-xs text-muted" @click="setEnabled(u, !u.enabled)">{{ u.enabled ? "Disable" : "Enable" }}</button>
					</li>
					<li v-if="!team.length" class="py-2 text-sm text-muted">Only the administrator account exists so far. Invite the people who handle intake and matters.</li>
				</ul>
				<div class="mt-4 grid gap-2 border-t border-line pt-4 sm:grid-cols-[1fr_1fr_1.4fr_auto_auto]">
					<input v-model="invite.first_name" class="input" placeholder="First name" aria-label="First name" />
					<input v-model="invite.last_name" class="input" placeholder="Last name" aria-label="Last name" />
					<input v-model="invite.email" type="email" class="input" placeholder="Email" aria-label="Email" />
					<select v-model="invite.role" class="input" aria-label="Role"><option>Staff</option><option>Manager</option></select>
					<button type="button" class="btn" :disabled="!invite.first_name.trim() || !invite.email.trim()" @click="inviteUser"><Icon name="plus" :size="14" />Invite</button>
				</div>
				<p class="hint">Staff work leads, deals and matters. Managers can also change settings, connectors and the team. The person gets an email to set a password.</p>
			</Panel>
			<Panel title="Practice areas">
				<p class="mb-3 text-xs text-muted">Choose who receives new inquiries in each area. With no owner, the agent picks the person with the fewest open inquiries.</p>
				<ul class="divide-y divide-line">
					<li v-for="p in practiceAreas" :key="p.name" class="flex items-center gap-3 py-2 first:pt-0">
						<span class="flex-1 truncate text-sm">{{ p.name }}</span>
						<select :value="p.intake_owner || ''" class="input w-56" :aria-label="`Intake owner for ${p.name}`" @change="setOwner(p, $event.target.value)"><option value="">Balance by workload</option><option v-for="u in team.filter((t) => t.enabled)" :key="u.name" :value="u.name">{{ u.full_name || u.name }}</option></select>
					</li>
				</ul>
				<div class="mt-3 flex gap-2 sm:w-1/2">
					<input v-model="newArea" class="input" placeholder="Add a practice area" aria-label="New practice area" @keydown.enter.prevent="addArea" />
					<button type="button" class="btn" :disabled="!newArea.trim()" @click="addArea">Add</button>
				</div>
			</Panel>
			<Panel title="Intake">
				<div class="grid gap-4 sm:grid-cols-2">
					<div><label class="label" for="s-sla">Call back new leads within (minutes)</label><input id="s-sla" v-model.number="v.speed_to_lead_minutes" type="number" min="1" class="input" /><p class="hint">Leads waiting longer are flagged "call now" in the inbox.</p></div>
				</div>
			</Panel>
			<Panel title="State playbooks">
				<p class="text-sm text-muted">Ready-made rules for each state: filing deadlines counted from the incident date, fee-agreement requirements and intake questions, each with its citation. They appear on a lead as soon as its jurisdiction is set, and the agent warns when a deadline is within 90 days.</p>
				<div class="mt-3 flex flex-wrap gap-1.5"><span v-for="b in books" :key="b.code" class="chip cursor-default text-xs">{{ b.name }} · {{ b.deadlines }} deadlines</span></div>
				<div class="mt-4 sm:w-1/2"><label class="label" for="s-states">States your firm practices in</label><input id="s-states" v-model="v.firm_jurisdictions" class="input" placeholder="e.g. California, New York" /><p class="hint">Leads from other states are flagged so they can be referred out.</p></div>
			</Panel>
			<Panel v-if="cap" title="Lead sources and capture">
				<div class="space-y-5">
					<div>
						<div class="label">Sources</div>
						<div class="flex flex-wrap gap-1.5"><span v-for="s in cap.sources" :key="s" class="chip cursor-default text-xs">{{ s }}</span></div>
						<form class="mt-2 flex gap-2 sm:w-1/2" @submit.prevent="addSource"><input v-model="newSource" class="input" placeholder="Add a source, e.g. Radio ad" aria-label="New source" /><button class="btn" :disabled="!newSource.trim()">Add</button></form>
					</div>
					<div>
						<div class="label">Links you can share</div>
						<ul class="space-y-1 text-sm">
							<li v-for="f in cap.forms" :key="f.url"><span class="text-muted">{{ f.title }}:</span> <code class="break-all">{{ f.url }}</code> <button type="button" class="link text-xs" @click="copy(f.url)">Copy</button></li>
							<li><span class="text-muted">Booking page:</span> <code class="break-all">{{ cap.booking_url }}</code> <button type="button" class="link text-xs" @click="copy(cap.booking_url)">Copy</button></li>
						</ul>
						<p class="hint">Add <code>?source=Avvo</code> (any source above) or <code>utm_campaign=…</code> to a form link to credit where the lead came from.</p>
					</div>
					<div>
						<div class="label">Capture from your website, ad lead forms and directories</div>
						<p class="text-sm text-muted">Post leads to this address from a website form, Zapier or Make. Repeat inquiries from the same person within 30 days are added to the existing lead.</p>
						<div class="mt-2 text-sm"><code class="break-all">{{ cap.capture_url }}</code> <button type="button" class="link text-xs" @click="copy(cap.capture_url)">Copy</button></div>
						<div class="mt-1 text-sm">Key (header <code>X-Capture-Key</code>): <code>{{ showKey ? cap.capture_key : "••••••••••••" }}</code> <button type="button" class="link text-xs" @click="showKey = !showKey">{{ showKey ? "Hide" : "Show" }}</button> <button type="button" class="link text-xs" @click="copy(cap.capture_key)">Copy</button> <button type="button" class="link text-xs text-bad" @click="rotateKey">Replace key</button></div>
						<p class="hint">Fields: {{ cap.capture_fields.join(", ") }}. A name and an email or phone are required.</p>
					</div>
				</div>
			</Panel>
			<Panel title="Email sending">
				<div v-if="mail" class="space-y-4">
					<p class="text-sm text-muted">Workflow emails, replies and engagement letters go out from this mailbox.</p>
					<div class="flex flex-wrap items-center gap-2 text-sm">
						<Badge :label="mail.connected ? 'Connected' : 'Not connected'" :kind="mail.connected ? 'Connected' : 'Pending'" /><span v-if="mail.connected">{{ mail.email }} via {{ mail.server }}</span>
						<Badge :label="mail.muted ? 'Sending is off' : 'Sending is on'" :kind="mail.muted ? 'Pending' : 'Connected'" />
						<span class="text-muted">{{ mail.waiting }} waiting · {{ mail.sent }} sent · {{ mail.failed }} failed</span>
					</div>
					<div class="grid gap-4 sm:grid-cols-2">
						<div><label class="label" for="m-em">Send from</label><input id="m-em" v-model="mailForm.email" type="email" class="input" placeholder="you@gmail.com" autocomplete="off" /></div>
						<div><label class="label" for="m-pw">Password or app password {{ mail.connected ? "(saved; leave blank to keep)" : "" }}</label><input id="m-pw" v-model="mailForm.password" type="password" class="input" autocomplete="new-password" /></div>
						<div><label class="label" for="m-sv">Mail server (blank for Gmail and Outlook)</label><input id="m-sv" v-model="mailForm.server" class="input" placeholder="smtp.gmail.com" /></div>
						<div><label class="label" for="m-pt">Port</label><input id="m-pt" v-model.number="mailForm.port" type="number" class="input" /></div>
					</div>
					<p class="hint !mt-0">Gmail needs an app password, not your normal one: turn on 2-Step Verification, then create one at myaccount.google.com/apppasswords. The details are checked against the server when you save.</p>
					<div class="flex flex-wrap items-center gap-2">
						<button class="btn-primary" :disabled="mailBusy || !mailForm.email" @click="mailDo('save_email', mailForm, 'Mailbox connected')">Connect mailbox</button>
						<button class="btn" :disabled="mailBusy" @click="mailDo('set_email_sending', { on: mail.muted ? 1 : 0 }, mail.muted ? 'Sending turned on' : 'Sending turned off')">{{ mail.muted ? "Turn sending on" : "Turn sending off" }}</button>
						<button v-if="mail.waiting" class="btn" :disabled="mailBusy" @click="mailDo('discard_waiting_email', {}, 'Waiting emails discarded')">Discard {{ mail.waiting }} waiting</button>
						<input v-model="mailTo" type="email" class="input !w-56" :placeholder="mail.me || 'Send test to'" aria-label="Send test to" />
						<button class="btn" :disabled="mailBusy || !mail.connected || mail.muted" @click="mailDo('send_test_email', { to: mailTo || undefined }, 'Test email sent')">Send test</button>
					</div>
					<p v-if="mail.muted && mail.waiting" class="hint !mt-0 text-warn">{{ mail.waiting }} emails queued while sending was off (demo data included). Discard them before turning sending on, or they will go out.</p>
				</div>
			</Panel>
			<Panel title="Payments">
				<div class="space-y-4">
					<p class="text-sm text-muted">Request consultation fees and retainers from a lead, deal or matter. Clients get a private link; with Stripe connected they pay by card on Stripe's page, and the request is marked paid automatically. Without it they see your instructions and you record the payment.</p>
					<div class="grid gap-4 sm:grid-cols-2">
						<div><label class="label" for="s-sk">Stripe secret key {{ v.has_stripe_secret_key ? "(saved; leave blank to keep)" : "" }}</label><input id="s-sk" v-model="secrets.stripe_secret_key" type="password" class="input" autocomplete="new-password" /></div>
						<div><label class="label" for="s-wh">Stripe webhook signing secret {{ v.has_stripe_webhook_secret ? "(saved; leave blank to keep)" : "" }}</label><input id="s-wh" v-model="secrets.stripe_webhook_secret" type="password" class="input" autocomplete="new-password" /></div>
						<div class="sm:col-span-2"><label class="label" for="s-pi">How to pay by check or wire</label><textarea id="s-pi" v-model="v.payment_instructions" class="input" rows="3" placeholder="e.g. Make checks payable to… / Wire to…"></textarea></div>
					</div>
					<div class="text-sm">In Stripe, add a webhook for <code>checkout.session.completed</code> to: <code class="break-all">{{ v.stripe_webhook_url }}</code> <button type="button" class="link text-xs" @click="copy(v.stripe_webhook_url)">Copy</button></div>
					<p class="hint !mt-0">Advance fees are usually client funds that belong in a trust account, and card fees must not come out of them. Confirm with your bar's rules which bank account your card payouts go to.</p>
				</div>
			</Panel>
			<Panel title="Texting and calls">
				<div class="space-y-4">
					<p class="text-sm text-muted">Text leads from their page, keep every text and call on one thread, and never lose a missed call: it becomes a lead, a call-back on the Agent desk and an automatic text. Uses your Twilio number.</p>
					<div class="grid gap-4 sm:grid-cols-2">
						<div><label class="label" for="s-ts">Twilio Account SID</label><input id="s-ts" v-model="v.twilio_account_sid" class="input" autocomplete="off" /></div>
						<div><label class="label" for="s-tt">Twilio auth token {{ v.has_twilio_auth_token ? "(saved; leave blank to keep)" : "" }}</label><input id="s-tt" v-model="secrets.twilio_auth_token" type="password" class="input" autocomplete="new-password" /></div>
						<div><label class="label" for="s-tf">Your Twilio number</label><input id="s-tf" v-model="v.twilio_from_number" class="input" placeholder="+14155550100" /></div>
						<div><label class="label" for="s-cf">Send incoming calls to</label><input id="s-cf" v-model="v.call_forward_to" class="input" placeholder="Office number, or the voice agent's sip: address" /><p class="hint">Leave blank to treat every call as missed and call back.</p></div>
						<div class="sm:col-span-2"><label class="label" for="s-ar">Automatic reply to a first text</label><textarea id="s-ar" v-model="v.sms_auto_reply" class="input" rows="2"></textarea></div>
						<div class="sm:col-span-2"><label class="label" for="s-mc">Text sent after a missed call</label><textarea id="s-mc" v-model="v.missed_call_text" class="input" rows="2"></textarea></div>
						<div class="sm:col-span-2"><label class="label" for="s-tn">Tracking numbers (one per line)</label><textarea id="s-tn" v-model="v.tracking_numbers" class="input font-mono" rows="3" placeholder="+14155550111 = Google Ads&#10;+14155550112 = Avvo"></textarea><p class="hint">Calls and texts to a tracking number credit its source on the lead.</p></div>
					</div>
					<div class="space-y-1 text-sm">
						<div>Messaging webhook: <code class="break-all">{{ v.sms_webhook_url }}</code> <button type="button" class="link text-xs" @click="copy(v.sms_webhook_url)">Copy</button></div>
						<div>Voice webhook: <code class="break-all">{{ v.call_webhook_url }}</code> <button type="button" class="link text-xs" @click="copy(v.call_webhook_url)">Copy</button></div>
					</div>
					<p class="hint !mt-0">Set both on your number in Twilio (HTTP POST). Requests are checked against your auth token. US carriers require your number to be registered (A2P 10DLC) before texts are delivered; people who reply STOP are never texted again until they send START.</p>
				</div>
			</Panel>
			<Panel title="Voice intake">
				<div class="space-y-4">
					<Toggle v-model="v.voice_enabled" label="Answer calls with a voice assistant, day and night" />
					<p class="hint !mt-0">A natural-sounding assistant (ElevenLabs voice, Claude for the conversation, LiveKit for the call) takes the caller's details, asks your practice-area questions and creates a scored lead with the transcript. It says it is an AI and never gives legal advice.</p>
					<div class="grid gap-4 sm:grid-cols-2">
						<div><label class="label" for="s-lku">LiveKit URL</label><input id="s-lku" v-model="v.livekit_url" class="input" placeholder="wss://your-project.livekit.cloud" /></div>
						<div><label class="label" for="s-lkk">LiveKit API key</label><input id="s-lkk" v-model="v.livekit_api_key" class="input" autocomplete="off" /></div>
						<div><label class="label" for="s-lks">LiveKit API secret {{ v.has_livekit_api_secret ? "(saved; leave blank to keep)" : "" }}</label><input id="s-lks" v-model="lkSecret" type="password" class="input" autocomplete="new-password" /></div>
						<div><label class="label" for="s-vid">ElevenLabs voice ID</label><input id="s-vid" v-model="v.elevenlabs_voice_id" class="input" placeholder="Leave blank for the default voice" /></div>
						<div class="sm:col-span-2"><label class="label" for="s-greet">Greeting</label><textarea id="s-greet" v-model="v.voice_greeting" class="input" rows="2" placeholder="Thank you for calling {firm}. I'm the firm's virtual intake assistant…"></textarea></div>
					</div>
					<div class="text-sm">Web call page: <code class="break-all">{{ v.call_url }}</code> <button type="button" class="link text-xs" @click="copy(v.call_url)">Copy</button></div>
					<p class="hint !mt-0">The assistant runs as a separate service (<code>voice/agent.py</code>) that holds the ElevenLabs and Claude keys. For phone calls, route a number to the agent named <code>vouchstone-intake</code> in LiveKit. Setup steps are in <code>docs/voice-agent.md</code>.</p>
				</div>
			</Panel>
			<Panel title="Agent">
				<div class="space-y-4">
					<Toggle v-model="v.agent_enabled" label="Triage new inquiries, draft first replies and chase stalled work" />
					<Toggle v-model="v.agent_auto_assign" label="Assign new inquiries to the routed owner without asking" />
					<div class="sm:w-1/2"><label class="label" for="s-fu">Remind about unsigned engagement letters after (days)</label><input id="s-fu" v-model.number="v.agent_followup_days" type="number" min="1" max="60" class="input" /></div>
					<p class="hint !mt-0">Suggestions appear on the Agent desk. Emails are only sent after a person approves them.</p>
				</div>
			</Panel>
			<Panel title="Conflict checks">
				<div class="space-y-4">
					<Toggle v-model="v.auto_conflict_check" label="Run a conflict check on every new lead and deal" />
					<Toggle v-model="v.search_court_data" label="Also search court party names (needs a court data account)" />
					<div class="sm:w-1/2"><label class="label" for="s-thr">Fuzzy match threshold (0–100)</label><input id="s-thr" v-model.number="v.conflict_threshold" type="number" min="0" max="100" class="input" /><p class="hint">Higher finds fewer, closer name matches. 88 is a good starting point.</p></div>
				</div>
			</Panel>
			<Panel title="Consultation booking">
				<div class="space-y-4">
					<Toggle v-model="v.booking_enabled" label="Public booking page is open" />
					<div class="grid gap-4 sm:grid-cols-2">
						<div><label class="label" for="s-att">Book with</label><select id="s-att" v-model="v.booking_attorney" class="input"><option :value="null">Choose a person</option><option v-for="u in users" :key="u.name" :value="u.name">{{ u.full_name || u.name }}</option></select></div>
						<div><label class="label" for="s-min">Consultation length (minutes)</label><input id="s-min" v-model.number="v.consult_minutes" type="number" min="5" class="input" /></div>
						<div><label class="label" for="s-start">Day starts at (hour, 0–23)</label><input id="s-start" v-model.number="v.booking_start_hour" type="number" min="0" max="23" class="input" /></div>
						<div><label class="label" for="s-end">Day ends at (hour, 1–24)</label><input id="s-end" v-model.number="v.booking_end_hour" type="number" min="1" max="24" class="input" /></div>
						<div><label class="label" for="s-ahead">Bookable days ahead</label><input id="s-ahead" v-model.number="v.booking_days_ahead" type="number" min="1" class="input" /></div>
						<div>
							<span class="label">Open on</span>
							<div class="flex flex-wrap gap-1.5">
								<button v-for="(day, i) in DAYS" :key="day" type="button" class="chip" :class="{ 'chip-active': weekdays.includes(i) }" :aria-pressed="weekdays.includes(i)" @click="toggleDay(i)">{{ day }}</button>
							</div>
						</div>
						<div><label class="label" for="s-meet">Default meeting link</label><input id="s-meet" v-model="v.meeting_url" type="url" class="input" placeholder="https://" /></div>
						<div><label class="label" for="s-fee">Consultation fee</label><input id="s-fee" v-model.number="v.consult_fee" type="number" min="0" step="0.01" class="input" /></div>
						<div class="sm:col-span-2"><label class="label" for="s-pay">Payment link</label><input id="s-pay" v-model="v.payment_url" type="url" class="input" placeholder="https://" /><p class="hint">Shown after booking when a fee is set.</p></div>
					</div>
				</div>
			</Panel>
			<Panel title="Connected systems">
				<p v-if="!accounts.length" class="mb-3 text-sm text-muted">No accounts yet. Add them under <RouterLink to="/connectors" class="link">Connectors</RouterLink>, then choose the defaults here.</p>
				<div class="grid gap-4 sm:grid-cols-2">
					<div v-for="s in SYSTEMS" :key="s.field">
						<label class="label" :for="`s-${s.field}`">{{ s.label }}</label>
						<select :id="`s-${s.field}`" v-model="v[s.field]" class="input" :disabled="!accounts.length"><option :value="null">None</option><option v-for="a in accounts" :key="a.name" :value="a.name">{{ a.account_label }} ({{ a.status }})</option></select>
						<p class="hint">{{ s.hint }}</p>
					</div>
					<div class="sm:col-span-2"><label class="label" for="s-folder">Document folder template</label><input id="s-folder" v-model="v.folder_template" class="input font-mono" /><p class="hint">Folder created for each matter. Use {client}, {matter_number} and {matter}.</p></div>
				</div>
			</Panel>
			<Panel title="AI assist">
				<div class="space-y-4">
					<Toggle v-model="v.ai_enabled" label="Summarize intake answers and suggest a fit score" />
					<p class="hint !mt-0">Summaries are drafts for staff. Nothing is sent to a client without a person approving it.</p>
					<div class="grid gap-4 sm:grid-cols-2">
						<div><label class="label" for="s-key">Anthropic API key {{ v.has_anthropic_api_key ? "(saved; leave blank to keep)" : "" }}</label><input id="s-key" v-model="apiKey" type="password" class="input" autocomplete="new-password" /></div>
						<div><label class="label" for="s-model">Model</label><input id="s-model" v-model="v.ai_model" class="input font-mono" /></div>
					</div>
				</div>
			</Panel>
			<Panel title="Security">
				<label class="label" for="s-ips">Webhook IP allowlist</label>
				<textarea id="s-ips" v-model="v.webhook_ip_allowlist" class="input font-mono" rows="3" placeholder="One IP address per line"></textarea>
				<p class="hint">Optional. Leave empty to accept any sender that has a valid webhook link.</p>
			</Panel>
		</form>
	</div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { call } from "../api"
import Avatar from "../components/Avatar.vue"
import Badge from "../components/Badge.vue"
import Icon from "../components/Icon.vue"
import Panel from "../components/Panel.vue"
import Toggle from "../components/Toggle.vue"
import { run, store, toast } from "../store"

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
const SYSTEMS = [
	{ field: "practice_account", label: "Practice management", hint: "Where engaged matters are created." },
	{ field: "signature_account", label: "E-signature", hint: "Default account for engagement letters." },
	{ field: "document_account", label: "Documents", hint: "Where each matter's folder lives." },
	{ field: "court_account", label: "Court data", hint: "Docket alerts and party search." },
]
const team = ref([])
const practiceAreas = ref([])
const newArea = ref("")
const invite = ref({ first_name: "", last_name: "", email: "", role: "Staff" })
const S = (name) => `vouchstone_legalcrm.api.settings.${name}`
const cap = ref(null)
const mail = ref(null)
const mailForm = ref({ email: "", password: "", server: "", port: 587 })
const mailTo = ref("")
const mailBusy = ref(false)
async function mailDo(method, args, message) {
	mailBusy.value = true
	try {
		mail.value = await run(() => call(S(method), args), message)
		mailForm.value.password = ""
	} finally {
		mailBusy.value = false
	}
}
async function loadMail() {
	mail.value = await call(S("email_status"), {}, { get: true })
	mailForm.value = { email: mail.value.email, password: "", server: mail.value.server, port: mail.value.port || 587 }
}
const books = ref([])
const newSource = ref("")
const showKey = ref(false)
async function addSource() {
	cap.value = await run(() => call(S("add_lead_source"), { source: newSource.value }), "Source added")
	newSource.value = ""
}
async function rotateKey() {
	if (!window.confirm("Replace the capture key? Anything still posting with the old key will stop working.")) return
	cap.value = await run(() => call(S("rotate_capture_key")), "Key replaced")
}
async function copy(text) {
	await navigator.clipboard.writeText(text)
	toast("Copied")
}
function applyTeam(data) {
	team.value = data.users
	practiceAreas.value = data.practice_areas
	store.lookups = { ...store.lookups, practice_areas: data.practice_areas.map((p) => p.name) }
}
async function inviteUser() {
	applyTeam(await run(() => call(S("invite_user"), invite.value), `Invitation sent to ${invite.value.email}`))
	invite.value = { first_name: "", last_name: "", email: "", role: "Staff" }
}
async function setEnabled(u, enabled) {
	applyTeam(await run(() => call(S("set_user_enabled"), { user: u.name, enabled }), enabled ? "Account enabled" : "Account disabled"))
}
async function setOwner(p, user) {
	applyTeam(await run(() => call(S("set_intake_owner"), { practice_area: p.name, user }), user ? `${p.name} inquiries go to ${user}` : `${p.name} inquiries are balanced by workload`))
}
async function addArea() {
	applyTeam(await run(() => call(S("add_practice_area"), { practice_area: newArea.value }), "Practice area added"))
	newArea.value = ""
}
const v = ref(null)
const accounts = ref([])
const users = ref([])
const apiKey = ref("")
const lkSecret = ref("")
const blankSecrets = () => ({ stripe_secret_key: "", stripe_webhook_secret: "", twilio_auth_token: "" })
const secrets = ref(blankSecrets())
const filled = () => Object.fromEntries(Object.entries(secrets.value).filter(([, x]) => x))
const saving = ref(false)
const saved = ref("")
const dirty = computed(() => !!apiKey.value || !!lkSecret.value || !!Object.keys(filled()).length || JSON.stringify(v.value) !== saved.value)
const weekdays = computed(() => String(v.value?.booking_weekdays || "").split(",").filter((x) => x !== "").map(Number))
function toggleDay(i) {
	const next = weekdays.value.includes(i) ? weekdays.value.filter((d) => d !== i) : [...weekdays.value, i]
	v.value.booking_weekdays = next.sort((a, b) => a - b).join(",")
}
function apply(data) {
	v.value = { ...data.values, auto_conflict_check: !!data.values.auto_conflict_check, search_court_data: !!data.values.search_court_data, booking_enabled: !!data.values.booking_enabled, ai_enabled: !!data.values.ai_enabled, agent_enabled: !!data.values.agent_enabled, agent_auto_assign: !!data.values.agent_auto_assign }
	accounts.value = data.accounts
	users.value = data.users
	saved.value = JSON.stringify(v.value)
	apiKey.value = ""
	lkSecret.value = ""
	secrets.value = blankSecrets()
}
async function save() {
	saving.value = true
	try {
		apply(await run(() => call("vouchstone_legalcrm.api.settings.save", { values: { ...v.value, anthropic_api_key: apiKey.value || undefined, livekit_api_secret: lkSecret.value || undefined, ...filled() } }), "Settings saved"))
		store.boot = { ...store.boot, firm_name: v.value.firm_name, brand_color: v.value.brand_color, speed_to_lead_minutes: v.value.speed_to_lead_minutes, ai_enabled: v.value.ai_enabled }
	} finally {
		saving.value = false
	}
}
onMounted(async () => {
	loadMail().catch(() => {})
	apply(await run(() => call(S("get"), {}, { get: true })))
	applyTeam(await run(() => call(S("team"), {}, { get: true })))
	books.value = await call(S("playbooks"), {}, { get: true })
	if (store.boot.is_manager) cap.value = await call(S("capture"), {}, { get: true })
})
</script>
