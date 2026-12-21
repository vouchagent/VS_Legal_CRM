"""Webhook signature verification.

Every function takes the raw request body as ``bytes``. Never verify against a
re-serialized JSON body: whitespace changes break the HMAC.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time


def _hmac(secret: str | bytes, message: bytes, digestmod=hashlib.sha256) -> bytes:
	key = secret.encode() if isinstance(secret, str) else secret
	return hmac.new(key, message, digestmod).digest()


def verify_hmac_hex(body: bytes, secret: str, signature: str | None) -> bool:
	"""HMAC-SHA256 of the body, hex encoded (Clio, Dropbox)."""
	if not signature or not secret:
		return False
	expected = _hmac(secret, body).hex()
	return hmac.compare_digest(expected, signature.strip().lower())


def verify_hmac_base64(body: bytes, secret: str, signature: str | None) -> bool:
	"""HMAC-SHA256 of the body, base64 encoded (Docusign Connect)."""
	if not signature or not secret:
		return False
	expected = base64.b64encode(_hmac(secret, body)).decode()
	return hmac.compare_digest(expected, signature.strip())


def verify_hmac_any(body: bytes, secret: str, signature: str | None) -> bool:
	"""Accept a hex or base64 HMAC-SHA256, optionally prefixed with ``sha256=``."""
	if not signature:
		return False
	sig = signature.strip()
	if sig.lower().startswith("sha256="):
		sig = sig[7:]
	return verify_hmac_hex(body, secret, sig) or verify_hmac_base64(body, secret, sig)


def verify_box(
	body: bytes,
	headers: dict[str, str],
	primary_key: str | None,
	secondary_key: str | None,
	max_age_seconds: int = 600,
	now: float | None = None,
) -> bool:
	"""Box signs ``body + BOX-DELIVERY-TIMESTAMP`` with HMAC-SHA256, base64.

	Either the primary or the secondary key may be valid (key rotation).
	"""
	h = {k.lower(): v for k, v in headers.items()}
	timestamp = h.get("box-delivery-timestamp")
	if not timestamp:
		return False
	if not _fresh_iso(timestamp, max_age_seconds, now):
		return False
	message = body + timestamp.encode()
	for key, header in ((primary_key, "box-signature-primary"), (secondary_key, "box-signature-secondary")):
		sig = h.get(header)
		if key and sig and hmac.compare_digest(base64.b64encode(_hmac(key, message)).decode(), sig):
			return True
	return False


def _fresh_iso(value: str, max_age_seconds: int, now: float | None) -> bool:
	from datetime import datetime

	try:
		sent = datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
	except ValueError:
		return False
	current = time.time() if now is None else now
	return abs(current - sent) <= max_age_seconds


def verify_token(provided: str | None, expected: str | None) -> bool:
	"""Constant-time comparison for URL or header tokens."""
	if not provided or not expected:
		return False
	return hmac.compare_digest(provided, expected)


def verify_rsa_sha256(body: bytes, public_key_pem: str, signature_b64: str | None) -> bool:
	"""RSA PKCS#1 v1.5 SHA-256 signature over the body (Ironclad)."""
	if not signature_b64 or not public_key_pem:
		return False
	try:
		from cryptography.exceptions import InvalidSignature
		from cryptography.hazmat.primitives import hashes, serialization
		from cryptography.hazmat.primitives.asymmetric import padding
	except ImportError:  # pragma: no cover - cryptography ships with Frappe
		return False
	try:
		key = serialization.load_pem_public_key(public_key_pem.encode())
		key.verify(base64.b64decode(signature_b64), body, padding.PKCS1v15(), hashes.SHA256())
		return True
	except (InvalidSignature, ValueError, TypeError):
		return False
