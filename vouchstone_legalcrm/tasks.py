"""Scheduled jobs (see scheduler_events in hooks.py)."""

from __future__ import annotations

import frappe
from frappe.utils import add_days, now_datetime

from vouchstone_legalcrm.core.connectors.base import CAP_CONTACTS, CAP_MATTERS
from vouchstone_legalcrm.jobs import commit, rollback, savepoint


def process_due_webhook_events():
	from vouchstone_legalcrm.services.sync import process_due_events

	process_due_events()


def poll_connectors():
	from vouchstone_legalcrm.core.connectors import get
	from vouchstone_legalcrm.services.sync import enqueue_pull

	for row in frappe.get_all(
		"Connector Account",
		filters={"enabled": 1, "status": ["in", ["Connected", "Error"]]},
		fields=["name", "connector"],
	):
		try:
			caps = get(row.connector).capabilities
		except KeyError:
			continue
		if CAP_MATTERS in caps or CAP_CONTACTS in caps:
			enqueue_pull(row.name)


def poll_dockets():
	from vouchstone_legalcrm.services.court import poll_all

	poll_all()


def run_agent():
	from vouchstone_legalcrm.services.agent import sweep

	sweep()


def rescore_leads():
	from vouchstone_legalcrm.services.leads import rescore_open

	rescore_open()


def run_nurture():
	from vouchstone_legalcrm.services.nurture import run_due

	run_due()


def send_consultation_reminders():
	from vouchstone_legalcrm.services.intake import send_reminders

	send_reminders()


def refresh_open_envelopes():
	from vouchstone_legalcrm.services.engagement import refresh_status

	cutoff = add_days(now_datetime(), -30)
	for name in frappe.get_all(
		"Engagement Letter", filters={"status": ["in", ["Sent", "Viewed"]], "sent_on": [">", cutoff]}, pluck="name"
	):
		savepoint()
		try:
			refresh_status(name)
			commit()
		except Exception:
			rollback()
			frappe.log_error(f"Vouchstone LegalCRM: could not refresh envelope status for {name}")


def renew_webhooks():
	from vouchstone_legalcrm.integrations.accounts import get_connector

	for name in frappe.get_all("Connector Account", filters={"enabled": 1, "status": "Connected"}, pluck="name"):
		try:
			get_connector(name).renew_webhooks()
		except Exception:
			frappe.log_error(f"Vouchstone LegalCRM: webhook renewal failed for {name}")


def prune_logs():
	"""Processed webhook payloads older than 90 days are trimmed; the event row stays for audit."""
	cutoff = add_days(now_datetime(), -90)
	frappe.db.set_value(
		"Webhook Event",
		{"status": ["in", ["Processed", "Ignored"]], "creation": ["<", cutoff], "payload": ["is", "set"]},
		"payload",
		"",
		update_modified=False,
	)
