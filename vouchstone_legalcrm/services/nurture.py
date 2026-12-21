"""Nurture sequences: timed follow-ups by email (and SMS where configured)."""

from __future__ import annotations

import frappe
from frappe.utils import add_to_date, get_url, now_datetime

from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.jobs import commit, rollback, savepoint

TRIGGERS = ("Lead created", "Engagement unsigned", "Consultation no-show", "Matter closed")


def _first_name(doctype: str, name: str) -> str:
	if doctype in ("CRM Lead", "CRM Deal"):
		return frappe.db.get_value(doctype, name, "first_name") or ""
	if doctype == "Legal Matter":
		contact = frappe.db.get_value("Legal Matter", name, "client_contact")
		return frappe.db.get_value("Contact", contact, "first_name") if contact else ""
	return ""


def enroll(
	trigger: str,
	doctype: str,
	name: str,
	email: str | None = None,
	phone: str | None = None,
	practice_area: str | None = None,
) -> list[str]:
	if not email and not phone:
		return []
	created = []
	for seq in frappe.get_all(
		"Nurture Sequence", filters={"enabled": 1, "trigger": trigger}, fields=["name", "practice_area"]
	):
		if seq.practice_area and seq.practice_area != practice_area:
			continue
		if frappe.db.exists(
			"Nurture Enrollment",
			{"sequence": seq.name, "reference_doctype": doctype, "reference_name": name, "status": "Active"},
		):
			continue
		steps = frappe.get_all(
			"Nurture Step",
			filters={"parent": seq.name, "parenttype": "Nurture Sequence"},
			fields=["delay_days"],
			order_by="idx asc",
		)
		if not steps:
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Nurture Enrollment",
				"sequence": seq.name,
				"reference_doctype": doctype,
				"reference_name": name,
				"email": email,
				"phone": phone,
				"status": "Active",
				"current_step": 0,
				"next_run_on": add_to_date(now_datetime(), days=steps[0].delay_days or 0),
			}
		).insert(ignore_permissions=True)
		created.append(doc.name)
	return created


def stop(doctype: str, name: str, reason: str) -> None:
	for enrollment in frappe.get_all(
		"Nurture Enrollment",
		filters={"reference_doctype": doctype, "reference_name": name, "status": "Active"},
		pluck="name",
	):
		frappe.db.set_value("Nurture Enrollment", enrollment, {"status": "Stopped", "stop_reason": reason[:140]})


def _unsubscribed(email: str) -> bool:
	return bool(frappe.db.exists("Email Unsubscribe", {"email": email, "global_unsubscribe": 1}))


def _send(enrollment, step) -> None:
	settings = accounts.settings()
	ctx = {
		"first_name": _first_name(enrollment.reference_doctype, enrollment.reference_name) or "there",
		"firm_name": settings.firm_name or "our firm",
		"booking_url": get_url("/book"),
	}
	message = frappe.render_template(step.message, ctx)
	subject = frappe.render_template(step.subject or settings.firm_name or "Update", ctx)
	if step.channel == "Email" and enrollment.email:
		frappe.sendmail(
			recipients=[enrollment.email],
			subject=subject,
			message=message,
			reference_doctype=enrollment.reference_doctype,
			reference_name=enrollment.reference_name,
			send_priority=0,
		)
	elif step.channel == "SMS" and enrollment.phone:
		from vouchstone_legalcrm.services import messaging

		if not messaging.configured():
			frappe.throw("Texting is not set up")  # retried hourly until Twilio details are added
		messaging.send_workflow_text(
			enrollment.reference_doctype, enrollment.reference_name, enrollment.phone, frappe.utils.strip_html(message)
		)
	elif step.channel == "WhatsApp":
		frappe.get_doc(enrollment.reference_doctype, enrollment.reference_name).add_comment(
			"Comment", f"WhatsApp nurture step due: {frappe.utils.strip_html(message)[:500]}"
		)


def run_due() -> int:
	sent = 0
	due = frappe.get_all(
		"Nurture Enrollment",
		filters={"status": "Active", "next_run_on": ["<=", now_datetime()]},
		fields=["name"],
		limit=500,
	)
	for row in due:
		enrollment = frappe.get_doc("Nurture Enrollment", row.name)
		if enrollment.email and _unsubscribed(enrollment.email):
			enrollment.db_set({"status": "Stopped", "stop_reason": "Unsubscribed"})
			continue
		seq = frappe.get_cached_doc("Nurture Sequence", enrollment.sequence)
		steps = list(seq.steps)
		if enrollment.current_step >= len(steps) or not seq.enabled:
			enrollment.db_set("status", "Completed")
			continue
		savepoint()
		try:
			_send(enrollment, steps[enrollment.current_step])
			sent += 1
		except Exception:
			rollback()
			frappe.log_error(f"Vouchstone LegalCRM: nurture step failed for {enrollment.name}")
			# Keep the step and try again in an hour (e.g. email not configured yet).
			enrollment.db_set("next_run_on", add_to_date(now_datetime(), hours=1))
			commit()
			continue
		nxt = enrollment.current_step + 1
		if nxt >= len(steps):
			enrollment.db_set({"current_step": nxt, "status": "Completed", "next_run_on": None})
		else:
			enrollment.db_set(
				{"current_step": nxt, "next_run_on": add_to_date(now_datetime(), days=steps[nxt].delay_days or 0)}
			)
		commit()
	return sent
