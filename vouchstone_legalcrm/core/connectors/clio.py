"""Clio Manage (API v4).

Docs: https://docs.developers.clio.com/
- OAuth 2.0 authorization code, regional hosts (US, CA, EU, AU).
- Webhooks: POST /api/v4/webhooks.json, handshake via ``X-Hook-Secret`` (we echo
  it back), deliveries signed with ``X-Hook-Signature`` (HMAC-SHA256 hex of the
  raw body keyed with that webhook's handshake secret). Webhooks expire after at
  most 31 days, so ``renew_webhooks`` runs daily.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from vouchstone_legalcrm.core.connectors.base import (
	AUTH_OAUTH2,
	CAP_CONTACTS,
	CAP_MATTERS,
	CAP_PUSH,
	CAP_WEBHOOKS,
	BaseConnector,
	load_json,
)
from vouchstone_legalcrm.core.models import (
	ENTITY_CONTACT,
	ENTITY_MATTER,
	ExternalRecord,
	PullPage,
	WebhookChange,
	WebhookResponse,
)
from vouchstone_legalcrm.core.signatures import verify_hmac_hex

HOSTS = {"us": "app.clio.com", "ca": "ca.app.clio.com", "eu": "eu.app.clio.com", "au": "au.app.clio.com"}

MATTER_FIELDS = (
	"id,etag,display_number,description,status,open_date,close_date,updated_at,"
	"client{id,name,type,primary_email_address},practice_area{id,name},responsible_attorney{id,name,email}"
)
CONTACT_FIELDS = (
	"id,etag,name,first_name,last_name,type,primary_email_address,primary_phone_number,updated_at,company{id,name}"
)
STATUS_TO_CANONICAL = {"Open": "Open", "Pending": "Pending", "Closed": "Closed"}
WEBHOOK_DAYS = 30


class ClioConnector(BaseConnector):
	key = "clio"
	name = "Clio"
	summary = "Practice management for law firms: matters, contacts, time and billing."
	category = "Matters and discovery"
	tier = 1
	auth_type = AUTH_OAUTH2
	docs_url = "https://docs.developers.clio.com/"
	capabilities = frozenset({CAP_MATTERS, CAP_CONTACTS, CAP_PUSH, CAP_WEBHOOKS})
	entities = (ENTITY_CONTACT, ENTITY_MATTER)
	oauth_authorize_url = "https://{host}/oauth/authorize"
	oauth_token_url = "https://{host}/oauth/token"

	@property
	def host(self) -> str:
		return HOSTS.get(self.config.region, HOSTS["us"])

	def resolve(self, url: str) -> str:
		return url.replace("{host}", self.host)

	def api_base(self) -> str:
		return self.config.base_url or f"https://{self.host}/api/v4"

	def test_connection(self) -> dict[str, Any]:
		data = self.http.get("users/who_am_i.json", params={"fields": "id,name,email"})["data"]
		return {"account": data.get("name"), "email": data.get("email"), "id": data.get("id")}

	# ----- pull -----------------------------------------------------------
	def pull(self, entity: str, cursor: str | None = None) -> PullPage:
		path, fields = self._endpoint(entity)
		if cursor and cursor.startswith("http"):
			payload = self.http.get(cursor)
		else:
			params: dict[str, Any] = {"fields": fields, "limit": 200, "order": "id(asc)"}
			if cursor:
				params["updated_since"] = cursor
			payload = self.http.get(path, params=params)
		records = [self._record(entity, row) for row in payload.get("data", [])]
		next_url = ((payload.get("meta") or {}).get("paging") or {}).get("next")
		if next_url:
			return PullPage(records, cursor=next_url, has_more=True)
		latest = max((r.updated_at for r in records if r.updated_at), default=None)
		return PullPage(records, cursor=latest or (cursor if cursor and not cursor.startswith("http") else None))

	def fetch(self, entity: str, external_id: str) -> ExternalRecord | None:
		path, fields = self._endpoint(entity)
		path = path.replace(".json", f"/{external_id}.json")
		payload = self.http.get(path, params={"fields": fields})
		return self._record(entity, payload["data"]) if payload and payload.get("data") else None

	def _endpoint(self, entity: str) -> tuple[str, str]:
		if entity == ENTITY_MATTER:
			return "matters.json", MATTER_FIELDS
		if entity == ENTITY_CONTACT:
			return "contacts.json", CONTACT_FIELDS
		raise ValueError(f"Clio does not sync {entity}")

	def _record(self, entity: str, row: dict[str, Any]) -> ExternalRecord:
		if entity == ENTITY_MATTER:
			client = row.get("client") or {}
			data = {
				"title": row.get("description") or row.get("display_number"),
				"number": row.get("display_number"),
				"description": row.get("description"),
				"status": STATUS_TO_CANONICAL.get(row.get("status"), row.get("status")),
				"open_date": row.get("open_date"),
				"close_date": row.get("close_date"),
				"practice_area": (row.get("practice_area") or {}).get("name"),
				"responsible_attorney_email": (row.get("responsible_attorney") or {}).get("email"),
				"external_url": self.link_for(ENTITY_MATTER, str(row["id"])),
				"client": {
					"external_id": str(client["id"]) if client.get("id") else None,
					"name": client.get("name"),
					"email": client.get("primary_email_address"),
					"is_company": client.get("type") == "Company",
				},
				"parties": [{"name": client.get("name"), "role": "Client"}] if client.get("name") else [],
			}
		else:
			data = {
				"first_name": row.get("first_name") or (row.get("name") if row.get("type") == "Company" else ""),
				"last_name": row.get("last_name") or "",
				"full_name": row.get("name"),
				"email": row.get("primary_email_address"),
				"phone": row.get("primary_phone_number"),
				"organization": (row.get("company") or {}).get("name")
				or (row.get("name") if row.get("type") == "Company" else None),
				"is_company": row.get("type") == "Company",
			}
		return ExternalRecord(entity, str(row["id"]), data, updated_at=row.get("updated_at"), raw=row)

	def link_for(self, entity: str, external_id: str) -> str | None:
		section = "matters" if entity == ENTITY_MATTER else "contacts"
		return f"https://{self.host}/nc/#/{section}/{external_id}"

	# ----- push -----------------------------------------------------------
	def push(self, entity: str, data: dict[str, Any], external_id: str | None = None) -> str:
		if entity == ENTITY_CONTACT:
			body = self._contact_body(data)
			path = "contacts.json"
		elif entity == ENTITY_MATTER:
			body = {"description": data.get("title") or data.get("description"), "status": data.get("status") or "Open"}
			if data.get("client_external_id"):
				body["client"] = {"id": int(data["client_external_id"])}
			elif not external_id:
				raise ValueError("Clio needs the client's Clio contact ID to create a matter")
			path = "matters.json"
		else:
			raise ValueError(f"Clio does not sync {entity}")
		if external_id:
			result = self.http.patch(path.replace(".json", f"/{external_id}.json"), json={"data": body})
		else:
			result = self.http.post(path, json={"data": body})
		return str(result["data"]["id"])

	def _contact_body(self, data: dict[str, Any]) -> dict[str, Any]:
		if data.get("is_company"):
			body: dict[str, Any] = {"type": "Company", "name": data.get("organization") or data.get("full_name")}
		else:
			body = {
				"type": "Person",
				"first_name": data.get("first_name") or "",
				"last_name": data.get("last_name") or "",
			}
		if data.get("email"):
			body["email_addresses"] = [{"name": "Work", "address": data["email"], "default_email": True}]
		if data.get("phone"):
			body["phone_numbers"] = [{"name": "Work", "number": data["phone"], "default_number": True}]
		return body

	# ----- webhooks -------------------------------------------------------
	def handshake(self, headers, body, query):
		h = {k.lower(): v for k, v in headers.items()}
		secret = h.get("x-hook-secret")
		if not secret:
			return None
		webhook_id = str(((load_json(body) or {}).get("data") or {}).get("webhook_id") or "")
		secrets = dict(self.option("webhook_secrets", {}) or {})
		secrets[webhook_id or "default"] = secret
		self.config.extra = {**(self.config.extra or {}), "webhook_secrets": secrets}
		if self.save_tokens:
			self.save_tokens({"extra": self.config.extra})
		return WebhookResponse(status=200, headers={"X-Hook-Secret": secret})

	def verify_signature(self, headers, body):
		signature = headers.get("x-hook-signature")
		webhook_id = str(((load_json(body) or {}).get("meta") or {}).get("webhook_id") or "")
		secrets = self.option("webhook_secrets", {}) or {}
		secret = secrets.get(webhook_id) or secrets.get("default") or self.config.webhook_secret
		return verify_hmac_hex(body, secret or "", signature)

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		meta = payload.get("meta") or {}
		data = payload.get("data") or {}
		models = self.option("webhooks", {}) or {}
		entity = models.get(str(meta.get("webhook_id")), ENTITY_MATTER)
		if not data.get("id"):
			return []
		return [WebhookChange(entity, str(data["id"]), action=meta.get("event", "updated"), meta=meta)]

	def register_webhooks(self, callback_url: str) -> list[str]:
		expires = (datetime.now(timezone.utc) + timedelta(days=WEBHOOK_DAYS)).isoformat()
		created: dict[str, str] = {}
		for model, entity in (("matter", ENTITY_MATTER), ("contact", ENTITY_CONTACT)):
			result = self.http.post(
				"webhooks.json",
				json={
					"data": {
						"url": callback_url,
						"model": model,
						"events": ["created", "updated", "deleted"],
						"fields": "id,etag",
						"expires_at": expires,
					}
				},
			)
			created[str(result["data"]["id"])] = entity
		self.config.extra = {**(self.config.extra or {}), "webhooks": created}
		if self.save_tokens:
			self.save_tokens({"extra": self.config.extra})
		return list(created)

	def renew_webhooks(self) -> int:
		expires = (datetime.now(timezone.utc) + timedelta(days=WEBHOOK_DAYS)).isoformat()
		count = 0
		for webhook_id in self.option("webhooks", {}) or {}:
			self.http.patch(f"webhooks/{webhook_id}.json", json={"data": {"expires_at": expires}})
			count += 1
		return count
