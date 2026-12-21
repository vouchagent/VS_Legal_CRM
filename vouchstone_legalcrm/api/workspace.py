"""Endpoints behind the Vouchstone LegalCRM web app: inbox, pipeline, records, conflicts, engagements, matters."""

from __future__ import annotations

import json

import frappe
from frappe import _

from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.services import jurisdiction as jurisdiction_service


def _require_staff() -> None:
	roles = set(frappe.get_roles())
	if not roles & {"System Manager", "Sales Manager", "Sales User"}:
		raise frappe.PermissionError


# ----------------------------------------------------------------- inbox and pipeline
@frappe.whitelist()
def inbox(search: str | None = None, status: str | None = None, limit: int = 100, view: str = "review") -> list[dict]:
	_require_staff()
	filters = {"converted": 0}
	ignored = frappe.get_all("CRM Lead Status", filters={"type": "Lost"}, pluck="name")
	if status:
		filters["status"] = status
	elif ignored:
		filters["status"] = ["in" if view == "ignored" else "not in", ignored]
	or_filters = None
	if search:
		like = f"%{search}%"
		or_filters = {
			"lead_name": ["like", like],
			"email": ["like", like],
			"organization": ["like", like],
			"mobile_no": ["like", like],
		}
	rows = frappe.get_list(
		"CRM Lead",
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name",
			"lead_name",
			"email",
			"mobile_no",
			"organization",
			"status",
			"source",
			"lead_owner",
			"creation",
			"vl_practice_area",
			"vl_conflict_status",
			"vl_fit_score",
			"vl_lead_score",
			"vl_lead_grade",
			"vl_urgency",
			"first_responded_on",
			"sla_status",
			"vl_jurisdiction",
			"vl_intake_summary",
			"vl_matter_type",
			"vl_ai_brief",
		],
		order_by="creation desc",
		limit_page_length=int(limit),
	)
	areas = set(frappe.get_all("Practice Area", pluck="name"))
	states = jurisdiction_service.firm_states()
	for row in rows:
		row["screen"] = _screen(row, areas, states)
		row["brief"] = frappe.parse_json(row.pop("vl_ai_brief", None) or "null")
	return rows


def _screen(lead: dict, areas: set[str], states: set[str]) -> list[dict]:
	"""Rule-based first look at an inquiry: does it fit what the firm does, where it works, and is it clear of conflicts."""
	from vouchstone_legalcrm.core.jurisdictions import resolve

	out = []
	area = lead.get("vl_practice_area")
	out.append(
		{
			"label": _("Case type match")
			if area in areas
			else _("Case type not given")
			if not area
			else _("Case type not matched"),
			"tone": "good" if area in areas else "warn",
		}
	)
	if states:
		book = resolve(lead.get("vl_jurisdiction"))
		if not lead.get("vl_jurisdiction"):
			out.append({"label": _("Location not given"), "tone": "muted"})
		elif book and book.code in states:
			out.append({"label": _("Location match"), "tone": "good"})
		else:
			out.append({"label": _("Location not matched"), "tone": "warn"})
	conflict = lead.get("vl_conflict_status")
	label, tone = {
		"Clear": (_("No conflict"), "good"),
		"Possible Conflict": (_("Possible conflict"), "warn"),
		"Conflict": (_("Conflict"), "bad"),
	}.get(conflict, (_("Conflict check pending"), "muted"))
	out.append({"label": label, "tone": tone})
	return out


@frappe.whitelist(methods=["POST"])
def set_lead_status(lead: str, status: str, reason: str | None = None) -> str:
	"""Ignore an inquiry (a 'Lost' type status) or bring it back. Nothing is deleted."""
	_require_staff()
	if not frappe.db.exists("CRM Lead Status", status):
		frappe.throw(_("Unknown status"))
	doc = frappe.get_doc("CRM Lead", lead)
	doc.check_permission("write")
	if frappe.db.get_value("CRM Lead Status", status, "type") == "Lost":
		reason = (reason or "").strip()[:140] or _("Not a fit")
		if not frappe.db.exists("CRM Lost Reason", reason):
			# A lookup value, created on first use; the lead itself was permission-checked above.
			frappe.get_doc({"doctype": "CRM Lost Reason", "lost_reason": reason}).insert(ignore_permissions=True)
		doc.lost_reason = reason
	doc.status = status
	doc.save()
	return doc.status


