"""Pull dated facts out of plain text. Pure, and deliberately simple: it finds sentences that
carry a date so a person can check them, and never decides what a document means."""

from __future__ import annotations

import re
from datetime import date

MONTHS = {
	m: i
	for i, m in enumerate(
		(
			"january",
			"february",
			"march",
			"april",
			"may",
			"june",
			"july",
			"august",
			"september",
			"october",
			"november",
			"december",
		),
		1,
	)
}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())} | {"sept": 9})
NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))
PATTERNS = (
	(
		re.compile(rf"\b({NAMES})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I),
		lambda m: (int(m[3]), MONTHS[m[1].lower()], int(m[2])),
	),
	(
		re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({NAMES})\.?,?\s+(\d{{4}})\b", re.I),
		lambda m: (int(m[3]), MONTHS[m[2].lower()], int(m[1])),
	),
	(re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
	(re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), lambda m: (int(m[3]), int(m[1]), int(m[2]))),  # US order
)
AMOUNT = re.compile(r"\$\s?\d[\d,]*(?:\.\d{2})?")
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def _dates(sentence: str) -> list[date]:
	found = []
	for pattern, parts in PATTERNS:
		for match in pattern.finditer(sentence):
			try:
				value = date(*parts(match))
			except ValueError:
				continue
			if 1950 <= value.year <= 2100 and value not in found:
				found.append(value)
	return found


def extract(text: str, source: str = "", limit: int = 60) -> list[dict]:
	"""Dated sentences, oldest first: ``[{"date": "2026-03-01", "event": "...", "source": "..."}]``."""
	events, seen = [], set()
	for sentence in SENTENCE.split(text or ""):
		sentence = " ".join(sentence.split())
		if not 12 <= len(sentence) <= 600:
			continue
		for value in _dates(sentence):
			key = (value, sentence[:80])
			if key not in seen:
				seen.add(key)
				events.append({"date": value.isoformat(), "event": sentence[:400], "source": source})
	events.sort(key=lambda e: e["date"])
	return events[:limit]


def amounts(text: str, limit: int = 20) -> list[str]:
	out = []
	for match in AMOUNT.finditer(text or ""):
		value = match.group(0).replace(" ", "")
		if value not in out:
			out.append(value)
	return out[:limit]
