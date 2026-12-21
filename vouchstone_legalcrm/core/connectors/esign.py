"""DocuSeal, SignNow, Ironclad and Juro.

DocuSeal follows its public API docs. SignNow, Ironclad and Juro follow each
vendor's API reference, but their contract templates and some event payloads
vary per customer, so the template IDs and field maps live in the account's
``extra_config`` (see docs/connectors/README.md).
"""

from __future__ import annotations

import base64
from typing import Any

from vouchstone_legalcrm.core.connectors.base import (
	AUTH_API_KEY,
	AUTH_OAUTH2,
	AUTH_TOKEN,
	CAP_SIGNATURE,
	CAP_WEBHOOKS,
	BaseConnector,
	load_json,
)
from vouchstone_legalcrm.core.models import ENTITY_ENVELOPE, SignatureRequest, SignatureStatus, WebhookChange
from vouchstone_legalcrm.core.signatures import verify_hmac_any, verify_rsa_sha256, verify_token

SIGNED_WORDS = {"completed", "complete", "signed", "fully_signed", "fully-signed", "executed"}


def _status_from_word(word: str | None) -> str:
	w = (word or "").lower()
	if any(s in w for s in SIGNED_WORDS):
		return "Signed"
	if "declin" in w:
		return "Declined"
	if "void" in w or "cancel" in w or "expire" in w:
		return "Voided"
	if "open" in w or "view" in w or "deliver" in w:
		return "Viewed"
	return "Sent"


# --------------------------------------------------------------------------
class DocusealConnector(BaseConnector):
	"""DocuSeal: open source e-signature, cloud or self-hosted.

	Signature fields are placed with text tags in the PDF, for example
	``{{Signature;role=Client;type=signature}}`` (our letter template has them).
	Webhooks are set up in DocuSeal settings with a custom header
	``X-Vouchstone-LegalCRM-Secret`` whose value is the account's webhook secret.
	"""

	key = "docuseal"
	name = "DocuSeal"
	summary = "Open-source e-signature you can host yourself."
	category = "Contracts"
	tier = 1
	auth_type = AUTH_API_KEY
	docs_url = "https://www.docuseal.com/docs/api"
	capabilities = frozenset({CAP_SIGNATURE, CAP_WEBHOOKS})

	def api_base(self) -> str:
		return self.config.base_url or (
			"https://api.docuseal.eu" if self.config.region == "eu" else "https://api.docuseal.com"
		)

	def api_key_headers(self) -> dict[str, str]:
		return {"X-Auth-Token": self.config.api_key or ""}

	def test_connection(self) -> dict[str, Any]:
		data = self.http.get("templates", params={"limit": 1})
		return {"account": "DocuSeal", "templates": len(data.get("data", data) if isinstance(data, dict) else data)}

	def send_for_signature(self, request: SignatureRequest) -> str:
		role = self.option("signer_role", "Client")
		body = {
			"name": request.subject,
			"send_email": True,
			"documents": [{"name": request.filename, "file": base64.b64encode(request.pdf).decode()}],
			"submitters": [
				{
					"role": role,
					"email": request.signer_email,
					"name": request.signer_name,
					"external_id": request.reference,
				}
			],
			"message": {
				"subject": request.subject,
				"body": request.message or "Please review and sign. {{submitter.link}}",
			},
		}
		result = self.http.post("submissions/pdf", json=body)
		if isinstance(result, list):  # some versions return the submitters list
			return str(result[0]["submission_id"])
		return str(result.get("id") or result["submitters"][0]["submission_id"])

	def signature_status(self, envelope_id: str) -> SignatureStatus:
		data = self.http.get(f"submissions/{envelope_id}")
		status = data.get("status")
		if not status:
			statuses = [s.get("status") for s in data.get("submitters", [])]
			status = (
				"completed"
				if statuses and all(s == "completed" for s in statuses)
				else (statuses[0] if statuses else "sent")
			)
		return SignatureStatus(envelope_id, _status_from_word(status), signed_at=data.get("completed_at"))

	def download_signed(self, envelope_id: str) -> bytes:
		docs = self.http.get(f"submissions/{envelope_id}/documents", params={"merge": "true"})
		items = docs.get("documents", docs) if isinstance(docs, dict) else docs
		url = items[0]["url"]
		return self.session.get(url, timeout=60).content

	def verify_signature(self, headers, body):
		if not self.config.webhook_secret:
			return True
		return verify_token(headers.get("x-vouchstone-legalcrm-secret"), self.config.webhook_secret)

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		event = payload.get("event_type") or ""
		data = payload.get("data") or {}
		submission_id = data.get("submission_id") or (data.get("submission") or {}).get("id")
		if not submission_id and event.startswith("submission."):
			submission_id = data.get("id")
		if not submission_id:
			return []
		status = _status_from_word(event.split(".")[-1])
		if event.startswith("form.") and status == "Signed":
			# One signer finished; the submission is complete only when all have.
			status = "Signed" if (data.get("submission") or {}).get("status") == "completed" else "Viewed"
		return [WebhookChange(ENTITY_ENVELOPE, str(submission_id), action=event, meta={"status": status})]


