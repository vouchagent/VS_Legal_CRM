"""Lead scoring. Pure Python: the same facts always give the same score, and every point is explained.

The score answers one question for intake staff: who should we call first? It is a priority,
not a prediction, and it never decides whether the firm takes a matter.
"""

from __future__ import annotations

from dataclasses import dataclass, field

HOT, WARM, COLD = "Hot", "Warm", "Cold"
STRONG_SOURCES = {"referral", "existing client", "client referral", "attorney referral", "bar referral service"}
INTENT_SOURCES = {
	"intake form",
	"website booking",
	"website",
	"phone call",
	"walk-in",
	"live chat",
	"google business profile",
}


@dataclass
class LeadFacts:
	has_email: bool = False
	has_phone: bool = False
	practice_area: str | None = None
	has_matter_detail: bool = False
	has_jurisdiction: bool = False
	has_adverse_parties: bool = False
	urgency: str | None = None
	source: str | None = None
	consultation_booked: bool = False
	intake_form_completed: bool = False
	estimated_value: float = 0.0
	conflict_status: str | None = None
	responded: bool = False
	age_days: float = 0.0
	ai_fit_score: int | None = None


@dataclass
class LeadScore:
	score: int
	grade: str
	reasons: list[dict] = field(default_factory=list)  # [{"points": 15, "why": "..."}]


def score_lead(f: LeadFacts) -> LeadScore:
	reasons: list[dict] = []

	def add(points: int, why: str) -> None:
		if points:
			reasons.append({"points": points, "why": why})

	if f.has_phone and f.has_email:
		add(20, "Phone and email on file")
	elif f.has_phone or f.has_email:
		add(10, "One way to reach them (phone or email)")
	if f.practice_area:
		add(15, f"Matches a practice area ({f.practice_area})")
	detail = sum([f.has_matter_detail, f.has_jurisdiction, f.has_adverse_parties])
	if detail:
		add(5 * detail, f"Intake detail given ({detail} of 3: matter, jurisdiction, other parties)")
	urgency = (f.urgency or "").lower()
	if urgency in ("high", "urgent"):
		add(15, "Marked urgent")
	elif urgency == "medium":
		add(8, "Some urgency")
	source = (f.source or "").lower()
	if source in STRONG_SOURCES:
		add(15, f"Came by {f.source}")
	elif source in INTENT_SOURCES:
		add(8, f"Reached out directly ({f.source})")
	elif source:
		add(4, f"Source: {f.source}")
	if f.consultation_booked:
		add(15, "Consultation booked")
	if f.intake_form_completed:
		add(5, "Completed the intake form")
	if f.estimated_value >= 10000:
		add(10, "Estimated value of $10,000 or more")
	elif f.estimated_value >= 2500:
		add(5, "Estimated value of $2,500 or more")
	if f.ai_fit_score is not None:
		add(round((f.ai_fit_score - 50) / 5), f"AI fit estimate {f.ai_fit_score}/100")
	if not f.responded:
		if f.age_days > 30:
			add(-20, "No response from us in over 30 days")
		elif f.age_days > 7:
			add(-10, "No response from us in over 7 days")
	conflict = f.conflict_status or ""
	if conflict == "Possible Conflict":
		add(-10, "Possible conflict to review")

	total = max(0, min(100, sum(r["points"] for r in reasons)))
	if conflict == "Conflict":
		reasons.append({"points": 0, "why": "Conflict found: the firm cannot take this matter (score capped at 10)"})
		total = min(total, 10)
	grade = HOT if total >= 70 else WARM if total >= 40 else COLD
	return LeadScore(score=total, grade=grade, reasons=reasons)
