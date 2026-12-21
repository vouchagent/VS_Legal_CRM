"""Integration tests. Importing this package mutes outgoing email for the test run.

On a site with live email sending (``mute_emails`` = 0), Frappe's send path commits after
every status change even in tests. That commit persists the test's leads, deals and letters
into the site and leaves queued mail to test addresses for the scheduler to send for real.
Muting here keeps every test inside its rollback, whatever the site's setting.
"""

import frappe
from frappe.tests.utils import FrappeTestCase

frappe.flags.mute_emails = True


class SiteTestCase(FrappeTestCase):
	"""Base for every integration test: starts each class with Claude switched off.

	A site with a real Claude key would otherwise send test records to the paid API.
	Tests that exercise AI turn it on themselves and mock the HTTP call. The change is
	made inside the class transaction, so it is rolled back with everything else.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.db.set_single_value("Vouchstone LegalCRM Settings", "ai_enabled", 0)
		frappe.clear_document_cache("Vouchstone LegalCRM Settings")
