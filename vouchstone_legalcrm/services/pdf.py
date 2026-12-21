"""PDF work, done with Emboss (https://github.com/vouchagent/Emboss, PyPI ``emboss-pdf``).

Emboss typesets the document natively (no browser), tags it for accessibility, embeds its own
source so it can be reproduced, and adds signatures as append-only revisions: the bytes that
were signed stay a byte-exact prefix of the file.

What the seal proves: the firm's site produced this exact file at signing time. It is made with
a certificate the site generates for itself, so PDF readers show it as "signed by an unknown
signer". The evidence that a *person* signed is the audit record (name typed, consent, time, IP
address) printed on the certificate page and stored on the record. Use a vendor e-signature
connector when a matter needs identity-verified or qualified signatures.
"""

from __future__ import annotations

import datetime
import hashlib
import os
import re

import frappe
from frappe import _

SEAL_DIR = "vouchstone_legalcrm_seal"


def sha256(data: bytes | str) -> str:
	return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def render_html(body: str, title: str) -> bytes:
	"""Typeset a document body (the editor's HTML) as a tagged, self-describing PDF."""
	from emboss import Document

	html = f'<html lang="en-US"><head><title>{frappe.utils.escape_html(title)}</title></head><body>{body}</body></html>'
	return Document.from_html(html).render(embed_spec=True)


def redacted(body: str, title: str, patterns: list[str]) -> tuple[bytes, list[dict]]:
	"""A copy with every block matching a pattern replaced before typesetting, so the text is not
	in the file at all (not a black box over it). Redaction is per block: paragraph, heading, list, table."""
	from emboss import Document, RedactionRule

	rules = []
	for i, pattern in enumerate(p for p in patterns if p.strip()):
		try:
			rules.append(RedactionRule(name=f"rule-{i + 1}", pattern=re.compile(pattern, re.I)))
		except re.error:
			frappe.throw(_("'{0}' is not a valid pattern").format(pattern))
	if not rules:
		frappe.throw(_("Enter the text to redact"))
	html = f'<html lang="en-US"><head><title>{frappe.utils.escape_html(title)}</title></head><body>{body}</body></html>'
	doc = Document.from_html(html).redact(rules)
	log = [
		{"rule": str(getattr(e, "rule", "")), "kind": str(getattr(e, "element_type", ""))} for e in doc.redaction_log
	]
	# No embedded source: a redacted copy must not carry anything it could be rebuilt from.
	return doc.render(), log


def _seal_paths() -> tuple[str, str]:
	"""The site's sealing certificate and key, created on first use.

	Emboss reads them from files, so they live in the site's private folder (never web-served,
	never committed) with owner-only permissions rather than in a Password field.
	"""
	folder = frappe.get_site_path("private", SEAL_DIR)
	cert_path, key_path = os.path.join(folder, "seal.crt"), os.path.join(folder, "seal.key")
	if os.path.exists(cert_path) and os.path.exists(key_path):
		return cert_path, key_path
	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import rsa
	from cryptography.x509.oid import NameOID

	os.makedirs(folder, mode=0o700, exist_ok=True)
	firm = frappe.get_cached_doc("Vouchstone LegalCRM Settings").firm_name or "Vouchstone LegalCRM"
	key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"{firm} document seal"[:64])])
	now = datetime.datetime.now(datetime.timezone.utc)
	cert = (
		x509.CertificateBuilder()
		.subject_name(name)
		.issuer_name(name)
		.public_key(key.public_key())
		.serial_number(x509.random_serial_number())
		.not_valid_before(now - datetime.timedelta(days=1))
		.not_valid_after(now + datetime.timedelta(days=3650))
		.sign(key, hashes.SHA256())
	)
	for path, data in (
		(
			key_path,
			key.private_bytes(
				serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
			),
		),
		(cert_path, cert.public_bytes(serialization.Encoding.PEM)),
	):
		with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
			f.write(data)
	return cert_path, key_path


def seal(pdf: bytes, signer_name: str, reason: str, when: datetime.datetime) -> bytes:
	"""Append the site's signature. Everything already in the file is covered by it."""
	from emboss import amend_sign

	cert, key = _seal_paths()
	return amend_sign(
		pdf,
		cert=cert,
		key=key,
		reason=reason[:200],
		name=signer_name[:100],
		timestamp=when.strftime("%Y-%m-%dT%H:%M:%SZ"),
	)


def integrity(pdf: bytes, expected_sha256: str | None = None) -> dict:
	"""Is this the file that was sealed, and was anything added after the seal?"""
	from emboss import coverage_report, revision_history

	digest = sha256(pdf)
	revisions = [
		{"index": r.index, "kind": r.kind, "signer": getattr(r, "signer", "") or "", "covered": bool(r.covered)}
		for r in revision_history(pdf)
	]
	report = coverage_report(pdf)
	matches = None if not expected_sha256 else digest == expected_sha256
	return {
		"sha256": digest,
		"matches_record": matches,
		"sealed": any(r["kind"] == "signature" for r in revisions),
		"nothing_added_after_seal": bool(report.fully_covered),
		"revisions": revisions,
		"ok": bool(report.fully_covered) and matches is not False,
	}
