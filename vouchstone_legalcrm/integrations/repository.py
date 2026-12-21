"""Frappe implementation of the sync engine's Repository interface."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any

import frappe
from frappe.utils import now_datetime

from vouchstone_legalcrm.core.mapping import DEFAULT_RULES, FieldRule, inbound_values
from vouchstone_legalcrm.core.models import ENTITY_CONTACT, ENTITY_MATTER, ExternalRecord
from vouchstone_legalcrm.core.sync import Ref

MATTER_STATUSES = {"Open", "Pending", "Closed"}


@contextmanager
def inbound():
	"""Mark writes as coming from a connector so doc hooks do not push them back."""
	previous = frappe.flags.get("vouchstone_legalcrm_inbound")
	frappe.flags.vouchstone_legalcrm_inbound = True
	try:
		yield
	finally:
		frappe.flags.vouchstone_legalcrm_inbound = previous


def is_inbound() -> bool:
	return bool(frappe.flags.get("vouchstone_legalcrm_inbound"))


def rules_for(connector_key: str, entity: str) -> list[FieldRule]:
	name = frappe.db.get_value("Sync Mapping", {"connector": connector_key, "entity": entity, "enabled": 1})
	if not name:
		return DEFAULT_RULES.get(entity, [])
	doc = frappe.get_cached_doc("Sync Mapping", name)
	return [FieldRule(r.crm_field, r.canonical_key, r.owner_side, r.transform or "none") for r in doc.fields]


def find_ref(account: str, entity: str, external_id: str) -> dict[str, Any] | None:
	return frappe.db.get_value(
		"External Reference",
		{"account": account, "entity": entity, "external_id": str(external_id)},
		["name", "reference_doctype", "reference_name", "payload_hash"],
		as_dict=True,
	)


def external_id_for(account: str, doctype: str, name: str, entity: str | None = None) -> str | None:
	filters = {"account": account, "reference_doctype": doctype, "reference_name": name}
	if entity:
		filters["entity"] = entity
	return frappe.db.get_value("External Reference", filters, "external_id")


def upsert_ref(account: str, entity: str, external_id: str, doctype: str, name: str, payload_hash: str | None) -> None:
	existing = find_ref(account, entity, external_id)
	values = {
		"reference_doctype": doctype,
		"reference_name": name,
		"payload_hash": payload_hash,
		"last_synced": now_datetime(),
	}
	if existing:
		frappe.db.set_value("External Reference", existing.name, values, update_modified=False)
	else:
		frappe.get_doc(
			{
				"doctype": "External Reference",
				"account": account,
				"entity": entity,
				"external_id": str(external_id),
				**values,
			}
		).insert(ignore_permissions=True)


def contact_by_email(email: str | None) -> str | None:
	if not email:
		return None
	return frappe.db.get_value("Contact Email", {"email_id": email.strip().lower(), "parenttype": "Contact"}, "parent")


def ensure_organization(name: str | None) -> str | None:
	if not name:
		return None
	name = name.strip()[:140]
	if not frappe.db.exists("CRM Organization", name):
		frappe.get_doc({"doctype": "CRM Organization", "organization_name": name}).insert(ignore_permissions=True)
	return name


def ensure_practice_area(name: str | None) -> str | None:
	if not name:
		return None
	name = str(name).strip()[:140]
	if not frappe.db.exists("Practice Area", name):
		frappe.get_doc({"doctype": "Practice Area", "practice_area_name": name}).insert(ignore_permissions=True)
	return name


def upsert_contact(data: dict[str, Any], existing: str | None = None, role: str | None = None) -> str:
	"""Create or update a Contact from canonical contact data. Returns the Contact name."""
	name = existing or contact_by_email(data.get("email"))
	doc = frappe.get_doc("Contact", name) if name else frappe.new_doc("Contact")
	first = data.get("first_name") or (data.get("full_name") or "").split(" ")[0] or "Unknown"
	doc.first_name = first[:140]
	doc.last_name = (data.get("last_name") or "")[:140]
	if data.get("organization"):
		doc.company_name = data["organization"][:140]
	if role and not doc.get("vl_party_role"):
		doc.vl_party_role = role
	email = (data.get("email") or "").strip().lower()
	if email and email not in [e.email_id for e in doc.email_ids]:
		doc.append("email_ids", {"email_id": email, "is_primary": 0 if doc.email_ids else 1})
	phone = (data.get("phone") or "").strip()
	if phone and phone not in [p.phone for p in doc.phone_nos]:
		doc.append("phone_nos", {"phone": phone, "is_primary_mobile_no": 0 if doc.phone_nos else 1})
	doc.save(ignore_permissions=True)
	return doc.name


class FrappeRepository:
	def __init__(self, account: str, connector_key: str):
		self.account = account
		self.connector_key = connector_key

	def get_ref(self, entity: str, external_id: str) -> Ref | None:
		row = find_ref(self.account, entity, external_id)
		if not row or not frappe.db.exists(row.reference_doctype, row.reference_name):
			return None
		return Ref(row.reference_doctype, row.reference_name, row.payload_hash)

	def save_ref(self, entity: str, external_id: str, ref: Ref, payload_hash: str) -> None:
		upsert_ref(self.account, entity, external_id, ref.doctype, ref.name, payload_hash)

	def apply(self, record: ExternalRecord, existing: Ref | None) -> Ref:
		with inbound():
			if record.entity == ENTITY_CONTACT:
				return self._apply_contact(record, existing)
			if record.entity == ENTITY_MATTER:
				return self._apply_matter(record, existing)
		raise ValueError(f"No repository handler for {record.entity}")

	def archive(self, entity: str, ref: Ref) -> None:
		with inbound():
			if ref.doctype == "Legal Matter":
				frappe.db.set_value("Legal Matter", ref.name, "status", "Closed")
			doc = frappe.get_doc(ref.doctype, ref.name)
			doc.add_comment(
				"Comment", f"Deleted in the source system ({self.connector_key}); kept here for conflict history."
			)

	# ------------------------------------------------------------------
	def _apply_contact(self, record: ExternalRecord, existing: Ref | None) -> Ref:
		data = record.data
		if data.get("is_company"):
			org = ensure_organization(data.get("organization") or data.get("full_name"))
			return Ref("CRM Organization", org)
		name = upsert_contact(data, existing.name if existing and existing.doctype == "Contact" else None)
		return Ref("Contact", name)

	def _client_link(self, client: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
		"""Return (contact, organization, display name) for a canonical client."""
		if not client:
			return None, None, None
		ref = find_ref(self.account, ENTITY_CONTACT, client["external_id"]) if client.get("external_id") else None
		if ref and ref.reference_doctype == "Contact":
			return ref.reference_name, None, client.get("name")
		if ref and ref.reference_doctype == "CRM Organization":
			return None, ref.reference_name, client.get("name")
		if client.get("is_company"):
			return None, ensure_organization(client.get("name")), client.get("name")
		if client.get("name") or client.get("email"):
			first, _, last = (client.get("name") or "").partition(" ")
			contact = upsert_contact(
				{"first_name": first, "last_name": last, "email": client.get("email")}, role="Client"
			)
			if client.get("external_id"):
				upsert_ref(self.account, ENTITY_CONTACT, client["external_id"], "Contact", contact, None)
			return contact, None, client.get("name")
		return None, None, None

	def _apply_matter(self, record: ExternalRecord, existing: Ref | None) -> Ref:
		data = record.data
		doc = frappe.get_doc("Legal Matter", existing.name) if existing else frappe.new_doc("Legal Matter")
		values = inbound_values(data, rules_for(self.connector_key, ENTITY_MATTER))
		if values.get("status") not in MATTER_STATUSES:
			values.pop("status", None)
		doc.update(values)
		if not doc.matter_title:
			doc.matter_title = data.get("number") or f"Matter {record.external_id}"
		doc.matter_title = doc.matter_title[:140]
		doc.practice_area = ensure_practice_area(data.get("practice_area")) or doc.practice_area
		contact, org, client_name = self._client_link(data.get("client") or {})
		doc.client_contact = contact or doc.client_contact
		doc.client_organization = org or doc.client_organization
		doc.client_name = client_name or doc.client_name
		attorney_email = data.get("responsible_attorney_email")
		if attorney_email and frappe.db.exists("User", attorney_email):
			doc.responsible_attorney = attorney_email
		known = {p.party_name.lower() for p in doc.parties}
		for party in data.get("parties") or []:
			if party.get("name") and party["name"].lower() not in known:
				doc.append("parties", {"party_name": party["name"][:140], "role": party.get("role") or "Related party"})
		doc.source_account = self.account
		doc.external_id = record.external_id
		doc.save(ignore_permissions=True)
		return Ref("Legal Matter", doc.name)
