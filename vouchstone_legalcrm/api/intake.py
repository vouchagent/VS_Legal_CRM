"""Public endpoints: intake forms and consultation booking. Rate limited."""

from __future__ import annotations

import json

import frappe
from frappe.rate_limiter import rate_limit

from vouchstone_legalcrm.services import intake


@frappe.whitelist(allow_guest=True, methods=["GET"])
def form(route: str) -> dict:
	return intake.form_schema(route)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 10)
def submit(route: str, answers: str | dict, tracking: str | dict | None = None) -> dict:
	if isinstance(answers, str):
		answers = json.loads(answers or "{}")
	if isinstance(tracking, str):
		try:
			tracking = json.loads(tracking or "{}")
		except ValueError:
			tracking = {}
	return intake.submit(route, answers or {}, channel="Web", tracking=tracking if isinstance(tracking, dict) else {})


@frappe.whitelist(allow_guest=True, methods=["GET"])
def slots() -> list[dict]:
	return intake.available_slots()


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=60 * 10)
def book(start: str, name: str, email: str, phone: str | None = None, notes: str | None = None) -> dict:
	return intake.book(start, name, email, phone=phone, notes=notes)


@frappe.whitelist()
def staff_submit(route: str, answers: str | dict) -> dict:
	"""Staff entering intake answers on a call."""
	if isinstance(answers, str):
		answers = json.loads(answers or "{}")
	return intake.submit(route, answers or {}, channel="Staff")
