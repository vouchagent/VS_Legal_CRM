# Vouchstone LegalCRM

**The legal CRM that ties every matter's threads together:** intake, conflict checks, engagement letters, matters, documents and court activity, connected to the systems your firm already uses.

Vouchstone LegalCRM is an open-source Frappe app that installs next to [Frappe CRM](https://github.com/frappe/crm). Frappe CRM stays unmodified; Vouchstone LegalCRM adds the legal layer and its own web app at `/legalcrm`.

![Lead inbox](docs/images/inbox.png)

## What it does

| Area | Features |
| --- | --- |
| Intake | Lead inbox with speed-to-lead timer, public intake forms with conditional questions (`/intake/<form>`), staff quick intake, call-back task on every new lead |
| Consultations | Public booking page (`/book`) with availability rules, calendar event, confirmation and 24-hour reminder emails, optional consult-fee payment link |
| Conflicts | Automatic check on every lead and deal across leads, deals, contacts, organizations, matters and parties; exact, alias and fuzzy matching; severity (adverse party vs existing client = High); review queue; sign-off that locks the record; optional CourtListener party search |
| Pipeline | Kanban with legal stages (Consultation scheduled → Conflict check → Engagement sent → Engaged / Declined); lost reasons; engaging a deal opens the matter |
| Engagement letters | Jinja templates per practice area, rendered from the deal, PDF via wkhtmltopdf, sent through Docusign, SignNow, DocuSeal, Ironclad or Juro; status by webhook and hourly safety-net polling; signed PDF attached |
| Matters | Matter 360: parties, documents (Box/Dropbox folder per matter), deadlines, watched court dockets, engagement and conflict records, client messages, "Open in…" menu for 30 legal tools |
| Ethical walls | Per-matter user lists enforced in list queries, record access and child records (documents, dockets, deadlines, messages) |
| Client portal | `/client-portal`: clients see only their matters, key dates and documents, upload files into the matter folder, and message the team |
| Nurture | Email/SMS sequences for new inquiries, unsigned engagement letters, consultation no-shows and closed matters; sequences stop when the letter is signed, the deal is lost or the person unsubscribes |
| Reports | Funnel, conversion, speed to lead, consult show rate, conflict turnaround, source and referrer ROI, open matters, upcoming deadlines |
| AI assist | Optional intake summary and fit score via the Anthropic API; drafts only, never sent automatically |
| AI-native | `AGENTS.md`/`CLAUDE.md`, Claude Code commands, and an MCP server so Claude can search and work with the CRM |

<table><tr>
<td><img src="docs/images/pipeline.png" alt="Intake pipeline"></td>
<td><img src="docs/images/conflict-check.png" alt="Conflict check on a new lead"></td>
</tr><tr>
<td><img src="docs/images/engagement-letter.png" alt="Engagement letter"></td>
<td><img src="docs/images/matter-360.png" alt="Matter 360"></td>
</tr></table>

## Connectors

| Tier | Connectors | Integration |
| --- | --- | --- |
| 1 | Clio, 8am MyCase, Filevine, LawVu | Two-way: matters and contacts, backfill, webhooks, polling fallback, write-back, lead-to-matter |
| 1 | Docusign, SignNow, DocuSeal, Ironclad, Juro | Send engagement letters, track status, download signed copy |
| 1 | Box, Dropbox | Folder per matter, document list kept current by webhooks, client uploads |
| 1 | CourtListener | Docket alerts, new filings become docket entries and review deadlines, party search for conflicts |
| 2 | NetDocuments, iManage, Egnyte, DocSend, Datasite, Everlaw, Relativity, Consilio, Trellis, Bloomberg Law, Ivo, Definely, TopCounsel | Link from the matter page (configurable tenant URL) |
| 3 | CoCounsel, Harvey, Legora, Legal Brain Agent, Patlytics, Solve Intelligence, SuperLawyer, Descrybe, Legal Data Hunter, Midpage, Paxton, BoardWise, Courtroom5, General Legal, Lawve AI, LegalZoom, Lloyd | Deep link from the matter page |

Clio, Docusign, Box, Dropbox, DocuSeal and CourtListener are built against the vendors' public API docs. MyCase, Filevine, LawVu, SignNow, Ironclad and Juro grant API access through partner or customer programs; their connectors follow the published references and keep firm-specific IDs in configuration. Confirm those details when the vendor enables your access. Setup for each is in [docs/connectors/README.md](docs/connectors/README.md).

## Run it on your Mac

You need macOS with [Homebrew](https://brew.sh). Two options:

**Native (recommended for development)**

```bash
cd vouchstone_legalcrm            # the unzipped repo (or your git clone)
make setup-mac          # MariaDB, Redis, Python 3.11, Node 20, bench, Frappe CRM, Vouchstone LegalCRM, demo data
make start              # then open http://legalcrm.localhost:8000/legalcrm  (Administrator / admin)
```

**Docker** (Docker Desktop or OrbStack)

```bash
make docker-up          # first run builds the bench, ~10 minutes
```

Open http://legalcrm.localhost:8000/legalcrm. The Docker setup mirrors Frappe CRM's own development compose file.

Details, troubleshooting and the PDF dependency (wkhtmltopdf) are in [docs/runbooks/mac-setup.md](docs/runbooks/mac-setup.md).

### Useful pages

| URL | What |
| --- | --- |
| `/legalcrm` | The Vouchstone LegalCRM app (staff) |
| `/crm` | Frappe CRM's own interface (still available) |
| `/app` | Frappe desk: settings, DocTypes, reports |
| `/intake/general`, `/intake/employment` | Public intake forms |
| `/book` | Public consultation booking |
| `/client-portal` | Client portal (website users invited from a matter) |

## Develop

```bash
make test-unit          # framework-free tests, < 1 second
make test-server        # end-to-end tests on a real site, vendors mocked
make lint               # ruff
make dev-ui             # Vue hot reload on :8080
```

Architecture, decisions and conventions: [docs/architecture.md](docs/architecture.md), [docs/adr/](docs/adr/), [AGENTS.md](AGENTS.md).

## Status

Version 0.1.0. Verified on Frappe v15 with Frappe CRM `main` (v1.x):

- 50 unit tests cover the matcher, signatures, mapping, sync engine and every Tier 1 connector against mocked APIs.
- 13 integration tests run full flows on a real site. They cover intake, conflicts, sign-off, letter to signature to matter in Clio and Box, the webhook endpoint, Clio backfill, ethical walls, booking, nurture, dockets, the portal and reports.

Connecting to live vendor accounts needs your own developer credentials and sandboxes. See [docs/connectors/README.md](docs/connectors/README.md).

## License

AGPL-3.0, matching Frappe CRM. See [LICENSE](LICENSE).
