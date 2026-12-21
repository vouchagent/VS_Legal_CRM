"""Public signing page API. The link's token is the only credential, so every call is rate limited."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit

from vouchstone_legalcrm.jobs import commit
from vouchstone_legalcrm.services import esign, pdf


def _doc(token: str | None):
	doc = esign.find(token)
	if not doc:
		frappe.throw(
			_("This signing link is not valid any more. Ask the firm to send a new one."), frappe.DoesNotExistError
		)
	return doc


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=60, seconds=60 * 10)
def view(token: str) -> dict:
	doc = _doc(token)
	esign.mark_viewed(doc)
	commit()
	return esign.public_view(doc)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 10)
def submit(token: str, full_name: str, agree: bool = False) -> dict:
	doc = _doc(token)
	if not frappe.utils.cint(agree):
		frappe.throw(_("Tick the box to agree to sign electronically"))
	esign.sign(doc, full_name, frappe.local.request_ip or "", frappe.get_request_header("User-Agent") or "")
	commit()
	return {"status": "Signed"}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 10)
def decline(token: str, reason: str | None = None) -> dict:
	doc = _doc(token)
	esign.decline(doc, reason or "")
	commit()
	return {"status": "Declined"}


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=30, seconds=60 * 10)
def download(token: str) -> None:
	"""The PDF behind the link: the signed copy once signed, otherwise the document as sent."""
	doc = _doc(token)
	content = esign.signed_bytes(doc) if doc.status == "Signed" else pdf.render_html(doc.body, esign.title_of(doc))
	frappe.local.response.filename = f"{doc.name}{'-signed' if doc.status == 'Signed' else ''}.pdf"
	frappe.local.response.filecontent = content
	frappe.local.response.type = "pdf"
