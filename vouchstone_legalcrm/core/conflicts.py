"""Conflict-of-interest matching.

Given the names involved in a new inquiry (the prospect and any adverse
parties) and every party the firm already knows about, return possible
conflicts with a score, a match type and a severity.

The matcher is deliberately conservative: it prefers false positives (a lawyer
dismisses them in seconds) over false negatives (a missed conflict is an ethics
problem).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

# Words that carry no identity in a party name.
_ENTITY_SUFFIXES = {
	"inc",
	"incorporated",
	"llc",
	"l.l.c",
	"ltd",
	"limited",
	"corp",
	"corporation",
	"co",
	"company",
	"plc",
	"lp",
	"llp",
	"pllc",
	"pc",
	"gmbh",
	"ag",
	"sa",
	"bv",
	"nv",
	"pty",
	"pte",
	"srl",
	"spa",
	"group",
	"holdings",
	"the",
}
_HONORIFICS = {"mr", "mrs", "ms", "miss", "dr", "prof", "esq", "jr", "sr", "ii", "iii"}

ROLE_CLIENT = "Client"
ROLE_PROSPECT = "Prospective client"
ROLE_ADVERSE = "Adverse party"
ROLE_OPPOSING_COUNSEL = "Opposing counsel"
ROLE_OTHER = "Related party"

# (searched role, matched role) -> severity
_SEVERITY = {
	(ROLE_ADVERSE, ROLE_CLIENT): "High",
	(ROLE_ADVERSE, ROLE_PROSPECT): "High",
	(ROLE_PROSPECT, ROLE_ADVERSE): "High",
	(ROLE_CLIENT, ROLE_ADVERSE): "High",
	(ROLE_ADVERSE, ROLE_OPPOSING_COUNSEL): "Medium",
}


@dataclass(frozen=True)
class KnownParty:
	"""A party the firm already has on record."""

	name: str
	doctype: str
	record: str
	role: str = ROLE_OTHER
	aliases: tuple[str, ...] = ()
	source: str = "Vouchstone LegalCRM"


@dataclass(frozen=True)
class SearchName:
	name: str
	role: str = ROLE_PROSPECT


@dataclass
class ConflictHit:
	searched_name: str
	searched_role: str
	matched_name: str
	matched_doctype: str
	matched_record: str
	matched_role: str
	match_type: str  # Exact | Alias | Fuzzy
	score: float  # 0..100
	severity: str  # High | Medium | Low
	source: str = "Vouchstone LegalCRM"


@dataclass
class ConflictResult:
	hits: list[ConflictHit] = field(default_factory=list)

	@property
	def status(self) -> str:
		return "Possible Conflict" if self.hits else "Clear"

	@property
	def highest_severity(self) -> str | None:
		order = {"High": 3, "Medium": 2, "Low": 1}
		if not self.hits:
			return None
		return max(self.hits, key=lambda h: order[h.severity]).severity


def normalize(name: str) -> str:
	"""Lowercase, strip accents, punctuation, honorifics and entity suffixes."""
	if not name:
		return ""
	text = unicodedata.normalize("NFKD", name)
	text = "".join(c for c in text if not unicodedata.combining(c)).lower()
	text = text.replace("&", " and ")
	text = re.sub(r"[^a-z0-9\s]", " ", text)
	tokens = [t for t in text.split() if t not in _ENTITY_SUFFIXES and t not in _HONORIFICS]
	return " ".join(tokens)


def _jaro_winkler(a: str, b: str) -> float:
	if a == b:
		return 1.0
	if not a or not b:
		return 0.0
	match_distance = max(len(a), len(b)) // 2 - 1
	a_matches = [False] * len(a)
	b_matches = [False] * len(b)
	matches = 0
	for i, ch in enumerate(a):
		lo, hi = max(0, i - match_distance), min(i + match_distance + 1, len(b))
		for j in range(lo, hi):
			if not b_matches[j] and b[j] == ch:
				a_matches[i] = b_matches[j] = True
				matches += 1
				break
	if not matches:
		return 0.0
	transpositions, k = 0, 0
	for i, matched in enumerate(a_matches):
		if matched:
			while not b_matches[k]:
				k += 1
			if a[i] != b[k]:
				transpositions += 1
			k += 1
	m = float(matches)
	jaro = (m / len(a) + m / len(b) + (m - transpositions / 2) / m) / 3
	prefix = 0
	for x, y in zip(a[:4], b[:4], strict=False):
		if x != y:
			break
		prefix += 1
	return jaro + prefix * 0.1 * (1 - jaro)


def _token_score(a: str, b: str) -> float:
	"""Match word by word: each word of the shorter name finds its best partner.

	Extra words in the longer name cost a little, so "acme logistics" still
	matches "acme logistics east", while one shared word ("brightline") does not
	make "lena brightline" match "brightline foods".
	"""
	ta, tb = a.split(), b.split()
	if not ta or not tb:
		return 0.0
	small, large = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
	mean = sum(max(_jaro_winkler(w, x) for x in large) for w in small) / len(small)
	return mean * (len(small) / len(large)) ** 0.25


def similarity(a: str, b: str) -> float:
	"""Score two already-normalized names from 0 to 100."""
	if not a or not b:
		return 0.0
	if a == b or sorted(a.split()) == sorted(b.split()):
		return 100.0
	whole = SequenceMatcher(None, " ".join(sorted(a.split())), " ".join(sorted(b.split()))).ratio()
	return round(max(_token_score(a, b), whole) * 100, 1)


def severity_for(searched_role: str, matched_role: str, match_type: str) -> str:
	sev = _SEVERITY.get((searched_role, matched_role))
	if sev:
		return sev
	return "Medium" if match_type in ("Exact", "Alias") else "Low"


def find_conflicts(
	searches: list[SearchName],
	known: list[KnownParty],
	threshold: float = 88.0,
	exclude: set[tuple[str, str]] | None = None,
) -> ConflictResult:
	"""Return every known party that may conflict with the searched names.

	``exclude`` holds ``(doctype, record)`` pairs to skip, typically the record
	being checked so it does not match itself.
	"""
	exclude = exclude or set()
	result = ConflictResult()
	seen: set[tuple[str, str, str]] = set()
	normalized_known = [
		(p, normalize(p.name), [normalize(a) for a in p.aliases if a])
		for p in known
		if (p.doctype, p.record) not in exclude
	]
	for search in searches:
		target = normalize(search.name)
		if not target:
			continue
		for party, norm_name, norm_aliases in normalized_known:
			match_type, score = None, 0.0
			if norm_name and norm_name == target:
				match_type, score = "Exact", 100.0
			elif target in norm_aliases:
				match_type, score = "Alias", 100.0
			else:
				best = max([similarity(target, norm_name)] + [similarity(target, a) for a in norm_aliases])
				if best >= threshold:
					match_type, score = "Fuzzy", best
			if not match_type:
				continue
			key = (search.name.lower(), party.doctype, party.record)
			if key in seen:
				continue
			seen.add(key)
			result.hits.append(
				ConflictHit(
					searched_name=search.name,
					searched_role=search.role,
					matched_name=party.name,
					matched_doctype=party.doctype,
					matched_record=party.record,
					matched_role=party.role,
					match_type=match_type,
					score=score,
					severity=severity_for(search.role, party.role, match_type),
					source=party.source,
				)
			)
	order = {"High": 0, "Medium": 1, "Low": 2}
	result.hits.sort(key=lambda h: (order[h.severity], -h.score))
	return result


def split_names(text: str | None) -> list[str]:
	"""Split a free-text list of parties (newlines, semicolons) into names."""
	if not text:
		return []
	parts = re.split(r"[\n;]+", text)
	return [p.strip() for p in parts if p.strip()]
