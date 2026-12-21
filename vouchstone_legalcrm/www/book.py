import frappe

no_cache = 1


def get_context(context):
	settings = frappe.get_cached_doc("Vouchstone LegalCRM Settings")
	context.firm_name = settings.firm_name or "Vouchstone LegalCRM"
	context.brand_color = settings.brand_color or "#5B50E6"
	context.minutes = settings.consult_minutes or 30
	context.enabled = bool(settings.booking_enabled)
	context.title = f"Book a consultation with {context.firm_name}"
	context.no_breadcrumbs = True
	# Signed-in staff previewing the public page need a CSRF token; guests have no session to protect.
	context.csrf_token = ""
	if frappe.session.user != "Guest":
		context.csrf_token = frappe.sessions.get_csrf_token()
		frappe.db.commit()  # nosemgrep: csrf token is stored on the session
	return context
