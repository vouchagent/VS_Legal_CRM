"""The intake agent: triage, routing, drafted replies and follow-ups.

The agent only *proposes*. Each proposal is an Agent Action a person approves, edits or dismisses.
The one thing it may do on its own is assign an inquiry to its routed owner, and only when the
firm turns that on. Nothing reaches a client without a person approving it (AGENTS.md rule 10).

Drafts come from plain templates. When AI assist is on they are rewritten by the model; if that
call fails the template stands, so the agent never depends on the AI service.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, get_url, getdate, now_datetime, nowdate, time_diff_in_seconds

from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.jobs import commit, rollback, savepoint

STAFF_ROLES = ("Sales User", "Sales Manager")
DISCLAIMER = "Until we confirm in writing that we can act for you, we do not yet represent you."


def enabled() -> bool:
	return bool(cint(accounts.settings().get("agent_enabled")))


# ----------------------------------------------------------------- proposals
def propose(action_type: str, title: str, key: str, **values) -> str | None:
	"""Create a proposal once. A dismissed or finished proposal with the same key is not raised again."""
	if frappe.db.exists("Agent Action", {"dedupe_key": key}):
		return None
	doc = frappe.get_doc(
		{"doctype": "Agent Action", "action_type": action_type, "title": title[:140], "dedupe_key": key, **values}
	)
	# System flow: the agent runs in background jobs and the scheduler, not as a signed-in user.
	doc.insert(ignore_permissions=True)
	return doc.name


def staff() -> list[str]:
	users = frappe.get_all(
		"Has Role", filters={"role": ["in", STAFF_ROLES], "parenttype": "User"}, pluck="parent", distinct=True
	)
	if not users:
		return []
	return frappe.get_all(
		"User",
		filters={"name": ["in", users], "enabled": 1, "user_type": "System User"},
		pluck="name",
		order_by="name asc",
	)


def open_lead_load() -> dict[str, int]:
	rows = frappe.get_all(
		"CRM Lead", filters={"converted": 0}, fields=["lead_owner", "count(name) as n"], group_by="lead_owner"
	)
	return {r.lead_owner: r.n for r in rows if r.lead_owner}


def route(practice_area: str | None, current: str | None = None) -> tuple[str | None, str]:
	"""Who should own a new inquiry, and why. Practice-area owner first, then the lightest load."""
	if practice_area:
		owner = frappe.db.get_value("Practice Area", practice_area, "intake_owner")
		if owner and frappe.db.get_value("User", owner, "enabled"):
			return owner, _("{0} is the intake owner for {1}").format(_full_name(owner), practice_area)
	people = [u for u in staff() if u != "Administrator"]
	if current and current in people:
		return current, ""
	if not people:
		return None, ""
	load = open_lead_load()
	owner = min(people, key=lambda u: (load.get(u, 0), u))
	return owner, _("{0} has the fewest open inquiries ({1})").format(_full_name(owner), load.get(owner, 0))


def _full_name(user: str | None) -> str:
	return (frappe.db.get_value("User", user, "full_name") if user else "") or user or ""


def missing_information(lead) -> list[str]:
	missing = []
	if not lead.get("mobile_no"):
		missing.append(_("a phone number we can reach you on"))
	if not lead.get("vl_practice_area"):
		missing.append(_("a short description of what you need help with"))
	if not lead.get("vl_adverse_parties"):
		missing.append(_("the names of the other people or companies involved, so we can check for conflicts"))
	if not lead.get("vl_jurisdiction"):
		missing.append(_("the state or country where this is happening"))
	return missing


def first_reply(lead, missing: list[str], owner: str | None) -> tuple[str, str]:
	"""Template first reply. Returns (message, source)."""
	settings = accounts.settings()
	firm = settings.firm_name or _("our firm")
	lines = [
		_("Hi {0},").format(lead.first_name or _("there")),
		"",
		_("Thank you for contacting {0}. We have your {1}inquiry and {2} will review it shortly.").format(
			firm,
			f"{lead.vl_practice_area.lower()} " if lead.get("vl_practice_area") else "",
			_full_name(owner).split(" ")[0] if owner and owner != "Administrator" else _("one of our attorneys"),
		),
	]
	if missing:
		lines += ["", _("To move quickly, could you reply with:")] + [f"- {m}" for m in missing]
	if cint(settings.booking_enabled):
		lines += ["", _("You can also pick a time to talk: {0}").format(get_url("/book"))]
	lines += ["", DISCLAIMER, "", firm]
	message = "\n".join(lines)
	if cint(settings.ai_enabled) and settings.get_password("anthropic_api_key", raise_exception=False):
		try:
			from vouchstone_legalcrm.services.ai import polish_reply

			return polish_reply(message, lead.get("vl_intake_summary") or ""), "AI"
		except Exception:
			frappe.log_error("Vouchstone LegalCRM: agent could not polish a reply; template used")
	return message, "Rules"


# ----------------------------------------------------------------- new inquiry
def _screen(lead: str) -> None:
	"""Claude's first read, when AI assist is on and there is something to read. A failure never blocks intake."""
	from vouchstone_legalcrm.services import ai

	try:
		if ai.configured() and frappe.db.get_value("CRM Lead", lead, "vl_intake_summary"):
			ai.screen_lead(lead)
	except Exception:
		frappe.log_error(f"Vouchstone LegalCRM: AI screening failed for {lead}")


