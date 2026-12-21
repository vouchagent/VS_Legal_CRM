"""Firm settings for the in-app settings page. Managers only (the DocType permissions decide)."""

from __future__ import annotations

import json

import frappe
from frappe import _

DOCTYPE = "Vouchstone LegalCRM Settings"

TEXT_FIELDS = (
	"call_forward_to",
	"payment_instructions",
	"twilio_account_sid",
	"twilio_from_number",
	"sms_auto_reply",
	"missed_call_text",
	"tracking_numbers",
	"livekit_url",
	"livekit_api_key",
	"elevenlabs_voice_id",
	"voice_greeting",
	"firm_jurisdictions",
	"firm_name",
	"firm_email",
	"brand_color",
	"folder_template",
	"payment_url",
	"meeting_url",
	"booking_weekdays",
	"ai_model",
	"webhook_ip_allowlist",
)
LINK_FIELDS = ("practice_account", "signature_account", "document_account", "court_account", "booking_attorney")
CHECK_FIELDS = (
	"voice_enabled",
	"auto_conflict_check",
	"search_court_data",
	"booking_enabled",
	"ai_enabled",
	"agent_enabled",
	"agent_auto_assign",
)
INT_FIELDS = {
	"conflict_threshold": (0, 100),
	"speed_to_lead_minutes": (1, 1440),
	"consult_minutes": (5, 480),
	"booking_days_ahead": (1, 365),
	"booking_start_hour": (0, 23),
	"booking_end_hour": (1, 24),
	"agent_followup_days": (1, 60),
}
FLOAT_FIELDS = ("consult_fee",)
MAX_TEXT = 2000
# Write-only: the page learns whether one is saved, never its value.
SECRET_FIELDS = ("stripe_secret_key", "stripe_webhook_secret", "twilio_auth_token")


def _payload(doc) -> dict:
	fields = (*TEXT_FIELDS, *LINK_FIELDS, *CHECK_FIELDS, *INT_FIELDS, *FLOAT_FIELDS)
	values = {name: doc.get(name) for name in fields}
	# The API key is write-only: the page learns whether one is saved, never its value.
	values["has_anthropic_api_key"] = bool(doc.get("anthropic_api_key"))
	values["has_livekit_api_secret"] = bool(doc.get("livekit_api_secret"))
	for secret in SECRET_FIELDS:
		values[f"has_{secret}"] = bool(doc.get(secret))
	base = "/api/method/vouchstone_legalcrm.api"
	values["stripe_webhook_url"] = frappe.utils.get_url(f"{base}.pay.stripe_webhook")
	values["sms_webhook_url"] = frappe.utils.get_url(f"{base}.messaging.twilio_sms")
	values["call_webhook_url"] = frappe.utils.get_url(f"{base}.messaging.twilio_call")
	values["call_url"] = frappe.utils.get_url("/call")
	return {
		"values": values,
		"accounts": frappe.get_all(
			"Connector Account", fields=["name", "account_label", "connector", "status"], order_by="account_label asc"
		),
		"users": frappe.get_all(
			"User",
			filters={"enabled": 1, "user_type": "System User", "name": ["not in", ["Guest"]]},
			fields=["name", "full_name"],
			order_by="full_name asc",
		),
	}


@frappe.whitelist()
def get() -> dict:
	doc = frappe.get_single(DOCTYPE)
	doc.check_permission("read")
	return _payload(doc)


@frappe.whitelist(methods=["POST"])
def save(values: str | dict) -> dict:
	if isinstance(values, str):
		values = json.loads(values or "{}")
	doc = frappe.get_single(DOCTYPE)
	doc.check_permission("write")

	for name in TEXT_FIELDS:
		if name in values:
			doc.set(name, str(values[name] or "").strip()[:MAX_TEXT])
	for name in LINK_FIELDS:
		if name in values:
			doc.set(name, values[name] or None)
	for name in CHECK_FIELDS:
		if name in values:
			doc.set(name, 1 if values[name] else 0)
	for name, (low, high) in INT_FIELDS.items():
		if name in values and values[name] not in (None, ""):
			number = frappe.utils.cint(values[name])
			if not low <= number <= high:
				frappe.throw(_("{0} must be between {1} and {2}").format(doc.meta.get_label(name), low, high))
			doc.set(name, number)
	for name in FLOAT_FIELDS:
		if name in values:
			doc.set(name, max(0.0, frappe.utils.flt(values[name])))
	if not doc.firm_name:
		frappe.throw(_("Firm name is required"))
	if cint_hours(doc) <= 0:
		frappe.throw(_("The booking day must end after it starts"))
	# Only replace the key when a new one is typed; an empty field keeps the saved key.
	if values.get("anthropic_api_key"):
		doc.anthropic_api_key = str(values["anthropic_api_key"]).strip()
	for secret in SECRET_FIELDS:
		if values.get(secret):
			doc.set(secret, str(values[secret]).strip())
	if values.get("livekit_api_secret"):
		doc.livekit_api_secret = str(values["livekit_api_secret"]).strip()
	doc.save()
	return _payload(doc)


