# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

from frappe.model.document import Document


class AgentAction(Document):
	"""Something the agent proposes (or did). A person approves anything that reaches a client."""
