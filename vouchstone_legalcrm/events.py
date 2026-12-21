"""Document event handlers wired in hooks.py. Keep them thin: enqueue work, do not block saves."""

from __future__ import annotations

import frappe
from frappe.utils import add_to_date, now_datetime

from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.integrations.repository import is_inbound
from vouchstone_legalcrm.jobs import enqueue


def _won(status: str | None) -> bool:
	return bool(status) and frappe.db.get_value("CRM Deal Status", status, "type") == "Won"


def _lost(status: str | None) -> bool:
	return bool(status) and frappe.db.get_value("CRM Deal Status", status, "type") == "Lost"


# ----------------------------------------------------------------- leads
def lead_after_insert(doc, method=None):
	from vouchstone_legalcrm.services.conflicts import enqueue_check
	from vouchstone_legalcrm.services.nurture import enroll

	settings = accounts.settings()
	if settings.auto_conflict_check:
		doc.db_set("vl_conflict_status", "Pending", update_modified=False)
		enqueue_check("CRM Lead", doc.name)
	enroll(
		"Lead created",
		"CRM Lead",
		doc.name,
		email=doc.email,
		phone=doc.mobile_no,
		practice_area=doc.get("vl_practice_area"),
	)
	minutes = int(settings.speed_to_lead_minutes or 15)
	frappe.get_doc(
		{
			"doctype": "CRM Task",
			"title": f"Call back {doc.lead_name or doc.first_name}",
			"priority": "High",
			"status": "Todo",
			"assigned_to": doc.lead_owner,
			"due_date": add_to_date(now_datetime(), minutes=minutes),
			"reference_doctype": "CRM Lead",
			"reference_docname": doc.name,
		}
	).insert(ignore_permissions=True)
	# Triage, routing and the drafted first reply happen off the request.
	enqueue("vouchstone_legalcrm.services.agent.on_new_lead", lead=doc.name)


def lead_on_update(doc, method=None):
	from vouchstone_legalcrm.services.conflicts import enqueue_check

	if not doc.is_new():
		enqueue("vouchstone_legalcrm.services.leads.rescore", lead=doc.name)
	if doc.is_new() or not accounts.settings().auto_conflict_check:
		return
	if (
		doc.has_value_changed("vl_adverse_parties")
		or doc.has_value_changed("lead_name")
		or doc.has_value_changed("organization")
	):
		enqueue_check("CRM Lead", doc.name)


# ----------------------------------------------------------------- deals
def deal_after_insert(doc, method=None):
	from vouchstone_legalcrm.services.conflicts import enqueue_check
	from vouchstone_legalcrm.services.nurture import stop

	if doc.lead:
		# The firm has taken the inquiry on; "still need help?" follow-ups must not reach a client.
		stop("CRM Lead", doc.lead, "Accepted as a deal")
		lead = frappe.db.get_value(
			"CRM Lead",
			doc.lead,
			["vl_practice_area", "vl_adverse_parties", "vl_referrer", "vl_conflict_status", "vl_conflict_check"],
			as_dict=True,
		)
		values = {k: v for k, v in (lead or {}).items() if v and not doc.get(k)}
		if values:
			frappe.db.set_value("CRM Deal", doc.name, values, update_modified=False)
			# Keep the in-memory deal in step, or the next save in the same request looks like
			# the parties changed and triggers a fresh check that discards the lead's sign-off.
			doc.update(values)
	# A check a person already signed off on the lead carries over to the deal: same client,
	# same parties. Re-running it here would discard the sign-off and block the engagement.
	# A later change to the parties still triggers a fresh check (deal_on_update).
	signed_off = bool(doc.lead and lead and lead.vl_conflict_check and lead.vl_conflict_status in ("Clear", "Waived"))
	if accounts.settings().auto_conflict_check and not signed_off:
		enqueue_check("CRM Deal", doc.name)


def _parties_changed(doc) -> bool:
	"""True only when the list of other parties really differs from what was saved before."""
	before = doc.get_doc_before_save()
	if not before:
		return False

	def names(value):
		return sorted(n.strip().lower() for n in (value or "").splitlines() if n.strip())

	return names(before.get("vl_adverse_parties")) != names(doc.get("vl_adverse_parties"))


