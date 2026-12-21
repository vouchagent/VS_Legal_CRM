"""The single public webhook endpoint for every connector.

URL: /api/method/vouchstone_legalcrm.api.webhook.receive?account=<Connector Account>&token=<webhook token>

The endpoint verifies the URL token and the vendor signature, stores the raw
event, enqueues processing and answers immediately, so vendors never time out.
"""

from __future__ import annotations

import hashlib
import ipaddress

import frappe
from werkzeug.wrappers import Response

from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.jobs import commit
from vouchstone_legalcrm.services.sync import enqueue_event, store_event


def _text(status: int, body: str = "", headers: dict | None = None, content_type: str = "text/plain") -> Response:
	resp = Response(body, status=status, content_type=content_type)
	for key, value in (headers or {}).items():
		resp.headers[key] = value
	return resp


def _ip_allowed() -> bool:
	allowlist = [line.strip() for line in (accounts.settings().webhook_ip_allowlist or "").splitlines() if line.strip()]
	if not allowlist:
		return True
	ip = frappe.local.request_ip
	try:
		addr = ipaddress.ip_address(ip)
		return any(addr in ipaddress.ip_network(entry, strict=False) for entry in allowlist)
	except ValueError:
		return False


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def receive(account: str | None = None, token: str | None = None, **kwargs) -> Response:
	request = frappe.local.request
	body = request.get_data() or b""
	headers = {k: v for k, v in request.headers.items()}
	query = {k: v for k, v in request.args.items()}

	if not account or not frappe.db.exists("Connector Account", account):
		return _text(404, "unknown account")
	if not _ip_allowed():
		return _text(403, "forbidden")
	doc = frappe.get_cached_doc("Connector Account", account)
	if not doc.enabled:
		return _text(410, "account disabled")
	connector = accounts.get_connector(doc)
	if not query.get("token") or query.get("token") != (doc.webhook_token or ""):
		return _text(401, "bad token")

	handshake = connector.handshake(headers, body, query)
	if handshake is not None:
		return _text(handshake.status, handshake.body, handshake.headers, handshake.content_type)
	if request.method == "GET":
		return _text(200, "ok")

	if not connector.verify_webhook(headers, body, query):
		return _text(401, "bad signature")

	lower = {k.lower(): v for k, v in headers.items()}
	idem = lower.get("idempotency-key") or lower.get("x-request-id") or lower.get("box-delivery-id") or ""
	digest = hashlib.sha256(account.encode() + b":" + idem.encode() + b":" + body).hexdigest()
	event_type = lower.get("x-event-type") or connector.key
	name = store_event(account, event_type, headers, body, digest)
	if name:
		enqueue_event(name)
	commit()
	return _text(200, "ok")
