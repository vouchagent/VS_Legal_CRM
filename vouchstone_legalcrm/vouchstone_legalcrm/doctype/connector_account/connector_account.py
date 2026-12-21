# Copyright (c) 2026, Vouchstone LegalCRM contributors
# License: AGPL-3.0. See LICENSE

import json

import frappe
from frappe import _
from frappe.model.document import Document

from vouchstone_legalcrm.integrations.accounts import load_extensions, new_token, webhook_url


class ConnectorAccount(Document):
	def before_insert(self):
		if not self.webhook_token:
			self.webhook_token = new_token()

	def validate(self):
		load_extensions()
		from vouchstone_legalcrm.core.connectors import get

		try:
			get(self.connector)
		except KeyError:
			frappe.throw(_("Unknown connector {0}").format(self.connector))
		try:
			parsed = json.loads(self.extra_config or "{}")
		except ValueError:
			frappe.throw(_("Extra config must be valid JSON"))
		if not isinstance(parsed, dict):
			frappe.throw(_("Extra config must be a JSON object"))
		if not self.webhook_token:
			self.webhook_token = new_token()
		self.webhook_url = webhook_url(self.name, self.webhook_token) if self.name else None
		if not self.enabled:
			self.status = "Disabled"
		elif self.status == "Disabled":
			self.status = "Not connected"

	def after_insert(self):
		self.db_set("webhook_url", webhook_url(self.name, self.webhook_token), update_modified=False)
