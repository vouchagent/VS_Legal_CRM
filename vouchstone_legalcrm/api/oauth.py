"""OAuth 2.0 authorization-code flow for connectors."""

from __future__ import annotations

import secrets
import urllib.parse

import frappe
from frappe import _

from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.jobs import commit, enqueue, rollback, savepoint

STATE_TTL = 15 * 60


@frappe.whitelist()
def start(account: str) -> str:
	"""Return the provider's authorization URL for this account."""
	frappe.only_for(["System Manager", "Sales Manager"])
	doc = frappe.get_doc("Connector Account", account)
	if not doc.client_id:
		frappe.throw(_("Enter the Client ID and Client Secret from the provider's developer console first"))
	connector = accounts.get_connector(doc)
	state = secrets.token_urlsafe(24)
	frappe.cache.set_value(
		f"vouchstone_legalcrm:oauth:{state}",
		{"account": account, "user": frappe.session.user},
		expires_in_sec=STATE_TTL,
	)
	return connector.authorize_url(accounts.oauth_redirect_uri(), state)


@frappe.whitelist(allow_guest=True, methods=["GET"])
def callback(code: str | None = None, state: str | None = None, error: str | None = None, **kwargs) -> None:
	info = frappe.cache.get_value(f"vouchstone_legalcrm:oauth:{state}") if state else None
	target = "/legalcrm/connectors"
	if not info:
		return _redirect(target, error="The sign-in link expired. Try connecting again.")
	frappe.cache.delete_value(f"vouchstone_legalcrm:oauth:{state}")
	if error or not code:
		return _redirect(target, error=error or "The provider did not return a code")
	account = info["account"]
	frappe.set_user(info["user"])
	savepoint()
	try:
		connector = accounts.get_connector(account)
		tokens = connector.exchange_code(code, accounts.oauth_redirect_uri())
		accounts.save_account_updates(account, tokens)
		who = connector.test_connection()
		accounts.set_status(account, "Connected", connected_as=str(who.get("email") or who.get("account") or ""))
		commit()
	except Exception as exc:
		rollback()
		accounts.set_status(account, "Error", str(exc))
		commit()
		return _redirect(target, error=str(exc)[:200])
	enqueue("vouchstone_legalcrm.api.connectors.after_connect", queue="short", account=account, after_commit=False)
	return _redirect(target, connected=account)


def _redirect(path: str, **params) -> None:
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = f"{path}?{urllib.parse.urlencode(params)}"
