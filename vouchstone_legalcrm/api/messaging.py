"""Texting and calls: staff endpoints and the two Twilio webhooks."""

from __future__ import annotations

import frappe
from werkzeug.wrappers import Response

from vouchstone_legalcrm.core import telephony
from vouchstone_legalcrm.jobs import commit
from vouchstone_legalcrm.services import messaging


def _staff() -> None:
	if frappe.session.user == "Guest" or frappe.db.get_value("User", frappe.session.user, "user_type") != "System User":
		frappe.throw(frappe._("Not permitted"), frappe.PermissionError)


@frappe.whitelist()
def thread(doctype: str, name: str) -> dict:
	_staff()
	return messaging.thread(doctype, name)


@frappe.whitelist()
def conversations(limit: int = 400) -> list[dict]:
	"""One row per person: their latest text or call, and whether the last word was theirs (needs a reply)."""
	_staff()
	rows = frappe.get_all(
		"Communication Log",
		fields=[
			"name",
			"channel",
			"direction",
			"status",
			"body",
			"from_number",
			"to_number",
			"occurred_on",
			"creation",
			"reference_doctype",
			"reference_name",
			"duration_seconds",
		],
		order_by="creation desc",
		limit=min(frappe.utils.cint(limit) or 400, 1000),
	)
	# Only threads on records this person may open (ethical walls apply through get_list).
	allowed = {
		dt: set(
			frappe.get_list(
				dt,
				filters={"name": ["in", list({r.reference_name for r in rows if r.reference_doctype == dt})]},
				pluck="name",
				limit_page_length=1000,
			)
		)
		for dt in ("CRM Lead", "CRM Deal")
	}
	out = {}
	for r in rows:
		if r.reference_doctype and r.reference_name not in allowed.get(r.reference_doctype, set()):
			continue
		number = r.from_number if r.direction == "Inbound" else r.to_number
		key = (r.reference_doctype, r.reference_name) if r.reference_name else ("", number)
		if key in out:
			out[key]["count"] += 1
			continue
		title = frappe.db.get_value(r.reference_doctype, r.reference_name, "lead_name") if r.reference_name else None
		missed = r.channel == "Call" and r.direction == "Inbound" and (r.status or "") in telephony.MISSED
		out[key] = {
			"doctype": r.reference_doctype,
			"name": r.reference_name,
			"title": title or number or frappe._("Unknown"),
			"number": number,
			"channel": r.channel,
			"direction": r.direction,
			"preview": (r.body or "")[:140] or (frappe._("Missed call") if missed else frappe._("Call")),
			"at": r.occurred_on or r.creation,
			"needs_reply": r.direction == "Inbound" and (r.channel == "Text" or missed),
			"count": 1,
		}
	return list(out.values())


@frappe.whitelist(methods=["POST"])
def send_text(doctype: str, name: str, body: str) -> dict:
	_staff()
	messaging.send_text(doctype, name, body)
	return messaging.thread(doctype, name)


@frappe.whitelist(methods=["POST"])
def log_call(doctype: str, name: str, direction: str = "Outbound", minutes: float = 0, note: str | None = None) -> dict:
	_staff()
	messaging.log_call(doctype, name, direction, minutes, note)
	return messaging.thread(doctype, name)


def _twiml(body: str = telephony.EMPTY_TWIML, status: int = 200) -> Response:
	return Response(body, status=status, content_type="text/xml")


def _verified() -> dict | None:
	"""The POST fields if Twilio signed this request with the firm's auth token, else None."""
	request = frappe.local.request
	params = {k: v for k, v in request.form.items()}
	token = messaging.settings().get_password("twilio_auth_token", raise_exception=False)
	url = frappe.utils.get_url(request.full_path.rstrip("?"))
	return (
		params if telephony.verify_twilio(token or "", url, params, request.headers.get("X-Twilio-Signature")) else None
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def twilio_sms(**kwargs) -> Response:
	params = _verified()
	if params is None:
		return _twiml(status=403)
	messaging.inbound_text(params)
	commit()
	return _twiml()


@frappe.whitelist(allow_guest=True, methods=["POST"])
def twilio_call(**kwargs) -> Response:
	"""Set as the number's voice URL. First request: say where to ring. Later requests: log the outcome."""
	params = _verified()
	if params is None:
		return _twiml(status=403)
	done = frappe.local.request.args.get("stage") == "done"
	if not done and (params.get("CallStatus") or "").lower() == "ringing":
		action = frappe.utils.get_url("/api/method/vouchstone_legalcrm.api.messaging.twilio_call?stage=done")
		twiml = messaging.call_twiml(params, action)
		if twiml != telephony.EMPTY_TWIML:
			return _twiml(twiml)
		params = {**params, "CallStatus": "no-answer"}  # nowhere to ring: treat as missed so someone calls back
	messaging.call_finished(params)
	commit()
	return _twiml()
