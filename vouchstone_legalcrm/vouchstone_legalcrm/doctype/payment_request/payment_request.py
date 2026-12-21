# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

from frappe.model.document import Document


class PaymentRequest(Document):
	"""Money the firm asked a client for: a consultation fee or a retainer. Paid by card or recorded by staff."""
