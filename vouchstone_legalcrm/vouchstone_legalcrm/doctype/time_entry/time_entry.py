# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

from frappe.model.document import Document


class TimeEntry(Document):
	"""Time a person spent on a matter, deal or lead: a running timer or a logged entry."""
