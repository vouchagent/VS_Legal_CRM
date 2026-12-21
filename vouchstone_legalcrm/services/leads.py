"""Lead management: scoring, capture from outside sources, edits and email from the lead page."""

from __future__ import annotations

import json
import re

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, now_datetime, time_diff_in_seconds

from vouchstone_legalcrm.core.scoring import LeadFacts, score_lead

EDITABLE = (
	"first_name",
	"last_name",
	"email",
	"mobile_no",
	"organization",
	"source",
	"status",
	"lead_owner",
	"vl_practice_area",
	"vl_matter_type",
	"vl_jurisdiction",
	"vl_incident_date",
	"vl_urgency",
	"vl_estimated_value",
	"vl_adverse_parties",
	"vl_referrer",
)
LINKS = {
	"source": "CRM Lead Source",
	"status": "CRM Lead Status",
	"lead_owner": "User",
	"vl_practice_area": "Practice Area",
	"vl_referrer": "Referrer",
}


# ----------------------------------------------------------------- scoring
def facts_for(lead) -> LeadFacts:
	return LeadFacts(
		has_email=bool(lead.get("email")),
		has_phone=bool(lead.get("mobile_no")),
		practice_area=lead.get("vl_practice_area"),
		has_matter_detail=bool(lead.get("vl_matter_type") or lead.get("vl_intake_summary")),
		has_jurisdiction=bool(lead.get("vl_jurisdiction")),
		has_adverse_parties=bool(lead.get("vl_adverse_parties")),
		urgency=lead.get("vl_urgency"),
		source=lead.get("source"),
		consultation_booked=bool(
			frappe.db.exists("Consultation", {"lead": lead.name, "status": ["in", ["Scheduled", "Completed"]]})
		),
		intake_form_completed=bool(frappe.db.exists("Intake Submission", {"lead": lead.name})),
		estimated_value=flt(lead.get("vl_estimated_value")),
		conflict_status=lead.get("vl_conflict_status"),
		responded=bool(lead.get("first_responded_on")),
		age_days=time_diff_in_seconds(now_datetime(), lead.creation) / 86400 if lead.get("creation") else 0,
		ai_fit_score=cint(lead.get("vl_fit_score")) if lead.get("vl_fit_score") else None,
	)


def rescore(lead: str) -> dict | None:
	"""Recompute and store a lead's score. Written with set_value so it never re-triggers save hooks."""
	if not frappe.db.exists("CRM Lead", lead):
		return None
	doc = frappe.get_doc("CRM Lead", lead)
	result = score_lead(facts_for(doc))
	values = {
		"vl_lead_score": result.score,
		"vl_lead_grade": result.grade,
		"vl_score_reasons": json.dumps(result.reasons),
	}
	if (doc.get("vl_lead_score"), doc.get("vl_lead_grade"), doc.get("vl_score_reasons")) != tuple(values.values()):
		frappe.db.set_value("CRM Lead", lead, values, update_modified=False)
	return {"score": result.score, "grade": result.grade, "reasons": result.reasons}


def rescore_open() -> int:
	"""Daily: scores decay when nobody responds, so open leads are re-scored."""
	names = frappe.get_all(
		"CRM Lead",
		filters={"converted": 0, "creation": [">", add_days(now_datetime(), -120)]},
		pluck="name",
		limit=5000,
	)
	for name in names:
		rescore(name)
	return len(names)


# ----------------------------------------------------------------- edits
def update(lead: str, values: dict) -> dict:
	doc = frappe.get_doc("CRM Lead", lead)
	doc.check_permission("write")
	for field, value in values.items():
		if field not in EDITABLE:
			continue
		value = value.strip()[:2000] if isinstance(value, str) else value
		if field in LINKS and value and not frappe.db.exists(LINKS[field], value):
			frappe.throw(_("{0} is not a known {1}").format(value, LINKS[field]))
		doc.set(field, value or None)
	if not doc.first_name:
		frappe.throw(_("A first name is required"))
	if doc.email and not frappe.utils.validate_email_address(doc.email):
		frappe.throw(_("That email address does not look right"))
	doc.save()
	rescore(lead)
	return doc.as_dict()


