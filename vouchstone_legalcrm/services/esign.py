"""Built-in signing: the signer opens a link on any device, reads the document, types their name and agrees.

Works for Engagement Letter and Legal Document (they share the signing fields). No vendor needed.
The signed PDF is the document plus a certificate page (who, when, from where, document
fingerprint), sealed by ``services.pdf.seal``.
"""

from __future__ import annotations

import datetime
import secrets

import frappe
from frappe import _
from frappe.utils import add_days, get_datetime, get_url, now_datetime

from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.services import pdf

SIGNABLE = ("Engagement Letter", "Legal Document")
OPEN = ("Sent", "Viewed")
LINK_DAYS = 30
CONSENT = (
	"I agree to sign this document electronically, and that my electronic signature is as valid as a handwritten one."
)


def title_of(doc) -> str:
	return doc.get("title") or doc.get("subject") or _("Engagement letter")


def sign_url(doc) -> str:
	return get_url(f"/sign/{doc.sign_token}")


def send(doc) -> str:
	"""Freeze the text, create the signing link and email it to the signer."""
	if not doc.signer_email or not frappe.utils.validate_email_address(doc.signer_email):
		frappe.throw(_("The signer needs a valid email address"))
	if not (doc.body or "").strip():
		frappe.throw(_("The document is empty"))
	doc.db_set(
		{
			"sign_token": secrets.token_urlsafe(32),
			"body_hash": pdf.sha256(doc.body),
			"status": "Sent",
			"sent_on": now_datetime(),
			"viewed_on": None,
			"decline_reason": None,
		}
	)
	firm = accounts.settings().firm_name or _("our firm")
	first = (doc.signer_name or "").split(" ")[0] or _("there")
	frappe.sendmail(
		recipients=[doc.signer_email],
		subject=_("Please sign: {0}").format(title_of(doc)),
		message=_(
			"<p>Hi {0},</p><p>{1} has sent you <b>{2}</b> to review and sign. It takes about a minute on a phone or computer.</p>"
			'<p><a href="{3}">Review and sign</a></p><p>The link works for {4} days. If you have questions, reply to this email.</p>'
		).format(
			frappe.utils.escape_html(first),
			frappe.utils.escape_html(firm),
			frappe.utils.escape_html(title_of(doc)),
			sign_url(doc),
			LINK_DAYS,
		),
		reference_doctype=doc.doctype,
		reference_name=doc.name,
	)
	return sign_url(doc)


def find(token: str | None):
	"""The document for a signing link, or None. Only links that are still open or already signed resolve."""
	if not token or len(token) < 32 or len(token) > 80:
		return None
	for doctype in SIGNABLE:
		name = frappe.db.get_value(doctype, {"sign_token": token}, "name")
		if name:
			doc = frappe.get_doc(doctype, name)
			if doc.status in ("Voided", "Draft"):
				return None
			if doc.status in OPEN and doc.sent_on and get_datetime(doc.sent_on) < add_days(now_datetime(), -LINK_DAYS):
				return None
			return doc
	return None


def public_view(doc) -> dict:
	settings = accounts.settings()
	return {
		"title": title_of(doc),
		"firm_name": settings.firm_name or "",
		"status": doc.status,
		"signer_name": doc.signer_name or "",
		"body": frappe.utils.sanitize_html(doc.body or ""),
		"consent": CONSENT,
		"signed_on": str(doc.signed_on or ""),
		"signed_name": doc.signed_name or "",
	}


def mark_viewed(doc) -> None:
	if doc.status == "Sent":
		# System flow: the signer is a guest holding the link.
		doc.db_set({"status": "Viewed", "viewed_on": now_datetime()})


def certificate_html(doc, name: str, when_utc: datetime.datetime, ip: str, user_agent: str) -> str:
	esc = frappe.utils.escape_html
	rows = [
		(_("Document"), title_of(doc)),
		(_("Reference"), doc.name),
		(_("Signed by"), name),
		(_("Email the link was sent to"), doc.signer_email),
		(_("Signed on"), when_utc.strftime("%d %B %Y, %H:%M:%S UTC")),
		(_("IP address"), ip),
		(_("Device"), user_agent[:160]),
		(_("Link opened"), str(doc.viewed_on or "")[:19]),
		(_("Document fingerprint (SHA-256)"), doc.body_hash),
		(_("Consent"), CONSENT),
	]
	body = "".join(f"<tr><td><strong>{esc(k)}</strong></td><td>{esc(str(v or ''))}</td></tr>" for k, v in rows)
	return f'<h2 style="page-break-before: always">{esc(_("Signature certificate"))}</h2><table>{body}</table>'


