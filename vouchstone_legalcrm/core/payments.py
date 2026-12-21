"""Card payments through Stripe Checkout. Pure: request shapes, signature check, event parsing.

Checkout Session fields: https://docs.stripe.com/api/checkout/sessions/create
Webhook signatures:      https://docs.stripe.com/webhooks#verify-manually
"""

from __future__ import annotations

import hashlib
import hmac
import time

STRIPE_SESSIONS_URL = "https://api.stripe.com/v1/checkout/sessions"
PAID_EVENTS = ("checkout.session.completed", "checkout.session.async_payment_succeeded")


def to_cents(amount: float) -> int:
	return round(float(amount) * 100)


def checkout_params(
	*,
	amount: float,
	currency: str,
	title: str,
	reference: str,
	success_url: str,
	cancel_url: str,
	email: str | None = None,
) -> dict[str, str]:
	"""Form fields for one fixed-amount Checkout Session."""
	params = {
		"mode": "payment",
		"line_items[0][quantity]": "1",
		"line_items[0][price_data][currency]": currency.lower(),
		"line_items[0][price_data][unit_amount]": str(to_cents(amount)),
		"line_items[0][price_data][product_data][name]": title[:250],
		"client_reference_id": reference,
		"metadata[payment_request]": reference,
		"success_url": success_url,
		"cancel_url": cancel_url,
	}
	if email:
		params["customer_email"] = email
	return params


def verify_stripe_signature(
	body: bytes, header: str | None, secret: str, tolerance: int = 300, now: float | None = None
) -> bool:
	"""``Stripe-Signature: t=<unix>,v1=<hex>[,v1=...]`` over ``"<t>.<raw body>"`` with HMAC-SHA256."""
	if not header or not secret:
		return False
	timestamp, candidates = None, []
	for part in header.split(","):
		key, _, value = part.strip().partition("=")
		if key == "t":
			timestamp = value
		elif key == "v1":
			candidates.append(value)
	if not timestamp or not timestamp.isdigit() or not candidates:
		return False
	if abs((now if now is not None else time.time()) - int(timestamp)) > tolerance:
		return False
	expected = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
	return any(hmac.compare_digest(expected, c) for c in candidates)


def paid_session(event: dict) -> dict | None:
	"""The paid Checkout Session in a webhook event, or None when the event is not a completed payment."""
	if event.get("type") not in PAID_EVENTS:
		return None
	session = (event.get("data") or {}).get("object") or {}
	if session.get("payment_status") != "paid":
		return None
	reference = (session.get("metadata") or {}).get("payment_request") or session.get("client_reference_id")
	if not reference:
		return None
	return {
		"reference": reference,
		"session": session.get("id"),
		"payment": session.get("payment_intent"),
		"amount_cents": session.get("amount_total"),
		"currency": (session.get("currency") or "").upper(),
	}
