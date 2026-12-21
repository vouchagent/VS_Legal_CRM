"""Connector catalog, account setup, health and manual sync."""

from __future__ import annotations

import json

import frappe
from frappe import _

from vouchstone_legalcrm.core.connectors import all_connectors
from vouchstone_legalcrm.core.connectors.base import AUTH_NONE, AUTH_OAUTH2, CAP_CONTACTS, CAP_LINK, CAP_MATTERS
from vouchstone_legalcrm.integrations import accounts

MANAGERS = ["System Manager", "Sales Manager"]


@frappe.whitelist()
def catalog() -> list[dict]:
	accounts.load_extensions()
	connected = {}
	for row in frappe.get_all(
		"Connector Account",
		fields=["name", "connector", "account_label", "status", "enabled", "last_sync", "connected_as"],
	):
		connected.setdefault(row.connector, []).append(row)
	return [
		{
			"key": cls.key,
			"name": cls.name,
			"category": cls.category,
			"tier": cls.tier,
			"auth_type": cls.auth_type,
			"verification": cls.verification,
			"capabilities": sorted(cls.capabilities),
			"docs_url": cls.docs_url,
			"summary": cls.summary,
			"accounts": connected.get(cls.key, []),
		}
		for cls in all_connectors()
	]


@frappe.whitelist()
def create_account(
	connector: str, label: str | None = None, region: str = "us", environment: str = "production"
) -> dict:
	frappe.only_for(MANAGERS)
	doc = frappe.get_doc(
		{
			"doctype": "Connector Account",
			"connector": connector,
			"account_label": label or frappe.db.get_value("Legal Connector", connector, "connector_name"),
			"region": region,
			"environment": environment,
		}
	).insert()
	return account_detail(doc.name)


@frappe.whitelist()
def account_detail(account: str) -> dict:
	frappe.only_for(MANAGERS)
	doc = frappe.get_doc("Connector Account", account)
	connector = accounts.get_connector(doc)
	logs = frappe.get_all(
		"Sync Log",
		filters={"account": account},
		fields=[
			"name",
			"direction",
			"entity",
			"status",
			"started_at",
			"created_count",
			"updated_count",
			"skipped_count",
			"failed_count",
		],
		order_by="creation desc",
		limit=10,
	)
	events = frappe.db.get_all(
		"Webhook Event", filters={"account": account}, fields=["status", "count(name) as count"], group_by="status"
	)
	return {
		"name": doc.name,
		"connector": doc.connector,
		"connector_name": connector.name,
		"label": doc.account_label,
		"status": doc.status,
		"enabled": doc.enabled,
		"region": doc.region,
		"environment": doc.environment,
		"connected_as": doc.connected_as,
		"auth_type": connector.auth_type,
		"needs_oauth": connector.auth_type == AUTH_OAUTH2,
		"needs_key": connector.auth_type not in (AUTH_OAUTH2, AUTH_NONE),
		"is_link": CAP_LINK in connector.capabilities,
		"capabilities": sorted(connector.capabilities),
		"client_id": doc.client_id,
		"has_client_secret": bool(accounts._secret(doc.name, "client_secret")),
		"has_api_key": bool(accounts._secret(doc.name, "api_key")),
		"has_webhook_secret": bool(accounts._secret(doc.name, "webhook_secret")),
		"webhook_url": accounts.webhook_url(doc.name, doc.webhook_token),
		"redirect_uri": accounts.oauth_redirect_uri(),
		"extra_config": doc.extra_config,
		"last_sync": doc.last_sync,
		"last_error": doc.last_error,
		"logs": logs,
		"events": {e.status: e.count for e in events},
		"docs_url": connector.docs_url,
		"verification": connector.verification,
	}


@frappe.whitelist()
def save_credentials(
	account: str,
	client_id: str | None = None,
	client_secret: str | None = None,
	api_key: str | None = None,
	webhook_secret: str | None = None,
	extra_config: str | None = None,
	region: str | None = None,
	environment: str | None = None,
	label: str | None = None,
	enabled: int | None = None,
) -> dict:
	frappe.only_for(MANAGERS)
	doc = frappe.get_doc("Connector Account", account)
	if client_id is not None:
		doc.client_id = client_id.strip()
	for field, value in (("client_secret", client_secret), ("api_key", api_key), ("webhook_secret", webhook_secret)):
		if value:
			doc.set(field, value.strip())
	if extra_config is not None:
		try:
			json.loads(extra_config or "{}")
		except ValueError:
			frappe.throw(_("Extra config must be valid JSON"))
		doc.extra_config = extra_config or "{}"
	for field, value in (("region", region), ("environment", environment), ("account_label", label)):
		if value:
			doc.set(field, value)
	if enabled is not None:
		doc.enabled = int(enabled)
	doc.save()
	return account_detail(account)


@frappe.whitelist()
def test(account: str) -> dict:
	frappe.only_for(MANAGERS)
	connector = accounts.get_connector(account)
	try:
		who = connector.test_connection()
	except Exception as exc:
		accounts.set_status(account, "Error", str(exc))
		return {"ok": False, "error": str(exc)}
	accounts.set_status(account, "Connected", connected_as=str(who.get("email") or who.get("account") or ""))
	return {"ok": True, "info": who}


@frappe.whitelist()
def sync_now(account: str) -> dict:
	frappe.only_for(MANAGERS)
	from vouchstone_legalcrm.services.sync import enqueue_pull

	enqueue_pull(account)
	return {"queued": True}


@frappe.whitelist()
def register_webhooks(account: str) -> dict:
	frappe.only_for(MANAGERS)
	doc = frappe.get_doc("Connector Account", account)
	connector = accounts.get_connector(doc)
	ids = connector.register_webhooks(accounts.webhook_url(doc.name, doc.webhook_token))
	return {"registered": ids}


def after_connect(account: str) -> None:
	"""Background: register webhooks and run the first backfill after connecting."""
	connector = accounts.get_connector(account)
	try:
		register_webhooks(account)
	except Exception:
		frappe.log_error(f"Vouchstone LegalCRM: webhook registration failed for {account}")
	if CAP_MATTERS in connector.capabilities or CAP_CONTACTS in connector.capabilities:
		from vouchstone_legalcrm.services.sync import enqueue_pull

		enqueue_pull(account)


@frappe.whitelist()
def disconnect(account: str) -> dict:
	frappe.only_for(MANAGERS)
	from frappe.utils.password import remove_encrypted_password

	for field in ("access_token", "refresh_token"):
		remove_encrypted_password("Connector Account", account, field)
	frappe.db.set_value(
		"Connector Account",
		account,
		{"status": "Not connected", "access_token": "", "refresh_token": "", "token_expires_at": 0, "connected_as": ""},
	)
	return account_detail(account)
