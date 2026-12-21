"""Lead-to-matter conversion and the Matter 360 view."""

from __future__ import annotations

import frappe
from frappe.utils import nowdate

from vouchstone_legalcrm.core.conflicts import split_names
from vouchstone_legalcrm.core.connectors.base import CAP_DOCUMENTS, CAP_LINK, CAP_MATTERS
from vouchstone_legalcrm.core.connectors.links import LINK_SPECS, render_link
from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.jobs import enqueue


def open_matter_for_deal(deal_name: str) -> str:
	"""Create the Legal Matter for an engaged deal (idempotent), then sync it out."""
	deal = frappe.get_doc("CRM Deal", deal_name)
	existing = deal.get("vl_legal_matter") or frappe.db.get_value("Legal Matter", {"deal": deal_name})
	if existing:
		return existing
	contact = deal.get("contact")
	if not contact and deal.get("contacts"):
		primary = [r for r in deal.contacts if r.get("is_primary")] or list(deal.contacts)
		contact = primary[0].contact
	client_person = deal.lead_name or f"{deal.first_name or ''} {deal.last_name or ''}".strip()
	client_name = deal.organization or client_person
	title = f"{client_name} - {deal.vl_practice_area}" if deal.get("vl_practice_area") else client_name
	matter = frappe.new_doc("Legal Matter")
	matter.update(
		{
			"matter_title": (title or deal.name)[:140],
			"deal": deal.name,
			"client_contact": contact,
			"client_organization": deal.organization,
			"client_name": client_name,
			"practice_area": deal.get("vl_practice_area"),
			"responsible_attorney": deal.deal_owner,
			"open_date": nowdate(),
			"status": "Open",
		}
	)
	if client_name:
		matter.append(
			"parties",
			{
				"party_name": client_name[:140],
				"role": "Client",
				"contact": contact,
				"organization": deal.organization,
			},
		)
	for adverse in split_names(deal.get("vl_adverse_parties")):
		matter.append("parties", {"party_name": adverse[:140], "role": "Adverse party"})
	settings = accounts.settings()
	matter.source_account = accounts.account_for(CAP_MATTERS, settings.practice_account)
	matter.document_account = accounts.account_for(CAP_DOCUMENTS, settings.document_account)
	matter.insert(ignore_permissions=True)
	frappe.db.set_value("CRM Deal", deal.name, "vl_legal_matter", matter.name, update_modified=False)
	enqueue(
		"vouchstone_legalcrm.services.matters.provision_matter",
		queue="short",
		after_commit=True,
		job_id=f"vouchstone-legalcrm-provision-{matter.name}",
		matter_name=matter.name,
	)
	return matter.name


def provision_matter(matter_name: str) -> dict:
	"""Create the matter in the practice-management system and its document folder."""
	from vouchstone_legalcrm.services.documents import ensure_matter_folder
	from vouchstone_legalcrm.services.sync import push_matter

	result = {}
	matter = frappe.get_doc("Legal Matter", matter_name)
	if matter.source_account and not matter.external_id:
		try:
			result["external_id"] = push_matter(matter_name)
		except Exception as exc:
			frappe.log_error(f"Vouchstone LegalCRM: could not create {matter_name} in the practice-management system")
			matter.add_comment("Comment", f"Could not create the matter in the practice-management system: {exc}")
			result["practice_error"] = str(exc)
	if matter.document_account and not matter.document_folder_id:
		try:
			result["folder"] = ensure_matter_folder(matter_name)
		except Exception as exc:
			frappe.log_error(f"Vouchstone LegalCRM: could not create the document folder for {matter_name}")
			matter.add_comment("Comment", f"Could not create the document folder: {exc}")
			result["folder_error"] = str(exc)
	return result


def link_menu(matter) -> list[dict]:
	"""The 'Open in…' menu: configured link accounts first, then defaults with a URL."""
	values = {
		"matter": matter.matter_title,
		"matter_number": matter.matter_number or matter.name,
		"client": matter.client_name or "",
		"query": matter.client_name or matter.matter_title,
	}
	links = []
	configured = set()
	for row in frappe.get_all(
		"Connector Account", filters={"enabled": 1}, fields=["name", "connector", "account_label"]
	):
		try:
			connector = accounts.get_connector(row.name)
		except KeyError:
			continue
		if CAP_LINK in connector.capabilities:
			url = connector.matter_link(values)
			configured.add(row.connector)
			if url:
				links.append(
					{
						"key": row.connector,
						"label": row.account_label or connector.name,
						"url": url,
						"category": connector.category,
						"tier": connector.tier,
					}
				)
	for spec in LINK_SPECS:
		if spec.key in configured or not spec.url_template:
			continue
		links.append(
			{
				"key": spec.key,
				"label": spec.name,
				"url": render_link(spec.url_template, values),
				"category": spec.category,
				"tier": spec.tier,
			}
		)
	return links


def matter_360(matter_name: str) -> dict:
	matter = frappe.get_doc("Legal Matter", matter_name)
	matter.check_permission("read")
	deal = matter.deal
	return {
		"matter": matter.as_dict(),
		# The matter's own client; whoever may read the matter may see who the client is.
		"client_email": (frappe.db.get_value("CRM Deal", deal, "email") if deal else None) or "",
		"documents": frappe.get_all(
			"Matter Document",
			filters={"matter": matter_name},
			fields=["name", "file_name", "url", "provider", "modified_on", "size"],
			order_by="modified_on desc",
		),
		"deadlines": frappe.get_all(
			"Legal Deadline",
			filters={"matter": matter_name},
			fields=["name", "title", "due_date", "deadline_type", "status", "source"],
			order_by="due_date asc",
		),
		"court_cases": frappe.get_all(
			"Court Case",
			filters={"matter": matter_name},
			fields=["name", "case_name", "court", "docket_number", "url", "last_entry_date"],
		),
		"docket_entries": frappe.get_all(
			"Docket Entry",
			filters={"matter": matter_name},
			fields=["name", "court_case", "entry_number", "date_filed", "description", "document_url"],
			order_by="date_filed desc",
			limit=50,
		),
		"engagement_letters": frappe.get_all(
			"Engagement Letter",
			filters={"deal": deal} if deal else {"name": ""},
			fields=["name", "status", "sent_on", "signed_on", "signed_pdf", "external_url"],
		),
		"conflict_checks": frappe.get_all(
			"Conflict Check",
			filters={"reference_doctype": "CRM Deal", "reference_name": deal} if deal else {"name": ""},
			fields=["name", "status", "highest_severity", "cleared_by", "cleared_on", "docstatus"],
		),
		"messages": frappe.get_all(
			"Portal Message",
			filters={"matter": matter_name},
			fields=["name", "sender", "from_client", "message", "creation"],
			order_by="creation desc",
			limit=50,
		),
		"links": link_menu(matter),
	}
