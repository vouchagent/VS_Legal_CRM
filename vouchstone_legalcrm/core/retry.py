"""Retry policy for webhook processing and outbound sync."""

from __future__ import annotations

from datetime import datetime, timedelta

# Minutes to wait before attempt n+1 (attempt numbers start at 1).
BACKOFF_MINUTES = (1, 5, 30, 120)
MAX_ATTEMPTS = len(BACKOFF_MINUTES) + 1


def next_attempt(attempts: int, now: datetime) -> datetime | None:
	"""Return when to try again after ``attempts`` failures, or None when dead."""
	if attempts >= MAX_ATTEMPTS:
		return None
	return now + timedelta(minutes=BACKOFF_MINUTES[attempts - 1])


def retry_after_seconds(header: str | None, default: int = 30, cap: int = 600) -> int:
	"""Parse a Retry-After header (seconds form) with a sane cap."""
	if not header:
		return default
	try:
		return max(1, min(int(float(header)), cap))
	except ValueError:
		return default
