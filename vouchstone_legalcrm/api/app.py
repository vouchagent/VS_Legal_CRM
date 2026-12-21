import frappe

STAFF_ROLES = {"System Manager", "Sales Manager", "Sales User"}


def has_app_permission() -> bool:
	if frappe.session.user == "Administrator":
		return True
	return bool(STAFF_ROLES & set(frappe.get_roles()))


@frappe.whitelist()
def boot() -> dict:
	s = frappe.get_cached_doc("Vouchstone LegalCRM Settings")
	roles = set(frappe.get_roles())
	return {
		"user": frappe.session.user,
		"full_name": frappe.utils.get_fullname(frappe.session.user),
		"is_manager": bool(roles & {"System Manager", "Sales Manager"}) or frappe.session.user == "Administrator",
		"server_now": frappe.utils.now(),
		"firm_name": s.firm_name or "Vouchstone LegalCRM",
		"brand_color": s.brand_color or "#5B50E6",
		"ai_enabled": bool(s.ai_enabled),
		"lead_sources": frappe.get_all("CRM Lead Source", pluck="name", order_by="name asc"),
		"speed_to_lead_minutes": int(s.speed_to_lead_minutes or 15),
	}
