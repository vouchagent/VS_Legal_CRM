"""Run pulls, process webhook events and push CRM changes for every connector."""

from __future__ import annotations

import json
import traceback

import frappe
from frappe.utils import add_to_date, now_datetime

from vouchstone_legalcrm.core.connectors.base import CAP_CONTACTS, CAP_MATTERS, CAP_PUSH, NotSupported
from vouchstone_legalcrm.core.mapping import outbound_values, payload_hash
from vouchstone_legalcrm.core.models import (
	ENTITY_CONTACT,
	ENTITY_DOCKET_ENTRY,
	ENTITY_DOCUMENT,
	ENTITY_ENVELOPE,
	ENTITY_MATTER,
	SyncStats,
	WebhookChange,
)
from vouchstone_legalcrm.core.retry import next_attempt
from vouchstone_legalcrm.core.sync import SyncEngine
from vouchstone_legalcrm.integrations import accounts
from vouchstone_legalcrm.integrations.repository import (
	FrappeRepository,
	external_id_for,
	find_ref,
	rules_for,
	upsert_ref,
)
from vouchstone_legalcrm.jobs import commit, enqueue, rollback, savepoint


def _log(account: str, direction: str, entity: str, stats: SyncStats, started, status: str | None = None) -> None:
	status = status or (
		"Failed"
		if stats.failed and not (stats.created or stats.updated)
		else ("Partial" if stats.failed else "Success")
	)
	frappe.get_doc(
		{
			"doctype": "Sync Log",
			"account": account,
			"direction": direction,
			"entity": entity,
			"status": status,
			"started_at": started,
			"finished_at": now_datetime(),
			"created_count": stats.created,
			"updated_count": stats.updated,
			"skipped_count": stats.skipped,
			"failed_count": stats.failed,
			"error_log": "\n".join(stats.errors[:200]),
		}
	).insert(ignore_permissions=True)


def run_pull(account: str, entity: str | None = None) -> dict:
	"""Pull every syncable entity (or one) for an account. Safe to run repeatedly."""
	doc = frappe.get_doc("Connector Account", account)
	connector = accounts.get_connector(doc)
	if not (connector.has(CAP_MATTERS) or connector.has(CAP_CONTACTS)):
		return {"skipped": "connector does not sync records"}
	engine = SyncEngine(connector, FrappeRepository(account, doc.connector))
	cursors = accounts.get_cursors(account)
	summary = {}
	for ent in [entity] if entity else list(connector.entities):
		started = now_datetime()
		savepoint()
		try:
			stats, cursor = engine.pull_entity(ent, cursors.get(ent))
			accounts.save_cursor(account, ent, cursor)
			_log(account, "Pull", ent, stats, started)
			summary[ent] = {
				"created": stats.created,
				"updated": stats.updated,
				"skipped": stats.skipped,
				"failed": stats.failed,
			}
		except Exception as exc:
			rollback()
			stats = SyncStats(failed=1, errors=[traceback.format_exc()])
			_log(account, "Pull", ent, stats, started, status="Failed")
			accounts.set_status(account, "Error", str(exc))
			commit()
			raise
		commit()
	frappe.db.set_value(
		"Connector Account",
		account,
		{"last_sync": now_datetime(), "status": "Connected", "last_error": ""},
		update_modified=False,
	)
	return summary


def enqueue_pull(account: str, entity: str | None = None) -> None:
	enqueue(
		"vouchstone_legalcrm.services.sync.run_pull",
		queue="long",
		timeout=3600,
		job_id=f"vouchstone-legalcrm-pull-{account}-{entity or 'all'}",
		account=account,
		entity=entity,
	)


# ----------------------------------------------------------------- webhooks
def store_event(account: str, event_type: str, headers: dict, body: bytes, idempotency_key: str) -> str | None:
	if frappe.db.exists("Webhook Event", {"idempotency_key": idempotency_key}):
		return None
	doc = frappe.get_doc(
		{
			"doctype": "Webhook Event",
			"account": account,
			"event_type": event_type[:140],
			"status": "Queued",
			"idempotency_key": idempotency_key,
			"received_at": now_datetime(),
			"headers": json.dumps({k: v for k, v in headers.items() if k.lower() not in ("authorization", "cookie")}),
			"payload": body.decode("utf-8", errors="replace"),
		}
	).insert(ignore_permissions=True)
	return doc.name


def process_event(event_name: str) -> str:
	event = frappe.get_doc("Webhook Event", event_name)
	if event.status in ("Processed", "Ignored", "Dead"):
		return event.status
	savepoint()
	try:
		connector = accounts.get_connector(event.account)
		headers = json.loads(event.headers or "{}")
		changes = connector.parse_webhook({k.lower(): v for k, v in headers.items()}, (event.payload or "").encode())
		if not changes:
			event.db_set({"status": "Ignored", "attempts": event.attempts + 1})
			return "Ignored"
		for change in changes:
			route_change(event.account, connector, change)
		event.db_set({"status": "Processed", "attempts": event.attempts + 1, "error": ""})
		commit()
		return "Processed"
	except Exception:
		error = traceback.format_exc()
		rollback()
		frappe.log_error(f"Vouchstone LegalCRM: webhook event {event_name} failed", error)
		attempts = (event.attempts or 0) + 1
		retry_at = next_attempt(attempts, now_datetime())
		frappe.db.set_value(
			"Webhook Event",
			event.name,
			{
				"status": "Failed" if retry_at else "Dead",
				"attempts": attempts,
				"next_attempt_at": retry_at,
				"error": error[-2000:],
			},
		)
		commit()
		return "Failed" if retry_at else "Dead"


