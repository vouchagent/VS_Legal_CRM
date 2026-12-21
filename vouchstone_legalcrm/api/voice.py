"""Voice intake endpoints.

``web_call`` is public (a visitor starts a browser call). The other three are called by the voice
worker with the firm's capture key in ``X-Capture-Key``.
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit

from vouchstone_legalcrm.api.capture import capture_key
from vouchstone_legalcrm.core.signatures import verify_token
from vouchstone_legalcrm.jobs import commit
from vouchstone_legalcrm.services import voice

INTAKE_FIELDS = (
	"name",
	"phone",
	"email",
	"practice_area",
	"summary",
	"state",
	"incident_date",
	"other_parties",
	"urgency",
)


def _require_key(key: str | None = None) -> None:
	header = frappe.get_request_header("X-Capture-Key") if getattr(frappe.local, "request", None) else None
	expected = capture_key()
	if not expected or not verify_token(header or key, expected):
		frappe.throw(_("Invalid key"), frappe.AuthenticationError)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=6, seconds=60 * 10)
def web_call() -> dict:
	return voice.web_call()


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
@rate_limit(limit=300, seconds=60 * 10)
def config(key: str | None = None) -> dict:
	_require_key(key)
	return voice.config()


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=300, seconds=60 * 10)
def intake(key: str | None = None, **kwargs) -> dict:
	_require_key(key)
	# Never trust input: known fields only, as text; lengths are capped in the services.
	data = {f: frappe.form_dict.get(f) for f in INTAKE_FIELDS if isinstance(frappe.form_dict.get(f), str | int | float)}
	result = voice.save_intake(data)
	commit()
	return result


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=300, seconds=60 * 10)
def call_ended(key: str | None = None, **kwargs) -> dict:
	_require_key(key)
	form = frappe.form_dict
	transcript = form.get("transcript") or []
	if isinstance(transcript, str):
		try:
			transcript = json.loads(transcript)
		except ValueError:
			transcript = []
	result = voice.call_ended(
		{
			"lead": form.get("lead"),
			"transcript": transcript if isinstance(transcript, list) else [],
			"caller_number": form.get("caller_number"),
			"channel": form.get("channel"),
			"duration_seconds": form.get("duration_seconds"),
		}
	)
	commit()
	return result
