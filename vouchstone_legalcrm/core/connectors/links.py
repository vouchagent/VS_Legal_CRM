"""Tier 2 and deep-link connectors.

These tools work *on* a matter rather than feed the CRM, or their APIs are
available only through enterprise agreements. Vouchstone LegalCRM integrates them as a
link from the matter page: each has a URL template that the firm can override
in the Connector Account (for example the firm's own NetDocuments or iManage
host). ``{matter}``, ``{matter_number}``, ``{client}`` and ``{query}`` are
replaced with URL-encoded values.
"""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from typing import Any

from vouchstone_legalcrm.core.connectors.base import AUTH_NONE, CAP_LINK, BaseConnector


@dataclass(frozen=True)
class LinkSpec:
	key: str
	name: str
	category: str
	tier: int
	url_template: str
	docs_url: str = ""
	summary: str = ""


LINK_SPECS: tuple[LinkSpec, ...] = (
	# Widely used tools only. Defaults point at each vendor's public site; firms set
	# ``url_template`` on the Connector Account to their own tenant or a deep-link pattern, for
	# example ``https://acme.relativity.one/Relativity/`` or a search URL with ``{query}``.
	LinkSpec(
		"netdocuments",
		"NetDocuments",
		"Documents and deals",
		2,
		"https://www.netdocuments.com/",
		summary="Cloud document management built for law firms.",
	),
	LinkSpec(
		"imanage",
		"iManage",
		"Documents and deals",
		2,
		"https://imanage.com/",
		summary="Document and email management used by large and mid-size firms.",
	),
	LinkSpec(
		"egnyte",
		"Egnyte",
		"Documents and deals",
		2,
		"https://www.egnyte.com/",
		summary="Secure file sharing with governance and access controls.",
	),
	LinkSpec(
		"docsend",
		"DocSend",
		"Documents and deals",
		2,
		"https://www.docsend.com/",
		summary="Share documents by link and see who viewed each page.",
	),
	LinkSpec(
		"everlaw",
		"Everlaw",
		"Matters and discovery",
		2,
		"https://www.everlaw.com/",
		summary="Cloud e-discovery and litigation review platform.",
	),
	LinkSpec(
		"relativity",
		"Relativity",
		"Matters and discovery",
		2,
		"https://www.relativity.com/",
		summary="E-discovery platform for document review and productions.",
	),
	LinkSpec(
		"westlaw",
		"Westlaw",
		"Research",
		2,
		"https://www.westlaw.com/",
		summary="Thomson Reuters legal research: cases, statutes and KeyCite.",
	),
	LinkSpec(
		"lexis",
		"Lexis+",
		"Research",
		2,
		"https://plus.lexis.com/",
		summary="LexisNexis legal research: cases, statutes and Shepard's.",
	),
	LinkSpec(
		"bloomberg_law",
		"Bloomberg Law",
		"Research",
		2,
		"https://www.bloomberglaw.com/",
		summary="Legal research, dockets and news in one subscription.",
	),
	LinkSpec(
		"cocounsel",
		"CoCounsel Legal",
		"Legal AI",
		3,
		"https://www.thomsonreuters.com/en/cocounsel",
		summary="Thomson Reuters AI assistant for research, review and drafting.",
	),
	LinkSpec(
		"harvey",
		"Harvey",
		"Legal AI",
		3,
		"https://www.harvey.ai/",
		summary="AI platform for legal research, drafting and document analysis.",
	),
	LinkSpec(
		"legalzoom",
		"LegalZoom",
		"Expertise and services",
		3,
		"https://www.legalzoom.com/",
		summary="Online legal services and business formation; a common referral source.",
	),
)


def render_link(template: str, values: dict[str, Any], extra: dict[str, Any] | None = None) -> str:
	merged = {**(extra or {}), **{k: v for k, v in values.items() if v is not None}}
	out = template
	for key, value in merged.items():
		out = out.replace("{" + key + "}", urllib.parse.quote(str(value), safe=""))
	# Drop any placeholder we could not fill rather than leaving braces in a URL.
	while "{" in out and "}" in out:
		start = out.index("{")
		end = out.index("}", start)
		out = out[:start] + out[end + 1 :]
	return out


def make_link_connector(spec: LinkSpec) -> type[BaseConnector]:
	class _Link(BaseConnector):
		key = spec.key
		name = spec.name
		category = spec.category
		tier = spec.tier
		auth_type = AUTH_NONE
		docs_url = spec.docs_url
		summary = spec.summary
		capabilities = frozenset({CAP_LINK})
		url_template = spec.url_template

		def api_base(self) -> str:
			return self.config.base_url or "https://example.invalid"

		def test_connection(self) -> dict[str, Any]:
			return {"account": self.name, "mode": "link"}

		def matter_link(self, values: dict[str, Any]) -> str | None:
			template = self.option("url_template") or self.url_template
			return render_link(template, values, self.config.extra) if template else None

	_Link.__name__ = f"{spec.name.replace(' ', '')}LinkConnector"
	return _Link
