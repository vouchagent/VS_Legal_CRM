"""End-to-end tests on a real site. Vendor APIs are mocked with ``responses``.

Run: bench --site <site> run-tests --app vouchstone_legalcrm
"""

import hashlib
import hmac
import json
from datetime import datetime

import frappe
import responses
from frappe.utils.pdf import get_pdf
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from vouchstone_legalcrm.core.models import ENTITY_MATTER
from vouchstone_legalcrm.services import conflicts, engagement, intake, nurture, sync
from vouchstone_legalcrm.tests import SiteTestCase

CLIO = "https://app.clio.com/api/v4"


def make_account(connector, label=None, **values):
	doc = frappe.get_doc(
		{"doctype": "Connector Account", "connector": connector, "account_label": label or connector, **values}
	).insert(ignore_permissions=True)
	return doc


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}
		)
		for role in roles:
			user.append("roles", {"role": role})
		user.insert(ignore_permissions=True)
	return email


def fake_request(method="POST", query=None, body=b"", headers=None):
	builder = EnvironBuilder(
		method=method,
		path="/api/method/vouchstone_legalcrm.api.webhook.receive",
		query_string=query or {},
		data=body,
		headers=headers or {},
	)
	frappe.local.request = Request(builder.get_environ())
	frappe.local.request_ip = "127.0.0.1"


def ensure_outgoing_email():
	if frappe.db.exists("Email Account", "Vouchstone LegalCRM Test Outgoing"):
		return
	frappe.get_doc(
		{
			"doctype": "Email Account",
			"email_account_name": "Vouchstone LegalCRM Test Outgoing",
			"email_id": "firm@legalcrm.test",
			"enable_outgoing": 1,
			"default_outgoing": 1,
			"smtp_server": "localhost",
			"smtp_port": 25,
			"no_smtp_authentication": 1,
		}
	).insert(ignore_permissions=True)


class VouchstoneLegalCRMTestCase(SiteTestCase):
	def setUp(self):
		ensure_outgoing_email()
		frappe.set_user("Administrator")
		settings = frappe.get_single("Vouchstone LegalCRM Settings")
		settings.update(
			{"auto_conflict_check": 1, "conflict_threshold": 88, "firm_name": "Test & Partners", "ai_enabled": 0}
		)
		settings.save()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.request = None


