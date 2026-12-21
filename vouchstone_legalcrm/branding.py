"""Product branding for the pages Frappe renders itself (login, website, desk, emails).

Applied on install and migrate. A value is only written while the setting is empty or
still holds a Frappe default, so a firm's own name and logo are never overwritten.
"""

from __future__ import annotations

import frappe

APP_NAME = "Vouchstone LegalCRM"
LOGO = "/assets/vouchstone_legalcrm/images/logo.svg"

FRAPPE_DEFAULTS = {"", "frappe", "frappe framework", "erpnext"}
# Desk help-menu entries that point at Frappe's own docs, forum, school and support.
VENDOR_HELP_MARKERS = ("frappe", "about", "documentation", "user forum", "report an issue")


def _is_default(value) -> bool:
	text = str(value or "").strip().lower()
	return text in FRAPPE_DEFAULTS or "frappe" in text


def _set(doc, fieldname: str, value) -> bool:
	if not doc.meta.has_field(fieldname) or not _is_default(doc.get(fieldname)):
		return False
	doc.set(fieldname, value)
	return True


def apply() -> None:
	# System flow (install/migrate): these are site-wide settings, no user is acting.
	website = frappe.get_single("Website Settings")
	changed = [
		_set(website, "app_name", APP_NAME),
		_set(website, "app_logo", LOGO),
		_set(website, "favicon", LOGO),
		_set(website, "splash_image", LOGO),
		_set(website, "banner_image", LOGO),
		_set(website, "footer_powered", APP_NAME),
	]
	if any(changed):
		website.flags.ignore_permissions = True
		website.save()

	system = frappe.get_single("System Settings")
	changed = [_set(system, "app_name", APP_NAME)]
	if system.meta.has_field("disable_standard_email_footer") and not system.disable_standard_email_footer:
		system.disable_standard_email_footer = 1
		changed.append(True)
	if system.meta.has_field("default_app") and not system.get("default_app"):
		system.default_app = "vouchstone_legalcrm"
		changed.append(True)
	if any(changed):
		system.flags.ignore_permissions = True
		system.flags.ignore_mandatory = True
		system.save()

	navbar = frappe.get_single("Navbar Settings")
	changed = [_set(navbar, "app_logo", LOGO)]
	for row in navbar.get("help_dropdown") or []:
		label = f"{row.get('item_label') or ''} {row.get('route') or ''}".lower()
		if not row.get("hidden") and any(marker in label for marker in VENDOR_HELP_MARKERS):
			row.hidden = 1
			changed.append(True)
	if any(changed):
		navbar.flags.ignore_permissions = True
		navbar.save()


def complete_first_run_setup() -> None:
	"""Finish Frappe's one-time setup wizard so staff never land on it.

	A fresh site shows the wizard (language, country, time zone, currency) the first time
	anyone opens the admin area. Defaults can be set in site_config.json before install:
	setup_language, setup_country, setup_time_zone, setup_currency.
	"""
	if frappe.is_setup_complete():
		return
	from frappe.desk.page.setup_wizard.setup_wizard import get_setup_stages, process_setup_stages

	args = frappe._dict(
		language=frappe.conf.get("setup_language", "English"),
		country=frappe.conf.get("setup_country", "United States"),
		timezone=frappe.conf.get("setup_time_zone", "America/New_York"),
		currency=frappe.conf.get("setup_currency", "USD"),
	)
	# Run the same stages the wizard runs, inline (it would otherwise queue a background job).
	process_setup_stages(get_setup_stages(args), args)


ADMIN_PREFIXES = {"app", "apps", "desk", "crm"}
REDIRECT_ENDPOINT = "vouchstone-legalcrm-keep-in-app"


def _admin_screens_allowed() -> bool:
	"""Maintenance escape hatch: site_config.json ``"allow_admin_screens": 1``, Administrator only."""
	return bool(frappe.conf.get("allow_admin_screens")) and frappe.session.user == "Administrator"


def resolve_path(path: str) -> str:
	"""hooks.website_path_resolver. Frappe hardcodes its admin area ahead of page renderers,
	so admin and Frappe CRM paths are turned into an endpoint that KeepInApp redirects."""
	from frappe.website.path_resolver import resolve_path as frappe_resolve_path

	if (path or "").strip("/").split("/")[0] in ADMIN_PREFIXES and not _admin_screens_allowed():
		return REDIRECT_ENDPOINT
	return frappe_resolve_path(path)


class KeepInApp:
	"""Page renderer (see hooks.page_renderer): Frappe's admin area and the Frappe CRM screens
	redirect to the staff app, so nobody lands on a Frappe screen by link or by URL."""

	def __init__(self, path: str, http_status_code: int | None = None):
		self.path = path or ""

	def can_render(self) -> bool:
		return self.path == REDIRECT_ENDPOINT

	def render(self):
		from frappe.website.page_renderers.redirect_page import RedirectPage

		frappe.local.flags.redirect_location = "/legalcrm"
		return RedirectPage(self.path, 302).render()
