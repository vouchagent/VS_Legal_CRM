import base64
import hashlib
import hmac
import json

import pytest
import responses

from vouchstone_legalcrm.core.connectors import AccountConfig, all_connectors, get
from vouchstone_legalcrm.core.connectors.base import NotSupported
from vouchstone_legalcrm.core.http import AuthError
from vouchstone_legalcrm.core.models import SignatureRequest

CLIO = "https://app.clio.com/api/v4"


def make(key, **cfg):
	saved = []
	config = AccountConfig(key=key, webhook_token="tok", **cfg)
	return get(key)(config, save_tokens=saved.append, clock=lambda: 1000.0), saved


# ---------------------------------------------------------------- registry
def test_registry_has_all_tiers():
	keys = {c.key for c in all_connectors()}
	assert {
		"clio",
		"mycase",
		"filevine",
		"lawvu",
		"docusign",
		"signnow",
		"docuseal",
		"ironclad",
		"juro",
		"box",
		"dropbox",
		"courtlistener",
	} <= keys
	assert {"harvey", "westlaw", "lexis", "netdocuments", "imanage", "relativity"} <= keys
	assert len(keys) == 24  # widely used tools only
	assert all(c.summary for c in all_connectors())
	tier1 = [c for c in all_connectors() if c.tier == 1]
	assert len(tier1) == 12


def test_link_connector_renders_template():
	conn, _ = make("relativity", extra={"url_template": "https://acme.relativity.one/search?q={query}"})
	assert conn.matter_link({"query": "Smith v. Acme"}) == "https://acme.relativity.one/search?q=Smith%20v.%20Acme"
	conn2, _ = make("westlaw")
	assert conn2.matter_link({"query": "x"}) == "https://www.westlaw.com/"
	assert conn2.summary.startswith("Thomson Reuters")


# ---------------------------------------------------------------- Clio
@responses.activate
def test_clio_pull_paginates_and_canonicalizes():
	responses.get(
		f"{CLIO}/matters.json",
		json={
			"data": [
				{
					"id": 11,
					"display_number": "00011-Smith",
					"description": "Smith v. Acme",
					"status": "Open",
					"open_date": "2026-01-05",
					"updated_at": "2026-02-01T10:00:00Z",
					"client": {"id": 7, "name": "Jane Smith", "type": "Person", "primary_email_address": "jane@x.com"},
					"practice_area": {"name": "Employment"},
				}
			],
			"meta": {"paging": {"next": f"{CLIO}/matters.json?page_token=abc"}},
		},
	)
	conn, _ = make("clio", access_token="AT", token_expires_at=99999)
	page = conn.pull("matter")
	assert page.has_more and page.cursor.startswith("https://")
	rec = page.records[0]
	assert rec.external_id == "11"
	assert rec.data["title"] == "Smith v. Acme"
	assert rec.data["client"] == {"external_id": "7", "name": "Jane Smith", "email": "jane@x.com", "is_company": False}
	assert responses.calls[0].request.headers["Authorization"] == "Bearer AT"
	assert "updated_since" not in responses.calls[0].request.url

	responses.get(f"{CLIO}/matters.json?page_token=abc", json={"data": [], "meta": {"paging": {}}})
	last = conn.pull("matter", page.cursor)
	assert not last.has_more


@responses.activate
def test_clio_refreshes_expired_token_and_saves_it():
	responses.post(
		"https://app.clio.com/oauth/token", json={"access_token": "NEW", "refresh_token": "R2", "expires_in": 3600}
	)
	responses.get(f"{CLIO}/users/who_am_i.json", json={"data": {"id": 1, "name": "Ann", "email": "ann@firm.com"}})
	conn, saved = make(
		"clio", access_token="OLD", refresh_token="R1", token_expires_at=10, client_id="c", client_secret="s"
	)
	assert conn.test_connection()["email"] == "ann@firm.com"
	assert saved[0]["access_token"] == "NEW" and saved[0]["refresh_token"] == "R2"
	assert responses.calls[1].request.headers["Authorization"] == "Bearer NEW"


@responses.activate
def test_clio_push_creates_matter_for_client():
	responses.post(f"{CLIO}/matters.json", json={"data": {"id": 99}})
	conn, _ = make("clio", access_token="AT", token_expires_at=99999)
	assert conn.push("matter", {"title": "Smith v. Acme", "client_external_id": "7"}) == "99"
	body = json.loads(responses.calls[0].request.body)
	assert body == {"data": {"description": "Smith v. Acme", "status": "Open", "client": {"id": 7}}}
	with pytest.raises(ValueError):
		conn.push("matter", {"title": "No client"})


