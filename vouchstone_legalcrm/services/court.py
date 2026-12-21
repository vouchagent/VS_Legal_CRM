"""Court dockets from CourtListener: watch a docket, store entries, flag new filings."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from vouchstone_legalcrm.core.connectors.base import CAP_COURT
from vouchstone_legalcrm.core.models import ExternalRecord
from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.jobs import commit, rollback, savepoint


def add_court_case(matter: str, docket_number: str, court: str | None = None, account: str | None = None) -> str:
	account = account or accounts.account_for(CAP_COURT, accounts.settings().court_account)
	if not account:
		frappe.throw(_("Connect CourtListener first"))
	connector = accounts.get_connector(account)
	found = connector.find_docket(court or "", docket_number)
	if not found:
		frappe.throw(_("No docket {0} found in {1}").format(docket_number, court or _("any court")))
	case = frappe.get_doc(
		{
			"doctype": "Court Case",
			"matter": matter,
			"case_name": (found.get("case_name") or docket_number)[:140],
			"court": found.get("court") or court,
			"docket_number": found.get("docket_number") or docket_number,
			"court_account": account,
			"courtlistener_docket_id": found["docket_id"],
			"url": found.get("url"),
		}
	).insert()
	case.db_set("alert_id", connector.subscribe_docket(found["docket_id"]))
	backfill(case.name)
	return case.name


def backfill(court_case: str) -> int:
	case = frappe.get_doc("Court Case", court_case)
	connector = accounts.get_connector(case.court_account)
	since = str(case.last_entry_date) if case.last_entry_date else None
	entries = connector.docket_entries(case.courtlistener_docket_id, since=since)
	for entry in entries:
		save_docket_entry(case.court_account, entry, court_case=case.name, flag=bool(since))
	return len(entries)


def save_docket_entry(
	account: str, record: ExternalRecord, court_case: str | None = None, flag: bool = True
) -> str | None:
	external_id = f"cl-{record.external_id}"
	if frappe.db.exists("Docket Entry", {"external_id": external_id}):
		return None
	if not court_case:
		court_case = frappe.db.get_value("Court Case", {"courtlistener_docket_id": record.data.get("docket_id")})
	if not court_case:
		return None
	case = frappe.get_doc("Court Case", court_case)
	entry = frappe.get_doc(
		{
			"doctype": "Docket Entry",
			"court_case": court_case,
			"matter": case.matter,
			"entry_number": str(record.data.get("entry_number") or ""),
			"date_filed": record.data.get("date_filed"),
			"description": record.data.get("description"),
			"document_url": record.data.get("document_url"),
			"external_id": external_id,
		}
	).insert(ignore_permissions=True)
	filed = record.data.get("date_filed")
	if filed and (not case.last_entry_date or getdate(filed) > getdate(case.last_entry_date)):
		case.db_set("last_entry_date", filed)
	if flag:
		frappe.get_doc(
			{
				"doctype": "Legal Deadline",
				"title": f"Review new filing: {(record.data.get('description') or 'docket entry')[:100]}",
				"matter": case.matter,
				"due_date": add_days(nowdate(), 2),
				"deadline_type": "Court",
				"source": "Docket",
				"assigned_to": frappe.db.get_value("Legal Matter", case.matter, "responsible_attorney"),
				"external_id": external_id,
			}
		).insert(ignore_permissions=True)
	return entry.name


def poll_all() -> int:
	total = 0
	for name in frappe.get_all("Court Case", filters={"courtlistener_docket_id": ["is", "set"]}, pluck="name"):
		savepoint()
		try:
			total += backfill(name)
			commit()
		except Exception:
			rollback()
			frappe.log_error(f"Vouchstone LegalCRM: docket poll failed for {name}")
	return total
