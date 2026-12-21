import base64
import hashlib
import hmac
import json

import pytest

from vouchstone_legalcrm.core.livekit_token import room_token

SECRET = "secretsecretsecretsecretsecretsecret"


def _decode(part: str) -> dict:
	return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def test_token_is_signed_and_carries_room_and_agent():
	token = room_token(
		"APIkey",
		SECRET,
		room="intake-abc",
		identity="caller-1",
		name="Caller",
		agent_name="vouchstone-intake",
		now=1000,
	)
	head, body, sig = token.split(".")
	expected = (
		base64.urlsafe_b64encode(hmac.new(SECRET.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
		.rstrip(b"=")
		.decode()
	)
	assert sig == expected
	claims = _decode(body)
	assert (claims["iss"], claims["sub"], claims["nbf"], claims["exp"]) == ("APIkey", "caller-1", 1000, 1900)
	assert claims["video"]["room"] == "intake-abc" and claims["video"]["roomJoin"] is True
	assert claims["roomConfig"]["agents"][0]["agentName"] == "vouchstone-intake"


def test_claims_match_the_official_library():
	api = pytest.importorskip("livekit.api")
	ours = _decode(
		room_token(
			"APIkey", SECRET, room="intake-abc", identity="caller-1", name="Caller", agent_name="vouchstone-intake"
		).split(".")[1]
	)
	theirs = _decode(
		api.AccessToken("APIkey", SECRET)
		.with_identity("caller-1")
		.with_name("Caller")
		.with_grants(api.VideoGrants(room_join=True, room="intake-abc", can_publish=True, can_subscribe=True))
		.with_room_config(
			api.RoomConfiguration(agents=[api.RoomAgentDispatch(agent_name="vouchstone-intake", metadata="{}")])
		)
		.to_jwt()
		.split(".")[1]
	)
	for claims in (ours, theirs):
		claims.pop("nbf"), claims.pop("exp")
	assert ours == theirs
	# and the library accepts a token we signed
	verified = api.TokenVerifier("APIkey", SECRET).verify(room_token("APIkey", SECRET, room="r", identity="i"))
	assert verified.identity == "i" and verified.video.room == "r"