# --------------------------------------------------------------------------
class SignNowConnector(BaseConnector):
	key = "signnow"
	name = "SignNow"
	summary = "E-signature with templates and bulk sending."
	category = "Contracts"
	tier = 1
	auth_type = AUTH_OAUTH2
	docs_url = "https://docs.signnow.com/docs/signnow/"
	verification = "partner"
	capabilities = frozenset({CAP_SIGNATURE, CAP_WEBHOOKS})
	oauth_authorize_url = "https://{app_host}/authorize"
	oauth_token_url = "https://{api_host}/oauth2/token"
	oauth_basic_auth = True

	@property
	def api_host(self) -> str:
		return "api-eval.signnow.com" if self.config.environment == "sandbox" else "api.signnow.com"

	def resolve(self, url: str) -> str:
		app_host = "app-eval.signnow.com" if self.config.environment == "sandbox" else "app.signnow.com"
		return url.replace("{api_host}", self.api_host).replace("{app_host}", app_host)

	def api_base(self) -> str:
		return self.config.base_url or f"https://{self.api_host}"

	def test_connection(self) -> dict[str, Any]:
		me = self.http.get("user")
		emails = me.get("emails") or []
		return {
			"account": f"{me.get('first_name', '')} {me.get('last_name', '')}".strip(),
			"email": emails[0] if emails else None,
		}

	def send_for_signature(self, request: SignatureRequest) -> str:
		doc = self.http.post("document", files={"file": (request.filename, request.pdf, "application/pdf")})
		document_id = doc["id"]
		sender = self.option("sender_email") or self.test_connection().get("email")
		self.http.post(
			f"document/{document_id}/invite",
			json={
				"to": request.signer_email,
				"from": sender,
				"subject": request.subject,
				"message": request.message or request.subject,
			},
		)
		if request.callback_url:
			self.http.post(
				"api/v2/events",
				json={
					"event": "document.complete",
					"entity_id": document_id,
					"action": "callback",
					"attributes": {"callback": request.callback_url, "use_tls_12": True},
				},
			)
		return document_id

	def signature_status(self, envelope_id: str) -> SignatureStatus:
		doc = self.http.get(f"document/{envelope_id}")
		requests_ = doc.get("requests") or []
		if doc.get("signatures") or (requests_ and all(r.get("signature_id") for r in requests_)):
			return SignatureStatus(envelope_id, "Signed")
		if any(r.get("canceled") for r in requests_):
			return SignatureStatus(envelope_id, "Voided")
		return SignatureStatus(envelope_id, "Sent")

	def download_signed(self, envelope_id: str) -> bytes:
		return self.http.get(f"document/{envelope_id}/download", params={"type": "collapsed"}, raw=True).content

	def verify_signature(self, headers, body):
		if not self.config.webhook_secret:
			return True
		return verify_hmac_any(body, self.config.webhook_secret, headers.get("x-signnow-signature"))

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		meta = payload.get("meta") or {}
		content = payload.get("content") or {}
		document_id = content.get("document_id") or payload.get("entity_id") or content.get("id")
		if not document_id:
			return []
		event = meta.get("event") or payload.get("event") or "document.complete"
		return [
			WebhookChange(ENTITY_ENVELOPE, str(document_id), action=event, meta={"status": _status_from_word(event)})
		]


