from vouchstone_legalcrm.core.connectors.base import AccountConfig, BaseConnector
from vouchstone_legalcrm.core.models import ExternalRecord, PullPage, WebhookChange
from vouchstone_legalcrm.core.sync import Ref, SyncEngine


class FakeConnector(BaseConnector):
	key = "fake"
	auth_type = "None"

	def __init__(self, pages, records=None):
		super().__init__(AccountConfig(key="fake"))
		self.pages = list(pages)
		self.records = records or {}

	def api_base(self):
		return "https://fake.invalid"

	def pull(self, entity, cursor=None):
		return self.pages.pop(0)

	def fetch(self, entity, external_id):
		return self.records.get(external_id)


class MemoryRepo:
	def __init__(self):
		self.refs = {}
		self.docs = {}
		self.archived = []

	def get_ref(self, entity, external_id):
		return self.refs.get((entity, external_id))

	def apply(self, record, existing):
		name = existing.name if existing else f"DOC-{len(self.docs) + 1}"
		if record.data.get("explode"):
			raise ValueError("bad record")
		self.docs[name] = record.data
		return Ref("Legal Matter", name)

	def save_ref(self, entity, external_id, ref, payload_hash):
		self.refs[(entity, external_id)] = Ref(ref.doctype, ref.name, payload_hash)

	def archive(self, entity, ref):
		self.archived.append(ref.name)


def rec(i, **data):
	return ExternalRecord("matter", str(i), {"title": f"M{i}", **data}, updated_at=f"2026-01-0{i}")


def test_pull_creates_then_skips_identical_then_updates():
	repo = MemoryRepo()
	engine = SyncEngine(
		FakeConnector(
			[PullPage([rec(1), rec(2)], cursor="c1", has_more=True), PullPage([rec(3)], cursor="2026-01-03")]
		),
		repo,
	)
	stats, cursor = engine.pull_entity("matter", None)
	assert (stats.created, stats.updated, stats.skipped) == (3, 0, 0)
	assert cursor == "2026-01-03"

	engine2 = SyncEngine(FakeConnector([PullPage([rec(1), rec(2, title="Changed")])]), repo)
	stats2, _ = engine2.pull_entity("matter", cursor)
	assert (stats2.created, stats2.updated, stats2.skipped) == (0, 1, 1)
	assert repo.docs["DOC-2"]["title"] == "Changed"


def test_one_bad_record_does_not_stop_the_run():
	repo = MemoryRepo()
	engine = SyncEngine(FakeConnector([PullPage([rec(1, explode=True), rec(2)])]), repo)
	stats, _ = engine.pull_entity("matter", None)
	assert stats.failed == 1 and stats.created == 1
	assert "bad record" in stats.errors[0]


def test_webhook_change_fetches_and_deletes_archive():
	repo = MemoryRepo()
	engine = SyncEngine(FakeConnector([], records={"9": rec(9)}), repo)
	assert engine.apply_change(WebhookChange("matter", "9")) == "created"
	assert engine.apply_change(WebhookChange("matter", "9", action="deleted")) == "updated"
	assert repo.archived == ["DOC-1"]
	assert engine.apply_change(WebhookChange("matter", "404")) == "skipped"


def test_max_pages_guard():
	pages = [PullPage([rec(1)], cursor=f"p{i}", has_more=True) for i in range(5)]
	engine = SyncEngine(FakeConnector(pages), MemoryRepo())
	_, cursor = engine.pull_entity("matter", None, max_pages=2)
	assert cursor == "p1"
