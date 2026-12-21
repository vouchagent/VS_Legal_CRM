"""8am MyCase, Filevine and LawVu practice-management connectors.

These vendors give API access through partner or customer programs. Endpoints
follow their published references; hosts and IDs that are specific to a firm
(MyCase OAuth hosts, the Filevine project type, the LawVu tenant URL) are read
from the account's ``extra_config`` so nothing needs a code change on onboarding.
"""

from __future__ import annotations

from typing import Any

from vouchstone_legalcrm.core.connectors.base import (
	AUTH_API_KEY,
	AUTH_OAUTH2,
	AUTH_PAT,
	CAP_CONTACTS,
	CAP_MATTERS,
	CAP_PUSH,
	CAP_WEBHOOKS,
	BaseConnector,
	load_json,
	split_name,
)
from vouchstone_legalcrm.core.http import AuthError
from vouchstone_legalcrm.core.models import ENTITY_CONTACT, ENTITY_MATTER, ExternalRecord, PullPage, WebhookChange
from vouchstone_legalcrm.core.signatures import verify_hmac_any

PAGE_SIZE = 100


def _items(payload: Any) -> list[dict[str, Any]]:
	if isinstance(payload, list):
		return payload
	if isinstance(payload, dict):
		for key in ("data", "items", "results", "cases", "clients", "matters", "contacts"):
			if isinstance(payload.get(key), list):
				return payload[key]
	return []


def _native(value: Any) -> str | None:
	if isinstance(value, dict):
		value = value.get("native", value.get("id"))
	return str(value) if value not in (None, "") else None


