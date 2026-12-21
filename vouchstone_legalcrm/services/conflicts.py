"""Conflict checks: gather every known party, run the matcher, record the result."""

from __future__ import annotations

import frappe
from frappe.utils import now_datetime

from vouchstone_legalcrm.core.conflicts import (
	ROLE_ADVERSE,
	ROLE_CLIENT,
	ROLE_OTHER,
	ROLE_PROSPECT,
	KnownParty,
	SearchName,
	find_conflicts,
	split_names,
)
from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.jobs import enqueue

WON = "Won"


def _won_statuses() -> set[str]:
	return set(frappe.get_all("CRM Deal Status", filters={"type": WON}, pluck="name"))


def known_parties() -> list[KnownParty]:
	"""Every person and company the firm has a relationship with, with their role."""
	parties: list[KnownParty] = []
	won = _won_statuses()

	for lead in frappe.get_all(
		"CRM Lead",
		fields=["name", "lead_name", "first_name", "last_name", "organization", "vl_adverse_parties", "converted"],
	):
		if lead.converted:
			continue  # the deal carries it forward
		person = lead.lead_name or f"{lead.first_name or ''} {lead.last_name or ''}".strip()
		if person:
			parties.append(KnownParty(person, "CRM Lead", lead.name, ROLE_PROSPECT))
		if lead.organization:
			parties.append(KnownParty(lead.organization, "CRM Lead", lead.name, ROLE_PROSPECT))
		for adverse in split_names(lead.vl_adverse_parties):
			parties.append(KnownParty(adverse, "CRM Lead", lead.name, ROLE_ADVERSE))

	for deal in frappe.get_all(
		"CRM Deal",
		fields=["name", "lead_name", "first_name", "last_name", "organization", "status", "vl_adverse_parties"],
	):
		role = ROLE_CLIENT if deal.status in won else ROLE_PROSPECT
		person = deal.lead_name or f"{deal.first_name or ''} {deal.last_name or ''}".strip()
		if person:
			parties.append(KnownParty(person, "CRM Deal", deal.name, role))
		if deal.organization:
			parties.append(KnownParty(deal.organization, "CRM Deal", deal.name, role))
		for adverse in split_names(deal.vl_adverse_parties):
			parties.append(KnownParty(adverse, "CRM Deal", deal.name, ROLE_ADVERSE))

	matter_clients = set(
		frappe.get_all("Legal Matter", filters={"client_contact": ["is", "set"]}, pluck="client_contact")
	)
	for contact in frappe.get_all("Contact", fields=["name", "full_name", "first_name", "last_name", "vl_party_role"]):
		full = contact.full_name or f"{contact.first_name or ''} {contact.last_name or ''}".strip()
		if not full:
			continue
		role = ROLE_CLIENT if contact.name in matter_clients else (contact.vl_party_role or ROLE_OTHER)
		parties.append(KnownParty(full, "Contact", contact.name, role))

	org_clients = set(
		frappe.get_all("Legal Matter", filters={"client_organization": ["is", "set"]}, pluck="client_organization")
	)
	for org in frappe.get_all("CRM Organization", pluck="name"):
		parties.append(KnownParty(org, "CRM Organization", org, ROLE_CLIENT if org in org_clients else ROLE_OTHER))

	for matter in frappe.get_all("Legal Matter", fields=["name", "client_name"]):
		if matter.client_name:
			parties.append(KnownParty(matter.client_name, "Legal Matter", matter.name, ROLE_CLIENT))
	for row in frappe.get_all(
		"Matter Party", filters={"parenttype": "Legal Matter"}, fields=["parent", "party_name", "role", "aliases"]
	):
		aliases = tuple(split_names(row.aliases))
		parties.append(KnownParty(row.party_name, "Legal Matter", row.parent, row.role or ROLE_OTHER, aliases=aliases))
	return parties


