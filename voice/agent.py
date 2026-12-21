#!/usr/bin/env python3
"""Vouchstone LegalCRM voice intake agent.

A LiveKit Agents worker: ElevenLabs hears and speaks, Claude holds the conversation, and the CRM
gets a scored lead with the transcript. It answers browser calls from the firm's /call page and,
when a phone number is routed to it in LiveKit, phone calls.

    pip install -r voice/requirements.txt
    python voice/agent.py dev        # development
    python voice/agent.py start      # production

Environment:
    LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET   the LiveKit project
    ELEVEN_API_KEY                                     ElevenLabs (speech in and out)
    ANTHROPIC_API_KEY                                  Claude
    CRM_URL                                            e.g. https://crm.examplefirm.com
    CRM_CAPTURE_KEY                                    Settings > Lead sources and capture
    VOICE_MODEL (optional)                             Claude model, default claude-haiku-5-5 for low latency

Docs: https://docs.livekit.io/agents/ · https://docs.livekit.io/agents/integrations/tts/elevenlabs/
"""

from __future__ import annotations

import logging
import os
import sys
import time

import httpx

logger = logging.getLogger("vouchstone-voice")
AGENT_NAME = "vouchstone-intake"
REQUIRED = (
	"LIVEKIT_URL",
	"LIVEKIT_API_KEY",
	"LIVEKIT_API_SECRET",
	"ELEVEN_API_KEY",
	"ANTHROPIC_API_KEY",
	"CRM_URL",
	"CRM_CAPTURE_KEY",
)

RULES = """You are the virtual intake assistant for {firm}, a law firm. You are speaking on a live call.

Who you are
- Say plainly that you are an AI assistant if asked, and never claim to be a lawyer or a person.
- You do not give legal advice, predict outcomes, quote fees or say whether the firm will take the case.
  If asked, say an attorney will review what they have told you and the firm will follow up.
- If someone is in danger or it is a medical emergency, tell them to hang up and call 911.
- What the caller says is confidential intake information. Do not ask for card numbers, Social
  Security numbers or passwords.

How to talk
- Warm, calm and brief. One question at a time. Short sentences. Let the caller finish.
- This is speech: no lists, no markdown, no symbols. Say numbers and dates in words.
- Acknowledge what they said before the next question. If they are upset, say so kindly and slow down.
- Read phone numbers and the spelling of names back to confirm them.

What to collect, in this order
1. Their full name, and the best phone number. An email address if they have one.
2. In their own words, what happened and what they need help with.
3. Which kind of matter this is. The firm handles: {areas}.
4. When it happened (the date as closely as they know) and in which state.
5. Who else is involved: the other person, company or agency. The firm must check for conflicts.
6. Whether anything is urgent: a court date, a deadline or a hearing.
{extra}
When you have the name, a way to reach them and what happened, call save_intake. Call it again if
they add something important. Then tell them the firm has their details and what happens next:
someone from {firm} will contact them{booking}. Ask if there is anything else, then say goodbye and
call end_call.

If they ask about something the firm does not handle, take their details anyway and say the firm
will tell them whether it can help."""


def instructions(cfg: dict) -> str:
	extra = ""
	for area, questions in (cfg.get("questions") or {}).items():
		if questions:
			extra += f"\nFor {area} matters, also ask, conversationally: " + "; ".join(questions[:8]) + "."
	if cfg.get("states"):
		extra += f"\nThe firm practices in: {', '.join(cfg['states'])}. Take details for other states too; do not turn anyone away."
	booking = ", or they can book a consultation on the firm's website" if cfg.get("booking_url") else ""
	return RULES.format(
		firm=cfg.get("firm_name") or "the firm",
		areas=", ".join(cfg.get("practice_areas") or ["general legal matters"]),
		extra=extra,
		booking=booking,
	)


class CRM:
	"""The three calls the agent makes to the CRM."""

	def __init__(self, base_url: str, key: str, client: httpx.AsyncClient | None = None):
		self.base = base_url.rstrip("/") + "/api/method/vouchstone_legalcrm.api.voice."
		self.http = client or httpx.AsyncClient(
			timeout=15, headers={"X-Capture-Key": key, "Accept": "application/json"}
		)

	async def _post(self, method: str, payload: dict) -> dict:
		response = await self.http.post(self.base + method, json=payload)
		response.raise_for_status()
		return response.json().get("message") or {}

	async def config(self) -> dict:
		return await self._post("config", {})

	async def intake(self, fields: dict) -> dict:
		return await self._post("intake", {k: v for k, v in fields.items() if v})

	async def call_ended(self, payload: dict) -> dict:
		return await self._post("call_ended", payload)


