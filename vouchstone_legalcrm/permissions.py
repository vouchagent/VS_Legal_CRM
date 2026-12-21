"""Ethical walls.

A matter with ``ethical_wall`` checked is visible only to users listed on the
wall, plus Sales Managers and System Managers. Records that belong to a matter
(documents, dockets, deadlines, portal messages) follow the matter.
"""

from __future__ import annotations

import frappe

OVERRIDE_ROLES = {"System Manager", "Sales Manager", "Administrator"}


def _bypass(user: str | None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(OVERRIDE_ROLES & set(frappe.get_roles(user)))


def _visible_condition(user: str, table: str = "`tabLegal Matter`") -> str:
	u = frappe.db.escape(user)
	return (
		f"({table}.ethical_wall = 0 or exists (select 1 from `tabMatter Wall User` w "
		f"where w.parent = {table}.name and w.parenttype = 'Legal Matter' and w.user = {u}))"
	)


def matter_query(user: str | None = None) -> str:
	user = user or frappe.session.user
	if _bypass(user):
		return ""
	return _visible_condition(user)


def matter_child_query(user: str | None = None, doctype: str | None = None) -> str:
	user = user or frappe.session.user
	if _bypass(user) or not doctype:
		return ""
	table = f"`tab{doctype}`"
	return (
		f"({table}.matter is null or {table}.matter = '' or exists (select 1 from `tabLegal Matter` m "
		f"where m.name = {table}.matter and {_visible_condition(user, 'm')}))"
	)


def can_see_matter(matter: str | None, user: str | None = None) -> bool:
	if not matter:
		return True
	user = user or frappe.session.user
	if _bypass(user):
		return True
	walled = frappe.db.get_value("Legal Matter", matter, "ethical_wall")
	if not walled:
		return True
	return bool(frappe.db.exists("Matter Wall User", {"parent": matter, "parenttype": "Legal Matter", "user": user}))


def matter_has_permission(doc, ptype: str | None = None, user: str | None = None) -> bool | None:
	if not can_see_matter(doc.name, user):
		return False
	return None


def matter_child_has_permission(doc, ptype: str | None = None, user: str | None = None) -> bool | None:
	if not can_see_matter(doc.get("matter"), user):
		return False
	return None
