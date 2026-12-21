# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

FINAL = ("Clear", "Conflict", "Waived")


class ConflictCheck(Document):
	def validate(self):
		if self.status == "Waived" and self.docstatus == 1 and not self.waiver:
			frappe.throw(_("Attach the signed waiver before marking the check as waived"))

	def before_submit(self):
		if self.status not in FINAL:
			frappe.throw(_("Choose Clear, Conflict or Waived before signing off"))
		if self.status == "Waived" and not self.waiver:
			frappe.throw(_("Attach the signed waiver before marking the check as waived"))
		if self.status == "Clear":
			open_hits = [h for h in self.hits if h.disposition in ("Not reviewed", "Conflict")]
			if open_hits:
				frappe.throw(_("Review every possible conflict before clearing ({0} left)").format(len(open_hits)))
		self.cleared_by = frappe.session.user
		self.cleared_on = now_datetime()

	def on_submit(self):
		frappe.db.set_value(
			self.reference_doctype, self.reference_name, "vl_conflict_status", self.status, update_modified=False
		)
		frappe.get_doc(self.reference_doctype, self.reference_name).add_comment(
			"Info", _("Conflict check {0} signed off as {1} by {2}").format(self.name, self.status, frappe.session.user)
		)
		if self.reference_doctype == "CRM Deal" and self.status in ("Clear", "Waived"):
			lead = frappe.db.get_value("CRM Deal", self.reference_name, "lead")
			if lead:
				frappe.db.set_value("CRM Lead", lead, "vl_conflict_status", self.status, update_modified=False)
		if self.reference_doctype == "CRM Lead" and self.status in ("Clear", "Waived"):
			for deal in frappe.get_all("CRM Deal", filters={"lead": self.reference_name}, pluck="name"):
				frappe.db.set_value("CRM Deal", deal, "vl_conflict_status", self.status, update_modified=False)

	def on_cancel(self):
		frappe.db.set_value(
			self.reference_doctype, self.reference_name, "vl_conflict_status", "Pending", update_modified=False
		)