def _subject(reference_doctype: str, reference_name: str) -> tuple[list[str], list[str], set[tuple[str, str]], str]:
	"""Names to search for a lead or deal, plus records to exclude (itself and its twin)."""
	doc = frappe.get_doc(reference_doctype, reference_name)
	person = doc.get("lead_name") or f"{doc.get('first_name') or ''} {doc.get('last_name') or ''}".strip()
	prospects = [n for n in (person, doc.get("organization")) if n]
	adverse = split_names(doc.get("vl_adverse_parties"))
	exclude = {(reference_doctype, reference_name)}
	if reference_doctype == "CRM Deal" and doc.get("lead"):
		exclude.add(("CRM Lead", doc.lead))
	if reference_doctype == "CRM Lead":
		for deal in frappe.get_all("CRM Deal", filters={"lead": reference_name}, pluck="name"):
			exclude.add(("CRM Deal", deal))
	contacts = {doc.get("contact")} | {row.contact for row in (doc.get("contacts") or []) if row.get("contact")}
	if reference_doctype == "CRM Deal" and doc.get("lead"):
		email = frappe.db.get_value("CRM Lead", doc.lead, "email")
		if email:
			contacts.add(frappe.db.get_value("Contact Email", {"email_id": email, "parenttype": "Contact"}, "parent"))
	for contact in contacts:
		if contact:
			exclude.add(("Contact", contact))
	return prospects, adverse, exclude, doc.get("organization") or ""


def run_check(reference_doctype: str, reference_name: str) -> str:
	"""Create or refresh the draft Conflict Check for a lead or deal. Returns its name."""
	settings = accounts.settings()
	prospects, adverse, exclude, organization = _subject(reference_doctype, reference_name)
	if organization:
		exclude.add(("CRM Organization", organization))
	searches = [SearchName(n, ROLE_PROSPECT) for n in prospects] + [SearchName(n, ROLE_ADVERSE) for n in adverse]
	result = find_conflicts(
		searches, known_parties(), threshold=float(settings.conflict_threshold or 88), exclude=exclude
	)

	existing = frappe.db.get_value(
		"Conflict Check", {"reference_doctype": reference_doctype, "reference_name": reference_name, "docstatus": 0}
	)
	check = frappe.get_doc("Conflict Check", existing) if existing else frappe.new_doc("Conflict Check")
	check.reference_doctype = reference_doctype
	check.reference_name = reference_name
	check.prospect_names = "\n".join(prospects)
	check.adverse_names = "\n".join(adverse)
	check.run_on = now_datetime()
	previous = {(h.searched_name, h.matched_doctype, h.matched_record): h.disposition for h in check.hits}
	check.set("hits", [])
	for hit in result.hits:
		check.append(
			"hits",
			{
				"searched_name": hit.searched_name,
				"searched_role": hit.searched_role,
				"matched_name": hit.matched_name,
				"matched_role": hit.matched_role,
				"matched_doctype": hit.matched_doctype,
				"matched_record": hit.matched_record,
				"match_type": hit.match_type,
				"score": hit.score,
				"severity": hit.severity,
				"source": hit.source,
				"disposition": previous.get(
					(hit.searched_name, hit.matched_doctype, hit.matched_record), "Not reviewed"
				),
			},
		)
	for hit in _court_hits(settings, adverse + prospects):
		check.append("hits", hit)
	check.status = "Possible Conflict" if check.hits else "Clear"
	check.highest_severity = result.highest_severity or ("Low" if check.hits else None)
	check.save(ignore_permissions=True)
	frappe.db.set_value(
		reference_doctype,
		reference_name,
		{"vl_conflict_status": check.status, "vl_conflict_check": check.name},
		update_modified=False,
	)
	return check.name


def _court_hits(settings, names: list[str]) -> list[dict]:
	"""Optional: litigation history from CourtListener as low-severity, informational hits."""
	if not settings.search_court_data or not settings.court_account or not names:
		return []
	try:
		connector = accounts.get_connector(settings.court_account)
		hits = []
		for name in names[:5]:
			for row in connector.search_parties(name)[:5]:
				hits.append(
					{
						"searched_name": name,
						"searched_role": "",
						"matched_name": (row.get("name") or "")[:140],
						"matched_role": "Court record",
						"match_type": "Fuzzy",
						"score": 0,
						"severity": "Low",
						"source": (row.get("url") or "CourtListener")[:140],
						"disposition": "Not reviewed",
					}
				)
		return hits
	except Exception:
		frappe.log_error("Vouchstone LegalCRM: CourtListener party search failed")
		return []


def enqueue_check(reference_doctype: str, reference_name: str) -> None:
	enqueue(
		"vouchstone_legalcrm.services.conflicts.run_check",
		queue="short",
		job_id=f"vouchstone-legalcrm-conflict-{reference_doctype}-{reference_name}",
		after_commit=True,
		reference_doctype=reference_doctype,
		reference_name=reference_name,
	)
