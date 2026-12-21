"""Text messages and call tracking through Twilio.

Outbound texts are written by a person on a lead or deal page. Inbound texts and calls arrive on
signed webhooks, are matched to the lead by phone number (or create one), and are kept in the
Communication Log. The two automatic replies are fixed text the firm writes in Settings, not AI.
"""

from __future__ import annotations

import frappe
import requests
from frappe import _
from frappe.utils import cint, now_datetime

from vouchstone_legalcrm.core import telephony
from vouchstone_legalcrm.services import leads

LOG = "Communication Log"
MAX_TEXT = 1200


def settings():
	return frappe.get_cached_doc("Vouchstone LegalCRM Settings")


def configured() -> bool:
	s = settings()
	return bool(
		s.get("twilio_account_sid")
		and s.get("twilio_from_number")
		and s.get_password("twilio_auth_token", raise_exception=False)
	)


def log(**values) -> str:
	values.setdefault("occurred_on", now_datetime())
	values["title"] = f"{values['direction']} {values['channel'].lower()} · {values.get('from_number') or ''}"[:140]
	# System flow: webhook events and staff actions already checked by the caller.
	return frappe.get_doc({"doctype": LOG, **values}).insert(ignore_permissions=True).name


def _deliver(to: str, body: str) -> dict:
	"""POST one message to Twilio. Returns the message resource."""
	s = settings()
	response = requests.post(
		telephony.messages_url(s.twilio_account_sid),
		auth=(s.twilio_account_sid, s.get_password("twilio_auth_token")),
		data={"To": to, "From": telephony.e164(s.twilio_from_number) or s.twilio_from_number, "Body": body},
		timeout=20,
	)
	if response.status_code >= 400:
		frappe.log_error(f"Twilio message failed ({response.status_code})", response.text[:1000])
		frappe.throw(_("The text could not be sent ({0}).").format(response.status_code))
	return response.json()


