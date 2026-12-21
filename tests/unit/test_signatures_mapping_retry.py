import base64
import hashlib
import hmac
from datetime import datetime, timezone

from vouchstone_legalcrm.core.mapping import (
	OWNER_CRM,
	FieldRule,
	apply_transform,
	get_path,
	inbound_values,
	outbound_values,
	payload_hash,
)
from vouchstone_legalcrm.core.retry import MAX_ATTEMPTS, next_attempt, retry_after_seconds
from vouchstone_legalcrm.core.signatures import (
	verify_box,
	verify_hmac_any,
	verify_hmac_base64,
	verify_hmac_hex,
	verify_rsa_sha256,
	verify_token,
)

BODY = b'{"data":{"id":1}}'
SECRET = "s3cret"


def test_hmac_hex_and_base64():
	digest = hmac.new(SECRET.encode(), BODY, hashlib.sha256).digest()
	assert verify_hmac_hex(BODY, SECRET, digest.hex())
	assert not verify_hmac_hex(BODY, SECRET, "00" * 32)
	assert verify_hmac_base64(BODY, SECRET, base64.b64encode(digest).decode())
	assert verify_hmac_any(BODY, SECRET, "sha256=" + digest.hex())
	assert not verify_hmac_any(BODY, SECRET, None)
	assert not verify_hmac_hex(BODY, "", digest.hex())


def test_box_signature_with_timestamp_and_rotation():
	ts = "2026-12-15T10:00:00Z"
	now = datetime(2026, 12, 15, 10, 1, tzinfo=timezone.utc).timestamp()
	sig = base64.b64encode(hmac.new(b"secondary", BODY + ts.encode(), hashlib.sha256).digest()).decode()
	headers = {"BOX-DELIVERY-TIMESTAMP": ts, "BOX-SIGNATURE-SECONDARY": sig, "BOX-SIGNATURE-PRIMARY": "bad"}
	assert verify_box(BODY, headers, "primary", "secondary", now=now)
	late = datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc).timestamp()
	assert not verify_box(BODY, headers, "primary", "secondary", now=late)


def test_rsa_signature():
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import padding, rsa

	key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	pem = (
		key.public_key()
		.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
		.decode()
	)
	sig = base64.b64encode(key.sign(BODY, padding.PKCS1v15(), hashes.SHA256())).decode()
	assert verify_rsa_sha256(BODY, pem, sig)
	assert not verify_rsa_sha256(BODY + b"x", pem, sig)


def test_token():
	assert verify_token("abc", "abc")
	assert not verify_token("abc", "abd")
	assert not verify_token(None, "abc")


def test_mapping_respects_ownership():
	rules = [
		FieldRule("matter_title", "title"),
		FieldRule("description", "description", owner=OWNER_CRM),
		FieldRule("email", "client.email", transform="lower"),
	]
	canonical = {"title": "Smith v. Acme", "description": "ignored inbound", "client": {"email": "A@B.COM"}}
	assert inbound_values(canonical, rules) == {"matter_title": "Smith v. Acme", "email": "a@b.com"}
	assert outbound_values({"matter_title": "x", "description": "Notes"}, rules) == {"description": "Notes"}


def test_get_path_and_transforms():
	assert get_path({"a": [{"b": 2}]}, "a.0.b") == 2
	assert get_path({"a": None}, "a.b") is None
	assert apply_transform("2026-01-02T03:04:05Z", "date") == "2026-01-02"
	assert apply_transform("yes", "bool") is True
	assert apply_transform("x", "int") is None


def test_payload_hash_is_order_independent():
	assert payload_hash({"a": 1, "b": 2}) == payload_hash({"b": 2, "a": 1})
	assert payload_hash({"a": 1}) != payload_hash({"a": 2})


def test_retry_schedule():
	now = datetime(2026, 1, 1)
	assert (next_attempt(1, now) - now).total_seconds() == 60
	assert next_attempt(MAX_ATTEMPTS, now) is None
	assert retry_after_seconds("12") == 12
	assert retry_after_seconds("Wed, 21 Oct 2015 07:28:00 GMT", default=7) == 7
	assert retry_after_seconds("99999") == 600
