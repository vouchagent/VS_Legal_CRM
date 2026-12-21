# Payments, texting and call tracking

## Payments (consultation fees and retainers)

Request a payment from a lead, deal or matter (Payments tab or panel). The client gets a private
link, `/pay/<token>`.

- **Card**: add your Stripe secret key and webhook signing secret under Settings → Payments, and
  in Stripe add a webhook for `checkout.session.completed` pointing at the URL shown there. The
  client pays on Stripe's hosted page; the CRM never sees card numbers. The request is marked paid
  only when a signed webhook reports a paid session for the exact amount.
- **Check, wire, cash**: write your instructions in Settings; the pay page shows them and staff
  choose "Record as paid".
- Booking a consultation with a fee set creates the request automatically and shows the pay link.

Trust accounting: advance fees are usually client funds. Tick "client funds" on the request, and
confirm with your bar's rules that card payouts land in the right account and that fees are not
taken from client money. The CRM records the flag; it does not do trust accounting.

## Texting and calls (Twilio)

Settings → Texting and calls: Account SID, auth token, your number. On the number in Twilio set
the messaging webhook and the voice webhook to the two URLs shown (HTTP POST). Every request is
checked against `X-Twilio-Signature`.

- Text from a lead or deal page; every text and call is on one thread. "Draft with Claude" is there.
- A text from an unknown number creates a lead and gets one automatic reply (your wording).
- STOP stops all texts to that person until they send START.
- Incoming calls ring "Send incoming calls to": your office number, or the voice agent's `sip:`
  address from LiveKit (see `voice-agent.md`). A missed call becomes a lead, a call-back on the
  Agent desk and a text.
- Tracking numbers credit the source: one line per number, `+14155550111 = Google Ads`.

US carriers require A2P 10DLC registration of your number before texts are delivered.

## What is tested

Stripe and Twilio are mocked in the integration tests (request shape, signature checks, amount
mismatch, webhook retries, opt-out, missed calls). Neither has been exercised against a live
account; make one $1 test payment in Stripe test mode and one test text before going live.