class TestIntakeAndConflicts(VouchstoneLegalCRMTestCase):
	def test_intake_creates_lead_task_nurture_and_conflict(self):
		frappe.get_doc(
			{
				"doctype": "Legal Matter",
				"matter_title": "Acme general counsel",
				"client_name": "Acme Logistics Inc",
				"status": "Open",
			}
		).insert()
		result = intake.submit(
			"employment",
			{
				"first_name": "Rita",
				"last_name": "Okafor",
				"email": "rita.okafor@example.com",
				"employer": "ACME Logistics LLC",
				"still_employed": "No",
				"end_date": "2026-11-30",
				"issue": "Termination",
				"summary": "Fired after reporting a safety issue.",
			},
		)
		lead = frappe.get_doc("CRM Lead", result["lead"])
		self.assertEqual(lead.vl_practice_area, "Employment")
		self.assertEqual(lead.vl_adverse_parties, "ACME Logistics LLC")
		self.assertEqual(lead.vl_conflict_status, "Possible Conflict")
		check = frappe.get_doc("Conflict Check", lead.vl_conflict_check)
		self.assertEqual(check.highest_severity, "High")
		self.assertTrue(any(h.matched_name == "Acme Logistics Inc" and h.severity == "High" for h in check.hits))
		self.assertTrue(frappe.db.exists("CRM Task", {"reference_docname": lead.name}))
		self.assertTrue(frappe.db.exists("Nurture Enrollment", {"reference_name": lead.name, "status": "Active"}))
		self.assertTrue(frappe.db.exists("Intake Submission", {"lead": lead.name}))

	def test_required_and_conditional_validation(self):
		with self.assertRaises(frappe.ValidationError):
			intake.submit("general", {"first_name": "No", "last_name": "Email"})
		# hidden conditional question is ignored even if sent
		result = intake.submit(
			"general",
			{
				"first_name": "Sam",
				"last_name": "Lee",
				"email": "sam.lee@example.com",
				"practice_area": "Family Law",
				"summary": "Custody",
				"other_parties": "Ignored Co",
			},
		)
		self.assertFalse(frappe.db.get_value("CRM Lead", result["lead"], "vl_adverse_parties"))

	def test_sign_off_requires_review_then_locks(self):
		frappe.get_doc({"doctype": "CRM Organization", "organization_name": "Globex Corporation"}).insert()
		lead = frappe.get_doc(
			{"doctype": "CRM Lead", "first_name": "Hank", "last_name": "Scorpio", "organization": "Globex Corp"}
		).insert()
		check = frappe.get_doc("Conflict Check", frappe.db.get_value("CRM Lead", lead.name, "vl_conflict_check"))
		self.assertEqual(check.status, "Possible Conflict")
		check.status = "Clear"
		with self.assertRaises(frappe.ValidationError):
			check.submit()
		check.reload()
		for hit in check.hits:
			hit.disposition = "Not a conflict"
		check.status = "Clear"
		check.save()
		check.submit()
		self.assertEqual(frappe.db.get_value("CRM Lead", lead.name, "vl_conflict_status"), "Clear")
		self.assertEqual(check.cleared_by, "Administrator")

	def test_signed_off_check_carries_over_when_the_lead_is_accepted(self):
		from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal

		frappe.get_doc(
			{"doctype": "CRM Lead", "first_name": "Other", "vl_adverse_parties": "Coastline Freight LLC"}
		).insert()
		lead = frappe.get_doc(
			{"doctype": "CRM Lead", "first_name": "Jordan", "vl_adverse_parties": "Coastline Freight LLC"}
		).insert()
		check = frappe.get_doc("Conflict Check", frappe.db.get_value("CRM Lead", lead.name, "vl_conflict_check"))
		self.assertEqual(check.status, "Possible Conflict")
		for hit in check.hits:
			hit.disposition = "Not a conflict"
		check.status = "Clear"
		check.save()
		check.submit()
		deal = convert_to_deal(lead=lead.name)
		# Inquiry follow-ups stop once the firm accepts the lead.
		self.assertFalse(
			frappe.db.exists(
				"Nurture Enrollment",
				{"reference_doctype": "CRM Lead", "reference_name": lead.name, "status": "Active"},
			)
		)
		# Accepting must not re-open what a person already reviewed.
		self.assertEqual(frappe.db.get_value("CRM Deal", deal, "vl_conflict_status"), "Clear")
		self.assertEqual(frappe.db.get_value("CRM Deal", deal, "vl_conflict_check"), check.name)
		self.assertFalse(frappe.db.exists("Conflict Check", {"reference_name": deal, "docstatus": 0}))
		# Naming a new party on the deal still triggers a fresh check.
		doc = frappe.get_doc("CRM Deal", deal)
		doc.vl_adverse_parties = "Coastline Freight LLC\nHarbor Tow Inc"
		doc.save()
		self.assertTrue(frappe.db.exists("Conflict Check", {"reference_name": deal, "docstatus": 0}))


