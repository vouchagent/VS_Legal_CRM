"""Fact timeline: read the files on a lead and lay out what happened, in date order.

With AI assist on, Claude reads the text and returns dated events, parties and amounts. Without
it, dated sentences are pulled out by rule (``core/timeline.py``). Either way it is a draft for a
person to check against the documents (rule 10), and every event names the file it came from.
"""

from __future__ import annotations

import io
import json

import frappe
from frappe import _
from frappe.utils import cint, now

from vouchstone_legalcrm.core import timeline
from vouchstone_legalcrm.services import ai

TEXT_TYPES = (".txt", ".eml", ".csv", ".md")
MAX_FILE_CHARS = 60000
MAX_TOTAL_CHARS = 150000
SYSTEM = (
	"You prepare a factual timeline for a law firm's intake team from documents a prospective client sent. "
	"Use only what the documents say. Do not give legal advice or conclusions. Reply with JSON only: "
	'{"timeline": [{"date": "YYYY-MM-DD", "event": "one plain sentence", "source": "file name"}], '
	'"parties": [{"name": "", "role": ""}], "amounts": [{"amount": "", "what": ""}], '
	'"questions": ["things an attorney should ask because the documents leave them unclear"]}. '
	"Use the first of the month when only a month is known. At most 40 events, oldest first."
)


def text_of(file) -> str:
	"""Plain text from a PDF or text file; empty for anything else (scans, images, Word)."""
	name = (file.file_name or "").lower()
	try:
		content = file.get_content()
	except Exception:
		return ""
	if name.endswith(".pdf"):
		try:
			from pypdf import PdfReader

			data = content if isinstance(content, bytes) else content.encode()
			return "\n".join((page.extract_text() or "") for page in PdfReader(io.BytesIO(data)).pages[:80])[
				:MAX_FILE_CHARS
			]
		except Exception:
			return ""
	if name.endswith(TEXT_TYPES):
		return (content.decode("utf-8", "replace") if isinstance(content, bytes) else content)[:MAX_FILE_CHARS]
	return ""


def build(lead: str) -> dict:
	doc = frappe.get_doc("CRM Lead", lead)
	doc.check_permission("write")
	texts, skipped = [], []
	for row in frappe.get_all(
		"File", filters={"attached_to_doctype": "CRM Lead", "attached_to_name": lead}, pluck="name", limit=25
	):
		file = frappe.get_doc("File", row)
		text = text_of(file).strip()
		(texts if text else skipped).append((file.file_name, text))
	if doc.get("vl_intake_summary"):
		texts.append((_("Intake summary"), doc.vl_intake_summary))
	if not texts:
		frappe.throw(_("Add a PDF or text file first. Scanned images and Word files cannot be read yet."))
	settings = frappe.get_cached_doc("Vouchstone LegalCRM Settings")
	result, method = None, "Rules"
	if cint(settings.ai_enabled) and settings.get_password("anthropic_api_key", raise_exception=False):
		budget, parts = MAX_TOTAL_CHARS, []
		for name, text in texts:
			parts.append(f"=== {name} ===\n{text[:budget]}")
			budget -= len(text)
			if budget <= 0:
				break
		reply = ai.parse_json_reply(ai.complete(SYSTEM, "\n\n".join(parts), max_tokens=4000))
		if isinstance(reply.get("timeline"), list):
			result, method = reply, "Claude"
	if result is None:
		events, amounts = [], []
		for name, text in texts:
			events += timeline.extract(text, name)
			amounts += [{"amount": a, "what": name} for a in timeline.amounts(text)]
		result = {
			"timeline": sorted(events, key=lambda e: e["date"])[:60],
			"parties": [],
			"amounts": amounts[:20],
			"questions": [],
		}
	clean = {
		"timeline": [
			{
				"date": str(e.get("date", ""))[:10],
				"event": str(e.get("event", ""))[:500],
				"source": str(e.get("source", ""))[:140],
			}
			for e in result.get("timeline", [])[:60]
			if isinstance(e, dict) and e.get("event")
		],
		"parties": [
			{"name": str(p.get("name", ""))[:140], "role": str(p.get("role", ""))[:140]}
			for p in result.get("parties", [])[:30]
			if isinstance(p, dict) and p.get("name")
		],
		"amounts": [
			{"amount": str(a.get("amount", ""))[:40], "what": str(a.get("what", ""))[:200]}
			for a in result.get("amounts", [])[:30]
			if isinstance(a, dict) and a.get("amount")
		],
		"questions": [str(q)[:300] for q in result.get("questions", [])[:12]],
		"method": method,
		"built_on": now(),
		"files": [name for name, _text in texts],
		"skipped": [name for name, _text in skipped],
	}
	frappe.db.set_value("CRM Lead", lead, "vl_fact_timeline", json.dumps(clean), update_modified=False)
	return clean
