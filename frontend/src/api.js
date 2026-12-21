// Thin client for Frappe whitelisted methods.
const csrf = () => document.querySelector('meta[name="csrf-token"]')?.content || window.csrf_token || ""

function errorMessage(data, status) {
	try {
		if (data._server_messages) {
			const msgs = JSON.parse(data._server_messages).map((m) => JSON.parse(m).message)
			return msgs.join(" ").replace(/<[^>]+>/g, " ")
		}
	} catch (e) {
		/* fall through */
	}
	if (data.exception) return String(data.exception).split(":").slice(1).join(":").trim() || data.exception
	return `Request failed (${status})`
}

export async function call(method, args = {}, { get = false } = {}) {
	let url = `/api/method/${method}`
	const opts = { method: get ? "GET" : "POST", headers: { Accept: "application/json", "X-Frappe-CSRF-Token": csrf() } }
	if (get) {
		const params = new URLSearchParams()
		for (const [k, v] of Object.entries(args)) if (v !== undefined && v !== null) params.append(k, typeof v === "object" ? JSON.stringify(v) : v)
		const qs = params.toString()
		if (qs) url += `?${qs}`
	} else {
		opts.headers["Content-Type"] = "application/json"
		opts.body = JSON.stringify(args)
	}
	const res = await fetch(url, opts)
	if (res.status === 403 && res.headers.get("content-type")?.includes("text/html")) {
		window.location.href = "/login?redirect-to=/legalcrm"
		return
	}
	const data = await res.json().catch(() => ({}))
	if (!res.ok) throw new Error(errorMessage(data, res.status))
	return data.message
}

// Multipart upload of one file (field "file") plus plain fields.
export async function upload(method, fields, file) {
	const body = new FormData()
	for (const [k, v] of Object.entries(fields || {})) body.append(k, v)
	body.append("file", file)
	const res = await fetch(`/api/method/${method}`, { method: "POST", headers: { Accept: "application/json", "X-Frappe-CSRF-Token": csrf() }, body })
	const data = await res.json().catch(() => ({}))
	if (!res.ok) throw new Error(errorMessage(data, res.status))
	return data.message
}

export const W = (name) => `vouchstone_legalcrm.api.workspace.${name}`

export function getList(doctype, { fields = ["name"], filters = {}, order_by = "modified desc", limit = 100 } = {}) {
	return call("frappe.client.get_list", { doctype, fields, filters, order_by, limit_page_length: limit })
}