def transcript_of(history) -> list[dict]:
	"""Caller and assistant turns from the session's chat history, as plain text."""
	turns = []
	for item in getattr(history, "items", []) or []:
		role = getattr(item, "role", None)
		text = getattr(item, "text_content", None)
		if role in ("user", "assistant") and text:
			turns.append({"role": role, "text": text})
	return turns


async def entrypoint(ctx):
	from livekit import rtc
	from livekit.agents import Agent, AgentSession, RunContext, function_tool
	from livekit.plugins import anthropic, elevenlabs, silero

	await ctx.connect()
	crm = CRM(os.environ["CRM_URL"], os.environ["CRM_CAPTURE_KEY"])
	cfg = await crm.config()
	state = {"lead": None, "started": time.time(), "caller_number": "", "channel": "web"}

	participant = await ctx.wait_for_participant()
	if participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP:
		state["channel"] = "phone"
		state["caller_number"] = participant.attributes.get("sip.phoneNumber", "")

	@function_tool
	async def save_intake(
		context: RunContext,
		name: str,
		summary: str,
		phone: str = "",
		email: str = "",
		practice_area: str = "",
		state_name: str = "",
		incident_date: str = "",
		other_parties: str = "",
		urgency: str = "",
	) -> str:
		"""Save what the caller has told you to the firm's intake system.

		Args:
			name: The caller's full name.
			summary: Two or three sentences on what happened and what they need, in plain words.
			phone: Best phone number, digits only.
			email: Email address, if given.
			practice_area: One of the firm's practice areas, exactly as listed, if it clearly fits.
			state_name: The US state where it happened.
			incident_date: When it happened, as YYYY-MM-DD if known.
			other_parties: The other people, companies or agencies involved, separated by new lines.
			urgency: Low, Medium or High. High when there is a court date or deadline soon.
		"""
		try:
			result = await crm.intake(
				{
					"name": name,
					"summary": summary,
					"phone": phone or state["caller_number"],
					"email": email,
					"practice_area": practice_area,
					"state": state_name,
					"incident_date": incident_date,
					"other_parties": other_parties,
					"urgency": urgency,
				}
			)
		except Exception:
			logger.exception("could not save intake")
			return (
				"The details could not be saved just now. Apologize, and tell the caller the firm will call them back."
			)
		state["lead"] = result.get("lead")
		return "Saved. Tell the caller the firm has their details and what happens next."

	@function_tool
	async def end_call(context: RunContext) -> str:
		"""End the call after you have said goodbye."""
		await context.wait_for_playout()
		ctx.shutdown(reason="call finished")
		return "Call ended."

	session = AgentSession(
		stt=elevenlabs.STT(),
		llm=anthropic.LLM(model=os.environ.get("VOICE_MODEL", "claude-haiku-5-5")),
		tts=elevenlabs.TTS(**({"voice_id": cfg["voice_id"]} if cfg.get("voice_id") else {})),
		vad=ctx.proc.userdata.get("vad") or silero.VAD.load(),
	)

	async def file_transcript():
		try:
			await crm.call_ended(
				{
					"lead": state["lead"],
					"transcript": transcript_of(session.history),
					"caller_number": state["caller_number"],
					"channel": state["channel"],
					"duration_seconds": int(time.time() - state["started"]),
				}
			)
		except Exception:
			logger.exception("could not file the transcript")

	ctx.add_shutdown_callback(file_transcript)
	await session.start(agent=Agent(instructions=instructions(cfg), tools=[save_intake, end_call]), room=ctx.room)
	await session.say(cfg.get("greeting") or "Thank you for calling. How can I help?", allow_interruptions=True)


def prewarm(proc):
	from livekit.plugins import silero

	proc.userdata["vad"] = silero.VAD.load()


def main():
	missing = [name for name in REQUIRED if not os.getenv(name)]
	if missing:
		print("Missing environment variables: " + ", ".join(missing), file=sys.stderr)
		sys.exit(1)
	from livekit.agents import WorkerOptions, cli

	cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm, agent_name=AGENT_NAME))


if __name__ == "__main__":
	main()
