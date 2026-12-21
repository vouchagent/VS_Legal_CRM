"""Client portal API. Clients only ever see matters listed on their Portal Client record."""

from __future__ import annotations

import frappe
from frappe import _

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


def _client_matters() -> list[str]:
	user = frappe.session.user
	if user == "Guest" or not frappe.db.exists("Portal Client", user):
		raise frappe.PermissionError(_("Sign in to see your matters"))
	return frappe.get_all(
		"Portal Client Matter", filters={"parent": user, "parenttype": "Portal Client"}, pluck="matter"
	)


def _check(matter: str) -> None:
	if matter not in _client_matters():
		raise frappe.PermissionError(_("You do not have access to this matter"))


@frappe.whitelist()
def my_matters() -> list[dict]:
	names = _client_matters()
	if not names:
		return []
	return frappe.get_all(
		"Legal Matter",
		filters={"name": ["in", names]},
		fields=["name", "matter_title", "status", "practice_area", "open_date"],
		ignore_permissions=True,
	)


@frappe.whitelist()
def matter(matter: str) -> dict:
	_check(matter)
	doc = frappe.db.get_value(
		"Legal Matter",
		matter,
		["name", "matter_title", "status", "practice_area", "open_date", "responsible_attorney"],
		as_dict=True,
	)
	doc["attorney_name"] = frappe.utils.get_fullname(doc.responsible_attorney) if doc.responsible_attorney else None
	return {
		"matter": doc,
		"documents": frappe.get_all(
			"Matter Document",
			filters={"matter": matter},
			fields=["file_name", "url", "modified_on"],
			ignore_permissions=True,
			order_by="modified_on desc",
		),
		"deadlines": frappe.get_all(
			"Legal Deadline",
			filters={"matter": matter, "deadline_type": ["in", ["Court", "Contract"]], "status": "Open"},
			fields=["title", "due_date"],
			ignore_permissions=True,
			order_by="due_date asc",
		),
		"messages": frappe.get_all(
			"Portal Message",
			filters={"matter": matter},
			fields=["message", "from_client", "creation", "sender"],
			ignore_permissions=True,
			order_by="creation asc",
		),
		"signatures": frappe.get_all(
			"Engagement Letter",
			filters={
				"deal": frappe.db.get_value("Legal Matter", matter, "deal") or "",
				"status": ["in", ["Sent", "Viewed"]],
			},
			fields=["name", "status", "external_url"],
			ignore_permissions=True,
		),
	}


@frappe.whitelist(methods=["POST"])
def post_message(matter: str, message: str) -> str:
	_check(matter)
	message = (message or "").strip()
	if not message:
		frappe.throw(_("Write a message first"))
	doc = frappe.get_doc(
		{
			"doctype": "Portal Message",
			"matter": matter,
			"sender": frappe.session.user,
			"from_client": 1,
			"message": message[:5000],
		}
	)
	doc.insert(ignore_permissions=True)
	attorney = frappe.db.get_value("Legal Matter", matter, "responsible_attorney")
	if attorney:
		frappe.sendmail(
			recipients=[attorney],
			subject=_("New client message on {0}").format(matter),
			message=frappe.utils.escape_html(message[:2000]),
			reference_doctype="Legal Matter",
			reference_name=matter,
		)
	return doc.name


@frappe.whitelist(methods=["POST"])
def upload(matter: str) -> dict:
	"""Upload one file (multipart field ``file``) into the matter's document folder."""
	_check(matter)
	files = frappe.request.files
	if "file" not in files:
		frappe.throw(_("Choose a file"))
	f = files["file"]
	content = f.stream.read(MAX_UPLOAD_BYTES + 1)
	if len(content) > MAX_UPLOAD_BYTES:
		frappe.throw(_("Files must be under 25 MB"))
	filename = frappe.utils.cstr(f.filename).replace("/", "-")[:200] or "upload"
	from vouchstone_legalcrm.services.documents import upload_to_matter

	external_id = upload_to_matter(matter, filename, content)
	if not external_id:
		# No document system connected: keep it as a private attachment on the matter.
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": filename,
				"attached_to_doctype": "Legal Matter",
				"attached_to_name": matter,
				"content": content,
				"is_private": 1,
			}
		).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Portal Message",
			"matter": matter,
			"sender": frappe.session.user,
			"from_client": 1,
			"message": _("Uploaded {0}").format(filename),
		}
	).insert(ignore_permissions=True)
	return {"uploaded": filename}
