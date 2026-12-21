import frappe

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/client-portal"
		raise frappe.Redirect
	settings = frappe.get_cached_doc("Vouchstone LegalCRM Settings")
	context.firm_name = settings.firm_name or "Vouchstone LegalCRM"
	context.brand_color = settings.brand_color or "#5B50E6"
	context.is_client = bool(frappe.db.exists("Portal Client", frappe.session.user))
	context.title = f"{context.firm_name} client portal"
	context.no_breadcrumbs = True
	return context