def send_email(doctype: str, name: str, subject: str, message: str) -> None:
	"""An email written by a person from a lead or deal page, kept on the timeline."""
	if doctype not in ("CRM Lead", "CRM Deal"):
		frappe.throw(_("Email can be sent from a lead or a deal"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("write")
	if not doc.email:
		frappe.throw(_("There is no email address on this record"))
	subject, message = (subject or "").strip()[:140], (message or "").strip()[:20000]
	if not subject or not message:
		frappe.throw(_("Write a subject and a message"))
	html = frappe.utils.escape_html(message).replace("\n", "<br>")
	frappe.sendmail(
		recipients=[doc.email], subject=subject, message=html, reference_doctype=doctype, reference_name=name
	)
	doc.add_comment(
		"Comment",
		_("Email to {0} · <b>{1}</b><br><br>{2}").format(
			frappe.utils.escape_html(doc.email), frappe.utils.escape_html(subject), html
		),
	)
	if doctype == "CRM Lead":
		from vouchstone_legalcrm.services.agent import mark_first_response

		mark_first_response(doc)
		rescore(name)


# ----------------------------------------------------------------- capture
def _digits(phone: str | None) -> str:
	return re.sub(r"\D", "", phone or "")[-10:]


def find_open_duplicate(email: str | None, phone: str | None) -> str | None:
	"""The same person asking again within 30 days is one inquiry, not two."""
	since = add_days(now_datetime(), -30)
	if email:
		name = frappe.db.get_value("CRM Lead", {"email": email, "converted": 0, "creation": [">", since]}, "name")
		if name:
			return name
	digits = _digits(phone)
	if len(digits) >= 7:
		for row in frappe.get_all(
			"CRM Lead",
			filters={"converted": 0, "creation": [">", since], "mobile_no": ["like", f"%{digits[-4:]}"]},
			fields=["name", "mobile_no"],
			limit=50,
		):
			if _digits(row.mobile_no) == digits:
				return row.name
	return None


def source_name(source: str | None, default: str | None = None) -> str | None:
	"""Match a source by name, ignoring case; unknown sources are not created by outside callers."""
	for candidate in (source, default):
		if not candidate:
			continue
		name = frappe.db.get_value("CRM Lead Source", {"source_name": candidate.strip()[:140]}, "name")
		if name:
			return name
	return None


def apply_tracking(lead, tracking: dict | None) -> None:
	tracking = tracking or {}
	for field in ("utm_source", "utm_medium", "utm_campaign"):
		if tracking.get(field):
			lead.set(f"vl_{field}", str(tracking[field])[:140])
	if tracking.get("landing_page"):
		lead.vl_landing_page = str(tracking["landing_page"])[:500]


def capture(data: dict) -> dict:
	"""Create a lead from an outside source (website form, ads lead form, directory, answering service, Zapier)."""
	clean = {k: str(v).strip() for k, v in data.items() if v not in (None, "")}
	first, last = clean.get("first_name", ""), clean.get("last_name", "")
	if not first and clean.get("name"):
		parts = clean["name"].split()
		first, last = parts[0], " ".join(parts[1:])
	email, phone = clean.get("email", "")[:140].lower(), clean.get("phone", "")[:30]
	if email and not frappe.utils.validate_email_address(email):
		email = ""
	if not first or not (email or _digits(phone)):
		frappe.throw(_("A name and an email or phone number are required"))
	message = clean.get("message", "")[:4000]
	source = source_name(clean.get("source"), "Website")
	note = _("New inquiry via {0}").format(clean.get("source") or source or _("capture link"))
	if message:
		note += ":<br>" + frappe.utils.escape_html(message).replace("\n", "<br>")

	existing = find_open_duplicate(email, phone)
	if existing:
		# System flow: an outside source posted with the firm's capture key.
		frappe.get_doc("CRM Lead", existing).add_comment("Comment", note)
		rescore(existing)
		return {"lead": existing, "duplicate": True}
	lead = frappe.new_doc("CRM Lead")
	lead.update(
		{
			"first_name": first[:100],
			"last_name": last[:100],
			"email": email or None,
			"mobile_no": phone or None,
			"source": source,
		}
	)
	area = clean.get("practice_area")
	if area and frappe.db.exists("Practice Area", area):
		lead.vl_practice_area = area
	if clean.get("adverse_parties"):
		lead.vl_adverse_parties = clean["adverse_parties"][:1000]
	if message:
		lead.vl_matter_type = message[:140]
	apply_tracking(lead, clean)
	# System flow: an outside source posted with the firm's capture key.
	lead.insert(ignore_permissions=True)
	lead.add_comment("Comment", note)
	return {"lead": lead.name, "duplicate": False}