def deal_on_update(doc, method=None):
	from vouchstone_legalcrm.services.conflicts import enqueue_check
	from vouchstone_legalcrm.services.nurture import stop

	if doc.has_value_changed("status"):
		if _won(doc.status) and not doc.get("vl_legal_matter"):
			enqueue(
				"vouchstone_legalcrm.services.matters.open_matter_for_deal",
				queue="short",
				after_commit=True,
				job_id=f"vouchstone-legalcrm-open-matter-{doc.name}",
				deal_name=doc.name,
			)
		if _lost(doc.status):
			stop("CRM Deal", doc.name, "Deal lost")
			if doc.lead:
				stop("CRM Lead", doc.lead, "Deal lost")
	if not doc.is_new() and _parties_changed(doc) and accounts.settings().auto_conflict_check:
		enqueue_check("CRM Deal", doc.name)


# ----------------------------------------------------------------- matters
def matter_on_update(doc, method=None):
	from vouchstone_legalcrm.services.nurture import enroll

	if doc.has_value_changed("status") and doc.status == "Closed" and not doc.is_new():
		email = frappe.db.get_value("Contact", doc.client_contact, "email_id") if doc.client_contact else None
		enroll("Matter closed", "Legal Matter", doc.name, email=email, practice_area=doc.practice_area)
	if is_inbound() or doc.is_new() or not doc.source_account or not doc.external_id:
		return
	if doc.has_value_changed("description") or doc.has_value_changed("matter_title"):
		enqueue(
			"vouchstone_legalcrm.services.sync.push_matter",
			queue="short",
			after_commit=True,
			job_id=f"vouchstone-legalcrm-push-matter-{doc.name}",
			matter_name=doc.name,
		)


def contact_on_update(doc, method=None):
	if is_inbound() or doc.is_new():
		return
	if not frappe.db.exists("External Reference", {"reference_doctype": "Contact", "reference_name": doc.name}):
		return
	enqueue(
		"vouchstone_legalcrm.services.sync.push_contact",
		queue="short",
		after_commit=True,
		job_id=f"vouchstone-legalcrm-push-contact-{doc.name}",
		contact_name=doc.name,
	)


# ----------------------------------------------------------------- consultations
def consultation_on_update(doc, method=None):
	from vouchstone_legalcrm.services.intake import create_calendar_event, send_confirmation
	from vouchstone_legalcrm.services.nurture import enroll

	if doc.status == "Scheduled" and not doc.event:
		doc.db_set("event", create_calendar_event(doc), update_modified=False)
		try:
			send_confirmation(doc)
		except Exception:
			frappe.log_error(f"Vouchstone LegalCRM: could not email confirmation for {doc.name}")
		if doc.lead:
			_mark_deal_stage(doc.lead, "Consultation scheduled")
	if doc.has_value_changed("status") and doc.status == "No-show" and doc.lead:
		enroll("Consultation no-show", "CRM Lead", doc.lead, email=doc.attendee_email)


def _mark_deal_stage(lead: str, status: str) -> None:
	deal = frappe.db.get_value("CRM Deal", {"lead": lead}, ["name", "status"], as_dict=True)
	if deal and frappe.db.exists("CRM Deal Status", status) and not _won(deal.status) and not _lost(deal.status):
		frappe.db.set_value("CRM Deal", deal.name, "status", status)


def system_settings_on_update(doc, method=None):
	"""Keep background jobs running after the site time zone changes.

	The scheduler stores each job's last run in site-local time. Moving the time zone
	west leaves those stamps in the future, so nothing (mail queue, workflows, sync)
	runs again until the clock catches up, which can be most of a day.
	"""
	frappe.db.sql(
		"update `tabScheduled Job Type` set last_execution = %(now)s where last_execution > %(now)s",
		{"now": now_datetime()},
	)


def email_queue_after_insert(doc, method=None):
	"""Send mail as soon as it is queued instead of waiting minutes for the scheduler's next sweep.

	A person who clicks Send expects the message to leave now. The scheduler remains the fallback.
	"""
	if frappe.flags.in_test or frappe.are_emails_muted():
		return
	enqueue("frappe.email.queue.flush", queue="short", job_id="vouchstone-legalcrm-send-mail")
