"""MyCase, LawVu, SignNow, Ironclad and Juro: auth, payloads and webhook parsing."""

import base64
import hashlib
import hmac
import json

import pytest
import responses

from vouchstone_legalcrm.core.connectors import AccountConfig, get
from vouchstone_legalcrm.core.models import SignatureRequest

REQ = SignatureRequest(b"%PDF", "letter.pdf", "Jane Roe", "jane@example.com", "Engagement letter", reference="EL-1")


def make(key, **cfg):
	return get(key)(
		AccountConfig(key=key, webhook_token="tok", **cfg), save_tokens=lambda _u: None, clock=lambda: 1000.0
	)


# ---------------------------------------------------------------- MyCase
@responses.activate
def test_mycase_pull_pages_and_push_case():
	base = "https://external-integrations.mycase.com/v1"
	rows = [
		{
			"id": i,
			"name": f"Case {i}",
			"status": "open",
			"clients": [{"id": 9, "name": "Jane Roe"}],
			"updated_at": f"2026-01-{i % 28 + 1:02d}T00:00:00Z",
		}
		for i in range(100)
	]
	responses.get(f"{base}/cases", json={"data": rows})
	responses.get(
		f"{base}/cases",
		json={"data": [{"id": 100, "name": "Last", "status": "closed", "updated_at": "2026-02-01T00:00:00Z"}]},
	)
	conn = make("mycase", access_token="AT", token_expires_at=99999, extra={"firm_subdomain": "roe"})
	first = conn.pull("matter")
	assert first.has_more and first.cursor.startswith("page:2")
	assert first.records[0].data["client"]["external_id"] == "9"
	assert first.records[0].data["external_url"] == "https://roe.mycase.com/court_cases/0"
	second = conn.pull("matter", first.cursor)
	assert not second.has_more and second.records[0].data["status"] == "Closed"
	assert second.cursor == "2026-02-01T00:00:00Z"

	responses.post(f"{base}/cases", json={"id": 555})
	assert conn.push("matter", {"title": "Roe v. Doe", "client_external_id": "9"}) == "555"
	assert json.loads(responses.calls[-1].request.body)["clients"] == [{"id": 9}]


def test_mycase_webhook_signature_and_parse():
	conn = make("mycase", webhook_secret="s")
	body = json.dumps({"resource": "case", "action": "updated", "data": {"id": 42}}).encode()
	sig = hmac.new(b"s", body, hashlib.sha256).hexdigest()
	assert conn.verify_webhook({"X-MyCase-Signature": sig}, body, {"token": "tok"})
	change = conn.parse_webhook({}, body)[0]
	assert (change.entity, change.external_id) == ("matter", "42")


# ---------------------------------------------------------------- LawVu
@responses.activate
def test_lawvu_pull_and_push():
	base = "https://api.lawvu.com/v1"
	responses.get(
		f"{base}/matters",
		json={
			"data": [{"id": "m1", "name": "Vendor dispute", "status": "Completed", "organisation": {"name": "Acme"}}]
		},
	)
	responses.post(f"{base}/matters", json={"id": "m2"})
	conn = make("lawvu", api_key="K")
	page = conn.pull("matter")
	assert page.records[0].data["status"] == "Closed"
	assert page.records[0].data["client"]["name"] == "Acme"
	assert responses.calls[0].request.headers["Authorization"] == "Bearer K"
	assert conn.push("matter", {"title": "New matter"}) == "m2"


# ---------------------------------------------------------------- SignNow
@responses.activate
def test_signnow_upload_invite_and_subscribe():
	base = "https://api.signnow.com"
	responses.post(f"{base}/document", json={"id": "doc1"})
	responses.post(f"{base}/document/doc1/invite", json={"status": "success"})
	responses.post(f"{base}/api/v2/events", json={"id": "evt"})
	responses.get(f"{base}/document/doc1", json={"requests": [{"signature_id": "s1"}]})
	conn = make("signnow", access_token="AT", token_expires_at=99999, extra={"sender_email": "firm@example.com"})
	req = SignatureRequest(**{**REQ.__dict__, "callback_url": "https://firm/cb"})
	assert conn.send_for_signature(req) == "doc1"
	invite = json.loads(responses.calls[1].request.body)
	assert invite["to"] == "jane@example.com" and invite["from"] == "firm@example.com"
	assert json.loads(responses.calls[2].request.body)["attributes"]["callback"] == "https://firm/cb"
	assert conn.signature_status("doc1").status == "Signed"


def test_signnow_authorize_url_sandbox():
	conn = make("signnow", client_id="cid", environment="sandbox")
	url = conn.authorize_url("https://firm/cb", "state1")
	assert url.startswith("https://app-eval.signnow.com/authorize?") and "client_id=cid" in url


# ---------------------------------------------------------------- Ironclad
@responses.activate
def test_ironclad_launch_workflow_and_webhook():
	base = "https://ironcladapp.com/public/api/v1"
	responses.post(f"{base}/workflows", json={"id": "wf1"})
	responses.get(f"{base}/workflows/wf1", json={"status": "completed"})
	conn = make(
		"ironclad", api_key="K", extra={"template_id": "tpl", "attribute_map": {"counterpartyName": "signer_name"}}
	)
	assert conn.send_for_signature(REQ) == "wf1"
	assert json.loads(responses.calls[0].request.body) == {
		"template": "tpl",
		"attributes": {"counterpartyName": "Jane Roe"},
	}
	assert conn.signature_status("wf1").status == "Signed"
	change = conn.parse_webhook(
		{}, json.dumps({"payload": {"workflowID": "wf1", "event": "workflow_completed"}}).encode()
	)[0]
	assert change.meta["status"] == "Signed"


def test_ironclad_requires_template():
	with pytest.raises(ValueError):
		make("ironclad", api_key="K").send_for_signature(REQ)


def test_ironclad_rsa_signature():
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import padding, rsa

	key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	pem = (
		key.public_key()
		.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
		.decode()
	)
	body = b'{"payload":{"workflowID":"wf1"}}'
	sig = base64.b64encode(key.sign(body, padding.PKCS1v15(), hashes.SHA256())).decode()
	conn = make("ironclad", api_key="K", extra={"public_key": pem})
	assert conn.verify_webhook({"X-Ironclad-Signature": sig}, body, {"token": "tok"})
	assert not conn.verify_webhook({"X-Ironclad-Signature": sig}, body + b" ", {"token": "tok"})


# ---------------------------------------------------------------- Juro
@responses.activate
def test_juro_create_contract_and_parse():
	base = "https://api.juro.com/v3"
	responses.post(f"{base}/contracts", json={"contract": {"id": "c1"}})
	conn = make("juro", api_key="K", extra={"template_id": "t1"})
	assert conn.send_for_signature(REQ) == "c1"
	assert responses.calls[0].request.headers["x-api-key"] == "K"
	sent = json.loads(responses.calls[0].request.body)
	assert sent["templateId"] == "t1"
	assert sent["signingSides"][0]["signatories"][0]["email"] == "jane@example.com"
	change = conn.parse_webhook(
		{}, json.dumps({"event": {"type": "contract.fully_signed"}, "contract": {"id": "c1"}}).encode()
	)[0]
	assert change.meta["status"] == "Signed"
