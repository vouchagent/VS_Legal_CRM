from vouchstone_legalcrm.core.conflicts import (
	ROLE_ADVERSE,
	ROLE_CLIENT,
	ROLE_PROSPECT,
	KnownParty,
	SearchName,
	find_conflicts,
	normalize,
	similarity,
	split_names,
)

KNOWN = [
	KnownParty("Acme Logistics, Inc.", "CRM Organization", "Acme Logistics", ROLE_CLIENT),
	KnownParty("Maria López", "Contact", "maria-lopez", ROLE_PROSPECT),
	KnownParty("Globex Corporation", "Legal Matter", "MAT-0001", ROLE_ADVERSE, aliases=("GBX Industries",)),
	KnownParty("John Smith", "Contact", "john-smith", ROLE_CLIENT),
]


def test_normalize_strips_suffixes_accents_and_punctuation():
	assert normalize("Acme Logistics, Inc.") == "acme logistics"
	assert normalize("The Globex Corporation") == "globex"
	assert normalize("María  López") == "maria lopez"
	assert normalize("Smith & Sons LLC") == "smith and sons"
	assert normalize("") == ""


def test_exact_match_after_normalization():
	result = find_conflicts([SearchName("ACME LOGISTICS LLC", ROLE_ADVERSE)], KNOWN)
	assert result.status == "Possible Conflict"
	hit = result.hits[0]
	assert hit.match_type == "Exact"
	assert hit.matched_record == "Acme Logistics"
	assert hit.severity == "High"  # adverse party is an existing client


def test_alias_match():
	result = find_conflicts([SearchName("GBX Industries", ROLE_PROSPECT)], KNOWN)
	assert [h.match_type for h in result.hits] == ["Alias"]
	assert result.hits[0].severity == "High"  # prospect was an adverse party


def test_fuzzy_match_catches_typos():
	result = find_conflicts([SearchName("Jon Smith", ROLE_ADVERSE)], KNOWN, threshold=88)
	assert result.hits and result.hits[0].match_type == "Fuzzy"
	assert result.hits[0].matched_record == "john-smith"


def test_word_order_does_not_matter():
	assert similarity(normalize("Smith John"), normalize("John Smith")) == 100.0


def test_unrelated_names_are_clear():
	result = find_conflicts([SearchName("Wayne Enterprises", ROLE_ADVERSE)], KNOWN)
	assert result.status == "Clear"
	assert result.highest_severity is None


def test_exclude_self():
	result = find_conflicts([SearchName("Maria Lopez")], KNOWN, exclude={("Contact", "maria-lopez")})
	assert result.status == "Clear"


def test_hits_sorted_by_severity_then_score():
	result = find_conflicts(
		[SearchName("Acme Logistics", ROLE_ADVERSE), SearchName("Maria Lopez", ROLE_PROSPECT)], KNOWN
	)
	assert [h.severity for h in result.hits] == sorted(
		[h.severity for h in result.hits], key=["High", "Medium", "Low"].index
	)


def test_split_names():
	assert split_names("Acme Inc.\nGlobex; Initech\n\n") == ["Acme Inc.", "Globex", "Initech"]
	assert split_names(None) == []


def test_single_first_name_is_not_a_conflict_but_multi_token_subset_is():
	assert similarity(normalize("Ada"), normalize("Ada Lovelace")) < 88
	assert similarity(normalize("Acme Logistics"), normalize("Acme Logistics Holdings East")) >= 88
	assert similarity(normalize("Jon Smith"), normalize("John Smith")) >= 88


def test_one_shared_word_is_not_a_match():
	assert similarity(normalize("Lena Brightline"), normalize("Brightline Foods")) < 88
	assert similarity(normalize("Acme Logistcs"), normalize("Acme Logistics")) >= 88
	assert similarity(normalize("Maria Lopez"), normalize("Maria Lopez Garcia")) >= 88