def test_clio_webhook_handshake_and_signature():
	conn, saved = make("clio", access_token="AT", token_expires_at=99999, extra={"webhooks": {"55": "matter"}})
	hs = conn.handshake({"X-Hook-Secret": "hooksecret"}, json.dumps({"data": {"webhook_id": 55}}).encode(), {})
	assert hs.headers == {"X-Hook-Secret": "hooksecret"}
	assert saved[-1]["extra"]["webhook_secrets"]["55"] == "hooksecret"
	body = json.dumps({"data": {"id": 11}, "meta": {"event": "updated", "webhook_id": 55}}).encode()
	sig = hmac.new(b"hooksecret", body, hashlib.sha256).hexdigest()
	assert conn.verify_webhook({"X-Hook-Signature": sig}, body, {"token": "tok"})
	assert not conn.verify_webhook({"X-Hook-Signature": sig}, body, {"token": "wrong"})
	assert not conn.verify_webhook({"X-Hook-Signature": "0" * 64}, body, {"token": "tok"})
	change = conn.parse_webhook({}, body)[0]
	assert (change.entity, change.external_id, change.action) == ("matter", "11", "updated")


# ---------------------------------------------------------------- Docusign
@responses.activate
def test_docusign_send_status_download_and_webhook():
	base = "https://na3.docusign.net/restapi/v2.1/accounts/acc1"
	responses.post(f"{base}/envelopes", json={"envelopeId": "env-1"})
	responses.get(f"{base}/envelopes/env-1", json={"status": "completed", "completedDateTime": "2026-02-02T00:00:00Z"})
	responses.get(f"{base}/envelopes/env-1/documents/combined", body=b"%PDF-1.4", content_type="application/pdf")
	conn, _ = make(
		"docusign",
		access_token="AT",
		token_expires_at=99999,
		webhook_secret="hk",
		extra={"account_id": "acc1", "base_uri": "https://na3.docusign.net"},
	)
	env = conn.send_for_signature(
		SignatureRequest(
			b"%PDF", "letter.pdf", "Jane", "jane@x.com", "Engagement", callback_url="https://firm/cb", reference="EL-1"
		)
	)
	assert env == "env-1"
	sent = json.loads(responses.calls[0].request.body)
	assert sent["recipients"]["signers"][0]["tabs"]["signHereTabs"][0]["anchorString"] == "/sig1/"
	assert sent["eventNotification"]["url"] == "https://firm/cb"
	assert conn.signature_status("env-1").status == "Signed"
	assert conn.download_signed("env-1") == b"%PDF-1.4"
	body = json.dumps({"event": "envelope-completed", "data": {"envelopeId": "env-1"}}).encode()
	sig = base64.b64encode(hmac.new(b"hk", body, hashlib.sha256).digest()).decode()
	assert conn.verify_webhook({"X-DocuSign-Signature-1": sig}, body, {"token": "tok"})
	change = conn.parse_webhook({}, body)[0]
	assert change.meta["status"] == "Signed"


# ---------------------------------------------------------------- Box
@responses.activate
def test_box_ensure_folder_is_idempotent():
	responses.post("https://api.box.com/2.0/folders", json={"id": "100"})
	responses.post(
		"https://api.box.com/2.0/folders",
		status=409,
		json={"context_info": {"conflicts": [{"id": "200", "type": "folder"}]}},
	)
	conn, _ = make("box", access_token="AT", token_expires_at=99999)
	ref = conn.ensure_folder("Clients/Jane Smith")
	assert ref.folder_id == "200"
	assert ref.url == "https://app.box.com/folder/200"


@responses.activate
def test_box_list_documents():
	responses.get(
		"https://api.box.com/2.0/folders/200/items",
		json={
			"total_count": 2,
			"entries": [
				{"type": "file", "id": "f1", "name": "a.pdf", "modified_at": "2026-01-01"},
				{"type": "folder", "id": "x"},
			],
		},
	)
	conn, _ = make("box", access_token="AT", token_expires_at=99999)
	docs = conn.list_documents("200")
	assert [d.external_id for d in docs] == ["f1"]


# ---------------------------------------------------------------- Dropbox
def test_dropbox_challenge_and_signature():
	conn, _ = make("dropbox", access_token="AT", token_expires_at=99999, client_secret="appsecret")
	assert conn.handshake({}, b"", {"challenge": "abc"}).body == "abc"
	body = b'{"list_folder":{"accounts":["dbid:1"]}}'
	sig = hmac.new(b"appsecret", body, hashlib.sha256).hexdigest()
	assert conn.verify_webhook({"X-Dropbox-Signature": sig}, body, {"token": "tok"})
	assert conn.parse_webhook({}, body)[0].meta["accounts"] == ["dbid:1"]


@responses.activate
def test_dropbox_folder_conflict_returns_existing():
	responses.post(
		"https://api.dropboxapi.com/2/files/create_folder_v2",
		status=409,
		json={"error_summary": "path/conflict/folder/"},
	)
	responses.post(
		"https://api.dropboxapi.com/2/files/get_metadata", json={"id": "id:abc", "path_display": "/Clients/Jane"}
	)
	conn, _ = make("dropbox", access_token="AT", token_expires_at=99999)
	ref = conn.ensure_folder("Clients/Jane")
	assert ref.folder_id == "id:abc" and ref.path == "/Clients/Jane"


