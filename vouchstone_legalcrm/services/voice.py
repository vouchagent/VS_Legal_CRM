"""Voice intake agent: the CRM side.

The agent itself is a LiveKit worker in ``voice/agent.py`` (ElevenLabs speech, Claude for the
conversation). It talks to the CRM only through the key-protected endpoints in ``api/voice.py``:
it reads the firm's intake script, saves what the caller said as a lead, and files the transcript.
"""

from __future__ import annotations

import json
import secrets

import frappe
from frappe import _
from frappe.utils import cint, getdate

from vouchstone_legalcrm.core.jurisdictions import PLAYBOOKS, resolve
from vouchstone_legalcrm.core.livekit_token import room_token
from vouchstone_legalcrm.services import leads

AGENT_NAME = "vouchstone-intake"
DEFAULT_GREETING = "Thank you for calling {firm}. I'm the firm's virtual intake assistant. I can take down what happened and get you to the right person. May I have your name?"
MAX_TRANSCRIPT = 60000


def settings():
	return frappe.get_cached_doc("Vouchstone LegalCRM Settings")


def configured() -> bool:
	s = settings()
	return bool(
		cint(s.get("voice_enabled"))
		and s.get("livekit_url")
		and s.get("livekit_api_key")
		and s.get_password("livekit_api_secret", raise_exception=False)
	)


def web_call() -> dict:
	"""A short-lived token for one browser call. The token asks LiveKit to send the intake agent."""
	if not configured():
		frappe.throw(_("Voice intake is not available right now"))
	s = settings()
	room = f"intake-{secrets.token_urlsafe(9)}"
	token = room_token(
		s.livekit_api_key,
		s.get_password("livekit_api_secret"),
		room=room,
		identity=f"caller-{secrets.token_hex(4)}",
		name="Caller",
		agent_name=AGENT_NAME,
		metadata={"channel": "web"},
		ttl_seconds=900,
	)
	return {"url": s.livekit_url, "token": token, "room": room}


def config() -> dict:
	"""What the worker needs to run a call: who the firm is and what to ask."""
	s = settings()
	firm = s.firm_name or "the firm"
	areas = frappe.get_all("Practice Area", pluck="name", order_by="name asc")
	questions = {}
	for tpl in frappe.get_all("Intake Form Template", filters={"published": 1}, fields=["name", "practice_area"]):
		if tpl.practice_area:
			questions[tpl.practice_area] = frappe.get_all(
				"Intake Question", filters={"parent": tpl.name}, pluck="label", order_by="idx asc", limit=12
			)
	return {
		"firm_name": firm,
		"greeting": (s.get("voice_greeting") or DEFAULT_GREETING).replace("{firm}", firm),
		"voice_id": s.get("elevenlabs_voice_id") or "",
		"practice_areas": areas,
		"questions": questions,
		"states": sorted(leads_states()),
		"playbook_states": [b.name for b in PLAYBOOKS.values()],
		"booking_url": frappe.utils.get_url("/book") if cint(s.get("booking_enabled")) else "",
	}


def leads_states() -> set[str]:
	from vouchstone_legalcrm.services.jurisdiction import firm_states

	return {PLAYBOOKS[c].name for c in firm_states()}


def save_intake(data: dict) -> dict:
	"""Create (or add to) a lead from what the caller told the agent. System flow: key-authenticated worker."""
	clean = {k: str(v).strip() for k, v in data.items() if v not in (None, "")}
	result = leads.capture(
		{
			"name": clean.get("name"),
			"email": clean.get("email"),
			"phone": clean.get("phone"),
			"practice_area": clean.get("practice_area"),
			"adverse_parties": clean.get("other_parties"),
			"message": clean.get("summary"),
			"source": "Phone call",
		}
	)
	values = {}
	if book := resolve(clean.get("state")):
		values["vl_jurisdiction"] = book.name
	elif clean.get("state"):
		values["vl_jurisdiction"] = clean["state"][:140]
	if clean.get("incident_date"):
		try:
			values["vl_incident_date"] = getdate(clean["incident_date"])
		except Exception:
			pass  # the agent heard something that is not a date; the transcript still has it
	if clean.get("urgency", "").title() in ("Low", "Medium", "High"):
		values["vl_urgency"] = clean["urgency"].title()
	if values:
		lead = frappe.get_doc("CRM Lead", result["lead"])
		lead.update(values)
		lead.save(ignore_permissions=True)  # system flow: saved for the caller by the intake agent
	leads.rescore(result["lead"])
	return result


def call_ended(data: dict) -> dict:
	"""File the transcript on the lead. A call that ended before intake was saved still leaves a record."""
	lead = data.get("lead")
	transcript = data.get("transcript") or []
	if isinstance(transcript, str):
		transcript = json.loads(transcript or "[]")
	lines = []
	for turn in transcript[:400]:
		who = _("Caller") if turn.get("role") == "user" else _("Assistant")
		lines.append(f"<b>{who}:</b> {frappe.utils.escape_html(str(turn.get('text', ''))[:2000])}")
	body = "<br>".join(lines)[:MAX_TRANSCRIPT]
	if not lead or not frappe.db.exists("CRM Lead", lead):
		phone = str(data.get("caller_number") or "").strip()[:30]
		if not phone or not lines:
			return {"lead": None}
		lead = leads.capture({"name": _("Unknown caller"), "phone": phone, "source": "Phone call"})["lead"]
	channel = _("phone") if data.get("channel") == "phone" else _("web call")
	seconds = cint(data.get("duration_seconds"))
	frappe.get_doc("CRM Lead", lead).add_comment(
		"Comment",
		_(
			"Voice intake ({0}, {1} min {2} s). The assistant is an AI; check the details against the transcript."
		).format(channel, seconds // 60, seconds % 60)
		+ "<br><br>"
		+ body,
	)
	return {"lead": lead}
