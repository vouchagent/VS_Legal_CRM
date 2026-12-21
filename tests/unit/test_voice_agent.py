"""The voice worker's own logic, without LiveKit, ElevenLabs or a model."""

import asyncio
import importlib.util
import json
import pathlib

import pytest

httpx = pytest.importorskip("httpx")
spec = importlib.util.spec_from_file_location("voice_agent", pathlib.Path(__file__).parents[2] / "voice" / "agent.py")
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


def test_instructions_carry_the_firm_script_and_guardrails():
	text = agent.instructions(
		{
			"firm_name": "Hale & Park",
			"practice_areas": ["Employment", "Personal Injury"],
			"questions": {"Employment": ["Who was your employer?", "When did it end?"]},
			"states": ["California"],
			"booking_url": "https://x/book",
		}
	)
	assert "Hale & Park" in text and "Employment, Personal Injury" in text
	assert "Who was your employer?" in text and "California" in text
	assert "do not give legal advice" in text and "call 911" in text and "AI assistant" in text
	assert "{" not in text


def test_crm_client_sends_the_key_and_only_filled_fields():
	seen = {}

	def handler(request):
		seen["url"], seen["key"], seen["body"] = (
			str(request.url),
			request.headers.get("X-Capture-Key"),
			json.loads(request.content),
		)
		return httpx.Response(200, json={"message": {"lead": "CRM-LEAD-1", "duplicate": False}})

	client = httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"X-Capture-Key": "k"})
	crm = agent.CRM("https://crm.test/", "k", client)
	result = asyncio.run(crm.intake({"name": "Ana", "summary": "Fired", "email": ""}))
	assert result["lead"] == "CRM-LEAD-1"
	assert seen["url"] == "https://crm.test/api/method/vouchstone_legalcrm.api.voice.intake"
	assert seen["key"] == "k" and seen["body"] == {"name": "Ana", "summary": "Fired"}


def test_transcript_keeps_spoken_turns_only():
	class Item:
		def __init__(self, role, text):
			self.role, self.text_content = role, text

	class History:
		items = [Item("system", "rules"), Item("assistant", "Hello"), Item("user", "Hi"), Item("user", None)]

	assert agent.transcript_of(History()) == [{"role": "assistant", "text": "Hello"}, {"role": "user", "text": "Hi"}]


def test_worker_objects_build_with_the_installed_livekit():
	pytest.importorskip("livekit.agents")
	from livekit.agents import WorkerOptions
	from livekit.plugins import anthropic, elevenlabs

	options = WorkerOptions(entrypoint_fnc=agent.entrypoint, prewarm_fnc=agent.prewarm, agent_name=agent.AGENT_NAME)
	assert options.agent_name == "vouchstone-intake"
	assert elevenlabs.TTS(api_key="x", voice_id="v") and elevenlabs.STT(api_key="x")
	assert anthropic.LLM(model="claude-haiku-5-5", api_key="x")
