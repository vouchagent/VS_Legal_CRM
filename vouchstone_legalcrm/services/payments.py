"""Payment requests: consultation fees and retainers.

A request has a private link (/pay/<token>). The client pays by card through Stripe Checkout when
the firm has added its Stripe key, or follows the firm's check/wire instructions and staff record it.
The CRM never sees card numbers.
"""

from __future__ import annotations

import secrets

import frappe
import requests
from frappe import _
from frappe.utils import escape_html, flt, fmt_money, get_url, now_datetime

from vouchstone_legalcrm.core import payments as core

DOCTYPE = "Payment Request"
REFERENCES = ("CRM Lead", "CRM Deal", "Legal Matter", "Consultation")
METHODS = ("Card", "Check", "Wire", "Cash", "Other")
MAX_AMOUNT = 1_000_000


def settings():
	return frappe.get_cached_doc("Vouchstone LegalCRM Settings")


def card_enabled() -> bool:
	return bool(settings().get_password("stripe_secret_key", raise_exception=False))


def pay_url(doc) -> str:
	return get_url(f"/pay/{doc.pay_token}")


def create(
	reference_doctype: str,
	reference_name: str,
	amount: float,
	purpose: str = "Retainer",
	payer_name: str | None = None,
	payer_email: str | None = None,
	note: str | None = None,
	trust: bool = False,
	send: bool = True,
	system: bool = False,
):
	if reference_doctype not in REFERENCES:
		frappe.throw(_("A payment can be requested from a lead, deal, matter or consultation"))
	ref = frappe.get_doc(reference_doctype, reference_name)
	if not system:
		ref.check_permission("read")
	amount = flt(amount, 2)
	if not 0 < amount <= MAX_AMOUNT:
		frappe.throw(_("Enter an amount between $1 and $1,000,000"))
	if purpose not in ("Consultation fee", "Retainer", "Other"):
		purpose = "Other"
	payer_name = (
		payer_name or ref.get("lead_name") or ref.get("client_name") or ref.get("attendee_name") or ""
	).strip()[:140]
	payer_email = (payer_email or ref.get("email") or ref.get("attendee_email") or "").strip()[:140]
	if payer_email and not frappe.utils.validate_email_address(payer_email):
		frappe.throw(_("That email address does not look right"))
	doc = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"title": f"{purpose} · {payer_name or reference_name}"[:140],
			"purpose": purpose,
			"amount": amount,
			"currency": "USD",
			"trust": 1 if trust else 0,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"payer_name": payer_name,
			"payer_email": payer_email,
			"note": (note or "").strip()[:1000],
			"pay_token": secrets.token_urlsafe(32),
			"requested_on": now_datetime(),
		}
	)
	# The reference was permission-checked above; booking (system) creates one for a guest.
	doc.insert(ignore_permissions=True)
	if send and payer_email:
		send_link(doc)
	return doc


def send_link(doc) -> None:
	firm = settings().firm_name or "The firm"
	amount = fmt_money(doc.amount, currency=doc.currency)
	frappe.sendmail(
		recipients=[doc.payer_email],
		subject=_("{0}: payment request for {1}").format(firm, amount),
		message=_(
			"Hello {0},<br><br>{1} has requested a payment of <b>{2}</b> ({3}).{4}<br><br>"
			'<a href="{5}">View and pay</a><br><br>If you did not expect this, please contact the firm before paying.'
		).format(
			escape_html(doc.payer_name or ""),
			escape_html(firm),
			amount,
			escape_html(doc.purpose.lower()),
			"<br><br>" + escape_html(doc.note) if doc.note else "",
			pay_url(doc),
		),
		reference_doctype=DOCTYPE,
		reference_name=doc.name,
	)


def find(token: str | None):
	if not token or len(token) < 32:
		return None
	name = frappe.db.get_value(DOCTYPE, {"pay_token": token, "status": ["in", ["Requested", "Paid"]]}, "name")
	return frappe.get_doc(DOCTYPE, name) if name else None


def public_view(doc) -> dict:
	s = settings()
	return {
		"firm": s.firm_name or "",
		"title": doc.purpose,
		"payer": doc.payer_name,
		"amount": fmt_money(doc.amount, currency=doc.currency),
		"note": doc.note,
		"status": doc.status,
		"paid_on": str(doc.paid_on) if doc.paid_on else None,
		"card": card_enabled() and doc.status == "Requested",
		"instructions": s.get("payment_instructions") or "",
	}


