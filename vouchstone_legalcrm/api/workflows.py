"""Outreach workflows: timed, firm-written follow-ups (the Nurture Sequence records) shown as a flow."""

from __future__ import annotations

import json
import re

import frappe
from frappe import _
from frappe.utils import cint

from vouchstone_legalcrm.services.nurture import TRIGGERS


def _to_text(message: str | None) -> str:
	"""Stored email steps use <br> for line breaks; the editor shows plain lines."""
	return re.sub(r"(?i)<br\s*/?>", "\n", message or "")


def _to_html(message: str) -> str:
	"""Line breaks typed in the editor must survive in an HTML email."""
	return _to_text(message).replace("\r\n", "\n").replace("\n", "<br>")


MANAGERS = ["System Manager", "Sales Manager"]
CHANNELS = ("Email", "SMS")
STARTERS = [
	{
		"sequence_name": "New inquiry follow-up",
		"trigger": "Lead created",
		"steps": [
			{
				"delay_days": 0,
				"channel": "Email",
				"subject": "We received your inquiry",
				"message": "Hi {{ first_name }},<br><br>Thank you for contacting {{ firm_name }}. We have your inquiry and will be in touch shortly. You can also pick a time to talk: {{ booking_url }}<br><br>Until we confirm in writing that we can act for you, we do not yet represent you.",
			},
			{
				"delay_days": 2,
				"channel": "SMS",
				"subject": "",
				"message": "{{ firm_name }}: we tried to reach you about your inquiry. Book a time that suits you: {{ booking_url }} Reply STOP to opt out.",
			},
			{
				"delay_days": 5,
				"channel": "Email",
				"subject": "Still need help?",
				"message": "Hi {{ first_name }},<br><br>We have not been able to connect. If you still need help, reply to this email or book a call: {{ booking_url }}",
			},
		],
	},
	{
		"sequence_name": "Unsigned engagement letter",
		"trigger": "Engagement unsigned",
		"steps": [
			{
				"delay_days": 2,
				"channel": "Email",
				"subject": "Your engagement letter is waiting",
				"message": "Hi {{ first_name }},<br><br>Your engagement letter from {{ firm_name }} is ready to sign. We cannot begin work until it is signed. Reply here if you have questions.",
			},
			{
				"delay_days": 4,
				"channel": "SMS",
				"subject": "",
				"message": "{{ firm_name }}: a reminder that your engagement letter is waiting for your signature. Reply STOP to opt out.",
			},
		],
	},
	{
		"sequence_name": "Missed consultation",
		"trigger": "Consultation no-show",
		"steps": [
			{
				"delay_days": 0,
				"channel": "Email",
				"subject": "Sorry we missed you",
				"message": "Hi {{ first_name }},<br><br>We missed you at your consultation. You can pick a new time here: {{ booking_url }}",
			}
		],
	},
	{
		"sequence_name": "After the matter closes",
		"trigger": "Matter closed",
		"steps": [
			{
				"delay_days": 7,
				"channel": "Email",
				"subject": "Thank you from {{ firm_name }}",
				"message": "Hi {{ first_name }},<br><br>Thank you for trusting {{ firm_name }}. If you know someone who needs help, we would be glad to speak with them.",
			}
		],
	},
]


@frappe.whitelist()
def overview() -> dict:
	frappe.only_for([*MANAGERS, "Sales User"])
	rows = []
	for seq in frappe.get_list(
		"Nurture Sequence",
		fields=["name", "sequence_name", "enabled", "trigger", "practice_area"],
		order_by="creation asc",
	):
		doc = frappe.get_doc("Nurture Sequence", seq.name)
		counts = {
			r.status: r.n
			for r in frappe.get_all(
				"Nurture Enrollment",
				filters={"sequence": seq.name},
				fields=["status", "count(name) as n"],
				group_by="status",
			)
		}
		rows.append(
			{
				**seq,
				"steps": [
					{
						"delay_days": s.delay_days or 0,
						"channel": s.channel,
						"subject": s.subject or "",
						"message": _to_text(s.message),
					}
					for s in doc.steps
				],
				"active": counts.get("Active", 0),
				"completed": counts.get("Completed", 0),
				"stopped": counts.get("Stopped", 0),
			}
		)
	from vouchstone_legalcrm.services import messaging

	have = {r["sequence_name"] for r in rows}
	return {
		"workflows": rows,
		"triggers": list(TRIGGERS),
		"starters": [
			{**s, "steps": [{**step, "message": _to_text(step["message"])} for step in s["steps"]]}
			for s in STARTERS
			if s["sequence_name"] not in have
		],
		"texting": messaging.configured(),
		"can_edit": bool(set(frappe.get_roles()) & set(MANAGERS)),
	}


@frappe.whitelist(methods=["POST"])
def save(workflow: str | dict) -> str:
	"""Create or update a workflow. Messages are the firm's own wording; nothing here is AI-written."""
	frappe.only_for(MANAGERS)
	data = json.loads(workflow) if isinstance(workflow, str) else workflow
	title = (data.get("sequence_name") or "").strip()[:140]
	if not title:
		frappe.throw(_("Give the workflow a name"))
	if data.get("trigger") not in TRIGGERS:
		frappe.throw(_("Choose when the workflow starts"))
	steps = []
	for step in (data.get("steps") or [])[:12]:
		message = (step.get("message") or "").strip()[:5000]
		if not message:
			frappe.throw(_("Every step needs a message"))
		if step.get("channel") not in CHANNELS:
			frappe.throw(_("A step is sent by email or text"))
		steps.append(
			{
				"delay_days": max(0, min(cint(step.get("delay_days")), 365)),
				"channel": step["channel"],
				"subject": (step.get("subject") or "").strip()[:140],
				"message": _to_html(message) if step["channel"] == "Email" else message,
			}
		)
	if not steps:
		frappe.throw(_("Add at least one step"))
	doc = frappe.get_doc("Nurture Sequence", data["name"]) if data.get("name") else frappe.new_doc("Nurture Sequence")
	area = data.get("practice_area") or None
	if area and not frappe.db.exists("Practice Area", area):
		frappe.throw(_("Unknown practice area"))
	doc.update(
		{
			"sequence_name": title,
			"trigger": data["trigger"],
			"practice_area": area,
			"enabled": 1 if cint(data.get("enabled")) else 0,
		}
	)
	doc.set("steps", steps)
	doc.save()
	return doc.name


@frappe.whitelist(methods=["POST"])
def set_enabled(name: str, enabled: bool) -> int:
	frappe.only_for(MANAGERS)
	doc = frappe.get_doc("Nurture Sequence", name)
	doc.enabled = 1 if cint(enabled) else 0
	doc.save()
	return doc.enabled
