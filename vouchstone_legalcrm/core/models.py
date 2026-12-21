"""Canonical data shapes shared by connectors and the sync engine.

Connectors translate vendor payloads to and from these shapes. The Frappe
layer only ever sees canonical dicts, never vendor JSON.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ENTITY_MATTER = "matter"
ENTITY_CONTACT = "contact"
ENTITY_DOCUMENT = "document"
ENTITY_DEADLINE = "deadline"
ENTITY_DOCKET_ENTRY = "docket_entry"
ENTITY_ENVELOPE = "envelope"


@dataclass
class ExternalRecord:
	"""One record pulled from an external system, already canonicalized."""

	entity: str
	external_id: str
	data: dict[str, Any]
	updated_at: str | None = None
	deleted: bool = False
	raw: dict[str, Any] | None = None


@dataclass
class PullPage:
	records: list[ExternalRecord]
	cursor: str | None = None  # resume token for the next page or next run
	has_more: bool = False


@dataclass
class WebhookChange:
	"""What a webhook told us changed. The engine re-fetches when ``record`` is None."""

	entity: str
	external_id: str
	action: str = "updated"  # created | updated | deleted | completed | ...
	record: ExternalRecord | None = None
	meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class WebhookResponse:
	"""A reply the receiver must send instead of the default 200 (handshakes)."""

	status: int = 200
	body: str = ""
	headers: dict[str, str] = field(default_factory=dict)
	content_type: str = "text/plain"


@dataclass
class SignatureRequest:
	pdf: bytes
	filename: str
	signer_name: str
	signer_email: str
	subject: str
	message: str = ""
	callback_url: str | None = None
	reference: str | None = None  # our Engagement Letter name


@dataclass
class SignatureStatus:
	envelope_id: str
	status: str  # Sent | Viewed | Signed | Declined | Voided
	signed_at: str | None = None


@dataclass
class FolderRef:
	folder_id: str
	url: str | None = None
	path: str | None = None


@dataclass
class SyncStats:
	created: int = 0
	updated: int = 0
	skipped: int = 0
	failed: int = 0
	errors: list[str] = field(default_factory=list)

	def merge(self, other: SyncStats) -> None:
		self.created += other.created
		self.updated += other.updated
		self.skipped += other.skipped
		self.failed += other.failed
		self.errors.extend(other.errors)