def cint_hours(doc) -> int:
	return frappe.utils.cint(doc.booking_end_hour) - frappe.utils.cint(doc.booking_start_hour)


# ----------------------------------------------------------------- team and practice areas
MANAGERS = ["System Manager", "Sales Manager"]
ROLE_SETS = {"Staff": ["Sales User"], "Manager": ["Sales User", "Sales Manager"]}


def _team() -> list[dict]:
	users = frappe.get_all(
		"User",
		filters={"user_type": "System User", "name": ["not in", ["Guest", "Administrator"]]},
		fields=["name", "full_name", "enabled", "last_active"],
		order_by="full_name asc",
	)
	for user in users:
		roles = set(frappe.get_roles(user.name))
		user["role"] = "Manager" if roles & set(MANAGERS) else "Staff" if "Sales User" in roles else "No access"
	return users


@frappe.whitelist()
def team() -> dict:
	frappe.only_for(MANAGERS)
	return {
		"users": _team(),
		"practice_areas": frappe.get_all("Practice Area", fields=["name", "intake_owner"], order_by="name asc"),
	}


@frappe.whitelist(methods=["POST"])
def invite_user(email: str, first_name: str, last_name: str | None = None, role: str = "Staff") -> dict:
	frappe.only_for(MANAGERS)
	email = (email or "").strip().lower()[:140]
	first_name = (first_name or "").strip()[:100]
	if not frappe.utils.validate_email_address(email) or not first_name:
		frappe.throw(_("Enter a first name and a valid email address"))
	if role not in ROLE_SETS:
		frappe.throw(_("Role must be Staff or Manager"))
	if frappe.db.exists("User", email):
		frappe.throw(_("{0} already has an account").format(email))
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": first_name,
			"last_name": (last_name or "").strip()[:100],
			"send_welcome_email": 1,
			"user_type": "System User",
		}
	)
	# The caller is a manager (checked above); creating users otherwise needs System Manager.
	user.insert(ignore_permissions=True)
	user.add_roles(*ROLE_SETS[role])
	return team()


@frappe.whitelist(methods=["POST"])
def set_user_enabled(user: str, enabled: bool) -> dict:
	frappe.only_for(MANAGERS)
	if user in ("Administrator", "Guest", frappe.session.user):
		frappe.throw(_("This account cannot be changed here"))
	doc = frappe.get_doc("User", user)
	doc.enabled = 1 if enabled else 0
	# The caller is a manager (checked above).
	doc.save(ignore_permissions=True)
	return team()


@frappe.whitelist(methods=["POST"])
def add_practice_area(practice_area: str) -> dict:
	frappe.only_for(MANAGERS)
	name = (practice_area or "").strip()[:100]
	if not name:
		frappe.throw(_("Enter a practice area"))
	if not frappe.db.exists("Practice Area", name):
		frappe.get_doc({"doctype": "Practice Area", "practice_area_name": name}).insert()
	return team()


@frappe.whitelist(methods=["POST"])
def set_intake_owner(practice_area: str, user: str | None = None) -> dict:
	"""Route new inquiries in a practice area to one person (empty = balance by workload)."""
	frappe.only_for(MANAGERS)
	doc = frappe.get_doc("Practice Area", practice_area)
	doc.intake_owner = user or None
	doc.save()
	return team()


# ----------------------------------------------------------------- lead sources and capture
def _capture() -> dict:
	from vouchstone_legalcrm.api.capture import FIELDS, capture_key

	return {
		"sources": frappe.get_all("CRM Lead Source", pluck="name", order_by="name asc"),
		"capture_url": frappe.utils.get_url("/api/method/vouchstone_legalcrm.api.capture.lead"),
		"capture_key": capture_key() or "",
		"capture_fields": list(FIELDS),
		"forms": [
			{"title": f.title or f.name, "url": frappe.utils.get_url(f"/intake/{f.name}")}
			for f in frappe.get_all("Intake Form Template", filters={"published": 1}, fields=["name", "title"])
		],
		"booking_url": frappe.utils.get_url("/book"),
	}


@frappe.whitelist()
def capture() -> dict:
	frappe.only_for(MANAGERS)
	return _capture()


@frappe.whitelist(methods=["POST"])
def add_lead_source(source: str) -> dict:
	frappe.only_for(MANAGERS)
	name = (source or "").strip()[:100]
	if not name:
		frappe.throw(_("Enter a source"))
	if not frappe.db.exists("CRM Lead Source", name):
		# Lead sources belong to Frappe CRM; a manager adds one here instead of in its admin screen.
		frappe.get_doc({"doctype": "CRM Lead Source", "source_name": name}).insert(ignore_permissions=True)
	return _capture()


@frappe.whitelist(methods=["POST"])
def rotate_capture_key() -> dict:
	"""Replace the capture key. Anything still posting with the old key stops working."""
	import secrets

	frappe.only_for(MANAGERS)
	doc = frappe.get_single(DOCTYPE)
	doc.capture_key = secrets.token_urlsafe(24)
	doc.save()
	return _capture()


@frappe.whitelist()
def playbooks() -> list[dict]:
	"""The built-in state playbooks."""
	from vouchstone_legalcrm.services.jurisdiction import catalog

	return catalog()


