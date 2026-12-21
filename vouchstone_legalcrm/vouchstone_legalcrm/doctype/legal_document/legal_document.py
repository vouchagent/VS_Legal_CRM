# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

import frappe
from frappe.model.document import Document


class LegalDocument(Document):
	"""A document written in the app, rendered to PDF with Emboss and signed through the built-in signing page."""

	def validate(self):
		# The body is shown to the signer on a public page: keep only safe markup.
		self.body = frappe.utils.sanitize_html(self.body or "")