@frappe.whitelist()
def nav_counts() -> dict:
	"""Small numbers shown beside the navigation. get_list applies permissions and ethical walls."""
	_require_staff()

	def count(doctype: str, filters: dict) -> int:
		return len(frappe.get_list(doctype, filters=filters, pluck="name", limit_page_length=1000))

	return {
		"inbox": count("CRM Lead", {"converted": 0}),
		"conflicts": count("Conflict Check", {"docstatus": 0, "status": "Possible Conflict"}),
		"matters": count("Legal Matter", {"status": "Open"}),
		"agent": count("Agent Action", {"status": "Proposed"}),
	}


@frappe.whitelist()
def pipeline(practice_area: str | None = None) -> dict:
	_require_staff()
	statuses = frappe.get_all("CRM Deal Status", fields=["name", "type", "color", "position"], order_by="position asc")
	filters = {}
	if practice_area:
		filters["vl_practice_area"] = practice_area
	deals = frappe.get_list(
		"CRM Deal",
		filters=filters,
		fields=[
			"name",
			"lead_name",
			"organization",
			"status",
			"deal_owner",
			"deal_value",
			"expected_deal_value",
			"modified",
			"vl_practice_area",
			"vl_conflict_status",
			"vl_engagement_letter",
			"vl_legal_matter",
			"vl_fee_arrangement",
			"email",
			"lead",
		],
		order_by="modified desc",
		limit_page_length=500,
	)
	# Priority on the board comes from the score of the inquiry the deal grew out of.
	leads = [d.lead for d in deals if d.get("lead")]
	grades = (
		dict(
			frappe.get_list(
				"CRM Lead",
				filters={"name": ["in", leads]},
				fields=["name", "vl_lead_grade"],
				as_list=True,
				limit_page_length=500,
			)
		)
		if leads
		else {}
	)
	for d in deals:
		d["priority"] = {"Hot": "High", "Warm": "Medium", "Cold": "Low"}.get(grades.get(d.get("lead")))
	return {"statuses": statuses, "deals": deals}


@frappe.whitelist()
def move_deal(deal: str, status: str, lost_reason: str | None = None) -> dict:
	doc = frappe.get_doc("CRM Deal", deal)
	status_type = frappe.db.get_value("CRM Deal Status", status, "type")
	if status_type == "Lost":
		if not lost_reason:
			frappe.throw(_("A reason is required to mark a deal as lost"))
		if not frappe.db.exists("CRM Lost Reason", lost_reason):
			frappe.get_doc({"doctype": "CRM Lost Reason", "lost_reason": lost_reason}).insert(ignore_permissions=True)
		doc.lost_reason = lost_reason
	if status_type == "Won" and doc.get("vl_conflict_status") in ("Pending", "Possible Conflict", "Conflict"):
		frappe.throw(_("Clear the conflict check before marking the deal engaged"))
	doc.status = status
	doc.save()
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def convert_lead(lead: str) -> str:
	from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal

	return convert_to_deal(lead=lead)


# ----------------------------------------------------------------- records
@frappe.whitelist()
def lead_record(lead: str) -> dict:
	doc = frappe.get_doc("CRM Lead", lead)
	doc.check_permission("read")
	return {
		"lead": doc.as_dict(),
		"deal": frappe.db.get_value("CRM Deal", {"lead": lead}, "name"),
		"conflict": _conflict(doc.get("vl_conflict_check")),
		"consultations": frappe.get_all(
			"Consultation",
			filters={"lead": lead},
			fields=["name", "starts_at", "status", "attorney", "meeting_url"],
			order_by="starts_at desc",
		),
		"submissions": frappe.get_all(
			"Intake Submission",
			filters={"lead": lead},
			fields=["name", "template", "submitted_on", "answers", "ai_summary", "fit_score"],
			order_by="creation desc",
		),
		"activity": _activity("CRM Lead", lead),
		"files": _files("CRM Lead", lead),
		"jurisdiction": _jurisdiction(doc),
		"options": _lead_options(),
	}


