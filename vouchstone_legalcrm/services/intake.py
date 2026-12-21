"""Public intake forms and consultation booking."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.utils import add_to_date, get_datetime, get_url, now_datetime

from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.jobs import enqueue

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LEAD_FIELDS = {"first_name", "last_name", "email", "mobile_no", "phone", "organization", "job_title", "website"}
CUSTOM_LEAD_FIELDS = {
	"vl_practice_area",
	"vl_matter_type",
	"vl_jurisdiction",
	"vl_urgency",
	"vl_adverse_parties",
	"vl_estimated_value",
}


def form_schema(route: str) -> dict:
	tpl = frappe.get_doc("Intake Form Template", route)
	if not tpl.published:
		raise frappe.DoesNotExistError
	return {
		"title": tpl.title,
		"intro": tpl.intro,
		"route": tpl.route,
		"questions": [
			{
				"fieldname": q.fieldname,
				"label": q.label,
				"fieldtype": q.fieldtype,
				"options": [o for o in (q.options or "").split("\n") if o != ""] if q.fieldtype == "Select" else None,
				"required": bool(q.required),
				"show_if_field": q.show_if_field,
				"show_if_value": q.show_if_value,
			}
			for q in tpl.questions
		],
	}


def _visible(q, answers: dict) -> bool:
	if not q.show_if_field:
		return True
	value = answers.get(q.show_if_field)
	if isinstance(value, bool):
		value = "1" if value else "0"
	return str(value or "") == str(q.show_if_value or "")


def validate_answers(tpl, answers: dict) -> dict:
	clean: dict = {}
	errors = []
	for q in tpl.questions:
		if not _visible(q, answers):
			continue
		value = answers.get(q.fieldname)
		if isinstance(value, str):
			value = value.strip()[:5000]
		if q.required and value in (None, "", False):
			errors.append(_("{0} is required").format(q.label))
			continue
		if value in (None, ""):
			continue
		if q.fieldtype == "Email" and not EMAIL_RE.match(str(value)):
			errors.append(_("{0} must be a valid email").format(q.label))
		if q.fieldtype == "Select":
			options = [o for o in (q.options or "").split("\n")]
			if str(value) not in options:
				errors.append(_("{0} has an invalid choice").format(q.label))
		if q.fieldtype == "Check":
			value = 1 if value in (True, 1, "1", "true", "on") else 0
		if q.fieldtype == "Int":
			try:
				value = int(value)
			except (TypeError, ValueError):
				errors.append(_("{0} must be a number").format(q.label))
		clean[q.fieldname] = value
	if errors:
		frappe.throw("<br>".join(errors), title=_("Please check the form"))
	return clean


def submit(route: str, answers: dict, channel: str = "Web", tracking: dict | None = None) -> dict:
	tpl = frappe.get_doc("Intake Form Template", route)
	if not tpl.published:
		frappe.throw(_("This form is not available"))
	clean = validate_answers(tpl, answers)
	lead = frappe.new_doc("CRM Lead")
	notes = []
	for q in tpl.questions:
		if q.fieldname not in clean:
			continue
		target = q.maps_to
		if target in LEAD_FIELDS or target in CUSTOM_LEAD_FIELDS:
			existing = lead.get(target)
			value = clean[q.fieldname]
			lead.set(target, f"{existing}\n{value}" if target == "vl_adverse_parties" and existing else value)
		else:
			notes.append(f"{q.label}: {clean[q.fieldname]}")
	if not lead.first_name:
		frappe.throw(_("A first name is required"))
	if tpl.practice_area and not lead.get("vl_practice_area"):
		lead.vl_practice_area = tpl.practice_area
	if lead.get("vl_practice_area") and not frappe.db.exists("Practice Area", lead.vl_practice_area):
		lead.vl_practice_area = None
	from vouchstone_legalcrm.services.leads import apply_tracking, source_name

	# ?source=Avvo on the form link credits that source; otherwise it is the intake form itself.
	lead.source = source_name((tracking or {}).get("source"), "Intake form")
	apply_tracking(lead, tracking)
	lead.flags.ignore_permissions = True
	lead.insert(ignore_permissions=True)
	if notes:
		frappe.get_doc(
			{
				"doctype": "FCRM Note",
				"title": "Intake answers",
				"content": "<br>".join(frappe.utils.escape_html(n) for n in notes),
				"reference_doctype": "CRM Lead",
				"reference_docname": lead.name,
			}
		).insert(ignore_permissions=True)
	submission = frappe.get_doc(
		{
			"doctype": "Intake Submission",
			"template": tpl.name,
			"lead": lead.name,
			"submitted_on": now_datetime(),
			"channel": channel,
			"answers": json.dumps(clean, indent=1, default=str),
		}
	).insert(ignore_permissions=True)
	if accounts.settings().ai_enabled:
		enqueue(
			"vouchstone_legalcrm.services.ai.summarize_submission",
			queue="short",
			after_commit=True,
			submission=submission.name,
		)
	return {
		"lead": lead.name,
		"message": tpl.thank_you,
		"booking_url": get_url("/book") if accounts.settings().booking_enabled else None,
	}


# ----------------------------------------------------------------- booking
def available_slots(days: int | None = None, now: datetime | None = None) -> list[dict]:
	s = accounts.settings()
	if not s.booking_enabled:
		return []
	minutes = int(s.consult_minutes or 30)
	start_hour, end_hour = int(s.booking_start_hour or 9), int(s.booking_end_hour or 17)
	weekdays = {int(d) for d in (s.booking_weekdays or "0,1,2,3,4").split(",") if d.strip().isdigit()}
	now = now or now_datetime()
	horizon = days or int(s.booking_days_ahead or 14)
	busy = [
		(get_datetime(c.starts_at), get_datetime(c.ends_at))
		for c in frappe.get_all(
			"Consultation",
			filters={
				"status": "Scheduled",
				"starts_at": [">=", now],
				"attorney": s.booking_attorney or ["is", "not set"],
			},
			fields=["starts_at", "ends_at"],
		)
	]
	slots = []
	for day in range(horizon + 1):
		date = (now + timedelta(days=day)).date()
		if date.weekday() not in weekdays:
			continue
		cursor = datetime.combine(date, datetime.min.time()).replace(hour=start_hour)
		day_end = cursor.replace(hour=end_hour)
		while cursor + timedelta(minutes=minutes) <= day_end:
			end = cursor + timedelta(minutes=minutes)
			if cursor > now + timedelta(hours=2) and not any(b0 < end and cursor < b1 for b0, b1 in busy):
				slots.append({"start": cursor.strftime("%Y-%m-%d %H:%M:%S"), "end": end.strftime("%Y-%m-%d %H:%M:%S")})
			cursor = end
	return slots


def book(
	start: str, name: str, email: str, phone: str | None = None, lead: str | None = None, notes: str | None = None
) -> dict:
	s = accounts.settings()
	if not s.booking_enabled:
		frappe.throw(_("Online booking is turned off"))
	if not EMAIL_RE.match(email or ""):
		frappe.throw(_("Enter a valid email"))
	starts = get_datetime(start)
	if start not in {slot["start"] for slot in available_slots()}:
		frappe.throw(_("That time is no longer available. Please pick another."))
	ends = add_to_date(starts, minutes=int(s.consult_minutes or 30))
	if not lead:
		lead = frappe.db.get_value("CRM Lead", {"email": email}, "name", order_by="creation desc")
	if not lead:
		first, _sep, last = (name or "").strip().partition(" ")
		new_lead = frappe.get_doc(
			{"doctype": "CRM Lead", "first_name": first or email, "last_name": last, "email": email, "mobile_no": phone}
		)
		if frappe.db.exists("CRM Lead Source", "Website booking"):
			new_lead.source = "Website booking"
		new_lead.insert(ignore_permissions=True)
		lead = new_lead.name
	consult = frappe.get_doc(
		{
			"doctype": "Consultation",
			"lead": lead,
			"attendee_name": name,
			"attendee_email": email,
			"attendee_phone": phone,
			"attorney": s.booking_attorney,
			"starts_at": starts,
			"ends_at": ends,
			"status": "Scheduled",
			"meeting_url": s.meeting_url,
			"payment_status": "Unpaid" if s.consult_fee else "Not required",
			"notes": (notes or "")[:2000],
		}
	).insert(ignore_permissions=True)
	payment_url = None
	if s.consult_fee:
		from vouchstone_legalcrm.services import payments

		# System flow: a guest booked; the fee request is created for them and emailed.
		request = payments.create("Consultation", consult.name, s.consult_fee, purpose="Consultation fee", system=True)
		payment_url = s.payment_url or payments.pay_url(request)
	return {"consultation": consult.name, "starts_at": start, "payment_url": payment_url}


def create_calendar_event(consult) -> str | None:
	if consult.event:
		return consult.event
	event = frappe.get_doc(
		{
			"doctype": "Event",
			"subject": f"Consultation: {consult.attendee_name}",
			"starts_on": consult.starts_at,
			"ends_on": consult.ends_at,
			"event_type": "Private",
			"description": f"Lead {consult.lead or ''}. {consult.meeting_url or ''}",
		}
	)
	event.insert(ignore_permissions=True)
	if consult.attorney:
		frappe.db.set_value("Event", event.name, "owner", consult.attorney, update_modified=False)
	return event.name


def send_confirmation(consult) -> None:
	settings = accounts.settings()
	when = get_datetime(consult.starts_at).strftime("%A %d %B %Y at %H:%M")
	lines = [
		f"<p>Hi {frappe.utils.escape_html(consult.attendee_name)},</p>",
		f"<p>Your consultation with {settings.firm_name} is booked for <strong>{when}</strong>.</p>",
	]
	if consult.meeting_url:
		lines.append(f'<p>Join here: <a href="{consult.meeting_url}">{consult.meeting_url}</a></p>')
	if consult.payment_status == "Unpaid" and settings.payment_url:
		lines.append(
			f'<p>Please pay the consultation fee before the meeting: <a href="{settings.payment_url}">pay now</a>.</p>'
		)
	frappe.sendmail(
		recipients=[consult.attendee_email],
		subject=f"Consultation booked: {when}",
		message="".join(lines),
		reference_doctype="Consultation",
		reference_name=consult.name,
	)


def send_reminders() -> int:
	window_end = add_to_date(now_datetime(), hours=24)
	due = frappe.get_all(
		"Consultation",
		filters={"status": "Scheduled", "reminder_sent": 0, "starts_at": ["between", [now_datetime(), window_end]]},
		pluck="name",
	)
	for name in due:
		consult = frappe.get_doc("Consultation", name)
		when = get_datetime(consult.starts_at).strftime("%A %d %B at %H:%M")
		frappe.sendmail(
			recipients=[consult.attendee_email],
			subject=f"Reminder: consultation {when}",
			message=f"<p>Hi {frappe.utils.escape_html(consult.attendee_name)},</p><p>This is a reminder of your consultation on {when}.</p>"
			+ (f'<p><a href="{consult.meeting_url}">Join the meeting</a></p>' if consult.meeting_url else ""),
			reference_doctype="Consultation",
			reference_name=name,
		)
		consult.db_set("reminder_sent", 1)
	return len(due)
