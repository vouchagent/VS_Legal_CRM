# Voice intake agent

A natural-sounding assistant that answers intake calls day and night, asks the firm's questions,
and leaves a scored lead with the transcript in the Lead inbox.

| Part | What does it |
| --- | --- |
| The call (browser or phone) | [LiveKit](https://docs.livekit.io/agents/) |
| Hearing and speaking | [ElevenLabs](https://docs.livekit.io/agents/integrations/tts/elevenlabs/) (speech-to-text and voice) |
| The conversation | Claude (`claude-haiku-5-5` by default for low latency; set `VOICE_MODEL` to change) |
| The record | Vouchstone LegalCRM: lead, score, state playbook, transcript |

The assistant says it is an AI, does not give legal advice or quote fees, sends emergencies to 911,
and takes details even for matters the firm may not handle. Rule 10 still holds: it only records;
nothing it produces is sent to a client.

## Set up

1. **LiveKit**: create a project at livekit.io (or run your own server). Copy the URL, API key and secret.
2. **CRM**: Settings → Voice intake. Turn it on and enter the LiveKit URL, key and secret. Optionally
   set an ElevenLabs voice ID and a greeting.
3. **Worker**: on any machine that can reach the CRM:

   ```bash
   pip install -r voice/requirements.txt
   export LIVEKIT_URL=wss://your-project.livekit.cloud LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=...
   export ELEVEN_API_KEY=... ANTHROPIC_API_KEY=...
   export CRM_URL=https://crm.yourfirm.com
   export CRM_CAPTURE_KEY=...        # Settings → Lead sources and capture → Key
   python voice/agent.py dev         # `start` in production
   ```

4. **Web calls**: share `/call` (a "Talk to us" page with one button). The page asks the CRM for a
   15-minute room token; the token tells LiveKit to send the agent named `vouchstone-intake`.
5. **Phone calls**: in LiveKit, add a phone number (LiveKit Phone Numbers, or a SIP trunk from Twilio
   or Telnyx) and a dispatch rule that sends inbound calls to the agent `vouchstone-intake`.
   See https://docs.livekit.io/sip/. If the number is on Twilio, put the agent's LiveKit `sip:` address in
   Settings → Texting and calls → "Send incoming calls to"; the CRM then answers Twilio with a dial to it
   and logs the call. The caller's number is saved on the lead; a call that drops
   before intake is finished still creates a lead from that number.

## What reaches the CRM

- `api/voice.config`: the worker reads the firm name, greeting, practice areas, the questions from
  each published intake form, and the states the firm practices in.
- `api/voice.intake`: name, phone, email, practice area, summary, state, incident date, other
  parties and urgency. Repeat callers within 30 days are added to their existing lead.
- `api/voice.call_ended`: the transcript and call length, saved on the lead's timeline.

All three need the capture key in `X-Capture-Key`. Replace the key in Settings if it leaks.

## What is tested, and what is not

Tested without any vendor: the room token (compared claim by claim with the official `livekit-api`
package), the CRM endpoints, the worker's prompt, CRM client and transcript handling, and that the
worker's LiveKit, ElevenLabs and Claude objects construct on `livekit-agents` 1.9.

Not tested: a live call. That needs a LiveKit project, an ElevenLabs key and a Claude key. Make one
test call on `/call` and one to the phone number before giving the number to clients.