# ---------------------------------------------------------------- CourtListener
@responses.activate
def test_courtlistener_find_subscribe_and_webhook():
	base = "https://www.courtlistener.com/api/rest/v4"
	responses.get(
		f"{base}/search/",
		json={
			"results": [
				{
					"docket_id": 123,
					"caseName": "Smith v. Acme",
					"court_id": "nysd",
					"docket_absolute_url": "/docket/123/smith-v-acme/",
				}
			]
		},
	)
	responses.post(f"{base}/docket-alerts/", json={"id": 9})
	conn, _ = make("courtlistener", api_key="KEY")
	found = conn.find_docket("nysd", "1:26-cv-1")
	assert found["docket_id"] == "123" and found["url"].startswith("https://www.courtlistener.com/docket/123")
	assert responses.calls[0].request.headers["Authorization"] == "Token KEY"
	assert conn.subscribe_docket("123") == "9"
	body = json.dumps(
		{
			"webhook": {"event_type": 1},
			"payload": {
				"results": [
					{
						"id": 5,
						"docket": 123,
						"entry_number": 4,
						"date_filed": "2026-03-01",
						"description": "<p>Motion</p>",
					}
				]
			},
		}
	).encode()
	change = conn.parse_webhook({}, body)[0]
	assert change.record.data == {
		"docket_id": "123",
		"entry_number": 4,
		"date_filed": "2026-03-01",
		"description": "Motion",
		"document_url": None,
	}


@responses.activate
def test_courtlistener_entries_fallback_when_restricted():
	base = "https://www.courtlistener.com/api/rest/v4"
	responses.get(f"{base}/docket-entries/", status=403, json={"detail": "no"})
	responses.get(f"{base}/dockets/123/", json={"date_last_filing": "2026-04-01"})
	conn, _ = make("courtlistener", api_key="KEY")
	entries = conn.docket_entries("123", since="2026-03-01")
	assert len(entries) == 1 and entries[0].data["date_filed"] == "2026-04-01"


# ---------------------------------------------------------------- DocuSeal
@responses.activate
def test_docuseal_send_and_webhook():
	responses.post("https://api.docuseal.com/submissions/pdf", json={"id": 42, "submitters": [{"submission_id": 42}]})
	conn, _ = make("docuseal", api_key="K", webhook_secret="ws")
	assert conn.send_for_signature(SignatureRequest(b"%PDF", "l.pdf", "Jane", "j@x.com", "Sign")) == "42"
	assert responses.calls[0].request.headers["X-Auth-Token"] == "K"
	body = json.dumps({"event_type": "submission.completed", "data": {"id": 42}}).encode()
	assert conn.verify_webhook({"X-Vouchstone-LegalCRM-Secret": "ws"}, body, {"token": "tok"})
	assert not conn.verify_webhook({}, body, {"token": "tok"})
	assert conn.parse_webhook({}, body)[0].meta["status"] == "Signed"


# ---------------------------------------------------------------- Filevine
@responses.activate
def test_filevine_pat_exchange_and_pull():
	responses.post("https://identity.filevine.com/connect/token", json={"access_token": "FV", "expires_in": 3600})
	responses.post(
		"https://api.filevineapp.com/fv-app/v2/utils/GetUserOrgsWithToken",
		json={"user": {"userId": {"native": 5}}, "orgs": [{"orgId": {"native": 77}}]},
	)
	responses.get(
		"https://api.filevineapp.com/fv-app/v2/Projects",
		json={
			"items": [
				{
					"projectId": {"native": 1},
					"projectName": "Smith PI",
					"clientName": "Jane Smith",
					"clientId": {"native": 3},
				}
			],
			"hasMore": False,
		},
	)
	conn, saved = make("filevine", api_key="PAT", client_id="c", client_secret="s")
	page = conn.pull("matter")
	assert page.records[0].data["title"] == "Smith PI"
	headers = responses.calls[2].request.headers
	assert headers["x-fv-orgid"] == "77" and headers["x-fv-userid"] == "5"
	assert saved[-1]["extra"]["org_id"] == "77"


def test_filevine_webhook_parse():
	conn, _ = make("filevine", api_key="PAT")
	body = json.dumps({"Object": "Project", "Event": "Updated", "ObjectId": {"ProjectId": 12}}).encode()
	assert conn.parse_webhook({}, body)[0].external_id == "12"


# ---------------------------------------------------------------- errors
@responses.activate
def test_auth_error_after_refresh_fails():
	responses.get(f"{CLIO}/users/who_am_i.json", status=401)
	responses.post("https://app.clio.com/oauth/token", status=400, body="invalid_grant")
	conn, _ = make("clio", access_token="AT", refresh_token="R", token_expires_at=99999)
	with pytest.raises(AuthError):
		conn.test_connection()


def test_unsupported_capability():
	conn, _ = make("courtlistener", api_key="K")
	with pytest.raises(NotSupported):
		conn.send_for_signature(SignatureRequest(b"", "a", "b", "c", "d"))
