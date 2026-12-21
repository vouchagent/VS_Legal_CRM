"""Lead capture for sources outside the app.

POST /api/method/vouchstone_legalcrm.api.capture.lead with the firm's capture key (header
``X-Capture-Key`` or field ``key``) and any of: name or first_name/last_name, email, phone,
practice_area, message, source, adverse_parties, utm_source, utm_medium, utm_campaign, landing_page.

Use it from a website form, Zapier or Make (Google Ads and Facebook lead forms, directory
leads, an answering service). The key is shown to managers under Settings.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit

from vouchstone_legalcrm.core.signatures import verify_token
from vouchstone_legalcrm.jobs import commit
from vouchstone_legalcrm.services import leads

FIELDS = (
	"name",
	"first_name",
	"last_name",
	"email",
	"phone",
	"practice_area",
	"message",
	"source",
	"adverse_parties",
	"utm_source",
	"utm_medium",
	"utm_campaign",
	"landing_page",
)


def capture_key() -> str | None:
	return frappe.get_cached_doc("Vouchstone LegalCRM Settings").get_password("capture_key", raise_exception=False)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=120, seconds=60 * 10)
def lead(key: str | None = None, **kwargs) -> dict:
	header = frappe.get_request_header("X-Capture-Key") if getattr(frappe.local, "request", None) else None
	supplied = header or key
	expected = capture_key()
	if not expected or not verify_token(supplied, expected):
		frappe.throw(_("Invalid capture key"), frappe.AuthenticationError)
	# Never trust input: only known fields, as text, with lengths capped in the service.
	data = {f: frappe.form_dict.get(f) for f in FIELDS if isinstance(frappe.form_dict.get(f), str | int | float)}
	result = leads.capture(data)
	commit()
	return result