@frappe.whitelist()
def deal_record(deal: str) -> dict:
	doc = frappe.get_doc("CRM Deal", deal)
	doc.check_permission("read")
	letter = doc.get("vl_engagement_letter")
	return {
		"deal": doc.as_dict(),
		"conflict": _conflict(doc.get("vl_conflict_check")),
		"engagement_letter": frappe.get_doc("Engagement Letter", letter).as_dict() if letter else None,
		"consultations": frappe.get_all(
			"Consultation",
			filters={"lead": doc.lead},
			fields=["name", "starts_at", "status", "attorney"],
			order_by="starts_at desc",
		)
		if doc.lead
		else [],
		"statuses": frappe.get_all("CRM Deal Status", fields=["name", "type", "position"], order_by="position asc"),
		"activity": _activity("CRM Deal", deal) + (_activity("CRM Lead", doc.lead) if doc.lead else []),
	}


def _conflict(name: str | None) -> dict | None:
	if not name or not frappe.db.exists("Conflict Check", name):
		return None
	return frappe.get_doc("Conflict Check", name).as_dict()


def _plain(html: str | None) -> str:
	"""HTML to text that keeps paragraph and line breaks, so a logged email stays readable."""
	import re

	text = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6])>", "\n", html or "")
	return re.sub(r"\n{3,}", "\n\n", frappe.utils.strip_html(text)).strip()


def _activity(doctype: str, name: str) -> list[dict]:
	items = []
	for c in frappe.get_all(
		"Comment",
		filters={
			"reference_doctype": doctype,
			"reference_name": name,
			"comment_type": ["in", ["Comment", "Info", "Created", "Edit"]],
		},
		fields=["content", "creation", "owner", "comment_type"],
		limit=50,
	):
		text = _plain(c.content)
		kind = "Email" if c.comment_type == "Comment" and text.startswith(_("Email to")) else c.comment_type
		items.append({"kind": kind, "text": text, "at": c.creation, "by": c.owner})
	for t in frappe.get_all(
		"CRM Task",
		filters={"reference_doctype": doctype, "reference_docname": name},
		fields=["title", "status", "due_date", "creation", "assigned_to"],
	):
		items.append(
			{
				"kind": "Task",
				"text": f"{t.title} ({t.status})",
				"at": t.creation,
				"by": t.assigned_to,
				"due": t.due_date,
			}
		)
	for n in frappe.get_all(
		"FCRM Note",
		filters={"reference_doctype": doctype, "reference_docname": name},
		fields=["title", "content", "creation", "owner"],
	):
		items.append(
			{
				"kind": "Note",
				"text": f"{n.title or ''}: {frappe.utils.strip_html(n.content or '')}"[:500],
				"at": n.creation,
				"by": n.owner,
			}
		)
	for e in frappe.get_all(
		"Communication",
		filters={"reference_doctype": doctype, "reference_name": name},
		fields=["subject", "communication_date", "sender", "sent_or_received"],
		limit=50,
	):
		items.append(
			{
				"kind": f"Email {e.sent_or_received.lower()}",
				"text": e.subject,
				"at": e.communication_date,
				"by": e.sender,
			}
		)
	return sorted(items, key=lambda i: str(i["at"]), reverse=True)


@frappe.whitelist()
def add_note(doctype: str, name: str, content: str) -> None:
	frappe.get_doc(doctype, name).check_permission("write")
	frappe.get_doc(
		{
			"doctype": "FCRM Note",
			"title": "Note",
			"content": frappe.utils.escape_html(content),
			"reference_doctype": doctype,
			"reference_docname": name,
		}
	).insert()


# ----------------------------------------------------------------- conflicts
@frappe.whitelist()
def run_conflict_check(reference_doctype: str, reference_name: str) -> dict:
	from vouchstone_legalcrm.services.conflicts import run_check

	frappe.get_doc(reference_doctype, reference_name).check_permission("write")
	return frappe.get_doc("Conflict Check", run_check(reference_doctype, reference_name)).as_dict()


