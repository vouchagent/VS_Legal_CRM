"""Reporting: funnel, sources, speed to lead, consult show rate, conflict turnaround."""

from __future__ import annotations

import frappe
from frappe.utils import add_days, flt, nowdate, time_diff_in_hours

from vouchstone_legalcrm.api.app import has_app_permission


@frappe.whitelist()
def metrics(days: int = 90) -> dict:
	if not has_app_permission():
		raise frappe.PermissionError
	since = add_days(nowdate(), -int(days))
	won = set(frappe.get_all("CRM Deal Status", filters={"type": "Won"}, pluck="name"))
	lost = set(frappe.get_all("CRM Deal Status", filters={"type": "Lost"}, pluck="name"))

	leads = frappe.get_all(
		"CRM Lead",
		filters={"creation": [">=", since]},
		fields=["name", "source", "first_response_time", "vl_practice_area", "converted"],
	)
	deals = frappe.get_all(
		"CRM Deal",
		filters={"creation": [">=", since]},
		fields=[
			"name",
			"status",
			"source",
			"deal_value",
			"expected_deal_value",
			"vl_referrer",
			"vl_engagement_letter",
			"lead",
		],
	)
	engaged = [d for d in deals if d.status in won]
	sent = [d for d in deals if d.vl_engagement_letter]

	funnel = [
		{"stage": "Inquiries", "count": len(leads)},
		{"stage": "Qualified (deals)", "count": len(deals)},
		{"stage": "Engagement sent", "count": len(sent)},
		{"stage": "Engaged", "count": len(engaged)},
	]

	sources: dict[str, dict] = {}
	for lead in leads:
		row = sources.setdefault(
			lead.source or "Unknown", {"source": lead.source or "Unknown", "leads": 0, "engaged": 0, "fees": 0.0}
		)
		row["leads"] += 1
	for deal in engaged:
		key = deal.source or "Unknown"
		row = sources.setdefault(key, {"source": key, "leads": 0, "engaged": 0, "fees": 0.0})
		row["engaged"] += 1
		row["fees"] += flt(deal.deal_value or deal.expected_deal_value)

	referrers: dict[str, dict] = {}
	for deal in engaged:
		if deal.vl_referrer:
			row = referrers.setdefault(deal.vl_referrer, {"referrer": deal.vl_referrer, "engaged": 0, "fees": 0.0})
			row["engaged"] += 1
			row["fees"] += flt(deal.deal_value or deal.expected_deal_value)

	responded = [flt(lead.first_response_time) for lead in leads if lead.first_response_time]
	speed_minutes = round(sum(responded) / len(responded) / 60, 1) if responded else None

	consults = frappe.get_all(
		"Consultation", filters={"starts_at": [">=", since], "status": ["in", ["Completed", "No-show"]]}, pluck="status"
	)
	show_rate = round(100 * consults.count("Completed") / len(consults), 1) if consults else None

	checks = frappe.get_all(
		"Conflict Check", filters={"docstatus": 1, "creation": [">=", since]}, fields=["run_on", "cleared_on"]
	)
	hours = [time_diff_in_hours(c.cleared_on, c.run_on) for c in checks if c.cleared_on and c.run_on]
	conflict_hours = round(sum(hours) / len(hours), 1) if hours else None

	# get_list (not get_all) so matters behind an ethical wall stay out of the numbers
	# and the deadline list for people who are not on the wall.
	open_matters = frappe.get_list(
		"Legal Matter", filters={"status": "Open"}, fields=["name", "practice_area"], limit_page_length=5000
	)
	by_area: dict[str, int] = {}
	for matter in open_matters:
		by_area[matter.practice_area or "Unassigned"] = by_area.get(matter.practice_area or "Unassigned", 0) + 1

	decided = len(engaged) + len([d for d in deals if d.status in lost])
	return {
		"since": since,
		"funnel": funnel,
		"conversion_rate": round(100 * len(engaged) / len(leads), 1) if leads else None,
		"win_rate": round(100 * len(engaged) / decided, 1) if decided else None,
		"sources": sorted(sources.values(), key=lambda r: -r["leads"]),
		"referrers": sorted(referrers.values(), key=lambda r: -r["fees"]),
		"speed_to_lead_minutes": speed_minutes,
		"consult_show_rate": show_rate,
		"conflict_turnaround_hours": conflict_hours,
		"open_matters": len(open_matters),
		"matters_by_practice_area": [
			{"practice_area": area, "count": count} for area, count in sorted(by_area.items(), key=lambda r: -r[1])
		],
		"open_conflicts": frappe.db.count("Conflict Check", {"docstatus": 0, "status": "Possible Conflict"}),
		"upcoming_deadlines": frappe.get_list(
			"Legal Deadline",
			filters={"status": "Open", "due_date": ["between", [nowdate(), add_days(nowdate(), 14)]]},
			fields=["name", "title", "matter", "due_date", "deadline_type"],
			order_by="due_date asc",
			limit_page_length=20,
		),
	}
