"""Load Connector Account records into connector instances and persist token updates."""

from __future__ import annotations

import json
import secrets
import urllib.parse
from typing import Any

import frappe
from frappe.utils import get_url
from frappe.utils.password import get_decrypted_password, set_encrypted_password

from vouchstone_legalcrm.core.connectors import AccountConfig, BaseConnector, register_path
from vouchstone_legalcrm.core.connectors import get as get_connector_class

SECRET_FIELDS = ("client_secret", "api_key", "access_token", "refresh_token", "webhook_secret")
MASK = "*" * 8


def load_extensions() -> None:
	if getattr(frappe.local, "vouchstone_legalcrm_ext_loaded", False):
		return
	for path in frappe.get_hooks("vouchstone_legalcrm_connectors") or []:
		register_path(path)
	frappe.local.vouchstone_legalcrm_ext_loaded = True


def _secret(name: str, field: str) -> str | None:
	return get_decrypted_password("Connector Account", name, field, raise_exception=False) or None


def parse_json(value: str | None) -> dict[str, Any]:
	if not value:
		return {}
	try:
		data = json.loads(value)
		return data if isinstance(data, dict) else {}
	except ValueError:
		return {}


def account_config(doc) -> AccountConfig:
	return AccountConfig(
		key=doc.connector,
		region=doc.region or "us",
		environment=doc.environment or "production",
		base_url=doc.base_url or None,
		client_id=doc.client_id or None,
		client_secret=_secret(doc.name, "client_secret"),
		api_key=_secret(doc.name, "api_key"),
		access_token=_secret(doc.name, "access_token"),
		refresh_token=_secret(doc.name, "refresh_token"),
		token_expires_at=doc.token_expires_at or None,
		webhook_secret=_secret(doc.name, "webhook_secret"),
		webhook_token=doc.webhook_token,
		extra=parse_json(doc.extra_config),
	)


def get_connector(account) -> BaseConnector:
	doc = frappe.get_doc("Connector Account", account) if isinstance(account, str) else account
	load_extensions()
	cls = get_connector_class(doc.connector)
	return cls(account_config(doc), save_tokens=lambda updates: save_account_updates(doc.name, updates))


def save_account_updates(name: str, updates: dict[str, Any]) -> None:
	values: dict[str, Any] = {}
	for field in ("access_token", "refresh_token", "webhook_secret"):
		if updates.get(field):
			set_encrypted_password("Connector Account", name, updates[field], field)
			values[field] = MASK
	if "token_expires_at" in updates:
		values["token_expires_at"] = updates["token_expires_at"] or 0
	if "extra" in updates:
		values["extra_config"] = json.dumps(updates["extra"], indent=1, default=str)
	if values:
		frappe.db.set_value("Connector Account", name, values, update_modified=False)


def new_token() -> str:
	return secrets.token_urlsafe(24)


def webhook_url(name: str, token: str) -> str:
	query = urllib.parse.urlencode({"account": name, "token": token})
	return get_url(f"/api/method/vouchstone_legalcrm.api.webhook.receive?{query}")


def oauth_redirect_uri() -> str:
	return get_url("/api/method/vouchstone_legalcrm.api.oauth.callback")


def set_status(name: str, status: str, error: str | None = None, connected_as: str | None = None) -> None:
	values: dict[str, Any] = {"status": status, "last_error": (error or "")[:1000]}
	if connected_as is not None:
		values["connected_as"] = connected_as
	frappe.db.set_value("Connector Account", name, values, update_modified=False)


def get_cursors(name: str) -> dict[str, Any]:
	return parse_json(frappe.db.get_value("Connector Account", name, "sync_cursors"))


def save_cursor(name: str, entity: str, cursor: str | None) -> None:
	cursors = get_cursors(name)
	cursors[entity] = cursor
	frappe.db.set_value("Connector Account", name, "sync_cursors", json.dumps(cursors), update_modified=False)


def settings():
	return frappe.get_cached_doc("Vouchstone LegalCRM Settings")


def account_for(capability: str, preferred: str | None = None) -> str | None:
	"""The account to use for a capability: the preferred one, or the first enabled match."""
	if preferred and frappe.db.get_value("Connector Account", preferred, "enabled"):
		return preferred
	load_extensions()
	for row in frappe.get_all(
		"Connector Account", filters={"enabled": 1}, fields=["name", "connector"], order_by="creation asc"
	):
		try:
			if capability in get_connector_class(row.connector).capabilities:
				return row.name
		except KeyError:
			continue
	return None
