# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

import frappe
from frappe import _
from frappe.model.document import Document


class ExternalReference(Document):
	def validate(self):
		duplicate = frappe.db.get_value(
			"External Reference",
			{
				"account": self.account,
				"entity": self.entity,
				"external_id": self.external_id,
				"name": ["!=", self.name],
			},
		)
		if duplicate:
			frappe.throw(_("{0} {1} is already linked ({2})").format(self.entity, self.external_id, duplicate))