# --------------------------------------------------------------------------
class MyCaseConnector(BaseConnector):
	key = "mycase"
	name = "8am MyCase"
	summary = "Practice management for small firms: cases, contacts, billing and client portal."
	category = "Matters and discovery"
	tier = 1
	auth_type = AUTH_OAUTH2
	docs_url = "https://mycaseapi.stoplight.io/"
	verification = "partner"
	capabilities = frozenset({CAP_MATTERS, CAP_CONTACTS, CAP_PUSH, CAP_WEBHOOKS})
	entities = (ENTITY_CONTACT, ENTITY_MATTER)
	oauth_authorize_url = "{oauth_authorize_url}"
	oauth_token_url = "{oauth_token_url}"

	def resolve(self, url: str) -> str:
		defaults = {
			"oauth_authorize_url": "https://auth.mycase.com/login_sessions/new",
			"oauth_token_url": "https://auth.mycase.com/tokens",
		}
		for key, default in defaults.items():
			url = url.replace("{" + key + "}", self.option(key, default))
		return url

	def api_base(self) -> str:
		return self.config.base_url or self.option("api_base", "https://external-integrations.mycase.com/v1")

	def test_connection(self) -> dict[str, Any]:
		firm = self.http.get("firm")
		return {"account": (firm or {}).get("name") if isinstance(firm, dict) else "MyCase"}

	def _path(self, entity: str) -> str:
		return "cases" if entity == ENTITY_MATTER else "clients"

	def pull(self, entity: str, cursor: str | None = None) -> PullPage:
		page, since = 1, None
		if cursor and cursor.startswith("page:"):
			_, page_s, since = ([*cursor.split(":", 2), ""])[:3]
			page, since = int(page_s), since or None
		elif cursor:
			since = cursor
		params: dict[str, Any] = {"page": page, "page_size": PAGE_SIZE}
		if since:
			params["updated_since"] = since
		rows = _items(self.http.get(self._path(entity), params=params))
		records = [self._record(entity, r) for r in rows]
		if len(rows) >= PAGE_SIZE:
			return PullPage(records, cursor=f"page:{page + 1}:{since or ''}", has_more=True)
		latest = max((r.updated_at for r in records if r.updated_at), default=since)
		return PullPage(records, cursor=latest)

	def fetch(self, entity: str, external_id: str) -> ExternalRecord | None:
		row = self.http.get(f"{self._path(entity)}/{external_id}")
		row = row.get("data", row) if isinstance(row, dict) else row
		return self._record(entity, row) if row else None

	def _record(self, entity: str, row: dict[str, Any]) -> ExternalRecord:
		if entity == ENTITY_MATTER:
			clients = row.get("clients") or []
			client = clients[0] if clients else {}
			data = {
				"title": row.get("name"),
				"number": row.get("case_number"),
				"description": row.get("description"),
				"status": "Closed" if (row.get("status") or "").lower() == "closed" else "Open",
				"open_date": row.get("opened_date") or row.get("date_opened"),
				"close_date": row.get("closed_date") or row.get("date_closed"),
				"practice_area": row.get("practice_area"),
				"external_url": self.link_for(ENTITY_MATTER, str(row.get("id"))),
				"client": {
					"external_id": _native(client.get("id")),
					"name": client.get("name"),
					"email": client.get("email"),
				},
				"parties": [{"name": c.get("name"), "role": "Client"} for c in clients if c.get("name")],
			}
		else:
			first, last = row.get("first_name"), row.get("last_name")
			if not first and not last:
				first, last = split_name(row.get("name"))
			data = {
				"first_name": first or "",
				"last_name": last or "",
				"full_name": row.get("name") or f"{first or ''} {last or ''}".strip(),
				"email": row.get("email"),
				"phone": row.get("cell_phone_number") or row.get("home_phone_number") or row.get("work_phone_number"),
				"organization": (row.get("company") or {}).get("name")
				if isinstance(row.get("company"), dict)
				else None,
				"is_company": False,
			}
		return ExternalRecord(entity, str(row.get("id")), data, updated_at=row.get("updated_at"), raw=row)

	def link_for(self, entity: str, external_id: str) -> str | None:
		firm = self.option("firm_subdomain")
		if not firm:
			return None
		section = "court_cases" if entity == ENTITY_MATTER else "contacts/clients"
		return f"https://{firm}.mycase.com/{section}/{external_id}"

	def push(self, entity: str, data: dict[str, Any], external_id: str | None = None) -> str:
		if entity == ENTITY_CONTACT:
			body = {
				"first_name": data.get("first_name"),
				"last_name": data.get("last_name"),
				"email": data.get("email"),
			}
			if data.get("phone"):
				body["cell_phone_number"] = data["phone"]
		else:
			body = {
				"name": data.get("title"),
				"description": data.get("description"),
				"status": (data.get("status") or "Open").lower(),
			}
			if data.get("number"):
				body["case_number"] = data["number"]
			if data.get("client_external_id"):
				body["clients"] = [{"id": int(data["client_external_id"])}]
		path = self._path(entity)
		result = self.http.put(f"{path}/{external_id}", json=body) if external_id else self.http.post(path, json=body)
		result = result.get("data", result) if isinstance(result, dict) else result
		return str(result.get("id")) if isinstance(result, dict) and result.get("id") else str(external_id)

	def verify_signature(self, headers, body):
		if not self.config.webhook_secret:
			return True
		return verify_hmac_any(
			body, self.config.webhook_secret, headers.get("x-mycase-signature") or headers.get("x-signature")
		)

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		resource = (payload.get("resource") or payload.get("model") or payload.get("object") or "").lower()
		data = payload.get("data") or payload
		ext_id = data.get("id") or payload.get("resource_id")
		if not ext_id:
			return []
		entity = ENTITY_MATTER if "case" in resource else ENTITY_CONTACT
		return [WebhookChange(entity, str(ext_id), action=payload.get("action") or payload.get("event") or "updated")]


