"""Staff endpoints for payment requests."""

from __future__ import annotations

import frappe
from frappe import _

from vouchstone_legalcrm.services import payments


def _staff() -> None:
	if frappe.session.user == "Guest" or frappe.db.get_value("User", frappe.session.user, "user_type") != "System User":
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _state(doctype: str, name: str) -> dict:
	return {"items": payments.for_record(doctype, name), "card": payments.card_enabled()}


@frappe.whitelist()
def for_record(doctype: str, name: str) -> dict:
	_staff()
	frappe.get_doc(doctype, name).check_permission("read")
	return _state(doctype, name)


@frappe.whitelist(methods=["POST"])
def request(
	doctype: str,
	name: str,
	amount: float,
	purpose: str = "Retainer",
	payer_email: str | None = None,
	note: str | None = None,
	trust: bool = False,
) -> dict:
	_staff()
	payments.create(
		doctype, name, amount, purpose=purpose, payer_email=payer_email, note=note, trust=bool(int(trust or 0))
	)
	return _state(doctype, name)


def _own(payment: str):
	doc = frappe.get_doc(payments.DOCTYPE, payment)
	frappe.get_doc(doc.reference_doctype, doc.reference_name).check_permission("write")
	return doc


@frappe.whitelist(methods=["POST"])
def mark_paid(payment: str, method: str) -> dict:
	_staff()
	doc = _own(payment)
	if method == "Card":
		frappe.throw(_("Card payments are confirmed by the payment provider"))
	payments.mark_paid(doc, method, by=frappe.session.user)
	return _state(doc.reference_doctype, doc.reference_name)


@frappe.whitelist(methods=["POST"])
def cancel(payment: str) -> dict:
	_staff()
	doc = _own(payment)
	payments.cancel(doc)
	return _state(doc.reference_doctype, doc.reference_name)
