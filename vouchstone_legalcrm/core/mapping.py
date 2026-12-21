"""Field mapping, field ownership and change detection."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

OWNER_CRM = "CRM"
OWNER_SOURCE = "Source"


@dataclass(frozen=True)
class FieldRule:
	crm_field: str
	canonical_key: str
	owner: str = OWNER_SOURCE
	transform: str = "none"  # none | lower | upper | date | datetime | bool | str | int


def get_path(data: dict[str, Any], path: str) -> Any:
	"""Read ``a.b.0.c`` style paths from nested dicts and lists."""
	current: Any = data
	for part in path.split("."):
		if current is None:
			return None
		if isinstance(current, list):
			try:
				current = current[int(part)]
			except (ValueError, IndexError):
				return None
		elif isinstance(current, dict):
			current = current.get(part)
		else:
			return None
	return current


def apply_transform(value: Any, transform: str) -> Any:
	if value is None:
		return None
	if transform == "lower":
		return str(value).lower()
	if transform == "upper":
		return str(value).upper()
	if transform == "str":
		return str(value)
	if transform == "int":
		try:
			return int(value)
		except (TypeError, ValueError):
			return None
	if transform == "bool":
		if isinstance(value, str):
			return value.strip().lower() in ("1", "true", "yes", "y")
		return bool(value)
	if transform == "date":
		return str(value)[:10]
	if transform == "datetime":
		text = str(value).replace("T", " ")
		return text[:19]
	return value


def inbound_values(canonical: dict[str, Any], rules: Iterable[FieldRule]) -> dict[str, Any]:
	"""Values the source system may write into the CRM (source-owned fields only)."""
	out: dict[str, Any] = {}
	for rule in rules:
		if rule.owner != OWNER_SOURCE:
			continue
		value = get_path(canonical, rule.canonical_key)
		if value is not None:
			out[rule.crm_field] = apply_transform(value, rule.transform)
	return out


def outbound_values(doc: dict[str, Any], rules: Iterable[FieldRule]) -> dict[str, Any]:
	"""Canonical values the CRM may push to the source (CRM-owned fields only)."""
	out: dict[str, Any] = {}
	for rule in rules:
		if rule.owner != OWNER_CRM:
			continue
		value = doc.get(rule.crm_field)
		if value is not None:
			out[rule.canonical_key] = value
	return out


def _default(o: Any) -> Any:
	if isinstance(o, datetime | date):
		return o.isoformat()
	return str(o)


def payload_hash(data: dict[str, Any]) -> str:
	"""Stable hash of a payload, used to drop echoes of our own writes."""
	encoded = json.dumps(data, sort_keys=True, default=_default, separators=(",", ":"))
	return hashlib.sha256(encoded.encode()).hexdigest()


# Default rules per entity. A firm can override them with Sync Mapping records.
DEFAULT_RULES: dict[str, list[FieldRule]] = {
	"matter": [
		FieldRule("matter_title", "title"),
		FieldRule("status", "status"),
		FieldRule("open_date", "open_date", transform="date"),
		FieldRule("close_date", "close_date", transform="date"),
		FieldRule("external_url", "external_url"),
		FieldRule("matter_number", "number"),
		FieldRule("description", "description", owner=OWNER_CRM),
	],
	"contact": [
		FieldRule("first_name", "first_name"),
		FieldRule("last_name", "last_name"),
		FieldRule("email_id", "email", transform="lower"),
		FieldRule("mobile_no", "phone"),
		FieldRule("company_name", "organization"),
	],
}