class TestEngagementToMatter(VouchstoneLegalCRMTestCase):
	@responses.activate
	def test_signed_letter_opens_matter_in_clio_and_box(self):
		responses.add_passthru("http://127.0.0.1")
		docuseal = make_account("docuseal", api_key="DS", webhook_secret="ws")
		clio = make_account("clio", access_token="AT", token_expires_at=4102444800)
		box = make_account("box", access_token="BX", token_expires_at=4102444800)
		settings = frappe.get_single("Vouchstone LegalCRM Settings")
		settings.update(
			{"practice_account": clio.name, "document_account": box.name, "signature_account": docuseal.name}
		)
		settings.save()

		lead = frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Ada",
				"last_name": "Lovelace",
				"email": "ada@example.com",
				"vl_practice_area": "Corporate",
			}
		).insert()
		from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal

		deal_name = convert_to_deal(lead=lead.name)
		check = frappe.get_doc("Conflict Check", conflicts.run_check("CRM Deal", deal_name))
		self.assertEqual(
			check.status, "Clear", [(h.matched_name, h.matched_doctype, h.matched_record) for h in check.hits]
		)
		check.status = "Clear"
		check.submit()

		letter = frappe.get_doc("Engagement Letter", engagement.create_letter(deal_name))
		self.assertIn("Ada Lovelace", letter.body)
		self.assertIn("/sig1/", letter.body)

		responses.post(
			"https://api.docuseal.com/submissions/pdf", json={"id": 501, "submitters": [{"submission_id": 501}]}
		)
		engagement.send_letter(letter.name)
		letter.reload()
		self.assertEqual((letter.status, letter.envelope_id), ("Sent", "501"))
		self.assertEqual(frappe.db.get_value("CRM Deal", deal_name, "status"), "Engagement sent")
		sent = json.loads(responses.calls[-1].request.body)
		self.assertEqual(sent["submitters"][0]["email"], "ada@example.com")

		# Signed: DocuSeal webhook -> download -> deal Engaged -> matter -> Clio + Box
		responses.get(
			"https://api.docuseal.com/submissions/501/documents",
			json={"documents": [{"name": "x", "url": "https://files.docuseal.test/signed.pdf"}]},
		)
		responses.get(
			"https://files.docuseal.test/signed.pdf",
			body=get_pdf("<p>Signed engagement letter</p>"),
			content_type="application/pdf",
		)
		responses.post(f"{CLIO}/contacts.json", json={"data": {"id": 7001}})
		responses.post(f"{CLIO}/matters.json", json={"data": {"id": 9001}})
		responses.get(
			f"{CLIO}/matters/9001.json",
			json={
				"data": {
					"id": 9001,
					"description": "Ada Lovelace - Corporate",
					"status": "Open",
					"client": {"id": 7001, "name": "Ada Lovelace"},
				}
			},
		)
		responses.post("https://api.box.com/2.0/folders", json={"id": "f1"})
		responses.post("https://api.box.com/2.0/webhooks", json={"id": "w1"})
		responses.get(
			"https://api.box.com/2.0/folders/f1/items",
			json={
				"total_count": 1,
				"entries": [{"type": "file", "id": "d1", "name": "intake.pdf", "modified_at": "2026-12-01T10:00:00Z"}],
			},
		)

		body = json.dumps({"event_type": "submission.completed", "data": {"id": 501}}).encode()
		event = sync.store_event(
			docuseal.name, "docuseal", {"X-Vouchstone-LegalCRM-Secret": "ws"}, body, frappe.generate_hash()
		)
		self.assertEqual(sync.process_event(event), "Processed", frappe.db.get_value("Webhook Event", event, "error"))

		letter.reload()
		self.assertEqual(letter.status, "Signed")
		self.assertTrue(letter.signed_pdf)
		deal = frappe.get_doc("CRM Deal", deal_name)
		self.assertEqual(deal.status, "Engaged")
		matter = frappe.get_doc("Legal Matter", deal.vl_legal_matter)
		notes = frappe.get_all("Comment", filters={"reference_name": matter.name}, pluck="content")
		self.assertEqual(matter.external_id, "9001", (matter.source_account, notes))
		self.assertEqual(matter.document_folder_id, "f1")
		self.assertEqual(frappe.db.count("Matter Document", {"matter": matter.name}), 1)
		self.assertTrue(
			frappe.db.exists(
				"External Reference", {"account": clio.name, "entity": ENTITY_MATTER, "external_id": "9001"}
			)
		)
		self.assertFalse(frappe.db.exists("Nurture Enrollment", {"reference_name": deal_name, "status": "Active"}))

	def test_cannot_send_with_open_conflict(self):
		docuseal = make_account("docuseal", api_key="DS")
		frappe.get_doc({"doctype": "CRM Organization", "organization_name": "Initech"}).insert()
		lead = frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Bill",
				"last_name": "Lumbergh",
				"email": "bill@example.com",
				"vl_adverse_parties": "Initech",
			}
		).insert()
		from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal

		deal = convert_to_deal(lead=lead.name)
		conflicts.run_check("CRM Deal", deal)
		letter = engagement.create_letter(deal, signature_account=docuseal.name)
		with self.assertRaises(frappe.ValidationError):
			engagement.send_letter(letter)


