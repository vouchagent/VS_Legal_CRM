"""Texting and call tracking through Twilio. Pure: numbers, signatures, keywords.

Send a message:    https://www.twilio.com/docs/messaging/api/message-resource#create-a-message-resource
Request signature: https://www.twilio.com/docs/usage/webhooks/webhooks-security#validating-signatures-from-twilio
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re

STOP_WORDS = {"stop", "stopall", "unsubscribe", "cancel", "end", "quit"}
START_WORDS = {"start", "unstop", "yes"}
MISSED = {"no-answer", "busy", "failed", "canceled"}
EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'


def messages_url(account_sid: str) -> str:
	return f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"


def e164(phone: str | None, country: str = "1") -> str:
	"""Best-effort E.164 for North American numbers; other numbers must already start with +."""
	raw = (phone or "").strip()
	digits = re.sub(r"\D", "", raw)
	if raw.startswith("+") and 8 <= len(digits) <= 15:
		return "+" + digits
	if len(digits) == 10:
		return f"+{country}{digits}"
	if len(digits) == 11 and digits.startswith(country):
		return "+" + digits
	return ""


def twilio_signature(auth_token: str, url: str, params: dict[str, str]) -> str:
	"""Base64 HMAC-SHA1 of the full URL followed by each POST field name and value, sorted by name."""
	payload = url + "".join(f"{key}{params[key]}" for key in sorted(params))
	return base64.b64encode(hmac.new(auth_token.encode(), payload.encode(), hashlib.sha1).digest()).decode()


def verify_twilio(auth_token: str, url: str, params: dict[str, str], signature: str | None) -> bool:
	if not auth_token or not signature:
		return False
	return hmac.compare_digest(twilio_signature(auth_token, url, params), signature)


def keyword(body: str | None) -> str | None:
	"""'stop' or 'start' when the whole message is an opt-out or opt-in keyword."""
	word = (body or "").strip().lower()
	return "stop" if word in STOP_WORDS else "start" if word in START_WORDS else None


def parse_tracking(text: str | None) -> dict[str, str]:
	"""Tracking numbers, one per line: ``+14155550100 = Google Ads``. Calls and texts to a number credit its source."""
	out = {}
	for line in (text or "").splitlines():
		number, _, source = line.partition("=")
		if e164(number) and source.strip():
			out[e164(number)] = source.strip()[:140]
	return out


def dial_twiml(target: str, action_url: str, caller_id: str = "", timeout: int = 20) -> str:
	"""TwiML that rings a phone number or a SIP address (for example the voice agent's LiveKit SIP
	address), then reports how the call ended to ``action_url``.
	https://www.twilio.com/docs/voice/twiml/dial"""
	from xml.sax.saxutils import escape, quoteattr

	target = (target or "").strip()
	if target.lower().startswith("sip:"):
		inner = f"<Sip>{escape(target)}</Sip>"
	elif e164(target):
		inner = f"<Number>{e164(target)}</Number>"
	else:
		return EMPTY_TWIML
	caller = f" callerId={quoteattr(caller_id)}" if caller_id else ""
	return f'<?xml version="1.0" encoding="UTF-8"?><Response><Dial action={quoteattr(action_url)} timeout="{int(timeout)}"{caller}>{inner}</Dial></Response>'
