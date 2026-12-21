from vouchstone_legalcrm.core.scoring import COLD, HOT, WARM, LeadFacts, score_lead


def test_complete_referred_urgent_lead_is_hot():
	s = score_lead(
		LeadFacts(
			has_email=True,
			has_phone=True,
			practice_area="Family Law",
			has_matter_detail=True,
			has_jurisdiction=True,
			has_adverse_parties=True,
			urgency="High",
			source="Referral",
			consultation_booked=True,
		)
	)
	assert s.grade == HOT and s.score == 95
	assert sum(r["points"] for r in s.reasons) == 95


def test_bare_lead_is_cold_and_explained():
	s = score_lead(LeadFacts(has_email=True))
	assert (s.score, s.grade) == (10, COLD)
	assert s.reasons == [{"points": 10, "why": "One way to reach them (phone or email)"}]


def test_conflict_caps_the_score():
	facts = LeadFacts(
		has_email=True,
		has_phone=True,
		practice_area="Employment",
		urgency="High",
		source="Referral",
		consultation_booked=True,
	)
	assert score_lead(facts).score >= 70
	facts.conflict_status = "Conflict"
	capped = score_lead(facts)
	assert (capped.score, capped.grade) == (10, COLD)
	assert "cannot take" in capped.reasons[-1]["why"]


def test_stale_unanswered_lead_decays_but_answered_one_does_not():
	base = LeadFacts(has_email=True, has_phone=True, practice_area="Employment", source="Intake form")
	fresh = score_lead(base).score
	base.age_days = 10
	assert score_lead(base).score == fresh - 10
	base.age_days = 45
	assert score_lead(base).score == fresh - 20
	base.responded = True
	assert score_lead(base).score == fresh


def test_score_stays_in_range_and_warm_band():
	assert score_lead(LeadFacts(conflict_status="Possible Conflict")).score == 0
	s = score_lead(LeadFacts(has_email=True, has_phone=True, practice_area="Immigration", source="Website"))
	assert s.grade == WARM and 40 <= s.score < 70
	top = score_lead(
		LeadFacts(True, True, "X", True, True, True, "Urgent", "Referral", True, True, 50000.0, None, True, 0, 100)
	)
	assert top.score == 100
