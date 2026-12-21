"""Connector contract.

A connector is one class per external system. It knows the vendor's API and
nothing about Frappe: it receives an ``AccountConfig`` and returns canonical
records (see ``vouchstone_legalcrm.core.models``). The sync engine and the Frappe layer
do the rest.

To add a connector, follow ``.claude/commands/add-connector.md``.
"""

from __future__ import annotations

import json
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar

import requests

from vouchstone_legalcrm.core.http import ApiError, AuthError, HttpClient
from vouchstone_legalcrm.core.models import (
	ExternalRecord,
	FolderRef,
	PullPage,
	SignatureRequest,
	SignatureStatus,
	WebhookChange,
	WebhookResponse,
)
from vouchstone_legalcrm.core.signatures import verify_token

CAP_MATTERS = "matters"
CAP_CONTACTS = "contacts"
CAP_SIGNATURE = "signature"
CAP_DOCUMENTS = "documents"
CAP_COURT = "court"
CAP_WEBHOOKS = "webhooks"
CAP_PUSH = "push"
CAP_LINK = "link"

AUTH_OAUTH2 = "OAuth 2.0"
AUTH_API_KEY = "API key"
AUTH_TOKEN = "API token"
AUTH_PAT = "Personal access token"
AUTH_NONE = "None"


class NotSupported(Exception):
	"""The connector does not offer this capability."""


@dataclass
class AccountConfig:
	key: str
	region: str = "us"
	environment: str = "production"  # production | sandbox
	base_url: str | None = None
	client_id: str | None = None
	client_secret: str | None = None
	api_key: str | None = None
	access_token: str | None = None
	refresh_token: str | None = None
	token_expires_at: float | None = None
	webhook_secret: str | None = None
	webhook_token: str | None = None
	extra: dict[str, Any] = field(default_factory=dict)


# Called after a token refresh so the Frappe layer can persist new tokens.
TokenSaver = Callable[[dict[str, Any]], None]