def record_titles(rows: list[dict]) -> list[dict]:
	"""Add ``reference_title`` (the person's name) so lists never show bare record numbers."""
	fields = {"CRM Lead": "lead_name", "CRM Deal": "lead_name", "Legal Matter": "matter_title"}
	for r in rows:
		field = fields.get(r.get("reference_doctype"))
		r["reference_title"] = None
		if field and r.get("reference_name") and frappe.get_meta(r["reference_doctype"]).has_field(field):
			r["reference_title"] = frappe.db.get_value(r["reference_doctype"], r["reference_name"], field)
	return rows


@frappe.whitelist()
def conflict_queue() -> list[dict]:
	_require_staff()
	return record_titles(_conflict_queue())


def _conflict_queue() -> list[dict]:
	return frappe.get_list(
		"Conflict Check",
		filters={"docstatus": 0},
		fields=[
			"name",
			"reference_doctype",
			"reference_name",
			"status",
			"highest_severity",
			"run_on",
			"prospect_names",
			"adverse_names",
		],
		order_by="run_on desc",
		limit_page_length=200,
	)


@frappe.whitelist()
def set_disposition(check: str, row: str, disposition: str) -> dict:
	doc = frappe.get_doc("Conflict Check", check)
	for hit in doc.hits:
		if hit.name == row:
			hit.disposition = disposition
	doc.save()
	return doc.as_dict()


MAX_WAIVER_BYTES = 25 * 1024 * 1024
WAIVER_TYPES = (".pdf", ".png", ".jpg", ".jpeg", ".doc", ".docx")


@frappe.whitelist(methods=["POST"])
def attach_waiver(check: str) -> dict:
	"""Attach the signed conflict waiver (multipart field ``file``) to a conflict check."""
	doc = frappe.get_doc("Conflict Check", check)
	doc.check_permission("write")
	upload = frappe.request.files.get("file")
	if not upload:
		frappe.throw(_("Choose a file"))
	filename = frappe.utils.cstr(upload.filename).replace("/", "-")[:200] or "waiver.pdf"
	if not filename.lower().endswith(WAIVER_TYPES):
		frappe.throw(_("Upload the waiver as a PDF, image or Word document"))
	content = upload.stream.read(MAX_WAIVER_BYTES + 1)
	if len(content) > MAX_WAIVER_BYTES:
		frappe.throw(_("Files must be under 25 MB"))
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": filename,
			"attached_to_doctype": "Conflict Check",
			"attached_to_name": doc.name,
			"attached_to_field": "waiver",
			"content": content,
			"is_private": 1,
		}
	).insert()
	doc.waiver = file.file_url
	doc.save()
	return doc.as_dict()


@frappe.whitelist()
def sign_off(check: str, decision: str, notes: str | None = None) -> dict:
	doc = frappe.get_doc("Conflict Check", check)
	if decision not in ("Clear", "Conflict", "Waived"):
		frappe.throw(_("Decision must be Clear, Conflict or Waived"))
	doc.status = decision
	if notes:
		doc.notes = notes
	doc.save()
	doc.submit()
	return doc.as_dict()


# ----------------------------------------------------------------- engagement letters
@frappe.whitelist()
def create_engagement(deal: str, template: str | None = None, signature_account: str | None = None) -> dict:
	from vouchstone_legalcrm.services.engagement import create_letter

	return frappe.get_doc("Engagement Letter", create_letter(deal, template, signature_account)).as_dict()


@frappe.whitelist()
def update_engagement(
	letter: str,
	body: str | None = None,
	fee_arrangement: str | None = None,
	fee_details: str | None = None,
	signature_account: str | None = None,
	signer_name: str | None = None,
	signer_email: str | None = None,
) -> dict:
	doc = frappe.get_doc("Engagement Letter", letter)
	if doc.status != "Draft":
		frappe.throw(_("Only draft letters can be edited"))
	for field, value in (
		("body", body),
		("fee_arrangement", fee_arrangement),
		("fee_details", fee_details),
		("signature_account", signature_account),
		("signer_name", signer_name),
		("signer_email", signer_email),
	):
		if value is not None:
			doc.set(field, value)
	if fee_arrangement is not None or fee_details is not None:
		from vouchstone_legalcrm.services.engagement import render

		render(doc)
	doc.save()
	return doc.as_dict()


@frappe.whitelist()
def send_engagement(letter: str) -> dict:
	from vouchstone_legalcrm.services.engagement import send_letter

	frappe.get_doc("Engagement Letter", letter).check_permission("write")
	send_letter(letter)
	return frappe.get_doc("Engagement Letter", letter).as_dict()


