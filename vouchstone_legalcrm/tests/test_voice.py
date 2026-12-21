"""Voice intake: the CRM endpoints the voice worker and the call page use."""

import frappe

from vouchstone_legalcrm.api import voice as voice_api
from vouchstone_legalcrm.api.capture import capture_key
from vouchstone_legalcrm.install import seed_lead_sources, seed_settings_defaults
from vouchstone_legalcrm.services import voice
from vouchstone_legalcrm.tests import SiteTestCase


class TestVoice(SiteTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		seed_lead_sources()
		seed_settings_defaults()

	def test_web_call_needs_setup_then_returns_a_room_token(self):
		with self.assertRaises(frappe.ValidationError):
			voice.web_call()
		s = frappe.get_single("Vouchstone LegalCRM Settings")
		s.update(
			{
				"voice_enabled": 1,
				"livekit_url": "wss://x.livekit.test",
				"livekit_api_key": "APIkey",
				"livekit_api_secret": "s" * 32,
			}
		)
		s.save()
		frappe.clear_document_cache("Vouchstone LegalCRM Settings")
		call = voice.web_call()
		self.assertEqual(call["url"], "wss://x.livekit.test")
		self.assertEqual(call["token"].count("."), 2)
		self.assertTrue(call["room"].startswith("intake-"))

	def test_intake_then_transcript_lands_on_one_scored_lead(self):
		with self.assertRaises(frappe.AuthenticationError):
			voice_api.config(key="wrong")
		config = voice_api.config(key=capture_key())
		self.assertIn("virtual intake assistant", config["greeting"])
		self.assertTrue(config["practice_areas"])
		result = voice.save_intake(
			{
				"name": "Lena Ortiz",
				"phone": "4155550123",
				"summary": "Rear-ended on the freeway last month; neck injury.",
				"practice_area": "Personal Injury",
				"state": "california",
				"incident_date": "2026-11-02",
				"other_parties": "Speedy Couriers Inc",
				"urgency": "high",
			}
		)
		lead = frappe.get_doc("CRM Lead", result["lead"])
		self.assertEqual((lead.source, lead.vl_jurisdiction, lead.vl_urgency), ("Phone call", "California", "High"))
		self.assertEqual(str(lead.vl_incident_date), "2026-11-02")
		self.assertGreaterEqual(lead.vl_lead_score, 60)
		voice.call_ended(
			{
				"lead": lead.name,
				"channel": "phone",
				"duration_seconds": 185,
				"transcript": [
					{"role": "assistant", "text": "May I have your name?"},
					{"role": "user", "text": "Lena <b>Ortiz</b>"},
				],
			}
		)
		note = frappe.get_all(
			"Comment", filters={"reference_name": lead.name}, pluck="content", order_by="creation desc"
		)[0]
		self.assertIn("3 min 5 s", note)
		self.assertIn("Lena &lt;b&gt;Ortiz", note)

	def test_dropped_phone_call_still_leaves_a_lead(self):
		out = voice.call_ended(
			{"caller_number": "+14155550188", "channel": "phone", "transcript": [{"role": "user", "text": "Hello?"}]}
		)
		self.assertEqual(frappe.db.get_value("CRM Lead", out["lead"], "mobile_no"), "+14155550188")
		self.assertEqual(voice.call_ended({"transcript": []}), {"lead": None})
