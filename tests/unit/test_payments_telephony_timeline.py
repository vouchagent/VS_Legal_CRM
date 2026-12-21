import base64
import hashlib
import hmac

from vouchstone_legalcrm.core import payments, telephony, timeline


def _sig(secret, body, t):
	return f"t={t},v1=" + hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()


def test_stripe_signature_accepts_only_fresh_untouched_bodies():
	body, secret = b'{"id":"evt_1"}', "whsec_test"
	header = _sig(secret, body, 1000)
	assert payments.verify_stripe_signature(body, header, secret, now=1100)
	assert not payments.verify_stripe_signature(body + b" ", header, secret, now=1100)
	assert not payments.verify_stripe_signature(body, header, "whsec_other", now=1100)
	assert not payments.verify_stripe_signature(body, header, secret, now=2000)  # replayed later
	assert not payments.verify_stripe_signature(body, "v1=abc", secret, now=1000)
	assert not payments.verify_stripe_signature(body, None, secret)
	assert payments.verify_stripe_signature(
		body, "t=1000,v1=bad," + header.split(",")[1], secret, now=1000
	)  # rotated secrets


def test_checkout_params_and_paid_event():
	p = payments.checkout_params(
		amount=1500.5,
		currency="USD",
		title="Retainer",
		reference="PAY-1",
		success_url="https://x/s",
		cancel_url="https://x/c",
		email="a@b.co",
	)
	assert p["line_items[0][price_data][unit_amount]"] == "150050" and p["line_items[0][price_data][currency]"] == "usd"
	assert p["mode"] == "payment" and p["metadata[payment_request]"] == "PAY-1" and p["customer_email"] == "a@b.co"
	assert payments.to_cents(19.99) == 1999
	session = {
		"id": "cs_1",
		"payment_status": "paid",
		"payment_intent": "pi_1",
		"amount_total": 150050,
		"currency": "usd",
		"metadata": {"payment_request": "PAY-1"},
	}
	paid = payments.paid_session({"type": "checkout.session.completed", "data": {"object": session}})
	assert paid == {
		"reference": "PAY-1",
		"session": "cs_1",
		"payment": "pi_1",
		"amount_cents": 150050,
		"currency": "USD",
	}
	assert (
		payments.paid_session(
			{"type": "checkout.session.completed", "data": {"object": {**session, "payment_status": "unpaid"}}}
		)
		is None
	)
	assert payments.paid_session({"type": "charge.refunded", "data": {"object": session}}) is None


def test_twilio_signature_matches_the_documented_algorithm():
	# Worked example from Twilio's webhook security page.
	url = "https://mycompany.com/myapp.php?foo=1&bar=2"
	params = {
		"CallSid": "CA1234567890ABCDE",
		"Caller": "+12349013030",
		"Digits": "1234",
		"From": "+12349013030",
		"To": "+18005551212",
	}
	token = "12345"
	payload = url + "CallSidCA1234567890ABCDECaller+12349013030Digits1234From+12349013030To+18005551212"
	expected = base64.b64encode(hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()).decode()
	assert telephony.twilio_signature(token, url, params) == expected
	assert telephony.verify_twilio(token, url, params, expected)
	assert not telephony.verify_twilio(token, url, {**params, "Digits": "9"}, expected)
	assert not telephony.verify_twilio(token, url, params, None)


def test_numbers_keywords_and_tracking():
	assert telephony.e164("(415) 555-0199") == "+14155550199"
	assert telephony.e164("1-415-555-0199") == "+14155550199"
	assert telephony.e164("+44 20 7946 0958") == "+442079460958"
	assert telephony.e164("555-0199") == "" and telephony.e164(None) == ""
	assert telephony.keyword(" STOP ") == "stop" and telephony.keyword("Start") == "start"
	assert telephony.keyword("please stop calling my employer") is None
	assert telephony.parse_tracking("+1 415 555 0100 = Google Ads\nbad = x\n(415) 555-0101=Avvo") == {
		"+14155550100": "Google Ads",
		"+14155550101": "Avvo",
	}


def test_timeline_finds_dated_sentences_in_order():
	text = (
		"I was hired on March 3, 2021 as a shift lead. On 11/02/2026 my manager told me I was let go.\n"
		"The written warning is dated 2026-10-15 and mentions $4,200.50 in unpaid overtime. "
		"Nothing here has a date. Invalid date 13/45/2026 is ignored. My last day was 6 Nov 2026."
	)
	events = timeline.extract(text, "letter.pdf")
	assert [e["date"] for e in events] == ["2021-03-03", "2026-10-15", "2026-11-02", "2026-11-06"]
	assert events[0]["source"] == "letter.pdf" and "hired" in events[0]["event"]
	assert timeline.amounts(text) == ["$4,200.50"]
	assert timeline.extract("") == []


def test_dial_twiml_rings_a_number_or_the_voice_agent():
	xml = telephony.dial_twiml("(415) 555-0100", "https://crm.test/cb?a=1&b=2")
	assert "<Number>+14155550100</Number>" in xml and 'action="https://crm.test/cb?a=1&amp;b=2"' in xml
	assert "<Sip>sip:intake@x.sip.livekit.cloud</Sip>" in telephony.dial_twiml(
		"sip:intake@x.sip.livekit.cloud", "https://crm.test/cb"
	)
	assert telephony.dial_twiml("", "https://crm.test/cb") == telephony.EMPTY_TWIML
