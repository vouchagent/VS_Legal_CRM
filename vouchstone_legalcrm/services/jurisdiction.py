"""State playbooks applied to a lead: deadlines from the incident date, fee rules, intake prompts."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from vouchstone_legalcrm.core.jurisdictions import PLAYBOOKS, applies, codes, resolve

WARN_DAYS = 90


def firm_states() -> set[str]:
	return codes(frappe.get_cached_doc("Vouchstone LegalCRM Settings").get("firm_jurisdictions"))


def for_lead(lead) -> dict | None:
	book = resolve(lead.get("vl_jurisdiction"))
	if not book:
		return None
	incident = getdate(lead.vl_incident_date) if lead.get("vl_incident_date") else None
	today = getdate(nowdate())
	deadlines = []
	for d in book.deadlines:
		due = d.due(incident) if incident else None
		deadlines.append(
			{
				"key": d.key,
				"label": d.label,
				"period": d.period,
				"citation": d.citation,
				"note": d.note,
				"applies": applies(d, lead.get("vl_practice_area"), lead.get("vl_matter_type")),
				"due": str(due) if due else None,
				"days_left": (due - today).days if due else None,
			}
		)
	deadlines.sort(key=lambda x: (not x["applies"], x["days_left"] if x["days_left"] is not None else 10**6))
	states = firm_states()
	return {
		"code": book.code,
		"name": book.name,
		"timezone": book.timezone,
		"incident_date": str(incident) if incident else None,
		"deadlines": deadlines,
		"fee_rules": [{"rule": r, "citation": c} for r, c in book.fee_rules],
		"intake_prompts": list(book.intake_prompts),
		"outside_firm": bool(states) and book.code not in states,
	}


def catalog() -> list[dict]:
	return [
		{"code": b.code, "name": b.name, "deadlines": len(b.deadlines), "fee_rules": len(b.fee_rules)}
		for b in PLAYBOOKS.values()
	]


def approaching() -> list[dict]:
	"""Open leads whose matching filing deadline is within WARN_DAYS (or already past)."""
	out = []
	for lead in frappe.get_all(
		"CRM Lead",
		filters={
			"converted": 0,
			"vl_incident_date": ["is", "set"],
			"vl_jurisdiction": ["is", "set"],
			"creation": [">", add_days(nowdate(), -365)],
		},
		fields=[
			"name",
			"lead_name",
			"lead_owner",
			"vl_jurisdiction",
			"vl_incident_date",
			"vl_practice_area",
			"vl_matter_type",
		],
		limit=500,
	):
		info = for_lead(lead)
		for d in (info or {}).get("deadlines", []):
			if d["applies"] and d["days_left"] is not None and d["days_left"] <= WARN_DAYS:
				out.append({"lead": lead, "state": info["name"], **d})
	return out


def describe(d: dict) -> str:
	if d["days_left"] < 0:
		return _("may have passed {0} day(s) ago").format(-d["days_left"])
	return _("in {0} day(s)").format(d["days_left"])
