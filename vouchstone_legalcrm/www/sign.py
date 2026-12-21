import frappe

from vouchstone_legalcrm.services import esign

no_cache = 1


def get_context(context):
	settings = frappe.get_cached_doc("Vouchstone LegalCRM Settings")
	context.firm_name = settings.firm_name or "Vouchstone LegalCRM"
	context.brand_color = settings.brand_color or "#5B50E6"
	context.token = frappe.form_dict.token or ""
	context.found = bool(esign.find(context.token))
	context.title = "Review and sign"
	context.no_breadcrumbs = True
	# Signed-in staff previewing the page need a CSRF token; guests have no session to protect.
	context.csrf_token = ""
	if frappe.session.user != "Guest":
		context.csrf_token = frappe.sessions.get_csrf_token()
		frappe.db.commit()  # nosemgrep: csrf token is stored on the session
	return context
