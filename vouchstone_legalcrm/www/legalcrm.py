import frappe

from vouchstone_legalcrm.api.app import boot, has_app_permission

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/legalcrm"
		raise frappe.Redirect
	if not has_app_permission():
		frappe.throw("You do not have access to Vouchstone LegalCRM", frappe.PermissionError)
	context.boot = boot()
	context.csrf_token = frappe.sessions.get_csrf_token()
	frappe.db.commit()  # nosemgrep: csrf token is stored on the session
	return context
