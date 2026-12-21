from datetime import date

from vouchstone_legalcrm.core.jurisdictions import PLAYBOOKS, applies, codes, resolve


def test_resolve_accepts_codes_names_and_places():
	assert resolve("ca").code == "CA"
	assert resolve("california").code == "CA"
	assert resolve("Los Angeles, California").code == "CA"
	assert resolve("Brooklyn, NY").code == "NY"
	assert resolve("Ontario") is None and resolve("") is None
	assert codes("CA, New York; nowhere") == {"CA", "NY"}


def test_due_dates_handle_years_months_days_and_month_ends():
	rules = {d.key: d for d in PLAYBOOKS["NY"].deadlines}
	assert rules["injury"].due(date(2026, 3, 1)) == date(2029, 3, 1)
	assert rules["malpractice"].due(date(2026, 8, 31)) == date(2029, 2, 28)  # 2 years 6 months, clamped
	assert rules["government"].due(date(2026, 1, 1)) == date(2026, 4, 1)  # 90 days
	assert rules["malpractice"].period == "2 years 6 months"
	ca = {d.key: d for d in PLAYBOOKS["CA"].deadlines}
	assert ca["government"].due(date(2026, 8, 31)) == date(2027, 2, 28)


def test_rules_match_the_practice_area():
	ca = {d.key: d for d in PLAYBOOKS["CA"].deadlines}
	assert applies(ca["injury"], "Personal Injury", None)
	assert applies(ca["employment"], "Employment", "wrongful termination")
	assert not applies(ca["injury"], "Immigration", "visa")
	assert not applies(ca["injury"], None, "")


def test_every_rule_has_a_citation_and_period():
	for book in PLAYBOOKS.values():
		assert book.fee_rules and book.intake_prompts
		for d in book.deadlines:
			assert d.citation and d.period
