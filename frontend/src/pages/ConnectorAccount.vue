<template>
	<div v-if="a" class="page !max-w-4xl">
		<div class="mb-4 flex flex-wrap items-start justify-between gap-3">
			<div>
				<h1 class="page-title">{{ a.connector_name }}</h1>
				<p class="text-sm text-muted">{{ a.connected_as ? `Connected as ${a.connected_as}` : "Not connected yet" }} · <a :href="a.docs_url" target="_blank" rel="noopener" class="link">API docs</a></p>
			</div>
			<div class="flex items-center gap-2">
				<Badge :label="a.status" />
				<button v-if="a.needs_oauth" class="btn-accent" :disabled="!a.client_id" @click="connect">{{ a.status === "Connected" ? "Reconnect" : "Connect" }}</button>
				<button v-if="!a.is_link" class="btn" @click="test">Test</button>
				<button v-if="a.capabilities.includes('matters') || a.capabilities.includes('contacts')" class="btn" @click="act('sync_now', 'Sync started')">Sync now</button>
			</div>
		</div>
		<div v-if="a.verification === 'partner'" class="mb-4 rounded border border-warn/40 bg-warn/10 p-3 text-sm">
			{{ a.connector_name }} gives API access through its partner or customer program. Ask your account manager to enable API access, then confirm any firm-specific IDs below.
		</div>
		<div v-if="a.last_error" class="mb-4 rounded border border-bad/40 bg-bad/10 p-3 text-sm text-bad">{{ a.last_error }}</div>
		<div class="grid gap-4 lg:grid-cols-2">
			<Panel title="Credentials">
				<form class="space-y-3" @submit.prevent="save">
					<div><label class="label" for="ca-label">Label</label><input id="ca-label" v-model="f.label" class="input" /></div>
					<div class="grid grid-cols-2 gap-2">
						<div><label class="label" for="ca-region">Region</label><select id="ca-region" v-model="f.region" class="input"><option value="us">US</option><option value="ca">Canada</option><option value="eu">EU / UK</option><option value="au">Australia</option></select></div>
						<div><label class="label" for="ca-env">Environment</label><select id="ca-env" v-model="f.environment" class="input"><option value="production">Production</option><option value="sandbox">Sandbox</option></select></div>
					</div>
					<template v-if="a.needs_oauth || a.connector === 'filevine'">
						<div><label class="label" for="ca-cid">Client ID</label><input id="ca-cid" v-model="f.client_id" class="input" autocomplete="off" /></div>
						<div><label class="label" for="ca-cs">Client secret {{ a.has_client_secret ? "(saved — leave blank to keep)" : "" }}</label><input id="ca-cs" v-model="f.client_secret" type="password" class="input" autocomplete="new-password" /></div>
					</template>
					<div v-if="a.needs_key"><label class="label" for="ca-key">API key / token {{ a.has_api_key ? "(saved — leave blank to keep)" : "" }}</label><input id="ca-key" v-model="f.api_key" type="password" class="input" autocomplete="new-password" /></div>
					<div v-if="!a.is_link"><label class="label" for="ca-ws">Webhook signing secret {{ a.has_webhook_secret ? "(saved)" : "(optional)" }}</label><input id="ca-ws" v-model="f.webhook_secret" type="password" class="input" autocomplete="new-password" /></div>
					<div>
						<label class="label" for="ca-extra">Extra config (JSON) — {{ a.is_link ? 'e.g. {"url_template": "https://yourfirm.example/search?q={query}"}' : "firm-specific IDs" }}</label>
						<textarea id="ca-extra" v-model="f.extra_config" class="input font-mono text-xs" rows="4"></textarea>
					</div>
					<label class="flex items-center gap-2 text-sm"><input v-model="f.enabled" type="checkbox" /> Enabled</label>
					<div class="flex gap-2"><button class="btn-primary">Save</button><button v-if="a.needs_oauth && a.status === 'Connected'" type="button" class="btn" @click="act('disconnect', 'Disconnected')">Disconnect</button></div>
				</form>
			</Panel>
			<div class="space-y-4">
				<Panel v-if="!a.is_link" title="URLs to give the vendor">
					<div class="space-y-3 text-sm">
						<div v-if="a.needs_oauth"><div class="label">OAuth redirect URI</div><Copy :text="a.redirect_uri" /></div>
						<div><div class="label">Webhook URL</div><Copy :text="a.webhook_url" /></div>
						<button v-if="a.capabilities.includes('webhooks') && a.status === 'Connected'" class="btn" @click="act('register_webhooks', 'Webhooks registered')">Register webhooks</button>
						<p class="text-xs text-muted">Webhooks need a public HTTPS address. On a laptop, use a tunnel (see docs/runbooks/mac-setup.md).</p>
					</div>
				</Panel>
				<Panel v-if="!a.is_link" title="Health" flush>
					<div class="flex gap-4 px-4 pt-3 text-sm">
						<span>Last sync: {{ fmtDateTime(a.last_sync) || "never" }}</span>
						<span v-for="(n, s) in a.events" :key="s">{{ s }} events: {{ n }}</span>
					</div>
					<table v-if="a.logs.length" class="mt-2 w-full">
						<tbody>
							<tr v-for="l in a.logs" :key="l.name" class="table-row">
								<td class="td">{{ l.direction }} {{ l.entity }}</td>
								<td class="td"><Badge :label="l.status" /></td>
								<td class="td tabular-nums text-muted">+{{ l.created_count }} ~{{ l.updated_count }} ={{ l.skipped_count }} ✕{{ l.failed_count }}</td>
								<td class="td text-right text-muted">{{ fmtDateTime(l.started_at) }}</td>
							</tr>
						</tbody>
					</table>
					<Empty v-else>No syncs yet.</Empty>
				</Panel>
			</div>
		</div>
	</div>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue"
import { call } from "../api"
import Badge from "../components/Badge.vue"
import Copy from "../components/Copy.vue"
import Empty from "../components/Empty.vue"
import Panel from "../components/Panel.vue"
import { fmtDateTime } from "../format"
import { run } from "../store"

const props = defineProps({ name: String })
const a = ref(null)
const f = reactive({})
const C = (m) => `vouchstone_legalcrm.api.connectors.${m}`
function fill(data) {
	a.value = data
	Object.assign(f, { label: data.label, region: data.region, environment: data.environment, client_id: data.client_id || "", client_secret: "", api_key: "", webhook_secret: "", extra_config: data.extra_config || "{}", enabled: !!data.enabled })
}
async function load() {
	fill(await call(C("account_detail"), { account: props.name }, { get: true }))
}
async function save() {
	fill(await run(() => call(C("save_credentials"), { account: props.name, ...f, enabled: f.enabled ? 1 : 0 }), "Saved"))
}
async function test() {
	const r = await run(() => call(C("test"), { account: props.name }))
	if (r.ok) run(async () => r, "Connection works")
	else run(async () => Promise.reject(new Error(r.error)))
	load()
}
async function act(method, msg) {
	const out = await run(() => call(C(method), { account: props.name }), msg)
	if (out && out.name) fill(out)
	else load()
}
async function connect() {
	await call(C("save_credentials"), { account: props.name, ...f, enabled: f.enabled ? 1 : 0 })
	window.location.href = await run(() => call("vouchstone_legalcrm.api.oauth.start", { account: props.name }))
}
onMounted(load)
</script>
