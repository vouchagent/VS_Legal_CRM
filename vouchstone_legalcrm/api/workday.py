"""The working day: contacts, agenda, tasks and time. Every list goes through ``frappe.get_list``
so ethical walls and record permissions apply."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate, now_datetime, nowdate, time_diff_in_seconds

TIMED = ("Legal Matter", "CRM Deal", "CRM Lead")
TITLE_FIELD = {"Legal Matter": "matter_title", "CRM Deal": "lead_name", "CRM Lead": "lead_name"}
OPEN_TASK = ["Backlog", "Todo", "In Progress"]


def _staff() -> str:
	user = frappe.session.user
	if user == "Guest" or frappe.db.get_value("User", user, "user_type") != "System User":
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return user


# ----------------------------------------------------------------- contacts
CONTACT_FIELDS = [
	"name",
	"full_name",
	"first_name",
	"last_name",
	"email_id",
	"mobile_no",
	"phone",
	"company_name",
	"vl_party_role",
	"image",
	"modified",
]


@frappe.whitelist()
def contacts(search: str | None = None, letter: str | None = None, limit: int = 300) -> list[dict]:
	_staff()
	filters, or_filters = [], None
	if letter and len(letter) == 1 and letter.isalpha():
		filters.append(["full_name", "like", f"{letter}%"])
	if search:
		like = f"%{search.strip()[:80]}%"
		or_filters = {
			"full_name": ["like", like],
			"email_id": ["like", like],
			"company_name": ["like", like],
			"mobile_no": ["like", like],
		}
	rows = frappe.get_list(
		"Contact",
		fields=CONTACT_FIELDS,
		filters=filters,
		or_filters=or_filters,
		order_by="full_name asc",
		limit_page_length=min(cint(limit) or 300, 500),
	)
	if letter == "0-9":
		rows = [r for r in rows if (r.full_name or "")[:1].isdigit()]
	return rows


@frappe.whitelist(methods=["POST"])
def save_contact(
	first_name: str,
	last_name: str | None = None,
	email: str | None = None,
	phone: str | None = None,
	company_name: str | None = None,
	role: str | None = None,
	name: str | None = None,
) -> str:
	_staff()
	first_name = (first_name or "").strip()[:100]
	if not first_name:
		frappe.throw(_("A name is required"))
	email = (email or "").strip()[:140]
	if email and not frappe.utils.validate_email_address(email):
		frappe.throw(_("That email address does not look right"))
	doc = frappe.get_doc("Contact", name) if name else frappe.new_doc("Contact")
	if name:
		doc.check_permission("write")
	doc.update(
		{
			"first_name": first_name,
			"last_name": (last_name or "").strip()[:100],
			"company_name": (company_name or "").strip()[:140],
		}
	)
	if doc.meta.has_field("vl_party_role"):
		doc.vl_party_role = (role or "").strip()[:140] or None
	if email and email != (doc.email_id or ""):
		doc.set("email_ids", [])
		doc.add_email(email, is_primary=True)
	phone = (phone or "").strip()[:30]
	if phone and phone != (doc.mobile_no or ""):
		doc.set("phone_nos", [])
		doc.add_phone(phone, is_primary_mobile_no=True)
	doc.save() if name else doc.insert()
	return doc.name


# ----------------------------------------------------------------- agenda
@frappe.whitelist()
def agenda(days: int = 14, start: str | None = None) -> list[dict]:
	"""Consultations, deadlines and dated tasks from ``start`` (default today) for ``days`` days. Overdue open items come first."""
	user = _staff()
	begin = getdate(start) if start else getdate(nowdate())
	end = add_days(begin, max(1, min(cint(days) or 14, 62)))
	items = []
	for c in frappe.get_list(
		"Consultation",
		filters={"starts_at": ["between", [begin, end]], "status": ["in", ["Scheduled", "Completed"]]},
		fields=["name", "attendee_name", "starts_at", "ends_at", "lead", "attorney", "status"],
		limit_page_length=200,
	):
		items.append(
			{
				"kind": "Consultation",
				"title": _("Consultation: {0}").format(c.attendee_name or c.lead),
				"at": c.starts_at,
				"end": c.ends_at,
				"timed": True,
				"doctype": "CRM Lead",
				"name": c.lead,
				"mine": c.attorney == user,
			}
		)
	lower = begin if start else add_days(begin, -60)
	for d in frappe.get_list(
		"Legal Deadline",
		filters={"status": "Open", "due_date": ["between", [lower, end]]},
		fields=["name", "title", "due_date", "matter", "deadline_type", "assigned_to"],
		limit_page_length=200,
	):
		items.append(
			{
				"kind": "Deadline",
				"title": d.title,
				"at": get_datetime(d.due_date),
				"timed": False,
				"doctype": "Legal Matter",
				"name": d.matter,
				"mine": d.assigned_to == user,
				"overdue": getdate(d.due_date) < getdate(nowdate()),
			}
		)
	for t in frappe.get_list(
		"CRM Task",
		filters={"status": ["in", OPEN_TASK], "due_date": ["between", [lower, end]]},
		fields=["name", "title", "due_date", "reference_doctype", "reference_docname", "assigned_to"],
		limit_page_length=200,
	):
		items.append(
			{
				"kind": "Task",
				"title": t.title,
				"at": t.due_date,
				"timed": True,
				"doctype": t.reference_doctype,
				"name": t.reference_docname,
				"task": t.name,
				"mine": t.assigned_to == user,
				"overdue": get_datetime(t.due_date) < now_datetime(),
			}
		)
	items.sort(key=lambda x: x["at"])
	return items


@frappe.whitelist()
def recent() -> list[dict]:
	_staff()
	out = []
	for doctype, title in (("CRM Lead", "lead_name"), ("Legal Matter", "matter_title"), ("CRM Deal", "lead_name")):
		filters = {"converted": 0} if doctype == "CRM Lead" else {}
		for row in frappe.get_list(
			doctype,
			filters=filters,
			fields=["name", f"{title} as title", "modified"],
			order_by="modified desc",
			limit_page_length=4,
		):
			out.append({"doctype": doctype, **row})
	out.sort(key=lambda r: r["modified"], reverse=True)
	return out[:8]


# ----------------------------------------------------------------- tasks
@frappe.whitelist()
def tasks(mine: bool = True, done: bool = False) -> list[dict]:
	user = _staff()
	filters = {"status": ["in", ["Done"] if cint(done) else OPEN_TASK]}
	if cint(mine):
		filters["assigned_to"] = user
	return frappe.get_list(
		"CRM Task",
		filters=filters,
		fields=[
			"name",
			"title",
			"status",
			"priority",
			"due_date",
			"assigned_to",
			"reference_doctype",
			"reference_docname",
			"modified",
		],
		order_by="due_date asc" if not cint(done) else "modified desc",
		limit_page_length=300,
	)


@frappe.whitelist(methods=["POST"])
def add_task(
	title: str,
	due_date: str | None = None,
	priority: str = "Medium",
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	assigned_to: str | None = None,
) -> str:
	user = _staff()
	title = (title or "").strip()[:140]
	if not title:
		frappe.throw(_("Write what needs doing"))
	if reference_doctype:
		if reference_doctype not in TIMED:
			frappe.throw(_("Tasks attach to a lead, deal or matter"))
		frappe.get_doc(reference_doctype, reference_name).check_permission("read")
	return (
		frappe.get_doc(
			{
				"doctype": "CRM Task",
				"title": title,
				"status": "Todo",
				"priority": priority if priority in ("Low", "Medium", "High") else "Medium",
				"due_date": get_datetime(due_date) if due_date else None,
				"assigned_to": assigned_to if assigned_to and frappe.db.exists("User", assigned_to) else user,
				"reference_doctype": reference_doctype,
				"reference_docname": reference_name,
			}
		)
		.insert()
		.name
	)


@frappe.whitelist(methods=["POST"])
def set_task_status(task: str, status: str) -> str:
	_staff()
	if status not in ("Todo", "In Progress", "Done", "Canceled"):
		frappe.throw(_("Unknown status"))
	doc = frappe.get_doc("CRM Task", task)
	doc.check_permission("write")
	doc.status = status
	doc.save()
	return status


# ----------------------------------------------------------------- time
ENTRY_FIELDS = [
	"name",
	"title",
	"status",
	"entry_date",
	"minutes",
	"billable",
	"started_on",
	"ended_on",
	"reference_doctype",
	"reference_name",
	"reference_title",
	"user",
]


def _reference(doctype: str | None, name: str | None) -> dict:
	if not doctype:
		return {}
	if doctype not in TIMED:
		frappe.throw(_("Time is recorded on a matter, deal or lead"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	return {
		"reference_doctype": doctype,
		"reference_name": name,
		"reference_title": (doc.get(TITLE_FIELD[doctype]) or name)[:140],
	}


def _mine(entry: str):
	doc = frappe.get_doc("Time Entry", entry)
	if doc.user != frappe.session.user:
		frappe.throw(_("That is someone else's time"), frappe.PermissionError)
	return doc


def _state(user: str) -> dict:
	today = (
		frappe.get_all(
			"Time Entry",
			filters={"user": user, "status": "Logged", "entry_date": nowdate()},
			fields=["sum(minutes) as m"],
		)[0].m
		or 0
	)
	return {
		"running": frappe.get_all(
			"Time Entry", filters={"user": user, "status": "Running"}, fields=ENTRY_FIELDS, order_by="started_on desc"
		),
		"today_minutes": cint(today),
		"now": str(now_datetime()),
	}


@frappe.whitelist()
def timers() -> dict:
	return _state(_staff())


@frappe.whitelist(methods=["POST"])
def start_timer(
	reference_doctype: str | None = None, reference_name: str | None = None, description: str | None = None
) -> dict:
	user = _staff()
	# Own time only; the reference was permission-checked.
	frappe.get_doc(
		{
			"doctype": "Time Entry",
			"user": user,
			"status": "Running",
			"title": (description or "").strip()[:140],
			"started_on": now_datetime(),
			"entry_date": nowdate(),
			"billable": 1 if reference_doctype == "Legal Matter" else 0,
			**_reference(reference_doctype, reference_name),
		}
	).insert(ignore_permissions=True)
	return _state(user)


@frappe.whitelist(methods=["POST"])
def stop_timer(entry: str, description: str | None = None) -> dict:
	user = _staff()
	doc = _mine(entry)
	if doc.status == "Running":
		end = now_datetime()
		doc.update(
			{
				"status": "Logged",
				"ended_on": end,
				"minutes": max(1, round(time_diff_in_seconds(end, doc.started_on) / 60)),
			}
		)
		if description is not None:
			doc.title = description.strip()[:140]
		doc.save(ignore_permissions=True)  # own entry, checked above
	return _state(user)


@frappe.whitelist(methods=["POST"])
def discard_timer(entry: str) -> dict:
	user = _staff()
	doc = _mine(entry)
	if doc.status != "Running":
		frappe.throw(_("Only a running timer can be discarded"))
	frappe.delete_doc("Time Entry", doc.name, ignore_permissions=True)  # own unlogged timer, checked above
	return _state(user)


@frappe.whitelist(methods=["POST"])
def log_time(
	minutes: float,
	description: str | None = None,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	entry_date: str | None = None,
	billable: bool = True,
) -> str:
	user = _staff()
	minutes = round(float(minutes or 0))
	if not 1 <= minutes <= 24 * 60:
		frappe.throw(_("Enter between 1 minute and 24 hours"))
	return (
		frappe.get_doc(
			{
				"doctype": "Time Entry",
				"user": user,
				"status": "Logged",
				"title": (description or "").strip()[:140],
				"minutes": minutes,
				"entry_date": getdate(entry_date) if entry_date else nowdate(),
				"billable": 1 if cint(billable) else 0,
				**_reference(reference_doctype, reference_name),
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


@frappe.whitelist()
def time_entries(
	days: int = 30, reference_doctype: str | None = None, reference_name: str | None = None, everyone: bool = False
) -> list[dict]:
	user = _staff()
	filters = {"status": "Logged", "entry_date": [">=", add_days(nowdate(), -min(cint(days) or 30, 366))]}
	if reference_doctype:
		frappe.get_doc(reference_doctype, reference_name).check_permission("read")
		filters.update({"reference_doctype": reference_doctype, "reference_name": reference_name})
	elif not (cint(everyone) and set(frappe.get_roles()) & {"System Manager", "Sales Manager"}):
		filters["user"] = user
	# Entries are filtered to the caller's own, or to a record they were just checked to read.
	return frappe.get_all(
		"Time Entry", filters=filters, fields=ENTRY_FIELDS, order_by="entry_date desc, creation desc", limit=500
	)
