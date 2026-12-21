# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

import re

import frappe
from frappe import _
from frappe.model.document import Document


class IntakeFormTemplate(Document):
	def validate(self):
		self.route = re.sub(r"[^a-z0-9-]+", "-", (self.route or "").lower()).strip("-")
		keys = set()
		for q in self.questions:
			if not re.match(r"^[a-z][a-z0-9_]*$", q.fieldname or ""):
				frappe.throw(_("Row {0}: keys use lowercase letters, numbers and underscores").format(q.idx))
			if q.fieldname in keys:
				frappe.throw(_("Row {0}: duplicate key {1}").format(q.idx, q.fieldname))
			keys.add(q.fieldname)
			if q.fieldtype == "Select" and not (q.options or "").strip():
				frappe.throw(_("Row {0}: add options for the select question").format(q.idx))
		for q in self.questions:
			if q.show_if_field and q.show_if_field not in keys:
				frappe.throw(_("Row {0}: show-if key {1} does not exist").format(q.idx, q.show_if_field))
