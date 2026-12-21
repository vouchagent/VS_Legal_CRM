"""Public payment page endpoints and the Stripe webhook."""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from werkzeug.wrappers import Response

from vouchstone_legalcrm.core.payments import verify_stripe_signature
from vouchstone_legalcrm.jobs import commit
from vouchstone_legalcrm.services import payments


def _find(token: str):
	doc = payments.find(token)
	if not doc:
		frappe.throw(_("This payment link is not valid any more"), frappe.DoesNotExistError)
	return doc


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=60, seconds=60 * 10)
def view(token: str) -> dict:
	return payments.public_view(_find(token))


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 10)
def checkout(token: str) -> dict:
	url = payments.start_checkout(_find(token))
	commit()
	return {"url": url}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def stripe_webhook(**kwargs) -> Response:
	"""Stripe calls this. The signature is checked over the raw body before anything is read."""
	request = frappe.local.request
	body = request.get_data() or b""
	secret = payments.settings().get_password("stripe_webhook_secret", raise_exception=False)
	if not secret or not verify_stripe_signature(body, request.headers.get("Stripe-Signature"), secret):
		return Response("bad signature", status=400, content_type="text/plain")
	try:
		event = json.loads(body)
	except ValueError:
		return Response("bad body", status=400, content_type="text/plain")
	payments.handle_stripe(event)
	commit()
	return Response("ok", status=200, content_type="text/plain")
