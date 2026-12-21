"""LiveKit room access tokens (HS256 JWT), built with the standard library.

Claims follow LiveKit's access-token format (https://docs.livekit.io/home/get-started/authentication/)
and are checked in the unit tests against the official ``livekit-api`` package when it is installed.
``roomConfig.agents`` asks LiveKit to dispatch the named agent when the caller joins.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time


def _b64(data: bytes) -> str:
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def room_token(
	api_key: str,
	api_secret: str,
	*,
	room: str,
	identity: str,
	name: str = "",
	agent_name: str | None = None,
	metadata: dict | None = None,
	ttl_seconds: int = 900,
	now: int | None = None,
) -> str:
	issued = int(now if now is not None else time.time())
	claims: dict = {
		"iss": api_key,
		"sub": identity,
		"nbf": issued,
		"exp": issued + ttl_seconds,
		"video": {"roomJoin": True, "room": room, "canPublish": True, "canSubscribe": True, "canPublishData": True},
	}
	if name:
		claims["name"] = name
	if agent_name:
		claims["roomConfig"] = {"agents": [{"agentName": agent_name, "metadata": json.dumps(metadata or {})}]}
	head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
	body = _b64(json.dumps(claims, separators=(",", ":")).encode())
	signature = hmac.new(api_secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
	return f"{head}.{body}.{_b64(signature)}"
