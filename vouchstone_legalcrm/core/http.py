"""Small HTTP client with retries, rate-limit handling and auth refresh."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import requests

from vouchstone_legalcrm.core.retry import retry_after_seconds

DEFAULT_TIMEOUT = 30
RETRY_STATUSES = {429, 500, 502, 503, 504}


class ApiError(Exception):
	def __init__(self, message: str, status: int | None = None, body: Any = None):
		super().__init__(message)
		self.status = status
		self.body = body


class AuthError(ApiError):
	"""Credentials were rejected; the account needs reconnecting."""


class HttpClient:
	"""requests.Session wrapper.

	``auth`` returns headers for each request and is called again after a 401 with
	``force_refresh=True`` so OAuth connectors can refresh their token once.
	"""

	def __init__(
		self,
		base_url: str,
		auth: Callable[[bool], dict[str, str]] | None = None,
		session: requests.Session | None = None,
		max_retries: int = 3,
		sleep: Callable[[float], None] = time.sleep,
		user_agent: str = "VouchstoneLegalCRM/1.0",
	):
		self.base_url = base_url.rstrip("/")
		self.auth = auth
		self.session = session or requests.Session()
		self.max_retries = max_retries
		self.sleep = sleep
		self.user_agent = user_agent

	def url(self, path: str) -> str:
		if path.startswith("http://") or path.startswith("https://"):
			return path
		return f"{self.base_url}/{path.lstrip('/')}"

	def request(self, method: str, path: str, *, raw: bool = False, **kwargs: Any) -> Any:
		url = self.url(path)
		headers = dict(kwargs.pop("headers", {}) or {})
		headers.setdefault("User-Agent", self.user_agent)
		headers.setdefault("Accept", "application/json")
		kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
		refreshed = False
		attempt = 0
		while True:
			attempt += 1
			req_headers = dict(headers)
			if self.auth:
				req_headers.update(self.auth(False))
			resp = self.session.request(method, url, headers=req_headers, **kwargs)
			if resp.status_code == 401 and self.auth and not refreshed:
				refreshed = True
				headers.update(self.auth(True))
				continue
			if resp.status_code in RETRY_STATUSES and attempt <= self.max_retries:
				wait = retry_after_seconds(resp.headers.get("Retry-After"), default=2**attempt)
				self.sleep(wait)
				continue
			break
		if resp.status_code in (401, 403):
			raise AuthError(f"{method} {url} rejected credentials", resp.status_code, _body(resp))
		if resp.status_code >= 400:
			raise ApiError(f"{method} {url} failed with {resp.status_code}", resp.status_code, _body(resp))
		if raw:
			return resp
		if resp.status_code == 204 or not resp.content:
			return None
		ctype = resp.headers.get("Content-Type", "")
		return resp.json() if "json" in ctype else resp.text

	def get(self, path: str, **kw: Any) -> Any:
		return self.request("GET", path, **kw)

	def post(self, path: str, **kw: Any) -> Any:
		return self.request("POST", path, **kw)

	def put(self, path: str, **kw: Any) -> Any:
		return self.request("PUT", path, **kw)

	def patch(self, path: str, **kw: Any) -> Any:
		return self.request("PATCH", path, **kw)

	def delete(self, path: str, **kw: Any) -> Any:
		return self.request("DELETE", path, **kw)


def _body(resp: requests.Response) -> Any:
	try:
		return resp.json()
	except ValueError:
		return resp.text[:2000]