def sign(doc, full_name: str, ip: str, user_agent: str) -> None:
	if doc.status not in OPEN:
		frappe.throw(_("This document is not waiting for a signature"))
	full_name = " ".join((full_name or "").split())[:140]
	if len(full_name) < 2:
		frappe.throw(_("Type your full name to sign"))
	if pdf.sha256(doc.body) != doc.body_hash:
		# The text changed after it was sent; never collect a signature on different words.
		frappe.throw(_("This document was changed after it was sent. Ask the firm to send it again."))
	when_utc = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
	content = pdf.render_html(doc.body + certificate_html(doc, full_name, when_utc, ip, user_agent), title_of(doc))
	signed = pdf.seal(content, full_name, f"Signed electronically by {full_name}", when_utc)
	# System flow: the signer is a guest; the file is private and attached to the record.
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{doc.name}-signed.pdf",
			"attached_to_doctype": doc.doctype,
			"attached_to_name": doc.name,
			"content": signed,
			"is_private": 1,
		}
	).insert(ignore_permissions=True)
	doc.db_set(
		{
			"status": "Signed",
			"signed_on": now_datetime(),
			"signed_name": full_name,
			"signed_ip": ip[:60],
			"signed_user_agent": user_agent[:300],
			"signed_pdf": file_doc.file_url,
			"signed_sha256": pdf.sha256(signed),
		}
	)
	after_signed(doc, signed)


def after_signed(doc, signed_pdf: bytes) -> None:
	settings = accounts.settings()
	if doc.doctype == "Engagement Letter":
		from vouchstone_legalcrm.services.engagement import _set_deal_status
		from vouchstone_legalcrm.services.nurture import stop

		stop("CRM Deal", doc.deal, "Engagement signed")
		_set_deal_status(doc.deal, "Engaged")  # deal_on_update opens the matter
	elif doc.get("reference_doctype") and doc.get("reference_name"):
		frappe.get_doc(doc.reference_doctype, doc.reference_name).add_comment(
			"Comment",
			_("{0} signed “{1}”.").format(
				frappe.utils.escape_html(doc.signed_name), frappe.utils.escape_html(title_of(doc))
			),
		)
	frappe.sendmail(
		recipients=[doc.signer_email],
		cc=[settings.firm_email] if settings.firm_email else None,
		subject=_("Signed: {0}").format(title_of(doc)),
		message=_("<p>Thank you. Your signed copy of <b>{0}</b> is attached for your records.</p>").format(
			frappe.utils.escape_html(title_of(doc))
		),
		attachments=[{"fname": f"{doc.name}-signed.pdf", "fcontent": signed_pdf}],
		reference_doctype=doc.doctype,
		reference_name=doc.name,
	)


def decline(doc, reason: str) -> None:
	if doc.status not in OPEN:
		frappe.throw(_("This document is not waiting for a signature"))
	doc.db_set({"status": "Declined", "decline_reason": (reason or "").strip()[:500]})
	target = (
		("CRM Deal", doc.deal)
		if doc.doctype == "Engagement Letter"
		else (doc.get("reference_doctype"), doc.get("reference_name"))
	)
	if target[0] and target[1]:
		frappe.get_doc(*target).add_comment(
			"Comment",
			_("{0} declined to sign “{1}”. {2}").format(
				frappe.utils.escape_html(doc.signer_name or doc.signer_email),
				frappe.utils.escape_html(title_of(doc)),
				frappe.utils.escape_html(doc.decline_reason or ""),
			),
		)


def void(doc) -> None:
	if doc.status in OPEN:
		doc.db_set({"status": "Voided", "sign_token": None})


def signed_bytes(doc) -> bytes | None:
	if not doc.signed_pdf:
		return None
	return frappe.get_doc("File", {"file_url": doc.signed_pdf, "attached_to_name": doc.name}).get_content()