# ----------------------------------------------------------------- outgoing email
EMAIL_ACCOUNT = "Firm outgoing email"
PRESETS = {"gmail": ("smtp.gmail.com", 587), "outlook": ("smtp.office365.com", 587)}


def _email_status() -> dict:
	row = frappe.db.get_value(
		"Email Account",
		{"enable_outgoing": 1, "default_outgoing": 1},
		["name", "email_id", "smtp_server", "smtp_port"],
		as_dict=True,
	)
	queue = dict(frappe.db.sql("select status, count(*) from `tabEmail Queue` group by status"))
	return {
		"connected": bool(row),
		"email": row.email_id if row else "",
		"server": row.smtp_server if row else "",
		"port": row.smtp_port if row else 587,
		"muted": bool(frappe.conf.get("mute_emails")),
		"waiting": int(queue.get("Not Sent", 0)),
		"failed": int(queue.get("Error", 0)),
		"sent": int(queue.get("Sent", 0)),
		"me": frappe.db.get_value("User", frappe.session.user, "email"),
	}


@frappe.whitelist()
def email_status() -> dict:
	frappe.only_for(MANAGERS)
	return _email_status()


@frappe.whitelist(methods=["POST"])
def save_email(
	email: str, password: str | None = None, server: str | None = None, port: int = 587, sender_name: str | None = None
) -> dict:
	"""Connect the mailbox the firm sends from. Frappe signs in to the server on save, so wrong details fail here."""
	frappe.only_for(MANAGERS)
	email = (email or "").strip()[:140]
	if not frappe.utils.validate_email_address(email):
		frappe.throw(_("Enter the email address you send from"))
	domain = email.rsplit("@", 1)[-1].lower()
	preset = (
		PRESETS["gmail"]
		if domain in ("gmail.com", "googlemail.com")
		else PRESETS["outlook"]
		if domain in ("outlook.com", "hotmail.com", "live.com")
		else None
	)
	server = (server or "").strip()[:140] or (preset[0] if preset else "")
	if not server:
		frappe.throw(_("Enter your mail server (SMTP host)"))
	exists = frappe.db.exists("Email Account", EMAIL_ACCOUNT)
	doc = frappe.get_doc("Email Account", EMAIL_ACCOUNT) if exists else frappe.new_doc("Email Account")
	if not exists and not password:
		frappe.throw(_("Enter the password or app password"))
	doc.update(
		{
			"email_account_name": EMAIL_ACCOUNT,
			"email_id": email,
			"login_id_is_different": 0,
			"auth_method": "Basic",
			"enable_incoming": 0,
			"enable_outgoing": 1,
			"default_outgoing": 1,
			"smtp_server": server,
			"smtp_port": frappe.utils.cint(port) or 587,
			"use_tls": 1,
			"always_use_account_email_id_as_sender": 1,
			"always_use_account_name_as_sender_name": 1 if sender_name else 0,
		}
	)
	if sender_name:
		doc.name_to_display = sender_name.strip()[:140] if doc.meta.has_field("name_to_display") else None
	if password:
		doc.password = password  # a Password field: stored encrypted, never returned or logged
	# Managers set this up from Settings; the Email Account record itself is a system record.
	doc.save(ignore_permissions=True) if exists else doc.insert(ignore_permissions=True)
	return _email_status()


@frappe.whitelist(methods=["POST"])
def set_email_sending(on: bool) -> dict:
	"""Development sites start with emails muted. Turning sending on releases whatever is waiting in the queue."""
	frappe.only_for(MANAGERS)
	from frappe.installer import update_site_config

	update_site_config("mute_emails", 0 if frappe.utils.cint(on) else 1)
	frappe.local.conf.mute_emails = 0 if frappe.utils.cint(on) else 1
	return _email_status()


@frappe.whitelist(methods=["POST"])
def discard_waiting_email() -> dict:
	"""Drop emails that queued up while sending was off (for example to demo addresses), so they never go out."""
	frappe.only_for(MANAGERS)
	frappe.db.sql("update `tabEmail Queue` set status = 'Cancelled' where status = 'Not Sent'")
	return _email_status()


@frappe.whitelist(methods=["POST"])
def send_test_email(to: str | None = None) -> dict:
	frappe.only_for(MANAGERS)
	status = _email_status()
	if not status["connected"]:
		frappe.throw(_("Connect your mailbox first"))
	if status["muted"]:
		frappe.throw(_("Sending is turned off on this site. Turn it on first."))
	to = (to or status["me"] or "").strip()
	if not frappe.utils.validate_email_address(to):
		frappe.throw(_("Enter an address to send the test to"))
	firm = frappe.db.get_single_value("Vouchstone LegalCRM Settings", "firm_name") or "Vouchstone LegalCRM"
	frappe.sendmail(
		recipients=[to],
		subject=_("Test email from {0}").format(firm),
		message=_(
			"This is a test from your legal CRM. If you can read it, workflow and client emails will be delivered."
		),
		now=True,
	)
	return {**_email_status(), "sent_to": to}
