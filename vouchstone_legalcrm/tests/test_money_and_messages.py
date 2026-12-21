"""Payments, texting, call tracking and the fact timeline. Stripe and Twilio are mocked with `responses`."""

import hashlib
import hmac
import json
import time

import frappe
import responses

from vouchstone_legalcrm.core import telephony
from vouchstone_legalcrm.core.payments import STRIPE_SESSIONS_URL
from vouchstone_legalcrm.install import seed_lead_sources, seed_settings_defaults
from vouchstone_legalcrm.services import enrich, messaging, payments
from vouchstone_legalcrm.tests import SiteTestCase
from vouchstone_legalcrm.tests.test_flows import ensure_outgoing_email

SID = "AC" + "0" * 32


def configure(**values):
	s = frappe.get_single("Vouchstone LegalCRM Settings")
	s.update(values)
	s.save()
	frappe.clear_document_cache("Vouchstone LegalCRM Settings")


def make_lead(first, phone=None, email=None):
	return frappe.get_doc({"doctype": "CRM Lead", "first_name": first, "mobile_no": phone, "email": email}).insert()


class Base(SiteTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		seed_lead_sources()
		seed_settings_defaults()
		ensure_outgoing_email()


class TestPayments(Base):
	@responses.activate
	def test_card_payment_from_request_to_receipt(self):
		configure(stripe_secret_key="sk_test_x", stripe_webhook_secret="whsec_x")
		lead = make_lead("Mona", email="mona@legalcrm.test")
		doc = payments.create("CRM Lead", lead.name, 1500, purpose="Retainer", trust=True)
		self.assertEqual((doc.status, doc.payer_email), ("Requested", "mona@legalcrm.test"))
		self.assertTrue(payments.public_view(payments.find(doc.pay_token))["card"])
		responses.post(STRIPE_SESSIONS_URL, json={"id": "cs_test_1", "url": "https://checkout.stripe.test/c/cs_test_1"})
		self.assertEqual(payments.start_checkout(doc), "https://checkout.stripe.test/c/cs_test_1")
		sent = responses.calls[0].request
		self.assertIn("line_items%5B0%5D%5Bprice_data%5D%5Bunit_amount%5D=150000", sent.body)
		self.assertTrue(sent.headers["Authorization"].startswith("Basic "))
		session = {
			"id": "cs_test_1",
			"payment_status": "paid",
			"payment_intent": "pi_1",
			"amount_total": 150000,
			"currency": "usd",
			"metadata": {"payment_request": doc.name},
		}
		# A wrong amount is refused.
		self.assertIsNone(
			payments.handle_stripe(
				{"type": "checkout.session.completed", "data": {"object": {**session, "amount_total": 100}}}
			)
		)
		self.assertEqual(
			payments.handle_stripe({"type": "checkout.session.completed", "data": {"object": session}}), doc.name
		)
		doc.reload()
		self.assertEqual((doc.status, doc.method, doc.provider_payment), ("Paid", "Card", "pi_1"))
		# Stripe retries webhooks: a second delivery changes nothing.
		payments.handle_stripe({"type": "checkout.session.completed", "data": {"object": session}})
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": doc.name}), 2)  # link + one receipt
		note = frappe.get_all(
			"Comment", filters={"reference_name": lead.name}, pluck="content", order_by="creation desc"
		)[0]
		self.assertIn("Payment received", note)

	def test_manual_payment_cancel_and_bad_links(self):
		configure(payment_instructions="Mail a check to 1 Main St.")
		frappe.db.delete(
			"__Auth", {"doctype": "Vouchstone LegalCRM Settings", "fieldname": "stripe_secret_key"}
		)  # no card set up
		lead = make_lead("Nico", email="nico@legalcrm.test")
		doc = payments.create("CRM Lead", lead.name, 250, purpose="Consultation fee")
		view = payments.public_view(doc)
		self.assertEqual((view["card"], view["instructions"]), (False, "Mail a check to 1 Main St."))
		payments.mark_paid(doc, "Check", by="Administrator")
		self.assertEqual(frappe.db.get_value("Payment Request", doc.name, "status"), "Paid")
		with self.assertRaises(frappe.ValidationError):
			payments.cancel(frappe.get_doc("Payment Request", doc.name))
		other = payments.create("CRM Lead", lead.name, 100, send=False)
		payments.cancel(other)
		self.assertIsNone(payments.find(other.pay_token))
		self.assertIsNone(payments.find("short"))
		with self.assertRaises(frappe.ValidationError):
			payments.create("CRM Lead", lead.name, 0)

	def test_stripe_webhook_signature_gate(self):
		from vouchstone_legalcrm.core.payments import verify_stripe_signature

		body = json.dumps({"type": "checkout.session.completed"}).encode()
		t = int(time.time())
		good = f"t={t},v1=" + hmac.new(b"whsec_x", f"{t}.".encode() + body, hashlib.sha256).hexdigest()
		self.assertTrue(verify_stripe_signature(body, good, "whsec_x"))
		self.assertFalse(verify_stripe_signature(body, good, "whsec_y"))


class TestMessaging(Base):
	def twilio(self):
		configure(
			twilio_account_sid=SID,
			twilio_auth_token="tok",
			twilio_from_number="+14155550100",
			tracking_numbers="+14155550111 = Google Ads",
		)
		responses.add_callback(
			responses.POST,
			telephony.messages_url(SID),
			callback=lambda request: (
				201,
				{},
				json.dumps({"sid": "SM" + frappe.generate_hash(length=12), "status": "queued"}),
			),
		)

	@responses.activate
	def test_send_text_logs_and_respects_stop(self):
		self.twilio()
		lead = make_lead("Olga", phone="(415) 555-0142")
		messaging.send_text("CRM Lead", lead.name, "Hi Olga, can we call you at 3?")
		self.assertIn("To=%2B14155550142", responses.calls[0].request.body)
		thread = messaging.thread("CRM Lead", lead.name)
		self.assertEqual((len(thread["items"]), thread["items"][0].direction), (1, "Outbound"))
		self.assertTrue(frappe.db.get_value("CRM Lead", lead.name, "first_responded_on"))
		messaging.inbound_text({"MessageSid": "SM-stop", "From": "+14155550142", "To": "+14155550100", "Body": "STOP"})
		with self.assertRaises(frappe.ValidationError):
			messaging.send_text("CRM Lead", lead.name, "One more thing")
		messaging.inbound_text(
			{"MessageSid": "SM-start", "From": "+14155550142", "To": "+14155550100", "Body": "start"}
		)
		messaging.send_text("CRM Lead", lead.name, "Welcome back")

	@responses.activate
	def test_text_from_a_stranger_becomes_a_lead_with_one_auto_reply(self):
		self.twilio()
		params = {
			"MessageSid": "SM-new-1",
			"From": "+14155550177",
			"To": "+14155550111",
			"Body": "I was fired yesterday, can you help?",
		}
		entry = messaging.inbound_text(params)
		lead = frappe.db.get_value("Communication Log", entry, "reference_name")
		self.assertEqual(
			frappe.db.get_value("CRM Lead", lead, "source"), "Google Ads"
		)  # tracking number credits the source
		self.assertEqual(len(responses.calls), 1)  # the automatic reply
		self.assertIsNone(messaging.inbound_text(params))  # Twilio retry is ignored
		messaging.inbound_text({**params, "MessageSid": "SM-new-2", "Body": "Hello?"})
		self.assertEqual(len(responses.calls), 1)  # no second auto-reply
		self.assertEqual(frappe.db.count("Communication Log", {"reference_name": lead}), 4 - 1)
		self.assertTrue(frappe.db.exists("Agent Action", {"dedupe_key": "text:SM-new-1"}))

	@responses.activate
	def test_missed_call_creates_a_lead_a_callback_and_a_text(self):
		self.twilio()
		self.assertEqual(messaging.call_twiml({}, "https://x/cb"), telephony.EMPTY_TWIML)
		configure(call_forward_to="sip:intake@firm.sip.livekit.test")
		self.assertIn("<Sip>sip:intake@firm.sip.livekit.test</Sip>", messaging.call_twiml({}, "https://x/cb"))
		self.assertIsNone(messaging.call_finished({"CallSid": "CA1", "From": "+14155550188", "CallStatus": "ringing"}))
		entry = messaging.call_finished(
			{"CallSid": "CA1", "From": "+14155550188", "To": "+14155550100", "DialCallStatus": "no-answer"}
		)
		log = frappe.get_doc("Communication Log", entry)
		self.assertEqual((log.channel, log.status), ("Call", "missed"))
		self.assertEqual(frappe.db.get_value("CRM Lead", log.reference_name, "source"), "Phone call")
		self.assertTrue(frappe.db.exists("Agent Action", {"dedupe_key": "call:CA1"}))
		self.assertEqual(len(responses.calls), 1)  # "sorry we missed your call"
		done = messaging.call_finished(
			{"CallSid": "CA2", "From": "+14155550188", "DialCallStatus": "completed", "DialCallDuration": "95"}
		)
		self.assertEqual(frappe.db.get_value("Communication Log", done, "duration_seconds"), 95)
		self.assertEqual(frappe.db.get_value("Communication Log", done, "reference_name"), log.reference_name)

	def test_webhook_signature_and_manual_call_log(self):
		url, params = "https://crm.test/api/method/x", {"From": "+14155550188", "Body": "hi"}
		self.assertTrue(telephony.verify_twilio("tok", url, params, telephony.twilio_signature("tok", url, params)))
		lead = make_lead("Pat", phone="415 555 0191")
		messaging.log_call("CRM Lead", lead.name, "Outbound", 4.5, "Left a voicemail")
		item = messaging.thread("CRM Lead", lead.name)["items"][0]
		self.assertEqual((item.channel, item.duration_seconds, item.body), ("Call", 270, "Left a voicemail"))
		with self.assertRaises(frappe.ValidationError):
			messaging.send_text("CRM Lead", lead.name, "Hi")  # Twilio not set up


class TestTimeline(Base):
	def test_timeline_from_an_uploaded_file_without_ai(self):
		lead = make_lead("Quinn", email="quinn@legalcrm.test")
		with self.assertRaises(frappe.ValidationError):
			enrich.build(lead.name)
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "termination-letter.txt",
				"attached_to_doctype": "CRM Lead",
				"attached_to_name": lead.name,
				"is_private": 1,
				"content": b"Quinn was hired on March 3, 2021. On 11/02/2026 Quinn was dismissed. Owed $4,200.50 in overtime as of 2026-10-15.",
			}
		).insert()
		out = enrich.build(lead.name)
		self.assertEqual(out["method"], "Rules")
		self.assertEqual([e["date"] for e in out["timeline"]], ["2021-03-03", "2026-10-15", "2026-11-02"])
		self.assertEqual(out["timeline"][0]["source"], "termination-letter.txt")
		self.assertEqual(out["amounts"][0]["amount"], "$4,200.50")
		self.assertEqual(
			json.loads(frappe.db.get_value("CRM Lead", lead.name, "vl_fact_timeline"))["files"],
			["termination-letter.txt"],
		)
