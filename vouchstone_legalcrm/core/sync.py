"""Sync engine: moves canonical records between a connector and a repository.

The repository is an interface (``Repository``) so the engine can be unit tested
with an in-memory fake. ``vouchstone_legalcrm.integrations.repository.FrappeRepository``
is the real implementation.

Loop prevention has two layers:
1. Every applied record stores a hash of its canonical payload; an identical
   payload (an echo, a duplicate webhook) is skipped.
2. The Frappe layer sets a flag while applying inbound data so document hooks do
   not push those same values back out.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from vouchstone_legalcrm.core.connectors.base import BaseConnector, NotSupported
from vouchstone_legalcrm.core.mapping import payload_hash
from vouchstone_legalcrm.core.models import ExternalRecord, SyncStats, WebhookChange

MAX_PAGES_PER_RUN = 50


@dataclass
class Ref:
	doctype: str
	name: str
	payload_hash: str | None = None


class Repository(Protocol):
	def get_ref(self, entity: str, external_id: str) -> Ref | None: ...

	def apply(self, record: ExternalRecord, existing: Ref | None) -> Ref: ...

	def save_ref(self, entity: str, external_id: str, ref: Ref, payload_hash: str) -> None: ...

	def archive(self, entity: str, ref: Ref) -> None: ...


class SyncEngine:
	def __init__(self, connector: BaseConnector, repo: Repository):
		self.connector = connector
		self.repo = repo

	def apply_record(self, record: ExternalRecord) -> str:
		"""Create, update, skip or archive one record. Returns the outcome."""
		existing = self.repo.get_ref(record.entity, record.external_id)
		if record.deleted:
			if existing:
				self.repo.archive(record.entity, existing)
				return "updated"
			return "skipped"
		digest = payload_hash(record.data)
		if existing and existing.payload_hash == digest:
			return "skipped"
		ref = self.repo.apply(record, existing)
		self.repo.save_ref(record.entity, record.external_id, ref, digest)
		return "updated" if existing else "created"

	def pull_entity(
		self, entity: str, cursor: str | None, max_pages: int = MAX_PAGES_PER_RUN
	) -> tuple[SyncStats, str | None]:
		"""Pull pages until caught up (or ``max_pages``). Returns stats and the cursor to store."""
		stats = SyncStats()
		pages = 0
		while True:
			page = self.connector.pull(entity, cursor)
			pages += 1
			for record in page.records:
				self._count(stats, record)
			cursor = page.cursor if page.cursor is not None else cursor
			if not page.has_more or pages >= max_pages:
				break
		return stats, cursor

	def apply_change(self, change: WebhookChange) -> str:
		record = change.record
		if record is None:
			if change.action in ("deleted", "delete", "destroyed"):
				existing = self.repo.get_ref(change.entity, change.external_id)
				if existing:
					self.repo.archive(change.entity, existing)
					return "updated"
				return "skipped"
			try:
				record = self.connector.fetch(change.entity, change.external_id)
			except NotSupported:
				return "skipped"
			if record is None:
				return "skipped"
		return self.apply_record(record)

	def _count(self, stats: SyncStats, record: ExternalRecord) -> None:
		try:
			outcome = self.apply_record(record)
		except Exception as exc:  # one bad record must not stop the run
			stats.failed += 1
			stats.errors.append(f"{record.entity} {record.external_id}: {exc}")
			return
		if outcome == "created":
			stats.created += 1
		elif outcome == "updated":
			stats.updated += 1
		else:
			stats.skipped += 1