def on_new_lead(lead: str) -> list[str]:
	"""Triage one new inquiry: score it, route it and draft the first reply."""
	from vouchstone_legalcrm.services.leads import rescore

	rescore(lead)  # scoring does not depend on the agent being on
	_screen(lead)
	if not enabled() or not frappe.db.exists("CRM Lead", lead):
		return []
	doc = frappe.get_doc("CRM Lead", lead)
	settings = accounts.settings()
	created = []
	owner, why = route(doc.get("vl_practice_area"), doc.lead_owner)
	name = doc.lead_name or doc.first_name or lead
	if owner and owner != doc.lead_owner:
		if cint(settings.get("agent_auto_assign")):
			assign_lead(doc, owner)
			created.append(
				propose(
					"Assign",
					_("Assigned {0} to {1}").format(name, _full_name(owner)),
					f"assign:{lead}",
					status="Done",
					automatic=1,
					reason=why,
					assign_to=owner,
					reference_doctype="CRM Lead",
					reference_name=lead,
					decided_on=now_datetime(),
				)
			)
		else:
			created.append(
				propose(
					"Assign",
					_("Assign {0} to {1}").format(name, _full_name(owner)),
					f"assign:{lead}",
					reason=why,
					assign_to=owner,
					reference_doctype="CRM Lead",
					reference_name=lead,
				)
			)
	if doc.email:
		missing = missing_information(doc)
		message, source = first_reply(doc, missing, owner or doc.lead_owner)
		reason = (
			_("New inquiry. The draft asks for {0} missing detail(s).").format(len(missing))
			if missing
			else _("New inquiry with complete details. The draft confirms receipt.")
		)
		created.append(
			propose(
				"Reply",
				_("Reply to {0}").format(name),
				f"reply:{lead}",
				priority="High" if (doc.get("vl_urgency") or "") in ("High", "Urgent") else "Normal",
				source=source,
				reason=reason,
				recipient=doc.email,
				subject=_("Your inquiry with {0}").format(settings.firm_name or _("our firm")),
				message=message,
				assign_to=owner or doc.lead_owner,
				reference_doctype="CRM Lead",
				reference_name=lead,
			)
		)
	return [c for c in created if c]


def assign_lead(doc, owner: str) -> None:
	doc.lead_owner = owner
	doc.flags.ignore_permissions = True  # checked by the caller (approval) or a firm setting (auto-assign)
	doc.save()
	frappe.db.set_value(
		"CRM Task",
		{"reference_doctype": "CRM Lead", "reference_docname": doc.name, "status": "Todo"},
		"assigned_to",
		owner,
	)


