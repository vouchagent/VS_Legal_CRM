"""Matter folders and document mirrors for Box, Dropbox and other document connectors."""

from __future__ import annotations

import re

import frappe

from vouchstone_legalcrm.core.models import WebhookChange
from vouchstone_legalcrm.integrations import accounts


def folder_path(matter) -> str:
	template = accounts.settings().folder_template or "Clients/{client}/{matter_number} {matter}"
	values = {
		"client": matter.client_name or "Unknown client",
		"matter": matter.matter_title,
		"matter_number": matter.matter_number or matter.name,
		"practice_area": matter.practice_area or "",
	}
	path = template
	for key, value in values.items():
		path = path.replace("{" + key + "}", re.sub(r'[\\/:*?"<>|]+', "-", str(value)).strip())
	return re.sub(r"\s+", " ", path).strip().strip("/")


def ensure_matter_folder(matter_name: str) -> dict:
	matter = frappe.get_doc("Legal Matter", matter_name)
	if not matter.document_account:
		return {}
	connector = accounts.get_connector(matter.document_account)
	ref = connector.ensure_folder(folder_path(matter))
	matter.db_set(
		{"document_folder_id": ref.folder_id, "document_folder_url": ref.url, "document_folder_path": ref.path}
	)
	account = frappe.get_doc("Connector Account", matter.document_account)
	try:
		connector.watch_folder(ref.folder_id, accounts.webhook_url(account.name, account.webhook_token))
	except Exception:
		frappe.log_error(f"Vouchstone LegalCRM: could not watch folder for {matter_name}; polling will pick up changes")
	refresh_documents(matter_name)
	return {"folder_id": ref.folder_id, "url": ref.url}


def refresh_documents(matter_name: str) -> int:
	matter = frappe.get_doc("Legal Matter", matter_name)
	if not matter.document_account or not matter.document_folder_id:
		return 0
	connector = accounts.get_connector(matter.document_account)
	records = connector.list_documents(matter.document_folder_id)
	seen = set()
	for rec in records:
		seen.add(rec.external_id)
		name = frappe.db.get_value("Matter Document", {"matter": matter_name, "external_id": rec.external_id})
		values = {
			"file_name": (rec.data.get("file_name") or "")[:140],
			"url": rec.data.get("url"),
			"modified_on": (rec.data.get("modified_on") or "").replace("T", " ")[:19] or None,
			"size": rec.data.get("size") or 0,
			"provider": connector.name,
			"account": matter.document_account,
		}
		if name:
			frappe.db.set_value("Matter Document", name, values, update_modified=False)
		else:
			frappe.get_doc(
				{"doctype": "Matter Document", "matter": matter_name, "external_id": rec.external_id, **values}
			).insert(ignore_permissions=True)
	for stale in frappe.get_all(
		"Matter Document",
		filters={"matter": matter_name, "account": matter.document_account},
		fields=["name", "external_id"],
	):
		if stale.external_id not in seen:
			frappe.delete_doc("Matter Document", stale.name, ignore_permissions=True, force=True)
	return len(records)


def handle_document_change(account: str, change: WebhookChange) -> None:
	folder_id = change.meta.get("folder_id")
	if folder_id:
		matters = frappe.get_all(
			"Legal Matter", filters={"document_account": account, "document_folder_id": folder_id}, pluck="name"
		)
	else:  # Dropbox: "something changed" for the account
		matters = frappe.get_all(
			"Legal Matter",
			filters={"document_account": account, "document_folder_id": ["is", "set"], "status": ["!=", "Closed"]},
			pluck="name",
		)
	for name in matters:
		refresh_documents(name)


def upload_to_matter(matter_name: str, filename: str, content: bytes) -> str | None:
	matter = frappe.get_doc("Legal Matter", matter_name)
	if not matter.document_account or not matter.document_folder_id:
		return None
	connector = accounts.get_connector(matter.document_account)
	target = (
		matter.document_folder_path
		if connector.key == "dropbox" and matter.document_folder_path
		else matter.document_folder_id
	)
	external_id = connector.upload(target, filename, content)
	refresh_documents(matter_name)
	return external_id
