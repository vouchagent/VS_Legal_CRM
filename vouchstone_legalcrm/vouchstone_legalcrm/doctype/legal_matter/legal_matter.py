# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

import frappe
from frappe import _
from frappe.model.document import Document


class LegalMatter(Document):
	def validate(self):
		if not self.client_name:
			if self.client_organization:
				self.client_name = self.client_organization
			elif self.client_contact:
				self.client_name = frappe.db.get_value("Contact", self.client_contact, "full_name")
		if self.close_date and self.open_date and str(self.close_date) < str(self.open_date):
			frappe.throw(_("Close date cannot be before the open date"))
		if self.status == "Closed" and not self.close_date:
			self.close_date = frappe.utils.nowdate()
		if self.ethical_wall and not self.walled_users:
			frappe.throw(_("Add at least one user to the ethical wall"))