def send_text(doctype: str, name: str, body: str) -> str:
	if doctype not in ("CRM Lead", "CRM Deal"):
		frappe.throw(_("Texts can be sent from a lead or a deal"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("write")
	if not configured():
		frappe.throw(_("Texting is not set up. Add your Twilio details in Settings."))
	to = telephony.e164(doc.get("mobile_no"))
	body = (body or "").strip()[:MAX_TEXT]
	if not to:
		frappe.throw(_("There is no valid mobile number on this record"))
	if not body:
		frappe.throw(_("Write a message"))
	if opted_out(to):
		frappe.throw(_("This person replied STOP. They must text START before you can text them again."))
	message = _deliver(to, body)
	entry = log(
		channel="Text",
		direction="Outbound",
		status=message.get("status") or "queued",
		from_number=settings().twilio_from_number,
		to_number=to,
		body=body,
		provider_id=message.get("sid"),
		reference_doctype=doctype,
		reference_name=name,
		sent_by=frappe.session.user,
	)
	if doctype == "CRM Lead":
		from vouchstone_legalcrm.services.agent import mark_first_response

		mark_first_response(doc)
		leads.rescore(name)
	return entry


def send_workflow_text(doctype: str, name: str, number: str, body: str) -> str | None:
	"""A firm-written workflow step, sent by the scheduler. Skips people who replied STOP."""
	to = telephony.e164(number)
	if not to or opted_out(to):
		return None
	message = _deliver(to, body[:MAX_TEXT])
	return log(
		channel="Text",
		direction="Outbound",
		status=message.get("status") or "queued",
		from_number=settings().twilio_from_number,
		to_number=to,
		body=body[:MAX_TEXT],
		provider_id=message.get("sid"),
		reference_doctype=doctype,
		reference_name=name,
	)


def opted_out(number: str) -> bool:
	digits = number[-10:]
	return bool(frappe.db.exists("CRM Lead", {"vl_sms_opt_out": 1, "mobile_no": ["like", f"%{digits[-4:]}"]})) and any(
		telephony.e164(n) == number
		for n in frappe.get_all(
			"CRM Lead", filters={"vl_sms_opt_out": 1, "mobile_no": ["like", f"%{digits[-4:]}"]}, pluck="mobile_no"
		)
	)


def find_lead(number: str) -> str | None:
	"""The open lead for this number, else the most recent lead with it."""
	found = leads.find_open_duplicate(None, number)
	if found:
		return found
	for row in frappe.get_all(
		"CRM Lead",
		filters={"mobile_no": ["like", f"%{number[-4:]}"]},
		fields=["name", "mobile_no"],
		order_by="creation desc",
		limit=50,
	):
		if telephony.e164(row.mobile_no) == number:
			return row.name
	return None


def _lead_for(number: str, source: str, message: str = "") -> tuple[str, bool]:
	existing = find_lead(number)
	if existing:
		return existing, False
	result = leads.capture(
		{"name": _("Unknown ({0})").format(number), "phone": number, "message": message, "source": source}
	)
	return result["lead"], True


def _auto_reply(number: str, lead: str, text: str | None) -> None:
	if not text or not configured() or opted_out(number):
		return
	try:
		message = _deliver(number, text[:MAX_TEXT])
	except Exception:
		return  # already logged; an auto-reply must never fail the webhook
	log(
		channel="Text",
		direction="Outbound",
		status="auto-reply",
		from_number=settings().twilio_from_number,
		to_number=number,
		body=text[:MAX_TEXT],
		provider_id=message.get("sid"),
		reference_doctype="CRM Lead",
		reference_name=lead,
	)


def _propose(kind: str, title: str, key: str, lead: str, reason: str) -> None:
	from vouchstone_legalcrm.services import agent

	if agent.enabled():
		agent.propose(
			kind,
			title,
			key,
			priority="High",
			reason=reason,
			reference_doctype="CRM Lead",
			reference_name=lead,
			assign_to=frappe.db.get_value("CRM Lead", lead, "lead_owner"),
		)


def inbound_text(params: dict) -> str | None:
	sid, number, body = (
		params.get("MessageSid"),
		telephony.e164(params.get("From")),
		(params.get("Body") or "")[:MAX_TEXT],
	)
	if not sid or not number or frappe.db.exists(LOG, {"provider_id": sid}):
		return None
	to = telephony.e164(params.get("To"))
	tracked = telephony.parse_tracking(settings().get("tracking_numbers")).get(to)
	word = telephony.keyword(body)
	lead, is_new = _lead_for(number, tracked or "Text message", "" if word else body)
	if word:
		frappe.db.set_value("CRM Lead", lead, "vl_sms_opt_out", 1 if word == "stop" else 0, update_modified=False)
	entry = log(
		channel="Text",
		direction="Inbound",
		status="opt-out" if word == "stop" else "received",
		from_number=number,
		to_number=to,
		body=body,
		provider_id=sid,
		reference_doctype="CRM Lead",
		reference_name=lead,
		tracking_source=tracked,
	)
	if not word:
		name = frappe.db.get_value("CRM Lead", lead, "lead_name") or number
		_propose(
			"Follow up",
			_("New text from {0}").format(name),
			f"text:{sid}",
			lead,
			_("They wrote: {0}").format(body[:200]),
		)
		if is_new:
			_auto_reply(number, lead, settings().get("sms_auto_reply"))
	return entry


def call_twiml(params: dict, action_url: str) -> str:
	"""What to do with a ringing inbound call: ring the firm's line or the voice agent, if one is set."""
	return telephony.dial_twiml(settings().get("call_forward_to") or "", action_url)


def call_finished(params: dict) -> str | None:
	"""Log a finished inbound call. A missed one becomes a lead, a call-back proposal and a text."""
	sid, number = params.get("CallSid"), telephony.e164(params.get("From"))
	status = (params.get("DialCallStatus") or params.get("CallStatus") or "").lower()
	if (
		not sid
		or not number
		or status in ("", "ringing", "in-progress", "queued", "initiated")
		or frappe.db.exists(LOG, {"provider_id": sid})
	):
		return None
	to = telephony.e164(params.get("To"))
	tracked = telephony.parse_tracking(settings().get("tracking_numbers")).get(to)
	lead, _is_new = _lead_for(number, tracked or "Phone call")
	missed = status in telephony.MISSED
	entry = log(
		channel="Call",
		direction="Inbound",
		status="missed" if missed else status,
		from_number=number,
		to_number=to,
		duration_seconds=cint(params.get("DialCallDuration") or params.get("CallDuration")),
		provider_id=sid,
		reference_doctype="CRM Lead",
		reference_name=lead,
		tracking_source=tracked,
	)
	if missed:
		name = frappe.db.get_value("CRM Lead", lead, "lead_name") or number
		_propose(
			"Follow up", _("Missed call from {0}").format(name), f"call:{sid}", lead, _("Call back {0}.").format(number)
		)
		_auto_reply(number, lead, settings().get("missed_call_text"))
	return entry


def log_call(doctype: str, name: str, direction: str, minutes: float, note: str | None) -> str:
	"""A call a person made or took, recorded by hand."""
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("write")
	if doctype not in ("CRM Lead", "CRM Deal") or direction not in ("Inbound", "Outbound"):
		frappe.throw(_("Choose a lead or deal and a direction"))
	entry = log(
		channel="Call",
		direction=direction,
		status="logged",
		from_number=doc.get("mobile_no") if direction == "Inbound" else "",
		to_number=doc.get("mobile_no") if direction == "Outbound" else "",
		body=(note or "").strip()[:MAX_TEXT],
		duration_seconds=max(0, int(float(minutes or 0) * 60)),
		reference_doctype=doctype,
		reference_name=name,
		sent_by=frappe.session.user,
	)
	if doctype == "CRM Lead":
		from vouchstone_legalcrm.services.agent import mark_first_response

		mark_first_response(doc)
		leads.rescore(name)
	return entry


def thread(doctype: str, name: str) -> dict:
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	return {
		"items": frappe.get_all(
			LOG,
			filters={"reference_doctype": doctype, "reference_name": name},
			fields=[
				"name",
				"channel",
				"direction",
				"status",
				"body",
				"duration_seconds",
				"occurred_on",
				"sent_by",
				"tracking_source",
			],
			order_by="occurred_on asc",
			limit=200,
		),
		"configured": configured(),
		"opted_out": bool(doc.get("vl_sms_opt_out")),
		"number": doc.get("mobile_no"),
	}