@frappe.whitelist()
def refresh_engagement(letter: str) -> dict:
	from vouchstone_legalcrm.services.engagement import refresh_status

	refresh_status(letter)
	return frappe.get_doc("Engagement Letter", letter).as_dict()


@frappe.whitelist()
def signature_accounts() -> list[dict]:
	from vouchstone_legalcrm.core.connectors import get
	from vouchstone_legalcrm.core.connectors.base import CAP_SIGNATURE

	rows = frappe.get_all(
		"Connector Account", filters={"enabled": 1}, fields=["name", "account_label", "connector", "status"]
	)
	from vouchstone_legalcrm.integrations.accounts import load_extensions

	load_extensions()
	out = []
	for r in rows:
		# An account can outlive its connector (removed from the catalog); skip it, never fail the page.
		try:
			if CAP_SIGNATURE in get(r.connector).capabilities:
				out.append(r)
		except KeyError:
			continue
	return out


# ----------------------------------------------------------------- matters
@frappe.whitelist()
def matters(search: str | None = None, status: str | None = None) -> list[dict]:
	filters = {}
	if status:
		filters["status"] = status
	or_filters = (
		{
			"matter_title": ["like", f"%{search}%"],
			"client_name": ["like", f"%{search}%"],
			"matter_number": ["like", f"%{search}%"],
		}
		if search
		else None
	)
	return frappe.get_list(
		"Legal Matter",
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name",
			"matter_title",
			"matter_number",
			"client_name",
			"practice_area",
			"status",
			"responsible_attorney",
			"open_date",
			"ethical_wall",
			"external_url",
		],
		order_by="modified desc",
		limit_page_length=500,
	)


@frappe.whitelist()
def matter_360(matter: str) -> dict:
	from vouchstone_legalcrm.services.matters import matter_360 as build

	return build(matter)


@frappe.whitelist()
def open_matter(deal: str) -> str:
	from vouchstone_legalcrm.services.matters import open_matter_for_deal

	frappe.get_doc("CRM Deal", deal).check_permission("write")
	return open_matter_for_deal(deal)


@frappe.whitelist()
def provision_matter(matter: str) -> dict:
	from vouchstone_legalcrm.services.matters import provision_matter as provision

	frappe.get_doc("Legal Matter", matter).check_permission("write")
	return provision(matter)


@frappe.whitelist()
def refresh_documents(matter: str) -> int:
	from vouchstone_legalcrm.services.documents import refresh_documents as refresh

	frappe.get_doc("Legal Matter", matter).check_permission("read")
	return refresh(matter)


@frappe.whitelist()
def add_court_case(matter: str, docket_number: str, court: str | None = None) -> str:
	from vouchstone_legalcrm.services.court import add_court_case as add

	frappe.get_doc("Legal Matter", matter).check_permission("write")
	return add(matter, docket_number, court)


@frappe.whitelist()
def add_deadline(matter: str, title: str, due_date: str, deadline_type: str = "Internal") -> str:
	frappe.get_doc("Legal Matter", matter).check_permission("write")
	return (
		frappe.get_doc(
			{
				"doctype": "Legal Deadline",
				"matter": matter,
				"title": title,
				"due_date": due_date,
				"deadline_type": deadline_type,
				"source": "Manual",
				"assigned_to": frappe.session.user,
			}
		)
		.insert()
		.name
	)


@frappe.whitelist()
def reply_to_client(matter: str, message: str) -> str:
	frappe.get_doc("Legal Matter", matter).check_permission("write")
	return (
		frappe.get_doc(
			{
				"doctype": "Portal Message",
				"matter": matter,
				"sender": frappe.session.user,
				"from_client": 0,
				"message": message,
				"read_by_firm": 1,
			}
		)
		.insert()
		.name
	)


