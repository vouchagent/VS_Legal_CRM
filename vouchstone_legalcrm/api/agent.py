"""Agent desk: what the agent proposes, what it did, and how work is spread across the team."""

from __future__ import annotations

import frappe
from frappe.utils import add_days, nowdate

from vouchstone_legalcrm.services import agent

STAFF = ["System Manager", "Sales Manager", "Sales User"]
ROUTES = {"CRM Lead": "lead", "CRM Deal": "deal", "Legal Matter": "matter"}
FIELDS = [
	"name",
	"title",
	"action_type",
	"status",
	"priority",
	"source",
	"reason",
	"recipient",
	"subject",
	"message",
	"assign_to",
	"reference_doctype",
	"reference_name",
	"decided_by",
	"decided_on",
	"automatic",
	"creation",
]


def _visible(rows: list[dict]) -> list[dict]:
	"""Drop proposals about records this user may not see (ethical walls on matters)."""
	out = []
	for row in rows:
		if not row.reference_name or not frappe.db.exists(row.reference_doctype, row.reference_name):
			continue
		if not frappe.has_permission(row.reference_doctype, "read", row.reference_name):
			continue
		row["route"] = (
			f"/{ROUTES[row.reference_doctype]}/{row.reference_name}" if row.reference_doctype in ROUTES else ""
		)
		row["assign_to_name"] = frappe.db.get_value("User", row.assign_to, "full_name") if row.assign_to else ""
		out.append(row)
	return out


@frappe.whitelist()
def feed() -> dict:
	frappe.only_for(STAFF)
	proposed = _visible(
		frappe.get_list(
			"Agent Action",
			filters={"status": "Proposed"},
			fields=FIELDS,
			order_by="priority asc, creation desc",
			limit_page_length=100,
		)
	)
	recent = _visible(
		frappe.get_list(
			"Agent Action",
			filters={"status": ["in", ["Done", "Dismissed"]]},
			fields=FIELDS,
			order_by="decided_on desc",
			limit_page_length=20,
		)
	)
	s = frappe.get_cached_doc("Vouchstone LegalCRM Settings")
	return {
		"proposed": proposed,
		"recent": recent,
		"enabled": bool(s.get("agent_enabled")),
		"auto_assign": bool(s.get("agent_auto_assign")),
		"ai": bool(s.ai_enabled and s.get_password("anthropic_api_key", raise_exception=False)),
		"workload": _workload(),
	}


@frappe.whitelist(methods=["POST"])
def decide(
	action: str,
	decision: str,
	subject: str | None = None,
	message: str | None = None,
	assign_to: str | None = None,
) -> dict:
	frappe.only_for(STAFF)
	if decision == "approve":
		return agent.approve(action, subject=subject, message=(message or "")[:10000], assign_to=assign_to)
	if decision == "dismiss":
		return agent.dismiss(action)
	frappe.throw(frappe._("Decision must be approve or dismiss"))


@frappe.whitelist(methods=["POST"])
def run_now() -> dict:
	"""Run the hourly sweep on demand, and triage open inquiries the agent has not looked at yet."""
	frappe.only_for(STAFF)
	created = agent.sweep()
	for lead in frappe.get_list("CRM Lead", filters={"converted": 0}, pluck="name", limit_page_length=200):
		created += len(agent.on_new_lead(lead))
	return {"created": created}


def _workload() -> list[dict]:
	"""Open work per person. get_list applies permissions and ethical walls, so a walled matter is not counted."""
	people: dict[str, dict] = {}

	def bump(user: str | None, key: str) -> None:
		if not user:
			return
		row = people.setdefault(user, {"user": user, "leads": 0, "deals": 0, "matters": 0, "deadlines": 0})
		row[key] += 1

	for user in agent.staff():
		if user != "Administrator":
			people.setdefault(user, {"user": user, "leads": 0, "deals": 0, "matters": 0, "deadlines": 0})
	for owner in frappe.get_list("CRM Lead", filters={"converted": 0}, pluck="lead_owner", limit_page_length=2000):
		bump(owner, "leads")
	closed = frappe.get_all("CRM Deal Status", filters={"type": ["in", ["Won", "Lost"]]}, pluck="name")
	for owner in frappe.get_list(
		"CRM Deal", filters={"status": ["not in", closed or [""]]}, pluck="deal_owner", limit_page_length=2000
	):
		bump(owner, "deals")
	for owner in frappe.get_list(
		"Legal Matter", filters={"status": "Open"}, pluck="responsible_attorney", limit_page_length=2000
	):
		bump(owner, "matters")
	for owner in frappe.get_list(
		"Legal Deadline",
		filters={"status": "Open", "due_date": ["<=", add_days(nowdate(), 7)]},
		pluck="assigned_to",
		limit_page_length=2000,
	):
		bump(owner, "deadlines")
	rows = list(people.values())
	for row in rows:
		row["full_name"] = frappe.db.get_value("User", row["user"], "full_name") or row["user"]
		row["total"] = row["leads"] + row["deals"] + row["matters"]
	return sorted(rows, key=lambda r: (-r["total"], r["full_name"]))


@frappe.whitelist(methods=["POST"])
def ask(question: str, history: str | list | None = None) -> dict:
	"""Ask Claude about the firm's data. Tools run with the caller's permissions."""
	import json

	from vouchstone_legalcrm.services import copilot

	frappe.only_for(STAFF)
	question = (question or "").strip()
	if not question:
		frappe.throw(frappe._("Ask a question"))
	if isinstance(history, str):
		history = json.loads(history or "[]")
	return copilot.ask(question, history or [])


DRAFT_CONTEXT_FIELDS = {
	"CRM Lead": [
		"lead_name",
		"first_name",
		"organization",
		"status",
		"source",
		"vl_practice_area",
		"vl_matter_type",
		"vl_jurisdiction",
		"vl_urgency",
		"vl_intake_summary",
	],
	"CRM Deal": ["lead_name", "first_name", "organization", "status", "vl_practice_area", "vl_fee_arrangement"],
	"Legal Matter": ["matter_title", "client_name", "practice_area", "status", "description"],
}


@frappe.whitelist(methods=["POST"])
def draft(
	kind: str,
	instruction: str | None = None,
	current: str | None = None,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
) -> dict:
	"""AI-assisted drafting for any message, note or document field. Returns text for the person to edit."""
	from vouchstone_legalcrm.services import ai

	frappe.only_for(STAFF)
	context = ""
	if reference_doctype in DRAFT_CONTEXT_FIELDS and reference_name:
		doc = frappe.get_doc(reference_doctype, reference_name)
		doc.check_permission("read")
		firm = frappe.get_cached_doc("Vouchstone LegalCRM Settings").firm_name
		lines = [f"firm: {firm}", f"written by: {frappe.utils.get_fullname(frappe.session.user)}"]
		lines += [f"{f}: {doc.get(f)}" for f in DRAFT_CONTEXT_FIELDS[reference_doctype] if doc.get(f)]
		context = "\n".join(lines)
	return {"text": ai.draft(kind, (instruction or "").strip()[:1000], (current or "")[:20000], context)}