# --------------------------------------------------------------------------
class FilevineConnector(BaseConnector):
	"""Filevine API v2 with a personal access token.

	The PAT is exchanged for a short-lived bearer token at Filevine's identity
	server, then ``GetUserOrgsWithToken`` supplies the org and user IDs that go in
	``x-fv-orgid`` / ``x-fv-userid`` headers.
	"""

	key = "filevine"
	name = "Filevine"
	summary = "Case management for litigation and personal-injury firms."
	category = "Matters and discovery"
	tier = 1
	auth_type = AUTH_PAT
	docs_url = "https://developer.filevine.io/"
	verification = "partner"
	capabilities = frozenset({CAP_MATTERS, CAP_CONTACTS, CAP_PUSH, CAP_WEBHOOKS})
	entities = (ENTITY_CONTACT, ENTITY_MATTER)
	scopes = "fv.api.gateway.access tenant filevine.v2.api.* email openid fv.auth.tenant.read"

	def api_base(self) -> str:
		if self.config.base_url:
			return self.config.base_url
		host = "api.filevineapp.ca" if self.config.region == "ca" else "api.filevineapp.com"
		return f"https://{host}/fv-app/v2"

	def identity_url(self) -> str:
		return self.option("identity_url", "https://identity.filevine.com/connect/token")

	def auth_headers(self, force_refresh: bool = False) -> dict[str, str]:
		if force_refresh or not self.config.access_token or self._token_expired():
			self._exchange_pat()
		return {
			"Authorization": f"Bearer {self.config.access_token}",
			"x-fv-orgid": str(self.option("org_id", "")),
			"x-fv-userid": str(self.option("user_id", "")),
		}

	def _exchange_pat(self) -> None:
		if not self.config.api_key:
			raise AuthError("Filevine needs a personal access token")
		resp = self.session.post(
			self.identity_url(),
			data={
				"grant_type": "personal_access_token",
				"token": self.config.api_key,
				"client_id": self.config.client_id or "",
				"client_secret": self.config.client_secret or "",
				"scope": self.scopes,
			},
			timeout=30,
		)
		if resp.status_code >= 400:
			raise AuthError("Filevine rejected the personal access token", resp.status_code, resp.text[:500])
		payload = resp.json()
		self.config.access_token = payload["access_token"]
		self.config.token_expires_at = self.clock() + float(payload.get("expires_in", 3600))
		if not self.option("org_id"):
			orgs = self.session.post(
				f"{self.api_base()}/utils/GetUserOrgsWithToken",
				headers={"Authorization": f"Bearer {self.config.access_token}"},
				timeout=30,
			).json()
			user_id = _native((orgs.get("user") or {}).get("userId"))
			org_list = orgs.get("orgs") or []
			org_id = _native(org_list[0].get("orgId")) if org_list else None
			self.config.extra = {**(self.config.extra or {}), "org_id": org_id, "user_id": user_id}
		if self.save_tokens:
			self.save_tokens(
				{
					"access_token": self.config.access_token,
					"token_expires_at": self.config.token_expires_at,
					"extra": self.config.extra,
				}
			)

	def test_connection(self) -> dict[str, Any]:
		self.http.get("Projects", params={"limit": 1})
		return {"account": "Filevine", "org_id": self.option("org_id")}

	def _path(self, entity: str) -> str:
		return "Projects" if entity == ENTITY_MATTER else "Contacts"

	def pull(self, entity: str, cursor: str | None = None) -> PullPage:
		offset = int(cursor.split(":", 1)[1]) if cursor and cursor.startswith("offset:") else 0
		payload = self.http.get(self._path(entity), params={"limit": 50, "offset": offset})
		rows = _items(payload)
		records = [self._record(entity, r) for r in rows]
		if payload.get("hasMore") if isinstance(payload, dict) else False:
			return PullPage(records, cursor=f"offset:{offset + len(rows)}", has_more=True)
		return PullPage(records, cursor=None)

	def fetch(self, entity: str, external_id: str) -> ExternalRecord | None:
		row = self.http.get(f"{self._path(entity)}/{external_id}")
		return self._record(entity, row) if row else None

	def _record(self, entity: str, row: dict[str, Any]) -> ExternalRecord:
		if entity == ENTITY_MATTER:
			ext_id = _native(row.get("projectId"))
			data = {
				"title": row.get("projectName") or row.get("projectOrClientName"),
				"number": row.get("number") or row.get("projectNumber"),
				"description": row.get("projectDescription") or row.get("description"),
				"status": "Closed" if row.get("isArchived") else "Open",
				"open_date": (row.get("createdDate") or "")[:10] or None,
				"practice_area": row.get("projectTypeName") or row.get("phaseName"),
				"phase": row.get("phaseName"),
				"external_url": row.get("projectUrl"),
				"client": {"external_id": _native(row.get("clientId")), "name": row.get("clientName")},
				"parties": [{"name": row.get("clientName"), "role": "Client"}] if row.get("clientName") else [],
			}
			updated = row.get("lastActivity") or row.get("createdDate")
		else:
			ext_id = _native(row.get("personId")) or _native(row.get("contactId"))
			emails = row.get("emails") or []
			phones = row.get("phones") or []
			data = {
				"first_name": row.get("firstName") or "",
				"last_name": row.get("lastName") or "",
				"full_name": row.get("fullName"),
				"email": emails[0].get("address") if emails else None,
				"phone": phones[0].get("number") if phones else None,
				"organization": row.get("orgName") or row.get("company"),
				"is_company": bool(row.get("isCompany")),
				"role": ", ".join(row.get("personTypes") or []) or None,
			}
			updated = row.get("modifiedDate") or row.get("lastModified")
		return ExternalRecord(entity, str(ext_id), data, updated_at=updated, raw=row)

	def push(self, entity: str, data: dict[str, Any], external_id: str | None = None) -> str:
		if entity == ENTITY_CONTACT:
			body: dict[str, Any] = {"firstName": data.get("first_name"), "lastName": data.get("last_name")}
			if data.get("email"):
				body["emails"] = [{"address": data["email"], "label": "Work"}]
			if data.get("phone"):
				body["phones"] = [{"number": data["phone"], "label": "Mobile"}]
			if external_id:
				self.http.patch(f"Contacts/{external_id}", json=body)
				return external_id
			return str(_native(self.http.post("Contacts", json=body).get("personId")))
		body = {"projectName": data.get("title"), "projectDescription": data.get("description")}
		if external_id:
			self.http.patch(f"Projects/{external_id}", json=body)
			return external_id
		project_type = self.option("project_type_id")
		if not project_type or not data.get("client_external_id"):
			raise ValueError("Filevine needs project_type_id (extra config) and the client's Filevine contact ID")
		body.update(
			{"projectTypeId": {"native": int(project_type)}, "clientId": {"native": int(data["client_external_id"])}}
		)
		return str(_native(self.http.post("Projects", json=body).get("projectId")))

	def verify_signature(self, headers, body):
		if not self.config.webhook_secret:
			return True
		return verify_hmac_any(
			body, self.config.webhook_secret, headers.get("x-fv-signature") or headers.get("x-signature")
		)

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		obj = (payload.get("Object") or payload.get("object") or "").lower()
		ids = payload.get("ObjectId") or payload.get("objectId") or {}
		event = payload.get("Event") or payload.get("event") or "Updated"
		if "project" in obj:
			ext = ids.get("ProjectId") or ids.get("projectId")
			entity = ENTITY_MATTER
		elif "contact" in obj or "person" in obj:
			ext = ids.get("PersonId") or ids.get("ContactId") or ids.get("personId")
			entity = ENTITY_CONTACT
		else:
			return []
		return [WebhookChange(entity, str(ext), action=str(event).lower())] if ext else []