# --------------------------------------------------------------------------
class IroncladConnector(BaseConnector):
	"""Ironclad CLM. A workflow is launched from a firm-specific template.

	``extra_config``: ``template_id`` (required), ``attribute_map`` mapping Ironclad
	attribute IDs to request keys (``signer_name``, ``signer_email``, ``subject``,
	``reference``), optional ``public_key`` (PEM) to verify webhook signatures.
	The executed contract stays in Ironclad's repository; we store its link.
	"""

	key = "ironclad"
	name = "Ironclad"
	summary = "Contract lifecycle management for legal teams."
	category = "Contracts"
	tier = 1
	auth_type = AUTH_TOKEN
	docs_url = "https://developer.ironcladapp.com/reference"
	verification = "partner"
	capabilities = frozenset({CAP_SIGNATURE, CAP_WEBHOOKS})

	def api_base(self) -> str:
		if self.config.base_url:
			return self.config.base_url
		host = "eu1.ironcladapp.com" if self.config.region == "eu" else "ironcladapp.com"
		if self.config.environment == "sandbox":
			host = "demo.ironcladapp.com"
		return f"https://{host}/public/api/v1"

	def test_connection(self) -> dict[str, Any]:
		data = self.http.get("workflows", params={"pageSize": 1})
		return {"account": "Ironclad", "workflows": data.get("count")}

	def send_for_signature(self, request: SignatureRequest) -> str:
		template = self.option("template_id")
		if not template:
			raise ValueError("Set template_id in the Ironclad account's extra config")
		values = {
			"signer_name": request.signer_name,
			"signer_email": request.signer_email,
			"subject": request.subject,
			"reference": request.reference,
		}
		attribute_map = self.option("attribute_map") or {
			"counterpartyName": "signer_name",
			"counterpartyEmail": "signer_email",
		}
		attributes = {attr: values.get(src) for attr, src in attribute_map.items() if values.get(src)}
		result = self.http.post("workflows", json={"template": template, "attributes": attributes})
		return str(result.get("id"))

	def signature_status(self, envelope_id: str) -> SignatureStatus:
		data = self.http.get(f"workflows/{envelope_id}")
		status = data.get("status") or data.get("step")
		if (data.get("step") or "").lower() in ("archive", "archived") or status == "completed":
			return SignatureStatus(envelope_id, "Signed")
		return SignatureStatus(envelope_id, _status_from_word(status))

	def link_for(self, entity: str, external_id: str) -> str | None:
		host = self.api_base().split("/public/")[0]
		return f"{host}/workflow/{external_id}"

	def register_webhooks(self, callback_url: str) -> list[str]:
		result = self.http.post(
			"webhooks",
			json={
				"events": ["workflow_completed", "workflow_cancelled", "workflow_updated"],
				"targetURL": callback_url,
			},
		)
		return [str(result.get("id"))]

	def verify_signature(self, headers, body):
		key = self.option("public_key")
		if not key:
			return True
		return verify_rsa_sha256(body, key, headers.get("x-ironclad-signature"))

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		inner = payload.get("payload") or payload
		workflow_id = inner.get("workflowID") or inner.get("workflowId") or inner.get("workflow_id")
		event = inner.get("event") or payload.get("event") or "workflow_updated"
		if not workflow_id:
			return []
		return [
			WebhookChange(ENTITY_ENVELOPE, str(workflow_id), action=event, meta={"status": _status_from_word(event)})
		]


# --------------------------------------------------------------------------
class JuroConnector(BaseConnector):
	"""Juro. Contracts are created from a Juro template.

	``extra_config``: ``template_id`` (required) and ``field_map`` mapping Juro
	smart-field titles to request keys.
	"""

	key = "juro"
	name = "Juro"
	summary = "Contract automation with browser-based drafting and signing."
	category = "Contracts"
	tier = 1
	auth_type = AUTH_API_KEY
	docs_url = "https://api-docs.juro.com/"
	verification = "partner"
	capabilities = frozenset({CAP_SIGNATURE, CAP_WEBHOOKS})

	def api_base(self) -> str:
		return self.config.base_url or "https://api.juro.com/v3"

	def api_key_headers(self) -> dict[str, str]:
		return {"x-api-key": self.config.api_key or ""}

	def test_connection(self) -> dict[str, Any]:
		self.http.get("templates", params={"limit": 1})
		return {"account": "Juro"}

	def send_for_signature(self, request: SignatureRequest) -> str:
		template = self.option("template_id")
		if not template:
			raise ValueError("Set template_id in the Juro account's extra config")
		values = {
			"signer_name": request.signer_name,
			"signer_email": request.signer_email,
			"subject": request.subject,
			"reference": request.reference,
		}
		field_map = self.option("field_map") or {"Client name": "signer_name", "Client email": "signer_email"}
		fields = [{"title": title, "value": values.get(src)} for title, src in field_map.items() if values.get(src)]
		result = self.http.post(
			"contracts",
			json={
				"templateId": template,
				"fields": fields,
				"signingSides": [{"signatories": [{"name": request.signer_name, "email": request.signer_email}]}],
			},
		)
		contract = result.get("contract", result)
		return str(contract.get("id"))

	def signature_status(self, envelope_id: str) -> SignatureStatus:
		data = self.http.get(f"contracts/{envelope_id}")
		contract = data.get("contract", data)
		return SignatureStatus(envelope_id, _status_from_word(contract.get("status") or contract.get("state")))

	def link_for(self, entity: str, external_id: str) -> str | None:
		return f"https://app.juro.com/sign/{external_id}"

	def verify_signature(self, headers, body):
		if not self.config.webhook_secret:
			return True
		return verify_hmac_any(body, self.config.webhook_secret, headers.get("x-juro-signature"))

	def parse_webhook(self, headers, body) -> list[WebhookChange]:
		payload = load_json(body)
		event = payload.get("event") or {}
		event_type = event.get("type") if isinstance(event, dict) else str(event)
		contract = payload.get("contract") or payload.get("data") or {}
		contract_id = contract.get("id")
		if not contract_id:
			return []
		return [
			WebhookChange(
				ENTITY_ENVELOPE,
				str(contract_id),
				action=event_type or "updated",
				meta={"status": _status_from_word(event_type)},
			)
		]
