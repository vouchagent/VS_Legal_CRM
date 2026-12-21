"""Docusign eSignature REST API v2.1.

- OAuth authorization code grant with scopes ``signature extended``.
- After connecting we call ``/oauth/userinfo`` to find the account ID and the
  account's ``base_uri``.
- Envelopes carry a per-envelope ``eventNotification`` so no account-wide Connect
  setup is required. Deliveries can be HMAC signed (``X-DocuSign-Signature-1``,
  base64 HMAC-SHA256) when an HMAC key is configured in Docusign Connect.
- Signature placement uses anchor text ``/sig1/`` and ``/date1/`` in the letter.
"""

from __future__ import annotations

import base64
from typing import Any

from vouchstone_legalcrm.core.connectors.base import AUTH_OAUTH2, CAP_SIGNATURE, CAP_WEBHOOKS, BaseConnector, load_json
from vouchstone_legalcrm.core.http import HttpClient
from vouchstone_legalcrm.core.models import ENTITY_ENVELOPE, SignatureRequest, SignatureStatus, WebhookChange
from vouchstone_legalcrm.core.signatures import verify_hmac_base64

STATUS_MAP = {
	"created": "Draft",
	"sent": "Sent",
	"delivered": "Viewed",
	"completed": "Signed",
	"signed": "Signed",
	"declined": "Declined",
	"voided": "Voided",
}
EVENTS = ["envelope-sent", "envelope-delivered", "envelope-completed", "envelope-declined", "envelope-voided"]


class DocusignConnector(BaseConnector):
	key = "docusign"
	name = "Docusign"
	summary = "The most widely used e-signature service."
	category = "Contracts"
	tier = 1
	auth_type = AUTH_OAUTH2
	docs_url = "https://developers.docusign.com/docs/esign-rest-api/"
	capabilities = frozenset({CAP_SIGNATURE, CAP_WEBHOOKS})
	oauth_authorize_url = "https://{auth_host}/oauth/auth"
	oauth_token_url = "https://{auth_host}/oauth/token"
	oauth_scopes = ("signature", "extended")
	oauth_basic_auth = True

	@property
	def auth_host(self) -> str:
		return "account-d.docusign.com" if self.config.environment == "sandbox" else "account.docusign.com"

	def resolve(self, url: str) -> str:
		return url.replace("{auth_host}", self.auth_host)

	def api_base(self) -> str:
		base_uri = self.option("base_uri") or "https://demo.docusign.net"
		account_id = self.option("account_id") or "unknown"
		return f"{base_uri.rstrip('/')}/restapi/v2.1/accounts/{account_id}"

	def after_connect(self) -> None:
		info = self.session.get(
			f"https://{self.auth_host}/oauth/userinfo",
			headers={"Authorization": f"Bearer {self.config.access_token}"},
			timeout=30,
		).json()
		accounts = info.get("accounts") or []
		account = next((a for a in accounts if a.get("is_default")), accounts[0] if accounts else None)
		if not account:
			raise ValueError("This Docusign user has no eSignature account")
		self.config.extra = {
			**(self.config.extra or {}),
			"account_id": account["account_id"],
			"base_uri": account["base_uri"],
			"account_name": account.get("account_name"),
		}
		self.http = HttpClient(self.api_base(), auth=self.auth_headers, session=self.session)
		if self.save_tokens:
			self.save_tokens({"extra": self.config.extra})

	def test_connection(self) -> dict[str, Any]:
		info = self.http.get(f"https://{self.auth_host}/oauth/userinfo")
		return {"account": self.option("account_name"), "email": info.get("email"), "id": self.option("account_id")}

	def send_for_signature(self, request: SignatureRequest) -> str:
		signer = {
			"email": request.signer_email,
			"name": request.signer_name,
			"recipientId": "1",
			"routingOrder": "1",
			"tabs": {
				"signHereTabs": [
					{"anchorString": "/sig1/", "anchorUnits": "pixels", "anchorXOffset": "0", "anchorYOffset": "0"}
				],
				"dateSignedTabs": [
					{"anchorString": "/date1/", "anchorUnits": "pixels", "anchorXOffset": "0", "anchorYOffset": "0"}
				],
			},
		}
		envelope: dict[str, Any] = {
			"emailSubject": request.subject[:100],
			"emailBlurb": request.message,
			"documents": [
				{
					"documentBase64": base64.b64encode(request.pdf).decode(),
					"name": request.filename,
					"fileExtension": "pdf",
					"documentId": "1",
				}
			],
			"recipients": {"signers": [signer]},
			"status": "sent",
		}
		if request.reference:
			envelope["customFields"] = {
				"textCustomFields": [
					{"name": "vouchstone_legalcrm_reference", "value": request.reference, "show": "false"}
				]
			}
		if request.callback_url:
			envelope["eventNotification"] = {
				"url": request.callback_url,
				"requireAcknowledgment": "true",
				"loggingEnabled": "true",
				"deliveryMode": "SIM",
				"includeHMAC": "true" if self.config.webhook_secret else "false",
				"events": EVENTS,
				"eventData": {"version": "restv2.1", "format": "json", "includeData": ["custom_fields", "recipients"]},
			}
		result = self.http.post("envelopes", json=envelope)
		return result["envelopeId"]

	def signature_status(self, envelope_id: str) -> SignatureStatus:
		data = self.http.get(f"envelopes/{envelope_id}")
		status = STATUS_MAP.get((data.get("status") or "").lower(), "Sent")
		return SignatureStatus(envelope_id, status, signed_at=data.get("completedDateTime"))

	def download_signed(self, envelope_id: str) -> bytes:
		resp = self.http.get(
			f"envelopes/{envelope_id}/documents/combined", raw=True, headers={"Accept": "application/pdf"}
		)
		return resp.content

	def verify_signature(self, headers, body):
		if not self.config.webhook_secret:
			return True  # URL token already checked; HMAC is optional in Docusign
		return verify_hmac_base64(body, self.config.webhook_secret, headers.get("x-docusign-signature-1"))

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		event = payload.get("event") or ""
		data = payload.get("data") or {}
		envelope_id = data.get("envelopeId") or (data.get("envelopeSummary") or {}).get("envelopeId")
		if not envelope_id:
			return []
		action = event.split("-", 1)[-1] if event else "updated"
		status = STATUS_MAP.get(action, None)
		return [WebhookChange(ENTITY_ENVELOPE, envelope_id, action=action, meta={"status": status, "event": event})]