class BaseConnector:
	key: ClassVar[str] = ""
	name: ClassVar[str] = ""
	category: ClassVar[str] = ""
	tier: ClassVar[int] = 1
	auth_type: ClassVar[str] = AUTH_OAUTH2
	docs_url: ClassVar[str] = ""
	# One line about the product itself, shown on its card.
	summary: ClassVar[str] = ""
	capabilities: ClassVar[frozenset[str]] = frozenset()
	# "docs" = endpoints checked against the vendor's public docs.
	# "partner" = endpoints follow the vendor's partner docs; confirm on onboarding.
	verification: ClassVar[str] = "docs"
	# Entities this connector syncs, in pull order (contacts before matters).
	entities: ClassVar[tuple[str, ...]] = ()

	# OAuth 2.0 settings (override per connector)
	oauth_authorize_url: ClassVar[str] = ""
	oauth_token_url: ClassVar[str] = ""
	oauth_scopes: ClassVar[tuple[str, ...]] = ()
	oauth_extra_params: ClassVar[dict[str, str]] = {}
	oauth_basic_auth: ClassVar[bool] = False  # send client credentials as HTTP Basic

	def __init__(
		self,
		config: AccountConfig,
		save_tokens: TokenSaver | None = None,
		session: requests.Session | None = None,
		clock: Callable[[], float] = time.time,
	):
		self.config = config
		self.save_tokens = save_tokens
		self.session = session or requests.Session()
		self.clock = clock
		self.http = HttpClient(self.api_base(), auth=self.auth_headers, session=self.session)

	# ----- configuration --------------------------------------------------
	def api_base(self) -> str:
		raise NotImplementedError

	def option(self, name: str, default: Any = None) -> Any:
		return (self.config.extra or {}).get(name, default)

	def has(self, capability: str) -> bool:
		return capability in self.capabilities

	# ----- authentication -------------------------------------------------
	def auth_headers(self, force_refresh: bool = False) -> dict[str, str]:
		if self.auth_type == AUTH_OAUTH2:
			if force_refresh or self._token_expired():
				self.refresh()
			if not self.config.access_token:
				raise AuthError(f"{self.name} is not connected")
			return {"Authorization": f"Bearer {self.config.access_token}"}
		if self.auth_type in (AUTH_API_KEY, AUTH_TOKEN, AUTH_PAT):
			if not self.config.api_key:
				raise AuthError(f"{self.name} has no API key")
			return self.api_key_headers()
		return {}

	def api_key_headers(self) -> dict[str, str]:
		return {"Authorization": f"Bearer {self.config.api_key}"}

	def _token_expired(self) -> bool:
		exp = self.config.token_expires_at
		return bool(exp) and exp - 60 <= self.clock()

	def authorize_url(self, redirect_uri: str, state: str) -> str:
		if self.auth_type != AUTH_OAUTH2:
			raise NotSupported(f"{self.name} does not use OAuth")
		params = {
			"response_type": "code",
			"client_id": self.config.client_id or "",
			"redirect_uri": redirect_uri,
			"state": state,
		}
		if self.oauth_scopes:
			params["scope"] = " ".join(self.oauth_scopes)
		params.update(self.oauth_extra_params)
		return f"{self.resolve(self.oauth_authorize_url)}?{urllib.parse.urlencode(params)}"

	def exchange_code(self, code: str, redirect_uri: str) -> dict[str, Any]:
		tokens = self._token_request({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri})
		self.after_connect()
		return tokens

	def refresh(self) -> dict[str, Any]:
		if not self.config.refresh_token:
			raise AuthError(f"{self.name} needs reconnecting (no refresh token)")
		return self._token_request({"grant_type": "refresh_token", "refresh_token": self.config.refresh_token})

	def _token_request(self, data: dict[str, str]) -> dict[str, Any]:
		auth = None
		if self.oauth_basic_auth:
			auth = (self.config.client_id or "", self.config.client_secret or "")
		else:
			data = {**data, "client_id": self.config.client_id or "", "client_secret": self.config.client_secret or ""}
		resp = self.session.post(self.resolve(self.oauth_token_url), data=data, auth=auth, timeout=30)
		if resp.status_code >= 400:
			raise AuthError(f"{self.name} token request failed ({resp.status_code})", resp.status_code, resp.text[:500])
		payload = resp.json()
		self.config.access_token = payload.get("access_token")
		if payload.get("refresh_token"):
			self.config.refresh_token = payload["refresh_token"]
		expires_in = payload.get("expires_in")
		self.config.token_expires_at = self.clock() + float(expires_in) if expires_in else None
		tokens = {
			"access_token": self.config.access_token,
			"refresh_token": self.config.refresh_token,
			"token_expires_at": self.config.token_expires_at,
		}
		if self.save_tokens:
			self.save_tokens(tokens)
		return tokens

	def after_connect(self) -> None:
		"""Hook for connectors that must discover account IDs after OAuth."""

	def resolve(self, url: str) -> str:
		"""Fill ``{region}``-style placeholders from the account config."""
		return url.format(
			region=self.config.region, **{k: v for k, v in (self.config.extra or {}).items() if isinstance(v, str)}
		)

	# ----- core operations ------------------------------------------------
	def test_connection(self) -> dict[str, Any]:
		raise NotImplementedError

	def pull(self, entity: str, cursor: str | None = None) -> PullPage:
		raise NotSupported(f"{self.name} cannot pull {entity}")

	def fetch(self, entity: str, external_id: str) -> ExternalRecord | None:
		raise NotSupported(f"{self.name} cannot fetch {entity}")

	def push(self, entity: str, data: dict[str, Any], external_id: str | None = None) -> str:
		raise NotSupported(f"{self.name} cannot push {entity}")

	def link_for(self, entity: str, external_id: str) -> str | None:
		return None

	# ----- webhooks -------------------------------------------------------
	def verify_webhook(self, headers: dict[str, str], body: bytes, query: dict[str, str]) -> bool:
		"""Every webhook URL carries a per-account token; vendors may add a signature."""
		if not verify_token(query.get("token"), self.config.webhook_token):
			return False
		return self.verify_signature(_lower(headers), body)

	def verify_signature(self, headers: dict[str, str], body: bytes) -> bool:
		return True

	def handshake(self, headers: dict[str, str], body: bytes, query: dict[str, str]) -> WebhookResponse | None:
		"""Return a response for verification requests (challenge, handshake)."""
		return None

	def parse_webhook(self, headers: dict[str, str], body: bytes) -> list[WebhookChange]:
		raise NotSupported(f"{self.name} does not send webhooks")

	def register_webhooks(self, callback_url: str) -> list[str]:
		return []

	def renew_webhooks(self) -> int:
		return 0

	# ----- e-signature ----------------------------------------------------
	def send_for_signature(self, request: SignatureRequest) -> str:
		raise NotSupported(f"{self.name} cannot send for signature")

	def signature_status(self, envelope_id: str) -> SignatureStatus:
		raise NotSupported(f"{self.name} cannot report signature status")

	def download_signed(self, envelope_id: str) -> bytes:
		raise NotSupported(f"{self.name} cannot download signed documents")

	# ----- documents ------------------------------------------------------
	def ensure_folder(self, path: str) -> FolderRef:
		raise NotSupported(f"{self.name} has no folders")

	def list_documents(self, folder_id: str) -> list[ExternalRecord]:
		raise NotSupported(f"{self.name} cannot list documents")

	def upload(self, folder_id: str, filename: str, content: bytes) -> str:
		raise NotSupported(f"{self.name} cannot upload")

	def watch_folder(self, folder_id: str, callback_url: str) -> str | None:
		"""Subscribe to file changes in one folder, when the vendor works that way."""
		return None

	# ----- court data -----------------------------------------------------
	def find_docket(self, court: str, docket_number: str) -> dict[str, Any] | None:
		raise NotSupported(f"{self.name} has no dockets")

	def subscribe_docket(self, docket_id: str) -> str:
		raise NotSupported(f"{self.name} has no docket alerts")

	def docket_entries(self, docket_id: str, since: str | None = None) -> list[ExternalRecord]:
		raise NotSupported(f"{self.name} has no docket entries")

	def search_parties(self, name: str) -> list[dict[str, Any]]:
		return []


def _lower(headers: dict[str, str]) -> dict[str, str]:
	return {k.lower(): v for k, v in (headers or {}).items()}


def load_json(body: bytes) -> Any:
	if not body:
		return {}
	try:
		return json.loads(body.decode("utf-8"))
	except (UnicodeDecodeError, json.JSONDecodeError) as exc:
		raise ApiError("Webhook body is not valid JSON") from exc


def split_name(full: str | None) -> tuple[str, str]:
	parts = (full or "").strip().split()
	if not parts:
		return "", ""
	if len(parts) == 1:
		return parts[0], ""
	return " ".join(parts[:-1]), parts[-1]
