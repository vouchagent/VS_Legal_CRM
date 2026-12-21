"""Dropbox API v2.

- OAuth 2.0 authorization code with ``token_access_type=offline`` for refresh tokens.
- Webhooks are configured once per app in the Dropbox App Console. Dropbox
  verifies the URL with ``GET ?challenge=...`` (we echo it) and signs
  notifications with ``X-Dropbox-Signature``: HMAC-SHA256 hex of the body keyed
  with the app secret. Notifications only say *something changed* for an
  account, so the engine re-lists the matter folders.
"""

from __future__ import annotations

import json
from typing import Any

from vouchstone_legalcrm.core.connectors.base import AUTH_OAUTH2, CAP_DOCUMENTS, CAP_WEBHOOKS, BaseConnector, load_json
from vouchstone_legalcrm.core.http import ApiError
from vouchstone_legalcrm.core.models import ENTITY_DOCUMENT, ExternalRecord, FolderRef, WebhookChange, WebhookResponse
from vouchstone_legalcrm.core.signatures import verify_hmac_hex

CONTENT = "https://content.dropboxapi.com/2"


class DropboxConnector(BaseConnector):
	key = "dropbox"
	name = "Dropbox"
	summary = "Cloud file storage and sharing."
	category = "Documents and deals"
	tier = 1
	auth_type = AUTH_OAUTH2
	docs_url = "https://www.dropbox.com/developers/documentation/http/documentation"
	capabilities = frozenset({CAP_DOCUMENTS, CAP_WEBHOOKS})
	oauth_authorize_url = "https://www.dropbox.com/oauth2/authorize"
	oauth_token_url = "https://api.dropboxapi.com/oauth2/token"
	oauth_extra_params = {"token_access_type": "offline"}

	def api_base(self) -> str:
		return self.config.base_url or "https://api.dropboxapi.com/2"

	def _rpc(self, endpoint: str, args: dict[str, Any] | None) -> Any:
		return self.http.post(
			endpoint,
			data=json.dumps(args) if args is not None else "null",
			headers={"Content-Type": "application/json"},
		)

	def test_connection(self) -> dict[str, Any]:
		me = self._rpc("users/get_current_account", None)
		return {
			"account": (me.get("name") or {}).get("display_name"),
			"email": me.get("email"),
			"id": me.get("account_id"),
		}

	def ensure_folder(self, path: str) -> FolderRef:
		full = "/" + path.strip("/")
		try:
			meta = self._rpc("files/create_folder_v2", {"path": full, "autorename": False})["metadata"]
		except ApiError as exc:
			if exc.status != 409:
				raise
			meta = self._rpc("files/get_metadata", {"path": full})
		return FolderRef(
			meta["id"],
			url=f"https://www.dropbox.com/home{meta.get('path_display', full)}",
			path=meta.get("path_display", full),
		)

	def list_documents(self, folder_id: str) -> list[ExternalRecord]:
		records: list[ExternalRecord] = []
		page = self._rpc("files/list_folder", {"path": folder_id, "recursive": False})
		while True:
			for entry in page.get("entries", []):
				if entry.get(".tag") != "file":
					continue
				records.append(
					ExternalRecord(
						ENTITY_DOCUMENT,
						entry["id"],
						{
							"file_name": entry.get("name"),
							"url": f"https://www.dropbox.com/home{entry.get('path_display', '')}",
							"modified_on": entry.get("server_modified"),
							"size": entry.get("size"),
							"folder_id": folder_id,
						},
						updated_at=entry.get("server_modified"),
					)
				)
			if not page.get("has_more"):
				break
			page = self._rpc("files/list_folder/continue", {"cursor": page["cursor"]})
		return records

	def upload(self, folder_id: str, filename: str, content: bytes) -> str:
		# folder_id may be a path ("/Clients/..") or an id ("id:abc"); Dropbox accepts both as a prefix.
		arg = {"path": f"{folder_id.rstrip('/')}/{filename}", "mode": "add", "autorename": True}
		result = self.http.post(
			f"{CONTENT}/files/upload",
			data=content,
			headers={"Content-Type": "application/octet-stream", "Dropbox-API-Arg": json.dumps(arg)},
		)
		return result["id"]

	def handshake(self, headers, body, query):
		challenge = query.get("challenge")
		if challenge is None:
			return None
		return WebhookResponse(200, body=challenge, headers={"X-Content-Type-Options": "nosniff"})

	def verify_signature(self, headers, body):
		return verify_hmac_hex(body, self.config.client_secret or "", headers.get("x-dropbox-signature"))

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		accounts = ((payload.get("list_folder") or {}).get("accounts")) or []
		if not accounts:
			return []
		return [WebhookChange(ENTITY_DOCUMENT, "*", action="changed", meta={"accounts": accounts})]
