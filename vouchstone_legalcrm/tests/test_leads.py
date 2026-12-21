"""Lead scoring, capture from outside sources, edits and email from the lead page."""

import json

import frappe

from vouchstone_legalcrm.api import capture as capture_api
from vouchstone_legalcrm.install import seed_lead_sources, seed_settings_defaults
from vouchstone_legalcrm.services import leads
from vouchstone_legalcrm.tests import SiteTestCase
from vouchstone_legalcrm.tests.test_flows import ensure_outgoing_email


class TestLeads(SiteTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		seed_lead_sources()
		seed_settings_defaults()
		ensure_outgoing_email()

	def test_new_lead_is_scored_with_reasons(self):
		lead = frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Nora",
				"last_name": "Quill",
				"email": "nora.quill@legalcrm.test",
				"mobile_no": "+1 415 555 0142",
				"source": "Client referral",
				"vl_urgency": "High",
			}
		).insert()
		lead.reload()
		reasons = json.loads(lead.vl_score_reasons)
		self.assertEqual(lead.vl_lead_score, sum(r["points"] for r in reasons))
		self.assertEqual((lead.vl_lead_score, lead.vl_lead_grade), (50, "Warm"))

	def test_capture_creates_then_merges_a_repeat_inquiry(self):
		first = leads.capture(
			{
				"name": "Omar Haddad",
				"email": "Omar.Haddad@legalcrm.test",
				"phone": "(415) 555-0177",
				"message": "Fired after reporting a safety problem.",
				"source": "avvo",
				"utm_campaign": "employment-q4",
			}
		)
		self.assertFalse(first["duplicate"])
		lead = frappe.get_doc("CRM Lead", first["lead"])
		self.assertEqual((lead.first_name, lead.last_name, lead.source), ("Omar", "Haddad", "Avvo"))
		self.assertEqual((lead.email, lead.vl_utm_campaign), ("omar.haddad@legalcrm.test", "employment-q4"))
		self.assertTrue(lead.vl_lead_score)
		again = leads.capture({"name": "Omar H", "phone": "415.555.0177", "message": "Following up."})
		self.assertEqual(again, {"lead": first["lead"], "duplicate": True})
		with self.assertRaises(frappe.ValidationError):
			leads.capture({"name": "No Contact"})

	def test_capture_endpoint_needs_the_key(self):
		frappe.local.form_dict = frappe._dict(name="Key Test", email="key.test@legalcrm.test")
		with self.assertRaises(frappe.AuthenticationError):
			capture_api.lead(key="wrong")
		result = capture_api.lead(key=capture_api.capture_key())
		self.assertTrue(frappe.db.exists("CRM Lead", result["lead"]))

	def test_update_and_email_from_the_lead_page(self):
		lead = frappe.get_doc({"doctype": "CRM Lead", "first_name": "Pia", "email": "pia@legalcrm.test"}).insert()
		before = leads.rescore(lead.name)["score"]
		leads.update(lead.name, {"mobile_no": "415 555 0190", "vl_jurisdiction": "California", "creation": "x"})
		self.assertGreater(leads.rescore(lead.name)["score"], before)
		with self.assertRaises(frappe.ValidationError):
			leads.update(lead.name, {"source": "Not a source"})
		leads.send_email("CRM Lead", lead.name, "Your inquiry", "Hello Pia,\n<b>thanks</b>")
		self.assertTrue(frappe.db.exists("Email Queue", {"reference_name": lead.name}))
		comment = frappe.get_all(
			"Comment", filters={"reference_name": lead.name}, pluck="content", order_by="creation desc"
		)[0]
		self.assertIn("&lt;b&gt;thanks", comment)
		self.assertTrue(frappe.db.get_value("CRM Lead", lead.name, "first_responded_on"))


class TestJurisdiction(SiteTestCase):
	def test_playbook_dates_and_agent_warning(self):
		from frappe.utils import add_days, nowdate

		from vouchstone_legalcrm.services import agent, jurisdiction

		frappe.set_user("Administrator")
		seed_settings_defaults()
		frappe.db.set_single_value("Vouchstone LegalCRM Settings", "firm_jurisdictions", "New York")
		lead = frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Ivy",
				"last_name": "Stone",
				"email": "ivy.stone@legalcrm.test",
				"vl_practice_area": "Personal Injury",
				"vl_jurisdiction": "San Diego, California",
				"vl_incident_date": add_days(nowdate(), -700),
			}
		).insert()
		info = jurisdiction.for_lead(lead)
		self.assertEqual((info["code"], info["outside_firm"]), ("CA", True))
		injury = next(d for d in info["deadlines"] if d["key"] == "injury")
		self.assertTrue(injury["applies"] and 25 <= injury["days_left"] <= 32)
		self.assertIsNone(jurisdiction.for_lead(frappe._dict(vl_jurisdiction="Ontario")))
		agent._filing_deadlines()
		action = frappe.get_all(
			"Agent Action",
			filters={"reference_name": lead.name, "dedupe_key": ["like", "filing:%:injury:%"]},
			fields=["title", "reason", "priority"],
		)
		self.assertEqual(len(action), 1)
		self.assertIn("§ 335.1", action[0].reason)
		self.assertEqual(agent._filing_deadlines(), 0)  # not raised twice