class TestWebhookEndpoint(VouchstoneLegalCRMTestCase):
	def test_token_signature_and_handshake(self):
		from vouchstone_legalcrm.api.webhook import receive

		clio = make_account("clio", access_token="AT", token_expires_at=4102444800)
		clio.reload()
		fake_request(query={"account": clio.name, "token": "wrong"}, body=b"{}")
		self.assertEqual(receive(account=clio.name, token="wrong").status_code, 401)

		handshake = json.dumps({"data": {"webhook_id": 77}}).encode()
		fake_request(
			query={"account": clio.name, "token": clio.webhook_token}, body=handshake, headers={"X-Hook-Secret": "hs"}
		)
		resp = receive(account=clio.name, token=clio.webhook_token)
		self.assertEqual((resp.status_code, resp.headers.get("X-Hook-Secret")), (200, "hs"))

		body = json.dumps({"data": {"id": 5}, "meta": {"event": "updated", "webhook_id": 77}}).encode()
		fake_request(
			query={"account": clio.name, "token": clio.webhook_token}, body=body, headers={"X-Hook-Signature": "0" * 64}
		)
		self.assertEqual(receive(account=clio.name, token=clio.webhook_token).status_code, 401)

		sig = hmac.new(b"hs", body, hashlib.sha256).hexdigest()
		frappe.flags.vouchstone_legalcrm_sync_jobs = False
		fake_request(
			query={"account": clio.name, "token": clio.webhook_token}, body=body, headers={"X-Hook-Signature": sig}
		)
		with responses.RequestsMock() as rsps:
			rsps.get(
				f"{CLIO}/matters/5.json", json={"data": {"id": 5, "description": "Webhook matter", "status": "Open"}}
			)
			self.assertEqual(receive(account=clio.name, token=clio.webhook_token).status_code, 200)
		self.assertTrue(frappe.db.exists("Legal Matter", {"external_id": "5", "matter_title": "Webhook matter"}))
		# The same delivery again is dropped as a duplicate.
		fake_request(
			query={"account": clio.name, "token": clio.webhook_token}, body=body, headers={"X-Hook-Signature": sig}
		)
		receive(account=clio.name, token=clio.webhook_token)
		self.assertEqual(frappe.db.count("Webhook Event", {"account": clio.name}), 1)


class TestPullSync(VouchstoneLegalCRMTestCase):
	@responses.activate
	def test_clio_backfill_then_idempotent(self):
		clio = make_account("clio", access_token="AT", token_expires_at=4102444800)
		responses.get(
			f"{CLIO}/contacts.json",
			json={
				"data": [
					{
						"id": 31,
						"type": "Person",
						"first_name": "Grace",
						"last_name": "Hopper",
						"primary_email_address": "grace@example.com",
						"updated_at": "2026-12-01T00:00:00Z",
					}
				],
				"meta": {"paging": {}},
			},
		)
		responses.get(
			f"{CLIO}/matters.json",
			json={
				"data": [
					{
						"id": 41,
						"display_number": "00041",
						"description": "Hopper estate",
						"status": "Open",
						"open_date": "2026-11-01",
						"client": {"id": 31, "name": "Grace Hopper"},
						"practice_area": {"name": "Estate Planning"},
						"updated_at": "2026-12-02T00:00:00Z",
					}
				],
				"meta": {"paging": {}},
			},
		)
		summary = sync.run_pull(clio.name)
		self.assertEqual(summary["contact"]["created"], 1)
		self.assertEqual(summary["matter"]["created"], 1)
		matter = frappe.get_doc("Legal Matter", {"external_id": "41"})
		self.assertEqual(matter.practice_area, "Estate Planning")
		contact = frappe.db.get_value(
			"External Reference", {"account": clio.name, "entity": "contact", "external_id": "31"}, "reference_name"
		)
		self.assertEqual(matter.client_contact, contact)
		again = sync.run_pull(clio.name)
		self.assertEqual(again["matter"]["skipped"], 1)
		self.assertEqual(frappe.db.get_value("Connector Account", clio.name, "status"), "Connected")


class TestEthicalWalls(VouchstoneLegalCRMTestCase):
	def test_walled_matter_hidden_from_other_staff(self):
		inside = make_user("inside@legalcrm.test", ["Sales User"])
		outside = make_user("outside@legalcrm.test", ["Sales User"])
		matter = frappe.get_doc(
			{
				"doctype": "Legal Matter",
				"matter_title": "Sensitive merger",
				"ethical_wall": 1,
				"walled_users": [{"user": inside}],
			}
		).insert()
		frappe.get_doc(
			{"doctype": "Legal Deadline", "title": "Closing", "matter": matter.name, "due_date": "2027-01-15"}
		).insert()
		frappe.set_user(outside)
		self.assertFalse(frappe.has_permission("Legal Matter", doc=matter.name))
		self.assertNotIn(matter.name, frappe.get_list("Legal Matter", pluck="name"))
		self.assertEqual(frappe.get_list("Legal Deadline", filters={"matter": matter.name}), [])
		frappe.set_user(inside)
		self.assertTrue(frappe.has_permission("Legal Matter", doc=matter.name))
		self.assertIn(matter.name, frappe.get_list("Legal Matter", pluck="name"))


