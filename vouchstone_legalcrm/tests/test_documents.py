"""Built-in documents and signing (Emboss). No vendor, no network."""

import frappe

from vouchstone_legalcrm.api import documents
from vouchstone_legalcrm.services import engagement, esign, pdf
from vouchstone_legalcrm.tests import SiteTestCase
from vouchstone_legalcrm.tests.test_flows import ensure_outgoing_email


def make_document(**values):
	return frappe.get_doc(
		{
			"doctype": "Legal Document",
			"title": "Fee agreement",
			"body": "<h1>Fee Agreement</h1><p>Terms for Dana Reyes.</p><p>The other party is Northwind Logistics.</p>",
			"signer_name": "Dana Reyes",
			"signer_email": "dana@legalcrm.test",
			**values,
		}
	).insert()


class TestSigning(SiteTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		ensure_outgoing_email()

	def test_send_sign_and_verify(self):
		doc = make_document()
		esign.send(doc)
		doc.reload()
		self.assertEqual(doc.status, "Sent")
		found = esign.find(doc.sign_token)
		esign.mark_viewed(found)
		esign.sign(found, "Dana Reyes", "203.0.113.9", "TestBrowser/1.0")
		doc.reload()
		self.assertEqual((doc.status, doc.signed_name, doc.signed_ip), ("Signed", "Dana Reyes", "203.0.113.9"))
		signed = esign.signed_bytes(doc)
		self.assertTrue(signed.startswith(b"%PDF"))
		report = pdf.integrity(signed, doc.signed_sha256)
		self.assertTrue(report["ok"] and report["sealed"] and report["matches_record"])
		# A changed byte no longer matches the fingerprint recorded at signing.
		tampered = bytearray(signed)
		tampered[len(tampered) // 2] ^= 1
		self.assertFalse(pdf.integrity(bytes(tampered), doc.signed_sha256)["ok"])
		# The signer gets the link and then the signed copy.
		subjects = frappe.get_all("Email Queue", filters={"reference_name": doc.name}, pluck="message")
		self.assertEqual(len(subjects), 2)
		# A second signature on the same link is refused.
		with self.assertRaises(frappe.ValidationError):
			esign.sign(esign.find(doc.sign_token), "Dana Reyes", "203.0.113.9", "x")

	def test_text_changed_after_sending_cannot_be_signed(self):
		doc = make_document()
		esign.send(doc)
		doc.reload()
		doc.db_set("body", doc.body + "<p>Extra clause.</p>")
		with self.assertRaises(frappe.ValidationError):
			esign.sign(esign.find(doc.sign_token), "Dana Reyes", "203.0.113.9", "x")

	def test_bad_void_and_declined_links(self):
		self.assertIsNone(esign.find("short"))
		self.assertIsNone(esign.find("x" * 43))
		doc = make_document()
		esign.send(doc)
		doc.reload()
		token = doc.sign_token
		esign.decline(esign.find(token), "Changed my mind")
		doc.reload()
		self.assertEqual(doc.status, "Declined")
		with self.assertRaises(frappe.ValidationError):
			esign.sign(esign.find(token), "Dana Reyes", "203.0.113.9", "x")
		other = make_document()
		esign.send(other)
		other.reload()
		token = other.sign_token
		esign.void(other)
		self.assertIsNone(esign.find(token))

	def test_editing_is_draft_only_and_body_is_sanitized(self):
		doc = make_document(body='<p>Hello</p><script>alert(1)</script><img src=x onerror="alert(1)">')
		self.assertNotIn("<script", doc.body)
		self.assertNotIn("onerror", doc.body)
		esign.send(doc)
		with self.assertRaises(frappe.ValidationError):
			documents.save(doc.name, "New title", "<p>Changed</p>")

	def test_redacted_copy_drops_matching_blocks(self):
		doc = make_document()
		content, log = pdf.redacted(doc.body, doc.title, ["Northwind"])
		self.assertTrue(content.startswith(b"%PDF"))
		self.assertEqual(len(log), 1)
		from emboss import Document

		self.assertNotIn(
			"Northwind",
			str(
				Document.from_html(f"<body>{doc.body}</body>")
				.redact([__import__("emboss").RedactionRule(name="r", pattern="Northwind")])
				.text_index()
			),
		)

	def test_engagement_letter_signs_without_a_vendor_and_opens_the_matter(self):
		lead = frappe.get_doc(
			{"doctype": "CRM Lead", "first_name": "Elsa", "last_name": "Marsh", "email": "elsa@legalcrm.test"}
		).insert(ignore_permissions=True)
		from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal

		deal = convert_to_deal(lead.name)
		frappe.db.set_value("CRM Deal", deal, "vl_conflict_status", "Clear")
		letter = frappe.get_doc("Engagement Letter", engagement.create_letter(deal))
		engagement.send_letter(letter.name)
		letter.reload()
		self.assertEqual(letter.status, "Sent")
		esign.sign(esign.find(letter.sign_token), "Elsa Marsh", "203.0.113.9", "x")
		letter.reload()
		self.assertEqual(letter.status, "Signed")
		self.assertTrue(frappe.db.exists("Legal Matter", {"deal": deal}))
