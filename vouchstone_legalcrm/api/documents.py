"""Documents: write, preview as PDF, redact a copy, send for signature, check integrity."""

from __future__ import annotations

import json

import frappe
from frappe import _

from vouchstone_legalcrm.services import esign, pdf

STAFF = ["System Manager", "Sales Manager", "Sales User"]
REFERENCES = {"CRM Lead": "lead", "CRM Deal": "deal", "Legal Matter": "matter"}
LIST_FIELDS = [
	"name",
	"title",
	"document_type",
	"status",
	"signer_name",
	"reference_doctype",
	"reference_name",
	"modified",
	"signed_on",
]
STARTERS = {
	"Blank": "<p></p>",
	"Fee agreement": "<h1>Fee Agreement</h1><p>This agreement is between <strong>{firm}</strong> and <strong>{signer}</strong>.</p><h2>Scope</h2><p>We will represent you in the matter described below.</p><h2>Fees</h2><p>Describe the fee arrangement.</p><h2>Agreement</h2><p>By signing, you confirm you have read and agree to these terms.</p>",
	"Authorization to release records": "<h1>Authorization to Release Records</h1><p>I, <strong>{signer}</strong>, authorize the release of my records to <strong>{firm}</strong> for the purpose of my legal matter.</p><p>This authorization remains in effect for one year from the date signed unless I revoke it in writing.</p>",
	"Conflict waiver": "<h1>Conflict Waiver and Informed Consent</h1><p><strong>{firm}</strong> has explained to me the nature of the potential conflict of interest and its possible effects on my representation.</p><p>Having been informed, I, <strong>{signer}</strong>, consent to the representation.</p>",
}


def _get(name: str, ptype: str = "read"):
	frappe.only_for(STAFF)
	doc = frappe.get_doc("Legal Document", name)
	doc.check_permission(ptype)
	# A document about a matter follows that matter's ethical wall.
	if doc.reference_doctype and doc.reference_name and frappe.db.exists(doc.reference_doctype, doc.reference_name):
		frappe.get_doc(doc.reference_doctype, doc.reference_name).check_permission("read")
	return doc


def _out(doc) -> dict:
	d = doc.as_dict()
	d.pop("sign_token", None)
	d["sign_url"] = esign.sign_url(doc) if doc.sign_token and doc.status in esign.OPEN else ""
	d["route"] = (
		f"/{REFERENCES[doc.reference_doctype]}/{doc.reference_name}" if doc.reference_doctype in REFERENCES else ""
	)
	return d


@frappe.whitelist()
def documents(reference_doctype: str | None = None, reference_name: str | None = None) -> dict:
	frappe.only_for(STAFF)
	filters = {}
	if reference_doctype and reference_name:
		filters = {"reference_doctype": reference_doctype, "reference_name": reference_name}
	rows = frappe.get_list(
		"Legal Document", filters=filters, fields=LIST_FIELDS, order_by="modified desc", limit_page_length=200
	)
	rows = [
		r for r in rows if not r.reference_name or frappe.has_permission(r.reference_doctype, "read", r.reference_name)
	]
	from vouchstone_legalcrm.api.workspace import record_titles

	return {"documents": record_titles(rows), "starters": list(STARTERS)}


@frappe.whitelist(methods=["POST"])
def create(
	title: str,
	starter: str = "Blank",
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	signer_name: str | None = None,
	signer_email: str | None = None,
) -> dict:
	frappe.only_for(STAFF)
	if reference_doctype and reference_doctype not in REFERENCES:
		frappe.throw(_("Documents attach to a lead, deal or matter"))
	if reference_doctype and reference_name:
		ref = frappe.get_doc(reference_doctype, reference_name)
		ref.check_permission("read")
		if reference_doctype != "Legal Matter":
			signer_name = signer_name or ref.get("lead_name") or ref.get("first_name")
			signer_email = signer_email or ref.get("email")
		else:
			signer_name = signer_name or ref.get("client_name")
	firm = frappe.get_cached_doc("Vouchstone LegalCRM Settings").firm_name or _("the firm")
	esc = frappe.utils.escape_html
	body = (
		STARTERS.get(starter, STARTERS["Blank"])
		.replace("{firm}", esc(firm))
		.replace("{signer}", esc(signer_name or _("the client")))
	)
	doc = frappe.get_doc(
		{
			"doctype": "Legal Document",
			"title": (title or "").strip()[:140] or starter,
			"document_type": "Authorization"
			if "Authorization" in starter
			else "Agreement"
			if starter != "Blank"
			else "Other",
			"body": body,
			"reference_doctype": reference_doctype if reference_name else None,
			"reference_name": reference_name or None,
			"signer_name": signer_name,
			"signer_email": signer_email,
		}
	).insert()
	return _out(doc)