# --------------------------------------------------------------------------
class LawVuConnector(BaseConnector):
	"""LawVu (in-house legal). Matters sync both ways.

	``extra_config``: ``api_base`` for the tenant (from LawVu onboarding).
	"""

	key = "lawvu"
	name = "LawVu"
	summary = "Legal workspace for in-house teams: matters, contracts and spend."
	category = "Matters and discovery"
	tier = 1
	auth_type = AUTH_API_KEY
	docs_url = "https://developer.lawvu.com/"
	verification = "partner"
	capabilities = frozenset({CAP_MATTERS, CAP_PUSH, CAP_WEBHOOKS})
	entities = (ENTITY_MATTER,)

	def api_base(self) -> str:
		return self.config.base_url or self.option("api_base", "https://api.lawvu.com/v1")

	def test_connection(self) -> dict[str, Any]:
		self.http.get("matters", params={"pageSize": 1})
		return {"account": "LawVu"}

	def pull(self, entity: str, cursor: str | None = None) -> PullPage:
		page = int(cursor.split(":", 1)[1]) if cursor and cursor.startswith("page:") else 1
		rows = _items(self.http.get("matters", params={"page": page, "pageSize": PAGE_SIZE}))
		records = [
			ExternalRecord(
				ENTITY_MATTER,
				str(r.get("id")),
				{
					"title": r.get("name") or r.get("title"),
					"number": r.get("reference") or r.get("matterNumber"),
					"description": r.get("description"),
					"status": "Closed"
					if (r.get("status") or "").lower() in ("closed", "complete", "completed")
					else "Open",
					"open_date": (r.get("createdDate") or r.get("openedDate") or "")[:10] or None,
					"practice_area": r.get("matterType") or r.get("category"),
					"client": {
						"name": (r.get("organisation") or r.get("organization") or {}).get("name")
						if isinstance(r.get("organisation") or r.get("organization"), dict)
						else None
					},
					"parties": [],
				},
				updated_at=r.get("modifiedDate") or r.get("updatedDate"),
				raw=r,
			)
			for r in rows
		]
		if len(rows) >= PAGE_SIZE:
			return PullPage(records, cursor=f"page:{page + 1}", has_more=True)
		return PullPage(records, cursor=None)

	def push(self, entity: str, data: dict[str, Any], external_id: str | None = None) -> str:
		body = {"name": data.get("title"), "description": data.get("description")}
		if external_id:
			self.http.put(f"matters/{external_id}", json=body)
			return external_id
		return str(self.http.post("matters", json=body).get("id"))

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		data = payload.get("data") or payload
		ext = data.get("matterId") or data.get("id")
		return [WebhookChange(ENTITY_MATTER, str(ext), action=payload.get("eventType") or "updated")] if ext else []