@frappe.whitelist()
def invite_client(matter: str, email: str, first_name: str) -> str:
	"""Create a portal login for the client and give them access to this matter."""
	frappe.only_for(["System Manager", "Sales Manager", "Sales User"])
	doc = frappe.get_doc("Legal Matter", matter)
	doc.check_permission("write")
	if not frappe.db.exists("Role", "Vouchstone LegalCRM Client"):
		frappe.get_doc({"doctype": "Role", "role_name": "Vouchstone LegalCRM Client", "desk_access": 0}).insert(
			ignore_permissions=True
		)
	if not frappe.db.exists("User", email):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first_name,
				"user_type": "Website User",
				"send_welcome_email": 1,
			}
		)
		user.append("roles", {"role": "Vouchstone LegalCRM Client"})
		user.insert(ignore_permissions=True)
	if frappe.db.exists("Portal Client", email):
		client = frappe.get_doc("Portal Client", email)
	else:
		client = frappe.get_doc(
			{
				"doctype": "Portal Client",
				"user": email,
				"contact": doc.client_contact,
				"organization": doc.client_organization,
			}
		)
	if matter not in [m.matter for m in client.matters]:
		client.append("matters", {"matter": matter})
	client.save(ignore_permissions=True)
	return email


@frappe.whitelist()
def lookups() -> dict:
	_require_staff()
	s = accounts.settings()
	return {
		"practice_areas": frappe.get_all("Practice Area", pluck="name", order_by="name asc"),
		"templates": frappe.get_all("Engagement Template", pluck="name"),
		"lead_statuses": frappe.get_all("CRM Lead Status", fields=["name", "type", "color"], order_by="position asc"),
		"deal_statuses": frappe.get_all("CRM Deal Status", fields=["name", "type", "color"], order_by="position asc"),
		"intake_forms": frappe.get_all("Intake Form Template", fields=["name", "title"], filters={"published": 1}),
		"firm_name": s.firm_name,
		"brand_color": s.brand_color,
		"users": frappe.get_all(
			"User",
			filters={"user_type": "System User", "enabled": 1, "name": ["not in", ["Guest", "Administrator"]]},
			fields=["name", "full_name"],
		),
	}


@frappe.whitelist()
def search(q: str) -> list[dict]:
	"""Command palette search across leads, deals, matters and contacts."""
	_require_staff()
	q = (q or "").strip()
	if len(q) < 2:
		return []
	like = f"%{q}%"
	out = []
	for row in frappe.get_list(
		"CRM Lead",
		or_filters={"lead_name": ["like", like], "email": ["like", like], "organization": ["like", like]},
		fields=["name", "lead_name", "email"],
		limit_page_length=6,
	):
		out.append(
			{
				"type": "Lead",
				"name": row.name,
				"title": row.lead_name or row.name,
				"subtitle": row.email,
				"route": f"/lead/{row.name}",
			}
		)
	for row in frappe.get_list(
		"CRM Deal",
		or_filters={"lead_name": ["like", like], "organization": ["like", like], "email": ["like", like]},
		fields=["name", "lead_name", "organization", "status"],
		limit_page_length=6,
	):
		out.append(
			{
				"type": "Deal",
				"name": row.name,
				"title": row.lead_name or row.organization or row.name,
				"subtitle": row.status,
				"route": f"/deal/{row.name}",
			}
		)
	for row in frappe.get_list(
		"Legal Matter",
		or_filters={"matter_title": ["like", like], "client_name": ["like", like], "matter_number": ["like", like]},
		fields=["name", "matter_title", "client_name"],
		limit_page_length=6,
	):
		out.append(
			{
				"type": "Matter",
				"name": row.name,
				"title": row.matter_title,
				"subtitle": row.client_name,
				"route": f"/matter/{row.name}",
			}
		)
	for row in frappe.get_list(
		"Contact",
		or_filters={"full_name": ["like", like], "email_id": ["like", like]},
		fields=["name", "full_name", "email_id"],
		limit_page_length=6,
	):
		out.append(
			{
				"type": "Contact",
				"name": row.name,
				"title": row.full_name or row.name,
				"subtitle": row.email_id,
				"route": f"/contacts?q={frappe.utils.quote(row.full_name or row.name)}",
			}
		)
	return out


