"""Box Platform API 2.0.

- OAuth 2.0 authorization code.
- One folder per matter, created from a path template; 409 conflicts return the
  existing folder ID so ``ensure_folder`` is idempotent.
- Webhooks are per folder (``watch_folder``). Deliveries are signed with
  ``BOX-SIGNATURE-PRIMARY`` / ``BOX-SIGNATURE-SECONDARY`` over
  ``body + BOX-DELIVERY-TIMESTAMP`` using the keys from the Box developer console.
"""

from __future__ import annotations

import json
from typing import Any

from vouchstone_legalcrm.core.connectors.base import AUTH_OAUTH2, CAP_DOCUMENTS, CAP_WEBHOOKS, BaseConnector, load_json
from vouchstone_legalcrm.core.http import ApiError
from vouchstone_legalcrm.core.models import ENTITY_DOCUMENT, ExternalRecord, FolderRef, WebhookChange
from vouchstone_legalcrm.core.signatures import verify_box

TRIGGERS = ["FILE.UPLOADED", "FILE.TRASHED", "FILE.DELETED", "FILE.RENAMED", "FILE.MOVED"]


class BoxConnector(BaseConnector):
	key = "box"
	name = "Box"
	summary = "Cloud file storage with enterprise security and retention controls."
	category = "Documents and deals"
	tier = 1
	auth_type = AUTH_OAUTH2
	docs_url = "https://developer.box.com/reference/"
	capabilities = frozenset({CAP_DOCUMENTS, CAP_WEBHOOKS})
	oauth_authorize_url = "https://account.box.com/api/oauth2/authorize"
	oauth_token_url = "https://api.box.com/oauth2/token"

	def api_base(self) -> str:
		return self.config.base_url or "https://api.box.com/2.0"

	def test_connection(self) -> dict[str, Any]:
		me = self.http.get("users/me")
		return {"account": me.get("name"), "email": me.get("login"), "id": me.get("id")}

	def ensure_folder(self, path: str) -> FolderRef:
		parent = str(self.option("root_folder_id", "0"))
		for name in [p for p in path.strip("/").split("/") if p]:
			parent = self._child_folder(parent, name[:255])
		return FolderRef(parent, url=f"https://app.box.com/folder/{parent}", path=path)

	def _child_folder(self, parent_id: str, name: str) -> str:
		try:
			return str(self.http.post("folders", json={"name": name, "parent": {"id": parent_id}})["id"])
		except ApiError as exc:
			if exc.status != 409:
				raise
			conflicts = ((exc.body or {}).get("context_info") or {}).get("conflicts")
			if isinstance(conflicts, list):
				conflicts = conflicts[0] if conflicts else None
			if conflicts and conflicts.get("id"):
				return str(conflicts["id"])
			raise

	def list_documents(self, folder_id: str) -> list[ExternalRecord]:
		records: list[ExternalRecord] = []
		offset = 0
		while True:
			page = self.http.get(
				f"folders/{folder_id}/items",
				params={"fields": "id,name,modified_at,type,size", "limit": 1000, "offset": offset},
			)
			for item in page.get("entries", []):
				if item.get("type") != "file":
					continue
				records.append(
					ExternalRecord(
						ENTITY_DOCUMENT,
						str(item["id"]),
						{
							"file_name": item.get("name"),
							"url": f"https://app.box.com/file/{item['id']}",
							"modified_on": item.get("modified_at"),
							"size": item.get("size"),
							"folder_id": folder_id,
						},
						updated_at=item.get("modified_at"),
					)
				)
			offset += len(page.get("entries", []))
			if offset >= int(page.get("total_count", 0)) or not page.get("entries"):
				break
		return records

	def upload(self, folder_id: str, filename: str, content: bytes) -> str:
		files = {
			"attributes": (None, json.dumps({"name": filename, "parent": {"id": folder_id}})),
			"file": (filename, content),
		}
		result = self.http.post("https://upload.box.com/api/2.0/files/content", files=files)
		return str(result["entries"][0]["id"])

	def watch_folder(self, folder_id: str, callback_url: str) -> str | None:
		try:
			result = self.http.post(
				"webhooks",
				json={"target": {"id": folder_id, "type": "folder"}, "address": callback_url, "triggers": TRIGGERS},
			)
			return str(result.get("id"))
		except ApiError as exc:
			if exc.status == 409:  # already watched
				return None
			raise

	def verify_signature(self, headers, body):
		primary, secondary = self.option("primary_signature_key"), self.option("secondary_signature_key")
		if not primary and not secondary:
			return True  # URL token already checked
		return verify_box(body, headers, primary, secondary)

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		source = payload.get("source") or {}
		if source.get("type") != "file" or not source.get("id"):
			return []
		folder_id = (source.get("parent") or {}).get("id")
		return [
			WebhookChange(
				ENTITY_DOCUMENT,
				str(source["id"]),
				action=payload.get("trigger", "FILE.UPLOADED"),
				meta={"folder_id": str(folder_id) if folder_id else None},
			)
		]