# ----------------------------------------------------------------- sweep
def sweep() -> int:
	"""Scheduled: look for stalled work and propose the next step."""
	if not enabled():
		return 0
	created = 0
	for step in (_stale_leads, _unsigned_letters, _deadlines, _filing_deadlines):
		savepoint()
		try:
			created += step()
		except Exception:
			rollback()
			frappe.log_error(f"Vouchstone LegalCRM: agent sweep step {step.__name__} failed")
		commit()
	return created


def _stale_leads() -> int:
	settings = accounts.settings()
	minutes = cint(settings.speed_to_lead_minutes) or 15
	created = 0
	for lead in frappe.get_all(
		"CRM Lead",
		filters={
			"converted": 0,
			"first_responded_on": ["is", "not set"],
			"creation": ["<", add_to_date(now_datetime(), minutes=-minutes)],
		},
		fields=["name", "lead_name", "first_name", "lead_owner", "creation", "email"],
		limit=200,
	):
		if frappe.db.exists("Agent Action", {"dedupe_key": f"reply:{lead.name}", "status": "Proposed"}):
			continue  # the first reply is already waiting for approval
		hours = int(time_diff_in_seconds(now_datetime(), lead.creation) // 3600)
		waited = _("{0} hours").format(hours) if hours else _("over {0} minutes").format(minutes)
		created += bool(
			propose(
				"Follow up",
				_("Call back {0}").format(lead.lead_name or lead.first_name or lead.name),
				f"stale:{lead.name}",
				priority="High",
				reason=_("No first response in {0}. Your target is {1} minutes.").format(waited, minutes),
				assign_to=lead.lead_owner,
				reference_doctype="CRM Lead",
				reference_name=lead.name,
			)
		)
	return created


def _unsigned_letters() -> int:
	settings = accounts.settings()
	days = cint(settings.get("agent_followup_days")) or 3
	created = 0
	for letter in frappe.get_all(
		"Engagement Letter",
		filters={"status": ["in", ["Sent", "Viewed"]], "sent_on": ["<", add_days(now_datetime(), -days)]},
		fields=["name", "deal", "signer_name", "signer_email", "external_url", "sent_on", "status"],
		limit=200,
	):
		if not letter.signer_email or not letter.deal:
			continue
		first = (letter.signer_name or "").split(" ")[0] or _("there")
		message = "\n".join(
			[
				_("Hi {0},").format(first),
				"",
				_(
					"A quick reminder that your engagement letter is waiting for your signature. We can start work as soon as it is signed."
				),
				*([letter.external_url] if letter.external_url else []),
				"",
				_("If you have any questions about the terms, just reply to this email."),
				"",
				settings.firm_name or "",
			]
		)
		created += bool(
			propose(
				"Reminder",
				_("Remind {0} to sign the engagement letter").format(letter.signer_name or letter.signer_email),
				f"unsigned:{letter.name}:{getdate(letter.sent_on)}",
				reason=_("Sent {0} days ago and still {1}.").format(
					(getdate(nowdate()) - getdate(letter.sent_on)).days, letter.status.lower()
				),
				recipient=letter.signer_email,
				subject=_("Reminder: your engagement letter"),
				message=message,
				assign_to=frappe.db.get_value("CRM Deal", letter.deal, "deal_owner"),
				reference_doctype="CRM Deal",
				reference_name=letter.deal,
			)
		)
	return created


def _filing_deadlines() -> int:
	"""Leads whose state filing deadline is close: an attorney should look before it is too late."""
	from vouchstone_legalcrm.services import jurisdiction

	created = 0
	for d in jurisdiction.approaching():
		lead = d["lead"]
		created += bool(
			propose(
				"Review",
				_("{0}: {1} filing deadline {2}").format(
					lead.lead_name or lead.name, d["state"], jurisdiction.describe(d)
				),
				f"filing:{lead.name}:{d['key']}:{d['due']}",
				priority="High",
				reason=_(
					"{0} in {1}: {2} from the incident on {3} ({4}). General rule; an attorney must confirm."
				).format(d["label"], d["state"], d["period"], lead.vl_incident_date, d["citation"]),
				reference_doctype="CRM Lead",
				reference_name=lead.name,
				assign_to=lead.lead_owner,
			)
		)
	return created


def _deadlines() -> int:
	created = 0
	for d in frappe.get_all(
		"Legal Deadline",
		filters={"status": "Open", "due_date": ["<=", add_days(nowdate(), 3)]},
		fields=["name", "title", "matter", "due_date", "assigned_to", "deadline_type"],
		limit=200,
	):
		days = (getdate(d.due_date) - getdate(nowdate())).days
		when = (
			_("overdue by {0} day(s)").format(-days)
			if days < 0
			else _("due today")
			if days == 0
			else _("due in {0} day(s)").format(days)
		)
		created += bool(
			propose(
				"Review",
				_("{0} is {1}").format(d.title, when),
				f"deadline:{d.name}:{d.due_date}",
				priority="High",
				reason=_("{0} deadline on {1}.").format(
					d.deadline_type or _("Matter"), frappe.utils.formatdate(d.due_date)
				),
				assign_to=d.assigned_to or frappe.db.get_value("Legal Matter", d.matter, "responsible_attorney"),
				reference_doctype="Legal Matter",
				reference_name=d.matter,
			)
		)
	return created


# ----------------------------------------------------------------- decisions
def approve(action: str, subject: str | None = None, message: str | None = None, assign_to: str | None = None) -> dict:
	doc = frappe.get_doc("Agent Action", action)
	doc.check_permission("write")
	if doc.status != "Proposed":
		frappe.throw(_("This has already been {0}").format(doc.status.lower()))
	target = frappe.get_doc(doc.reference_doctype, doc.reference_name)
	target.check_permission("write")
	if doc.action_type == "Assign":
		doc.assign_to = assign_to or doc.assign_to
		if not doc.assign_to:
			frappe.throw(_("Choose who to assign this to"))
		assign_lead(target, doc.assign_to)
	elif doc.action_type in ("Reply", "Reminder") or (doc.action_type == "Follow up" and doc.recipient):
		doc.subject = (subject or doc.subject or "").strip()[:140]
		doc.message = (message or doc.message or "").strip()
		if not doc.message or not doc.recipient:
			frappe.throw(_("The message and recipient are required"))
		send(doc, target)
	if doc.action_type in ("Reply", "Follow up") and doc.reference_doctype == "CRM Lead":
		mark_first_response(target)
	doc.status = "Done"
	doc.decided_by = frappe.session.user
	doc.decided_on = now_datetime()
	doc.save()
	return doc.as_dict()


def dismiss(action: str) -> dict:
	doc = frappe.get_doc("Agent Action", action)
	doc.check_permission("write")
	if doc.status == "Proposed":
		doc.status = "Dismissed"
		doc.decided_by = frappe.session.user
		doc.decided_on = now_datetime()
		doc.save()
	return doc.as_dict()


def send(action, target) -> None:
	"""Send an approved draft by email and keep it on the record's timeline."""
	html = frappe.utils.escape_html(action.message).replace("\n", "<br>")
	frappe.sendmail(
		recipients=[action.recipient],
		subject=action.subject or accounts.settings().firm_name,
		message=html,
		reference_doctype=action.reference_doctype,
		reference_name=action.reference_name,
	)
	target.add_comment(
		"Comment",
		_("Email to {0} (drafted by the agent, approved by {1}):<br><br>{2}").format(
			frappe.utils.escape_html(action.recipient), _full_name(frappe.session.user), html
		),
	)


def mark_first_response(lead) -> None:
	if lead.get("first_responded_on"):
		return
	now = now_datetime()
	frappe.db.set_value(
		"CRM Lead",
		lead.name,
		{"first_responded_on": now, "first_response_time": time_diff_in_seconds(now, lead.creation)},
		update_modified=False,
	)
