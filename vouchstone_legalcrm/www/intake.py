import frappe

from vouchstone_legalcrm.services.intake import form_schema

no_cache = 1


def get_context(context):
	route = frappe.form_dict.form or "general"
	try:
		context.schema = form_schema(route)
	except frappe.DoesNotExistError:
		raise frappe.PageDoesNotExistError
	settings = frappe.get_cached_doc("Vouchstone LegalCRM Settings")
	context.firm_name = settings.firm_name or "Vouchstone LegalCRM"
	context.brand_color = settings.brand_color or "#5B50E6"
	context.title = context.schema["title"]
	context.no_breadcrumbs = True
	# Signed-in staff previewing the public page need a CSRF token; guests have no session to protect.
	context.csrf_token = ""
	if frappe.session.user != "Guest":
		context.csrf_token = frappe.sessions.get_csrf_token()
		frappe.db.commit()  # nosemgrep: csrf token is stored on the session
	return context
