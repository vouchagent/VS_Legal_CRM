# Changelog

## Unreleased

### Payments, texting, timeline
- Payment requests for consultation fees and retainers: private pay page, Stripe Checkout with a
  signed webhook, or check/wire recorded by staff. Booking fees create a request automatically.
- Texting and call tracking through Twilio: one thread per lead, automatic first reply, missed-call
  text and call-back, STOP/START, tracking numbers that credit a source, calls routed to the office
  or the voice agent.
- Fact timeline: dated facts, amounts and (with AI assist) parties and questions from a lead's files.

### Working day
- Contacts as cards with an A–Z filter, search across name, email, company and phone, and add/edit.
- Timers and time entries (new Time Entry record): start from a lead or matter, stop to log, log by hand.
- Tasks page, and a "My day" rail on every page: running timers, upcoming consultations, deadlines
  and tasks, recent records.
- Lead inbox is a review queue: screening chips (case type, location, conflict), Accept, Remove with
  a reason, and an Ignored tab. Pipeline has Intake / Hired / Not hired tabs and column value totals.
- Colour-coded tags, a chevron stage path, and coloured connector tiles.

### Outreach and conversations
- Outreach workflows page: the follow-up sequences shown as a flow (trigger, waits, email and text
  steps), with ready-made templates and progress counts. Text steps go out through Twilio and skip
  anyone who replied STOP.
- Conversations page: every text and call thread, with "Needs reply" when the last word was theirs.
- Pipeline cards show practice area, priority (from the lead score), amount, conflicts and owner.
- Tasks can be linked to matters. `demo.seed_more` and `demo.seed_conversations` add fictional data.
- Gradient brand styling; the My day rail folds by section and can be hidden.

### Design
- New design system and shell: neutral canvas, hairline borders, sidebar with search and New intake,
  breadcrumb bar, tabbed lead record. Date-only values no longer show a day early.


### Lead management
- Lead score (0–100, Hot/Warm/Cold) with every point explained; sortable in the inbox; re-scored daily.
- In-app lead profile: edit details, assign, email (kept on the timeline), files, campaign and source.
- Lead capture endpoint for website forms, ad lead forms, directories and Zapier, with a firm key;
  repeat inquiries within 30 days are merged. Intake form links accept `?source=` and UTM tags.
- Lead sources are managed in Settings; legal-specific sources are seeded.
- State playbooks (CA, NY, TX, FL, IL): filing deadlines from the incident date, fee-agreement
  rules and intake prompts, each cited. The agent warns when a deadline is within 90 days.

### Voice intake
- LiveKit voice agent (`voice/agent.py`) with ElevenLabs speech and Claude; `/call` web call page;
  transcripts and leads saved through key-protected endpoints. See `docs/voice-agent.md`.

### Documents and signing
- Built-in documents with PDF rendering, redacted copies and e-signature on a phone (Emboss);
  engagement letters can be signed without an outside vendor.

### Connectors
- Catalog trimmed to widely used tools (24); every card has a one-line description of the product.

### Drafting
- "Draft with Claude" on emails, notes, Agent desk replies, client messages and documents.


### Agent and Claude
- **Agent desk** (`/legalcrm/agent`): the agent triages each new inquiry, routes it (practice-area intake owner, else lightest workload), drafts the first reply, and every 30 minutes looks for unanswered inquiries, unsigned engagement letters and deadlines within 3 days. Each suggestion is an Agent Action a person approves, edits or dismisses; only routing can be automatic, and only when turned on in Settings.
- **Ask Claude**: questions about the firm's leads, matters, deadlines and intake numbers, answered with tools that run with the asker's permissions (ethical walls hold). It cannot change records; drafts it suggests go to the Agent desk. Needs `pip install anthropic` and an API key in Settings.
- **Team workload** on the Agent desk: open inquiries, deals, matters and near deadlines per person.

### In-app administration
- Settings, team (invite, disable), practice areas and intake owners are pages in the app. Waiver upload is on the conflict review page.
- `/app`, `/desk` and `/crm` redirect to `/legalcrm`. For maintenance, set `"allow_admin_screens": 1` in `site_config.json` and sign in as Administrator.
- Text is about 12% larger across the staff app and public pages.

- Renamed from Caseloom to Vouchstone LegalCRM: package `vouchstone_legalcrm`, staff app at `/legalcrm`, custom field prefix `vl_`, settings DocType "Vouchstone LegalCRM Settings", default site `legalcrm.localhost`
- Vouchstone look: emerald `#167A68` primary, ink and canvas neutrals, Inter and JetBrains Mono
- Login page, website, desk navbar and email footer carry the product name and logo instead of Frappe's (`branding.py`, applied on install and migrate)
- Docker setup: first run now works on a fresh machine (volume ownership, Python 3.12, `apps.txt`, database client TLS, retry of a failed site setup)

## 0.1.0 (2026-12-15)

First release.

- Legal intake: inbox, public intake forms, consultation booking, call-back tasks, nurture sequences
- Conflict checks with exact, alias and fuzzy matching, severity, review queue and locked sign-off
- Engagement letters with templates, PDF rendering and five e-signature/CLM connectors
- Legal Matter with Matter 360, deadlines, documents, court dockets, ethical walls and client portal
- Connectors: Clio, 8am MyCase, Filevine, LawVu, Docusign, SignNow, DocuSeal, Ironclad, Juro, Box, Dropbox, CourtListener (Tier 1); 30 link connectors (Tier 2 and 3)
- Reports: funnel, sources, referrers, speed to lead, consult show rate, conflict turnaround
- AI assist (Anthropic API) for intake summaries; MCP server for AI assistants
