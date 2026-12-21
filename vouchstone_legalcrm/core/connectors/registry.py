"""Registry of every connector Vouchstone LegalCRM ships.

Apps can add their own by listing dotted class paths in their ``hooks.py``
under ``vouchstone_legalcrm_connectors``; the Frappe layer merges those in.
"""

from __future__ import annotations

import importlib

from vouchstone_legalcrm.core.connectors.base import BaseConnector
from vouchstone_legalcrm.core.connectors.box import BoxConnector
from vouchstone_legalcrm.core.connectors.clio import ClioConnector
from vouchstone_legalcrm.core.connectors.courtlistener import CourtListenerConnector
from vouchstone_legalcrm.core.connectors.docusign import DocusignConnector
from vouchstone_legalcrm.core.connectors.dropbox import DropboxConnector
from vouchstone_legalcrm.core.connectors.esign import (
	DocusealConnector,
	IroncladConnector,
	JuroConnector,
	SignNowConnector,
)
from vouchstone_legalcrm.core.connectors.links import LINK_SPECS, make_link_connector
from vouchstone_legalcrm.core.connectors.practice import FilevineConnector, LawVuConnector, MyCaseConnector

TIER1: tuple[type[BaseConnector], ...] = (
	ClioConnector,
	MyCaseConnector,
	FilevineConnector,
	LawVuConnector,
	DocusignConnector,
	SignNowConnector,
	DocusealConnector,
	IroncladConnector,
	JuroConnector,
	BoxConnector,
	DropboxConnector,
	CourtListenerConnector,
)

_REGISTRY: dict[str, type[BaseConnector]] = {cls.key: cls for cls in TIER1}
for _spec in LINK_SPECS:
	_REGISTRY[_spec.key] = make_link_connector(_spec)


def register(cls: type[BaseConnector]) -> None:
	if not cls.key:
		raise ValueError("Connector classes need a key")
	_REGISTRY[cls.key] = cls


def register_path(path: str) -> None:
	module_name, _, class_name = path.rpartition(".")
	register(getattr(importlib.import_module(module_name), class_name))


def get(key: str) -> type[BaseConnector]:
	try:
		return _REGISTRY[key]
	except KeyError as exc:
		raise KeyError(f"Unknown connector '{key}'") from exc


CATEGORY_ORDER = [
	"Matters and discovery",
	"Contracts",
	"Documents and deals",
	"Research",
	"Legal AI",
	"Expertise and services",
]


def _category_rank(category: str) -> int:
	return CATEGORY_ORDER.index(category) if category in CATEGORY_ORDER else len(CATEGORY_ORDER)


def all_connectors() -> list[type[BaseConnector]]:
	return sorted(_REGISTRY.values(), key=lambda c: (c.tier, _category_rank(c.category), c.name.lower()))
