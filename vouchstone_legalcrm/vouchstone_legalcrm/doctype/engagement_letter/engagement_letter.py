# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

from frappe.model.document import Document


class EngagementLetter(Document):
	def before_insert(self):
		if not self.body and self.template:
			from vouchstone_legalcrm.services.engagement import render

			render(self)