@frappe.whitelist()
def quick_lead(
	first_name: str,
	last_name: str | None = None,
	email: str | None = None,
	mobile_no: str | None = None,
	practice_area: str | None = None,
	adverse_parties: str | None = None,
	source: str | None = None,
) -> str:
	"""Staff 'New intake' from the top bar."""
	_require_staff()
	doc = frappe.get_doc(
		{
			"doctype": "CRM Lead",
			"first_name": first_name,
			"last_name": last_name,
			"email": email,
			"mobile_no": mobile_no,
			"vl_practice_area": practice_area,
			"vl_adverse_parties": adverse_parties,
			"source": source if source and frappe.db.exists("CRM Lead Source", source) else None,
			"lead_owner": frappe.session.user,
		}
	).insert()
	return doc.name


@frappe.whitelist(methods=["POST"])
def update_lead(lead: str, values: str | dict) -> dict:
	"""Edit a lead's details from its page."""
	from vouchstone_legalcrm.services import leads

	_require_staff()
	if isinstance(values, str):
		values = json.loads(values or "{}")
	return leads.update(lead, values)


@frappe.whitelist(methods=["POST"])
def screen_lead(lead: str) -> dict:
	"""Ask Claude for a first read of the inquiry. Saved for staff; nothing goes to the person."""
	from vouchstone_legalcrm.services import ai

	_require_staff()
	frappe.get_doc("CRM Lead", lead).check_permission("write")
	return ai.screen_lead(lead)


@frappe.whitelist(methods=["POST"])
def rescore_lead(lead: str) -> dict:
	from vouchstone_legalcrm.services import leads

	_require_staff()
	frappe.get_doc("CRM Lead", lead).check_permission("read")
	return leads.rescore(lead)


@frappe.whitelist(methods=["POST"])
def send_email(doctype: str, name: str, subject: str, message: str) -> dict:
	from vouchstone_legalcrm.services import leads

	_require_staff()
	leads.send_email(doctype, name, subject, message)
	return {"sent": True}


def _files(doctype: str, name: str) -> list[dict]:
	return frappe.get_all(
		"File",
		filters={"attached_to_doctype": doctype, "attached_to_name": name},
		fields=["name", "file_name", "file_url", "file_size", "creation", "owner"],
		order_by="creation desc",
		limit=50,
	)


def _lead_options() -> dict:
	from vouchstone_legalcrm.services.agent import staff

	return {
		"sources": frappe.get_all("CRM Lead Source", pluck="name", order_by="name asc"),
		"statuses": frappe.get_all("CRM Lead Status", pluck="name", order_by="position asc"),
		"practice_areas": frappe.get_all("Practice Area", pluck="name", order_by="name asc"),
		"users": [{"name": u, "full_name": frappe.utils.get_fullname(u)} for u in staff()],
		"urgencies": ["Low", "Medium", "High"],
	}


@frappe.whitelist(methods=["POST"])
def attach_file(doctype: str, name: str) -> list[dict]:
	"""Attach a file (multipart field ``file``) to a lead or deal. Stored private."""
	_require_staff()
	if doctype not in ("CRM Lead", "CRM Deal"):
		frappe.throw(_("Files can be attached to a lead or a deal"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("write")
	upload = frappe.request.files.get("file")
	if not upload:
		frappe.throw(_("Choose a file"))
	filename = frappe.utils.cstr(upload.filename).replace("/", "-")[:200] or "file"
	if not filename.lower().endswith((*WAIVER_TYPES, ".txt", ".csv", ".xlsx", ".eml", ".msg", ".heic")):
		frappe.throw(_("That file type is not accepted"))
	content = upload.stream.read(MAX_WAIVER_BYTES + 1)
	if len(content) > MAX_WAIVER_BYTES:
		frappe.throw(_("Files must be under 25 MB"))
	frappe.get_doc(
		{
			"doctype": "File",
			"file_name": filename,
			"attached_to_doctype": doctype,
			"attached_to_name": name,
			"content": content,
			"is_private": 1,
		}
	).insert()
	return _files(doctype, name)


def _jurisdiction(doc) -> dict | None:
	from vouchstone_legalcrm.services.jurisdiction import for_lead

	return for_lead(doc)


@frappe.whitelist(methods=["POST"])
def build_timeline(lead: str) -> dict:
	"""Read the lead's files and build a dated fact timeline (a draft to check)."""
	from vouchstone_legalcrm.services import enrich

	_require_staff()
	return enrich.build(lead)