def route_change(account: str, connector, change: WebhookChange) -> None:
	if change.entity in (ENTITY_MATTER, ENTITY_CONTACT):
		doc = frappe.get_cached_doc("Connector Account", account)
		SyncEngine(connector, FrappeRepository(account, doc.connector)).apply_change(change)
	elif change.entity == ENTITY_ENVELOPE:
		from vouchstone_legalcrm.services.engagement import apply_signature_update

		apply_signature_update(account, change.external_id, change.meta.get("status"))
	elif change.entity == ENTITY_DOCUMENT:
		from vouchstone_legalcrm.services.documents import handle_document_change

		handle_document_change(account, change)
	elif change.entity == ENTITY_DOCKET_ENTRY:
		from vouchstone_legalcrm.services.court import save_docket_entry

		if change.record:
			save_docket_entry(account, change.record)


def enqueue_event(event_name: str) -> None:
	enqueue(
		"vouchstone_legalcrm.services.sync.process_event",
		queue="short",
		job_id=f"vouchstone-legalcrm-event-{event_name}",
		after_commit=True,
		event_name=event_name,
	)


def process_due_events() -> int:
	due = frappe.get_all(
		"Webhook Event",
		filters=[["status", "in", ["Queued", "Failed"]], ["next_attempt_at", "<=", now_datetime()]],
		pluck="name",
		limit=200,
	)
	stale_queued = frappe.get_all(
		"Webhook Event",
		filters=[
			["status", "=", "Queued"],
			["next_attempt_at", "is", "not set"],
			["received_at", "<", add_to_date(now_datetime(), minutes=-2)],
		],
		pluck="name",
		limit=200,
	)
	for name in {*due, *stale_queued}:
		process_event(name)
	return len(due) + len(stale_queued)


# ----------------------------------------------------------------- push
def push_matter(matter_name: str) -> str | None:
	"""Push CRM-owned matter fields to its source system. Returns the external ID."""
	matter = frappe.get_doc("Legal Matter", matter_name)
	if not matter.source_account:
		return None
	connector = accounts.get_connector(matter.source_account)
	if not connector.has(CAP_PUSH):
		return None
	key = frappe.db.get_value("Connector Account", matter.source_account, "connector")
	values = outbound_values(matter.as_dict(), rules_for(key, ENTITY_MATTER))
	values.setdefault("title", matter.matter_title)
	if not matter.external_id:
		values["title"] = matter.matter_title
		values["status"] = matter.status
		values["client_external_id"] = ensure_client_external_id(matter, connector)
	external_id = connector.push(ENTITY_MATTER, values, matter.external_id or None)
	if not matter.external_id:
		matter.db_set({"external_id": external_id, "external_url": connector.link_for(ENTITY_MATTER, external_id)})
	try:
		record = connector.fetch(ENTITY_MATTER, external_id)
	except Exception:  # the push succeeded; a failed read-back only loses echo suppression
		record = None
	digest = payload_hash(record.data) if record else None
	upsert_ref(matter.source_account, ENTITY_MATTER, external_id, "Legal Matter", matter.name, digest)
	return external_id


def ensure_client_external_id(matter, connector) -> str | None:
	account = matter.source_account
	if matter.client_contact:
		existing = external_id_for(account, "Contact", matter.client_contact, ENTITY_CONTACT)
		if existing:
			return existing
		contact = frappe.get_doc("Contact", matter.client_contact)
		data = {
			"first_name": contact.first_name,
			"last_name": contact.last_name,
			"email": contact.email_id,
			"phone": contact.mobile_no or contact.phone,
			"organization": contact.company_name,
		}
		ext = connector.push(ENTITY_CONTACT, data)
		upsert_ref(account, ENTITY_CONTACT, ext, "Contact", contact.name, None)
		return ext
	if matter.client_organization:
		existing = external_id_for(account, "CRM Organization", matter.client_organization, ENTITY_CONTACT)
		if existing:
			return existing
		ext = connector.push(
			ENTITY_CONTACT,
			{"is_company": True, "organization": matter.client_organization, "full_name": matter.client_organization},
		)
		upsert_ref(account, ENTITY_CONTACT, ext, "CRM Organization", matter.client_organization, None)
		return ext
	return None


def push_contact(contact_name: str) -> None:
	refs = frappe.get_all(
		"External Reference",
		filters={"reference_doctype": "Contact", "reference_name": contact_name, "entity": ENTITY_CONTACT},
		fields=["account", "external_id"],
	)
	if not refs:
		return
	contact = frappe.get_doc("Contact", contact_name)
	data = {
		"first_name": contact.first_name,
		"last_name": contact.last_name,
		"email": contact.email_id,
		"phone": contact.mobile_no or contact.phone,
	}
	for ref in refs:
		connector = accounts.get_connector(ref.account)
		if connector.has(CAP_PUSH):
			try:
				connector.push(ENTITY_CONTACT, data, ref.external_id)
			except NotSupported:
				continue


def ref_exists(account: str, entity: str, external_id: str) -> bool:
	return bool(find_ref(account, entity, external_id))