def start_checkout(doc) -> str:
	"""Create a Stripe Checkout Session for this request and return its hosted page URL."""
	if doc.status != "Requested":
		frappe.throw(_("This request is not open for payment"))
	key = settings().get_password("stripe_secret_key", raise_exception=False)
	if not key:
		frappe.throw(_("Card payment is not set up"))
	response = requests.post(
		core.STRIPE_SESSIONS_URL,
		auth=(key, ""),
		data=core.checkout_params(
			amount=doc.amount,
			currency=doc.currency or "USD",
			title=f"{doc.purpose} · {settings().firm_name or ''}".strip(" ·"),
			reference=doc.name,
			success_url=pay_url(doc) + "?paid=1",
			cancel_url=pay_url(doc),
			email=doc.payer_email or None,
		),
		headers={"Idempotency-Key": f"{doc.name}-{int(flt(doc.amount) * 100)}-{now_datetime().strftime('%Y%m%d%H')}"},
		timeout=20,
	)
	if response.status_code >= 400:
		frappe.log_error(f"Stripe checkout failed ({response.status_code})", response.text[:1000])
		frappe.throw(_("Card payment could not be started. Please try again or contact the firm."))
	session = response.json()
	doc.db_set("provider_session", session.get("id"))
	return session["url"]


def handle_stripe(event: dict) -> str | None:
	"""Mark the request paid when Stripe reports a completed, paid session of the right amount."""
	paid = core.paid_session(event)
	if not paid or not frappe.db.exists(DOCTYPE, paid["reference"]):
		return None
	doc = frappe.get_doc(DOCTYPE, paid["reference"])
	if doc.status == "Paid":
		return doc.name
	if paid["amount_cents"] != core.to_cents(doc.amount):
		frappe.log_error("Stripe payment amount does not match the request", f"{doc.name}: {paid}")
		return None
	mark_paid(doc, "Card", provider_payment=paid["payment"], provider_session=paid["session"])
	return doc.name


def mark_paid(
	doc, method: str, provider_payment: str | None = None, provider_session: str | None = None, by: str | None = None
) -> None:
	if doc.status == "Paid":
		return
	if doc.status != "Requested":
		frappe.throw(_("This request was cancelled"))
	if method not in METHODS:
		frappe.throw(_("Choose how it was paid"))
	doc.update({"status": "Paid", "method": method, "paid_on": now_datetime(), "recorded_by": by})
	if provider_payment:
		doc.provider_payment = provider_payment
	if provider_session:
		doc.provider_session = provider_session
	doc.save(ignore_permissions=True)  # system flow (verified webhook) or staff checked by the API
	amount = fmt_money(doc.amount, currency=doc.currency)
	if frappe.db.exists(doc.reference_doctype, doc.reference_name):
		ref = frappe.get_doc(doc.reference_doctype, doc.reference_name)
		ref.add_comment(
			"Comment", _("Payment received: {0} for {1} ({2}).").format(amount, doc.purpose.lower(), method.lower())
		)
		if doc.reference_doctype == "Consultation":
			ref.db_set("payment_status", "Paid")
	if doc.payer_email:
		frappe.sendmail(
			recipients=[doc.payer_email],
			subject=_("Receipt: {0} received").format(amount),
			message=_(
				"Hello {0},<br><br>{1} received your payment of <b>{2}</b> ({3}) on {4}. Reference {5}.<br><br>Thank you."
			).format(
				escape_html(doc.payer_name or ""),
				escape_html(settings().firm_name or "The firm"),
				amount,
				escape_html(doc.purpose.lower()),
				frappe.utils.format_date(doc.paid_on),
				doc.name,
			),
			reference_doctype=DOCTYPE,
			reference_name=doc.name,
		)


def cancel(doc) -> None:
	if doc.status == "Paid":
		frappe.throw(_("A paid request cannot be cancelled here. Refund it with your payment provider."))
	doc.db_set("status", "Cancelled")


def for_record(reference_doctype: str, reference_name: str) -> list[dict]:
	rows = frappe.get_all(
		DOCTYPE,
		filters={"reference_doctype": reference_doctype, "reference_name": reference_name},
		fields=[
			"name",
			"purpose",
			"status",
			"amount",
			"currency",
			"trust",
			"payer_email",
			"requested_on",
			"paid_on",
			"method",
			"pay_token",
		],
		order_by="creation desc",
		limit=50,
	)
	for row in rows:
		row["url"] = get_url(f"/pay/{row.pop('pay_token')}")
	return rows
