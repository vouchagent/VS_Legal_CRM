"""Vouchstone LegalCRM MCP server.

Exposes a running Vouchstone LegalCRM site to MCP clients (Claude Desktop, Claude Code and
others) through the site's REST API, using a Frappe API key. Every call runs as
that user, so Frappe permissions and ethical walls apply unchanged.

Environment:
  VOUCHSTONE_LEGALCRM_URL         e.g. http://legalcrm.localhost:8000
  VOUCHSTONE_LEGALCRM_API_KEY     from User > API Access > Generate Keys
  VOUCHSTONE_LEGALCRM_API_SECRET
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

mcp = MCPServer(
	"vouchstone_legalcrm",
	instructions="Read and update a Vouchstone LegalCRM legal CRM. Conflict sign-off, engagement letters and client messages stay with a person in Vouchstone LegalCRM.",
)


def _client() -> httpx.Client:
	url = os.environ.get("VOUCHSTONE_LEGALCRM_URL", "http://legalcrm.localhost:8000").rstrip("/")
	key, secret = os.environ.get("VOUCHSTONE_LEGALCRM_API_KEY"), os.environ.get("VOUCHSTONE_LEGALCRM_API_SECRET")
	if not key or not secret:
		raise RuntimeError("Set VOUCHSTONE_LEGALCRM_API_KEY and VOUCHSTONE_LEGALCRM_API_SECRET")
	return httpx.Client(
		base_url=url, headers={"Authorization": f"token {key}:{secret}", "Accept": "application/json"}, timeout=30
	)


def _call(method: str, params: dict[str, Any] | None = None, post: bool = False) -> Any:
	with _client() as c:
		path = f"/api/method/{method}"
		resp = (
			c.post(path, json=params or {})
			if post
			else c.get(path, params={k: v for k, v in (params or {}).items() if v is not None})
		)
		if resp.status_code >= 400:
			raise RuntimeError(f"Vouchstone LegalCRM returned {resp.status_code}: {resp.text[:500]}")
		return resp.json().get("message")


W = "vouchstone_legalcrm.api.workspace."


@mcp.tool()
def search(query: str) -> list[dict]:
	"""Find leads, deals, matters and contacts by name, email, company or matter number."""
	return _call(W + "search", {"q": query})


@mcp.tool()
def lead_inbox(search: str | None = None, limit: int = 25) -> list[dict]:
	"""Open inquiries, newest first, with practice area, conflict status and fit score."""
	return _call(W + "inbox", {"search": search, "limit": limit})


@mcp.tool()
def get_lead(lead: str) -> dict:
	"""A lead with its intake answers, conflict check, consultations and activity."""
	return _call(W + "lead_record", {"lead": lead})


@mcp.tool()
def get_deal(deal: str) -> dict:
	"""A deal with its conflict check, engagement letter and activity."""
	return _call(W + "deal_record", {"deal": deal})


@mcp.tool()
def intake_pipeline(practice_area: str | None = None) -> dict:
	"""Deals grouped by stage."""
	return _call(W + "pipeline", {"practice_area": practice_area})


@mcp.tool()
def run_conflict_check(record_type: str, record: str) -> dict:
	"""Run (or refresh) a conflict check. record_type is 'CRM Lead' or 'CRM Deal'. Does not sign it off."""
	return _call(W + "run_conflict_check", {"reference_doctype": record_type, "reference_name": record}, post=True)


@mcp.tool()
def conflict_queue() -> list[dict]:
	"""Conflict checks waiting for a lawyer's review."""
	return _call(W + "conflict_queue")


@mcp.tool()
def list_matters(search: str | None = None, status: str | None = "Open") -> list[dict]:
	"""Matters the user can see (ethical walls apply)."""
	return _call(W + "matters", {"search": search, "status": status})


@mcp.tool()
def get_matter(matter: str) -> dict:
	"""Matter 360: parties, documents, deadlines, docket entries, engagement and client messages."""
	return _call(W + "matter_360", {"matter": matter})


@mcp.tool()
def add_deadline(matter: str, title: str, due_date: str, deadline_type: str = "Internal") -> str:
	"""Add a deadline (YYYY-MM-DD) to a matter. Types: Court, Contract, Statute, Internal."""
	return _call(
		W + "add_deadline",
		{"matter": matter, "title": title, "due_date": due_date, "deadline_type": deadline_type},
		post=True,
	)


@mcp.tool()
def add_note(record_type: str, record: str, note: str) -> None:
	"""Add a note to a lead ('CRM Lead') or deal ('CRM Deal')."""
	return _call(W + "add_note", {"doctype": record_type, "name": record, "content": note}, post=True)


@mcp.tool()
def intake_metrics(days: int = 90) -> dict:
	"""Funnel, sources, speed to lead, consult show rate, conflict turnaround and upcoming deadlines."""
	return _call("vouchstone_legalcrm.api.dashboard.metrics", {"days": days})


def main() -> None:
	mcp.run()


if __name__ == "__main__":
	main()
