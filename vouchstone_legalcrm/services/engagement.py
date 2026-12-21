"""Engagement letters: render from a template, send for signature, track status."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import formatdate, get_fullname, now_datetime, nowdate

from vouchstone_legalcrm.core.connectors.base import CAP_SIGNATURE, NotSupported
from vouchstone_legalcrm.core.models import SignatureRequest
from vouchstone_legalcrm.integrations import accounts

SIGNED = "Signed"


def _deal_client(deal) -> tuple[str, str]:
	name = deal.lead_name or f"{deal.first_name or ''} {deal.last_name or ''}".strip() or deal.organization or ""
	email = deal.email or ""
	contact = deal.get("contact") or next((r.contact for r in (deal.get("contacts") or []) if r.contact), None)
	if not email and contact:
		email = frappe.db.get_value("Contact", contact, "email_id") or ""
	return name, email


def pick_template(deal) -> str:
	if deal.get("vl_practice_area"):
		tpl = frappe.db.get_value("Practice Area", deal.vl_practice_area, "engagement_template")
		if tpl:
			return tpl
		tpl = frappe.db.get_value("Engagement Template", {"practice_area": deal.vl_practice_area})
		if tpl:
			return tpl
	tpl = frappe.db.get_value("Engagement Template", {}, "name", order_by="creation asc")
	if not tpl:
		frappe.throw(_("Create an Engagement Template first"))
	return tpl


def context_for(letter, escape: bool = True) -> dict:
	deal = frappe.get_doc("CRM Deal", letter.deal)
	settings = accounts.settings()
	client_name, _email = _deal_client(deal)
	esc = frappe.utils.escape_html  # names can come from public intake forms
	ctx = {
		"firm_name": settings.firm_name or "Our firm",
		"client_name": letter.signer_name or client_name,
		"matter_title": deal.get("organization") or client_name,
		"practice_area": deal.get("vl_practice_area") or "",
		"fee_arrangement": letter.fee_arrangement or "Hourly",
		"fee_details": letter.fee_details or "",
		"attorney_name": get_fullname(deal.deal_owner) if deal.deal_owner else settings.firm_name,
		"today": formatdate(nowdate(), "d MMMM yyyy"),
	}
	if escape:
		ctx = {k: esc(v) if isinstance(v, str) else v for k, v in ctx.items()}
	ctx["deal"] = deal
	return ctx


def render(letter) -> None:
	template = frappe.get_doc("Engagement Template", letter.template)
	ctx = context_for(letter)
	letter.body = frappe.render_template(template.body, ctx)
	letter.subject = frappe.render_template(template.subject or "Engagement letter", context_for(letter, escape=False))


def create_letter(deal_name: str, template: str | None = None, signature_account: str | None = None) -> str:
	deal = frappe.get_doc("CRM Deal", deal_name)
	existing = frappe.db.get_value(
		"Engagement Letter", {"deal": deal_name, "status": ["in", ["Draft", "Sent", "Viewed"]]}
	)
	if existing:
		return existing
	name, email = _deal_client(deal)
	tpl = template or pick_template(deal)
	letter = frappe.new_doc("Engagement Letter")
	letter.update(
		{
			"deal": deal_name,
			"template": tpl,
			"signer_name": name,
			"signer_email": email,
			"fee_arrangement": deal.get("vl_fee_arrangement")
			or frappe.db.get_value("Engagement Template", tpl, "default_fee_arrangement")
			or "Hourly",
			"signature_account": signature_account
			or accounts.account_for(CAP_SIGNATURE, accounts.settings().signature_account),
		}
	)
	render(letter)
	letter.insert()
	frappe.db.set_value("CRM Deal", deal_name, "vl_engagement_letter", letter.name, update_modified=False)
	return letter.name


def pdf_for(letter) -> bytes:
	from frappe.utils.pdf import get_pdf

	try:
		from vouchstone_legalcrm.services.pdf import render_html

		return render_html(letter.body, letter.subject or "Engagement letter")
	except Exception:
		# Markup Emboss does not import (or Emboss not installed): keep sending with the HTML renderer.
		frappe.log_error("Vouchstone LegalCRM: Emboss could not render an engagement letter; HTML renderer used")

	html = f"<html><head><meta charset='utf-8'></head><body>{letter.body}</body></html>"
	return get_pdf(html, {"page-size": "Letter", "margin-top": "20mm", "margin-bottom": "20mm"})


def send_letter(letter_name: str) -> str:
	letter = frappe.get_doc("Engagement Letter", letter_name)
	if letter.status not in ("Draft", "Declined", "Voided"):
		frappe.throw(_("This letter was already sent"))
	if not letter.signer_email:
		frappe.throw(_("The signer needs an email address"))
	conflict = frappe.db.get_value("CRM Deal", letter.deal, "vl_conflict_status")
	if conflict in ("Possible Conflict", "Conflict", "Pending"):
		frappe.throw(_("Clear the conflict check before sending an engagement letter (status: {0})").format(conflict))
	from vouchstone_legalcrm.services.nurture import enroll

	if not letter.signature_account:
		# Built-in signing: the client signs on our own page, no vendor involved.
		from vouchstone_legalcrm.services import esign

		url = esign.send(letter)
		letter.db_set({"envelope_id": None, "external_url": None})
		_set_deal_status(letter.deal, "Engagement sent")
		enroll("Engagement unsigned", "CRM Deal", letter.deal, email=letter.signer_email)
		return url
	connector = accounts.get_connector(letter.signature_account)
	account = frappe.get_doc("Connector Account", letter.signature_account)
	envelope_id = connector.send_for_signature(
		SignatureRequest(
			pdf=pdf_for(letter),
			filename=f"{letter.name}.pdf",
			signer_name=letter.signer_name,
			signer_email=letter.signer_email,
			subject=letter.subject or "Engagement letter",
			message="Please review and sign your engagement letter.",
			callback_url=accounts.webhook_url(account.name, account.webhook_token),
			reference=letter.name,
		)
	)
	letter.db_set(
		{
			"status": "Sent",
			"envelope_id": envelope_id,
			"sent_on": now_datetime(),
			"external_url": connector.link_for("envelope", envelope_id),
		}
	)
	_set_deal_status(letter.deal, "Engagement sent")
	enroll("Engagement unsigned", "CRM Deal", letter.deal, email=letter.signer_email)
	return envelope_id


def _set_deal_status(deal_name: str, status: str) -> None:
	if frappe.db.exists("CRM Deal Status", status):
		deal = frappe.get_doc("CRM Deal", deal_name)
		if deal.status != status:
			deal.status = status
			deal.save(ignore_permissions=True)


def apply_signature_update(account: str, envelope_id: str, status: str | None) -> None:
	letter_name = frappe.db.get_value("Engagement Letter", {"envelope_id": envelope_id, "signature_account": account})
	if not letter_name:
		return
	letter = frappe.get_doc("Engagement Letter", letter_name)
	connector = accounts.get_connector(account)
	if not status:
		status = connector.signature_status(envelope_id).status
	if status == letter.status:
		return
	letter.db_set("status", status)
	if status == SIGNED:
		letter.db_set("signed_on", now_datetime())
		try:
			pdf = connector.download_signed(envelope_id)
			file_doc = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": f"{letter.name}-signed.pdf",
					"attached_to_doctype": "Engagement Letter",
					"attached_to_name": letter.name,
					"content": pdf,
					"is_private": 1,
				}
			).insert(ignore_permissions=True)
			letter.db_set("signed_pdf", file_doc.file_url)
		except NotSupported:
			pass  # the signed copy stays in the provider (Ironclad, Juro); external_url links to it
		from vouchstone_legalcrm.services.nurture import stop

		stop("CRM Deal", letter.deal, "Engagement signed")
		_set_deal_status(letter.deal, "Engaged")  # deal_on_update opens the matter
	elif status == "Declined":
		frappe.get_doc("CRM Deal", letter.deal).add_comment("Comment", f"Engagement letter {letter.name} was declined.")


def refresh_status(letter_name: str) -> str:
	letter = frappe.get_doc("Engagement Letter", letter_name)
	if not letter.envelope_id or not letter.signature_account:
		return letter.status
	status = accounts.get_connector(letter.signature_account).signature_status(letter.envelope_id).status
	apply_signature_update(letter.signature_account, letter.envelope_id, status)
	return status
