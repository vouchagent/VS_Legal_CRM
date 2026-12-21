"""CourtListener REST API v4 (Free Law Project).

- Token auth: ``Authorization: Token <key>``.
- Docket alerts (``/docket-alerts/``) plus webhooks push new docket entries.
  Webhook deliveries carry an ``Idempotency-Key`` header and no signature, so we
  rely on the per-account URL token (and an optional IP allowlist).
- The ``/docket-entries/`` endpoint needs extra permission on some accounts; we
  fall back to the docket's ``date_last_filing`` when it is refused.
"""

from __future__ import annotations

import re
from typing import Any

from vouchstone_legalcrm.core.connectors.base import AUTH_TOKEN, CAP_COURT, CAP_WEBHOOKS, BaseConnector, load_json
from vouchstone_legalcrm.core.http import ApiError
from vouchstone_legalcrm.core.models import ENTITY_DOCKET_ENTRY, ExternalRecord, WebhookChange

SITE = "https://www.courtlistener.com"
EVENT_DOCKET_ALERT = 1


def _docket_id(value: Any) -> str | None:
	if value is None:
		return None
	if isinstance(value, int):
		return str(value)
	match = re.search(r"/dockets/(\d+)/", str(value))
	if match:
		return match.group(1)
	return str(value) if str(value).isdigit() else None


class CourtListenerConnector(BaseConnector):
	key = "courtlistener"
	name = "CourtListener"
	summary = "Free court opinions, dockets and party data from Free Law Project."
	category = "Research"
	tier = 1
	auth_type = AUTH_TOKEN
	docs_url = "https://www.courtlistener.com/help/api/rest/"
	capabilities = frozenset({CAP_COURT, CAP_WEBHOOKS})

	def api_base(self) -> str:
		return self.config.base_url or f"{SITE}/api/rest/v4"

	def api_key_headers(self) -> dict[str, str]:
		return {"Authorization": f"Token {self.config.api_key}"}

	def test_connection(self) -> dict[str, Any]:
		data = self.http.get("docket-alerts/", params={"page_size": 1})
		return {"account": "CourtListener", "docket_alerts": data.get("count")}

	def find_docket(self, court: str, docket_number: str) -> dict[str, Any] | None:
		params = {"type": "d", "docket_number": docket_number}
		if court:
			params["court"] = court
		results = self.http.get("search/", params=params).get("results") or []
		if not results:
			return None
		top = results[0]
		docket_id = top.get("docket_id") or top.get("id")
		url = top.get("docket_absolute_url") or top.get("absolute_url")
		return {
			"docket_id": str(docket_id),
			"case_name": top.get("caseName") or top.get("case_name"),
			"court": top.get("court_id") or top.get("court"),
			"docket_number": top.get("docketNumber") or docket_number,
			"url": f"{SITE}{url}" if url and url.startswith("/") else url,
		}

	def subscribe_docket(self, docket_id: str) -> str:
		try:
			result = self.http.post("docket-alerts/", data={"docket": docket_id})
			return str(result["id"])
		except ApiError as exc:
			if exc.status == 400:  # already subscribed
				existing = self.http.get("docket-alerts/", params={"docket": docket_id}).get("results") or []
				if existing:
					return str(existing[0]["id"])
			raise

	def docket_entries(self, docket_id: str, since: str | None = None) -> list[ExternalRecord]:
		params: dict[str, Any] = {"docket": docket_id, "order_by": "-date_filed"}
		if since:
			params["date_filed__gte"] = since[:10]
		try:
			results = self.http.get("docket-entries/", params=params).get("results") or []
		except ApiError as exc:
			if exc.status not in (401, 403):
				raise
			docket = self.http.get(f"dockets/{docket_id}/")
			last = docket.get("date_last_filing")
			if not last or (since and last[:10] <= since[:10]):
				return []
			return [
				self._entry(
					{
						"id": f"{docket_id}-{last}",
						"date_filed": last,
						"description": "New filing on docket",
						"docket": docket_id,
					}
				)
			]
		return [self._entry(row) for row in results]

	def _entry(self, row: dict[str, Any]) -> ExternalRecord:
		docs = row.get("recap_documents") or []
		doc_url = None
		if docs:
			path = docs[0].get("filepath_local") or docs[0].get("absolute_url")
			if path:
				doc_url = path if path.startswith("http") else f"{SITE}/{path.lstrip('/')}"
		description = row.get("description") or (docs[0].get("description") if docs else "") or ""
		return ExternalRecord(
			ENTITY_DOCKET_ENTRY,
			str(row.get("id")),
			{
				"docket_id": _docket_id(row.get("docket")),
				"entry_number": row.get("entry_number"),
				"date_filed": row.get("date_filed"),
				"description": re.sub(r"<[^>]+>", "", description)[:1000],
				"document_url": doc_url,
			},
			updated_at=row.get("date_modified") or row.get("date_filed"),
		)

	def search_parties(self, name: str) -> list[dict[str, Any]]:
		results = self.http.get("search/", params={"type": "d", "q": f'caseName:"{name}"'}).get("results") or []
		out = []
		for r in results[:20]:
			url = r.get("docket_absolute_url") or r.get("absolute_url")
			out.append(
				{
					"name": r.get("caseName") or r.get("case_name"),
					"record": str(r.get("docket_id") or r.get("id")),
					"url": f"{SITE}{url}" if url and url.startswith("/") else url,
				}
			)
		return out

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		event_type = (payload.get("webhook") or {}).get("event_type")
		if event_type not in (None, EVENT_DOCKET_ALERT):
			return []
		results = (payload.get("payload") or {}).get("results") or []
		changes = []
		for row in results:
			record = self._entry(row)
			changes.append(WebhookChange(ENTITY_DOCKET_ENTRY, record.external_id, action="created", record=record))
		return changes