class TestBookingAndNurture(VouchstoneLegalCRMTestCase):
	def test_slots_and_booking(self):
		settings = frappe.get_single("Vouchstone LegalCRM Settings")
		settings.update(
			{
				"booking_enabled": 1,
				"consult_minutes": 60,
				"booking_start_hour": 9,
				"booking_end_hour": 12,
				"booking_weekdays": "0,1,2,3,4",
				"booking_days_ahead": 7,
			}
		)
		settings.save()
		slots = intake.available_slots()
		self.assertTrue(slots)
		self.assertTrue(all(datetime.strptime(s["start"], "%Y-%m-%d %H:%M:%S").weekday() < 5 for s in slots))
		booked = intake.book(slots[0]["start"], "Marie Curie", "marie@example.com")
		consult = frappe.get_doc("Consultation", booked["consultation"])
		self.assertTrue(consult.event)
		self.assertTrue(frappe.db.exists("Email Queue", {"reference_name": consult.name}))
		self.assertNotIn(slots[0]["start"], [s["start"] for s in intake.available_slots()])
		with self.assertRaises(frappe.ValidationError):
			intake.book(slots[0]["start"], "Pierre", "pierre@example.com")

	def test_nurture_sends_and_advances(self):
		lead = frappe.get_doc({"doctype": "CRM Lead", "first_name": "Nora", "email": "nora@example.com"}).insert()
		enrollment = frappe.get_doc("Nurture Enrollment", {"reference_name": lead.name})
		self.assertEqual(enrollment.current_step, 0)
		sent = nurture.run_due()
		self.assertGreaterEqual(sent, 1)
		enrollment.reload()
		self.assertEqual(enrollment.current_step, 1)
		self.assertTrue(frappe.db.exists("Email Queue", {"reference_name": lead.name}))
		nurture.stop("CRM Lead", lead.name, "Test")
		self.assertEqual(frappe.db.get_value("Nurture Enrollment", enrollment.name, "status"), "Stopped")


class TestCourtAndPortal(VouchstoneLegalCRMTestCase):
	def test_docket_webhook_creates_entry_and_review_deadline(self):
		cl = make_account("courtlistener", api_key="K")
		entry_id = int(frappe.generate_hash(length=6), 16)
		matter = frappe.get_doc({"doctype": "Legal Matter", "matter_title": "Doe v. Roe"}).insert()
		case = frappe.get_doc(
			{
				"doctype": "Court Case",
				"matter": matter.name,
				"docket_number": "1:26-cv-1",
				"court_account": cl.name,
				"courtlistener_docket_id": "555",
			}
		).insert()
		body = json.dumps(
			{
				"webhook": {"event_type": 1},
				"payload": {
					"results": [
						{
							"id": entry_id,
							"docket": 555,
							"entry_number": 12,
							"date_filed": "2026-12-10",
							"description": "Motion to dismiss",
						}
					]
				},
			}
		).encode()
		event = sync.store_event(cl.name, "courtlistener", {}, body, frappe.generate_hash())
		self.assertEqual(sync.process_event(event), "Processed")
		self.assertTrue(frappe.db.exists("Docket Entry", {"court_case": case.name, "entry_number": "12"}))
		self.assertTrue(frappe.db.exists("Legal Deadline", {"matter": matter.name, "source": "Docket"}))
		self.assertEqual(str(frappe.db.get_value("Court Case", case.name, "last_entry_date")), "2026-12-10")

	def test_portal_client_sees_only_their_matter(self):
		from vouchstone_legalcrm.api import portal, workspace

		mine = frappe.get_doc({"doctype": "Legal Matter", "matter_title": "Client A matter"}).insert()
		other = frappe.get_doc({"doctype": "Legal Matter", "matter_title": "Someone else"}).insert()
		workspace.invite_client(mine.name, "client.a@example.com", "Client")
		frappe.set_user("client.a@example.com")
		self.assertEqual([m.name for m in portal.my_matters()], [mine.name])
		portal.post_message(mine.name, "Hello")
		with self.assertRaises(frappe.PermissionError):
			portal.matter(other.name)
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("Portal Message", {"matter": mine.name, "from_client": 1}))

	def test_dashboard_and_matter_360(self):
		from vouchstone_legalcrm.api.dashboard import metrics
		from vouchstone_legalcrm.services.matters import matter_360

		data = metrics()
		for key in ("funnel", "sources", "speed_to_lead_minutes", "consult_show_rate", "conflict_turnaround_hours"):
			self.assertIn(key, data)
		matter = frappe.get_doc(
			{"doctype": "Legal Matter", "matter_title": "Links matter", "client_name": "Ada"}
		).insert()
		view = matter_360(matter.name)
		self.assertTrue(any(link["key"] == "harvey" for link in view["links"]))
