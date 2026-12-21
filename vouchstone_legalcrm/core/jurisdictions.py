"""State playbooks: what intake staff want to know the moment a jurisdiction is entered.

Each playbook lists the general filing deadlines by kind of matter, the state's fee-agreement
rules and the questions worth asking at intake, each with the statute or rule it comes from.

These are general rules for triage. Tolling, discovery rules, minors, government defendants and
later amendments change the answer in real cases, so every screen that shows one says an attorney
must confirm it. Pure Python, no I/O.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Deadline:
	key: str
	label: str
	areas: tuple[str, ...]  # words matched against the practice area and matter type
	citation: str
	years: int = 0
	months: int = 0
	days: int = 0
	note: str = ""

	@property
	def period(self) -> str:
		parts = []
		if self.years:
			parts.append(f"{self.years} year{'s' if self.years != 1 else ''}")
		if self.months:
			parts.append(f"{self.months} month{'s' if self.months != 1 else ''}")
		if self.days:
			parts.append(f"{self.days} days")
		return " ".join(parts)

	def due(self, start: date) -> date:
		total = start.month - 1 + self.months + self.years * 12
		year, month = start.year + total // 12, total % 12 + 1
		day = min(start.day, calendar.monthrange(year, month)[1])
		return date(year, month, day) + timedelta(days=self.days)


@dataclass(frozen=True)
class Playbook:
	code: str
	name: str
	timezone: str
	deadlines: tuple[Deadline, ...]
	fee_rules: tuple[tuple[str, str], ...]  # (rule, citation)
	intake_prompts: tuple[str, ...]


INJURY = ("injury", "accident", "negligence", "tort", "wrongful death", "premises", "slip")
MALPRACTICE = ("malpractice", "medical")
CONTRACT = ("contract", "business", "commercial", "collection")
GOVERNMENT = ("government", "public entity", "city", "county", "municipal")
EMPLOYMENT = ("employment", "discrimination", "harassment", "wrongful termination", "retaliation")
COMMON_PROMPTS = (
	"Date of the incident or of the last event",
	"Has anything already been filed, and has any deadline been given in writing?",
	"Is a government body, a public employee or a public hospital involved?",
	"Is the client under 18, or was the harm discovered later than it happened?",
)

PLAYBOOKS: dict[str, Playbook] = {
	p.code: p
	for p in (
		Playbook(
			"CA",
			"California",
			"America/Los_Angeles",
			(
				Deadline("injury", "Personal injury", INJURY, "Cal. Code Civ. Proc. § 335.1", years=2),
				Deadline(
					"malpractice",
					"Medical malpractice",
					MALPRACTICE,
					"Cal. Code Civ. Proc. § 340.5",
					years=1,
					note="1 year from discovery, and no more than 3 years from the injury.",
				),
				Deadline(
					"contract",
					"Written contract",
					CONTRACT,
					"Cal. Code Civ. Proc. § 337",
					years=4,
					note="Oral contracts: 2 years (§ 339).",
				),
				Deadline(
					"government",
					"Claim against a public entity",
					GOVERNMENT + INJURY,
					"Cal. Gov. Code § 911.2",
					months=6,
					note="A written claim must be presented first, within 6 months for injury claims.",
				),
				Deadline(
					"employment",
					"Employment discrimination (FEHA)",
					EMPLOYMENT,
					"Cal. Gov. Code § 12960",
					years=3,
					note="Time to file with the Civil Rights Department before suing.",
				),
			),
			(
				(
					"Contingency fee agreements must be in writing, signed, with a copy given to the client.",
					"Cal. Bus. & Prof. Code § 6147",
				),
				(
					"Other fee agreements must be in writing when fees and costs are expected to pass $1,000.",
					"Cal. Bus. & Prof. Code § 6148",
				),
			),
			COMMON_PROMPTS,
		),
		Playbook(
			"NY",
			"New York",
			"America/New_York",
			(
				Deadline("injury", "Personal injury", INJURY, "N.Y. C.P.L.R. 214", years=3),
				Deadline("malpractice", "Medical malpractice", MALPRACTICE, "N.Y. C.P.L.R. 214-a", years=2, months=6),
				Deadline("contract", "Contract", CONTRACT, "N.Y. C.P.L.R. 213", years=6),
				Deadline(
					"government",
					"Notice of claim against a municipality",
					GOVERNMENT + INJURY,
					"N.Y. Gen. Mun. Law § 50-e",
					days=90,
					note="A notice of claim is due within 90 days for tort claims against a city, county or other public corporation.",
				),
			),
			(
				(
					"A written letter of engagement is required when the fee is expected to be $3,000 or more.",
					"22 N.Y.C.R.R. Part 1215",
				),
				("Contingent fee agreements must be in writing.", "N.Y. Rules of Prof. Conduct 1.5(c)"),
			),
			COMMON_PROMPTS,
		),
		Playbook(
			"TX",
			"Texas",
			"America/Chicago",
			(
				Deadline("injury", "Personal injury", INJURY, "Tex. Civ. Prac. & Rem. Code § 16.003", years=2),
				Deadline(
					"malpractice", "Health care liability", MALPRACTICE, "Tex. Civ. Prac. & Rem. Code § 74.251", years=2
				),
				Deadline("contract", "Contract", CONTRACT, "Tex. Civ. Prac. & Rem. Code § 16.051", years=4),
				Deadline(
					"government",
					"Notice of claim against a governmental unit",
					GOVERNMENT + INJURY,
					"Tex. Civ. Prac. & Rem. Code § 101.101",
					months=6,
					note="Notice is due within 6 months; city charters can set a shorter time.",
				),
			),
			(("Contingent fee agreements must be in writing.", "Tex. Disciplinary Rules of Prof. Conduct 1.04(d)"),),
			COMMON_PROMPTS,
		),
		Playbook(
			"FL",
			"Florida",
			"America/New_York",
			(
				Deadline(
					"injury",
					"Negligence and personal injury",
					INJURY,
					"Fla. Stat. § 95.11",
					years=2,
					note="2 years for claims arising after March 24, 2023; older claims may have 4 years.",
				),
				Deadline(
					"malpractice",
					"Medical malpractice",
					MALPRACTICE,
					"Fla. Stat. § 95.11",
					years=2,
					note="From when the incident was or should have been discovered.",
				),
				Deadline("contract", "Written contract", CONTRACT, "Fla. Stat. § 95.11", years=5),
			),
			(
				(
					"Contingent fee agreements must be in writing with the Statement of Client's Rights; the client may cancel within 3 business days.",
					"R. Regulating Fla. Bar 4-1.5(f)",
				),
			),
			COMMON_PROMPTS,
		),
		Playbook(
			"IL",
			"Illinois",
			"America/Chicago",
			(
				Deadline("injury", "Personal injury", INJURY, "735 ILCS 5/13-202", years=2),
				Deadline("malpractice", "Medical malpractice", MALPRACTICE, "735 ILCS 5/13-212", years=2),
				Deadline(
					"contract",
					"Written contract",
					CONTRACT,
					"735 ILCS 5/13-206",
					years=10,
					note="Oral contracts: 5 years (5/13-205).",
				),
				Deadline(
					"government",
					"Claim against a local public entity",
					GOVERNMENT + INJURY,
					"745 ILCS 10/8-101",
					years=1,
				),
			),
			(
				(
					"Contingent fee agreements must be in writing and signed by the client.",
					"Ill. Rules of Prof. Conduct 1.5(c)",
				),
			),
			COMMON_PROMPTS,
		),
	)
}


def resolve(text: str | None) -> Playbook | None:
	"""Find the playbook for free text such as 'CA', 'california' or 'Los Angeles, California'."""
	value = (text or "").strip()
	if not value:
		return None
	if value.upper() in PLAYBOOKS:
		return PLAYBOOKS[value.upper()]
	lowered = value.lower()
	for book in PLAYBOOKS.values():
		if book.name.lower() in lowered or re.search(rf"(^|[\s,]){book.code}($|[\s,.])", value):
			return book
	return None


def applies(deadline: Deadline, *descriptions: str | None) -> bool:
	text = " ".join(d for d in descriptions if d).lower()
	return bool(text) and any(word in text for word in deadline.areas)


def codes(text: str | None) -> set[str]:
	"""Parse a firm's list of states, e.g. 'CA, New York'."""
	return {book.code for part in re.split(r"[,;\n]", text or "") if (book := resolve(part))}