@frappe.whitelist()
def get(name: str) -> dict:
	return _out(_get(name))


@frappe.whitelist(methods=["POST"])
def save(
	name: str,
	title: str,
	body: str,
	signer_name: str | None = None,
	signer_email: str | None = None,
	document_type: str | None = None,
) -> dict:
	doc = _get(name, "write")
	if doc.status != "Draft":
		frappe.throw(_("Only a draft can be edited. Void it first to change the text."))
	doc.title = (title or "").strip()[:140] or doc.title
	doc.body = body[:500000]
	doc.signer_name = (signer_name or "").strip()[:140]
	doc.signer_email = (signer_email or "").strip()[:140]
	if document_type:
		doc.document_type = document_type
	doc.save()
	return _out(doc)


def _pdf_response(content: bytes, filename: str) -> None:
	frappe.local.response.filename = filename
	frappe.local.response.filecontent = content
	frappe.local.response.type = "pdf"


@frappe.whitelist()
def preview(name: str) -> None:
	doc = _get(name)
	_pdf_response(pdf.render_html(doc.body or "", doc.title), f"{doc.name}.pdf")


@frappe.whitelist()
def redacted_copy(name: str, patterns: str | list) -> None:
	"""Download a copy with matching blocks removed before typesetting. The document itself is unchanged."""
	doc = _get(name)
	if isinstance(patterns, str):
		patterns = json.loads(patterns) if patterns.strip().startswith("[") else [patterns]
	content, log = pdf.redacted(doc.body or "", doc.title, [str(p)[:200] for p in patterns][:20])
	doc.add_comment(
		"Comment", _("{0} downloaded a redacted copy ({1} block(s) redacted).").format(frappe.session.user, len(log))
	)
	_pdf_response(content, f"{doc.name}-redacted.pdf")


@frappe.whitelist(methods=["POST"])
def send(name: str) -> dict:
	doc = _get(name, "write")
	if doc.status not in ("Draft", "Declined", "Voided"):
		frappe.throw(_("This document was already sent"))
	esign.send(doc)
	doc.reload()
	return _out(doc)


@frappe.whitelist(methods=["POST"])
def void(name: str) -> dict:
	doc = _get(name, "write")
	esign.void(doc)
	doc.reload()
	return _out(doc)


@frappe.whitelist(methods=["POST"])
def reopen(name: str) -> dict:
	"""Back to draft to change the text after a void or a decline."""
	doc = _get(name, "write")
	if doc.status not in ("Voided", "Declined"):
		frappe.throw(_("Void the document before editing it again"))
	doc.db_set({"status": "Draft", "sign_token": None})
	doc.reload()
	return _out(doc)


@frappe.whitelist()
def integrity(doctype: str, name: str) -> dict:
	"""Check the stored signed PDF against the fingerprint recorded when it was signed."""
	frappe.only_for(STAFF)
	if doctype not in esign.SIGNABLE:
		frappe.throw(_("Not a signable document"))
	doc = _get(name) if doctype == "Legal Document" else frappe.get_doc(doctype, name)
	doc.check_permission("read")
	content = esign.signed_bytes(doc)
	if not content:
		frappe.throw(_("There is no signed copy yet"))
	return pdf.integrity(content, doc.signed_sha256)
