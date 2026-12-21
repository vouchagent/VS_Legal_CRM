# AGENTS.md

Instructions for AI coding agents (Claude Code, Codex, Cursor, Copilot and others) working in this repo. Humans: this is also the fastest orientation to the codebase.

## What this is

Vouchstone LegalCRM is a legal CRM for law firms. It is a Frappe app (`vouchstone_legalcrm`) that installs next to Frappe CRM (`crm`) on Frappe Framework v15. It adds legal intake, conflict checks, engagement letters, matters, a client portal and connectors to legal systems (Clio, MyCase, Filevine, LawVu, Docusign, SignNow, DocuSeal, Ironclad, Juro, Box, Dropbox, CourtListener, plus link-only tools).

Frappe CRM is never modified. Vouchstone LegalCRM only adds DocTypes, custom fields (`vl_` prefix), hooks and its own web app at `/legalcrm`.

## Layout

```
vouchstone_legalcrm/
  core/            Pure Python. NEVER import frappe here. Unit tested in milliseconds.
    conflicts.py   Name normalization and conflict matching
    scoring.py     Lead score with reasons
    jurisdictions.py State playbooks: filing deadlines, fee rules (each with a citation)
    signatures.py  Webhook signature verification
    mapping.py     Field rules, ownership (CRM vs source), payload hashing
    sync.py        SyncEngine + Repository protocol
    http.py        HTTP client: retries, 429 handling, OAuth refresh
    connectors/    One class per vendor; registry.py lists them
  integrations/    Frappe adapters: Connector Account -> connector, FrappeRepository
  services/        Business flows that use Frappe (conflicts, engagement, matters, sync, court, documents, nurture, intake, ai,
                   agent = triage/routing/drafts as Agent Action proposals, copilot = Ask Claude tool loop)
  api/             @frappe.whitelist endpoints. Keep them thin: check permissions, call a service
  vouchstone_legalcrm/doctype DocType JSON + controllers (generated layout, edit via desk or JSON)
  events.py        doc_events handlers wired in hooks.py (enqueue work, never block saves)
  permissions.py   Ethical walls (query conditions + has_permission)
  tasks.py         Scheduler jobs
  jobs.py          enqueue/commit/savepoint helpers (inline in tests)
  www/             Public pages: intake form, booking, client portal; SPA shell
  tests/           Frappe integration tests (real site, vendors mocked with `responses`)
frontend/          Vue 3 + Vite + Tailwind SPA served at /legalcrm
voice/             LiveKit voice intake worker (ElevenLabs + Claude). Runs outside Frappe; see docs/voice-agent.md
tests/unit/        Framework-free tests for vouchstone_legalcrm/core
docs/              Architecture, ADRs, connector setup, runbooks
```

## Commands

| Task | Command |
| --- | --- |
| Unit tests (no site) | `python -m pytest` |
| Lint / format | `ruff check . && ruff format --check .` / `ruff format .` |
| Integration tests | `bench --site <site> run-tests --app vouchstone_legalcrm` (site needs `allow_tests`) |
| One test class | `bench --site <site> run-tests --app vouchstone_legalcrm --test vouchstone_legalcrm.tests.test_flows.TestPullSync` |
| Build front end | `cd frontend && yarn build` (or `bench build --app vouchstone_legalcrm`) |
| Apply DocType changes | `bench --site <site> migrate` |
| Demo data | `bench --site <site> execute vouchstone_legalcrm.demo.seed` |

Integration tests run inside a real site and roll back. They mute email on import (`tests/__init__.py`); never run them with email unmuted any other way, because Frappe's send path commits and leaks test records into the site.

Run unit tests and lint before saying a change is done. Run integration tests when you touch `services/`, `api/`, `events.py`, `permissions.py` or DocTypes.

## Rules

1. **Core stays pure.** `vouchstone_legalcrm/core/**` must not import `frappe`. Put Frappe calls in `integrations/` or `services/`.
2. **Tabs, not spaces**, in Python, JS and Vue (Frappe style). `ruff format` enforces Python.
3. **Whitelisted methods are type annotated** (`require_type_annotated_api_methods = True`). Guest endpoints (`allow_guest=True`) need `@rate_limit` and must never trust input: validate, cap lengths, escape before rendering.
4. **Permissions first.** Use `doc.check_permission(...)` or `frappe.get_list` (which applies ethical walls). Use `ignore_permissions=True` only in system flows (webhooks, scheduled jobs, intake) and say why in a comment.
5. **Background work goes through `vouchstone_legalcrm.jobs.enqueue`**, never `frappe.enqueue` directly, so tests run it inline. Use `vouchstone_legalcrm.jobs.commit/savepoint/rollback` rather than `frappe.db.commit/rollback` in services.
6. **Inbound writes are wrapped in `integrations.repository.inbound()`** so doc hooks do not push the same data back (loop prevention). Field ownership lives in `core/mapping.py` and Sync Mapping records.
7. **Never delete synced records.** A delete in the source archives the CRM record; conflict history must stay reproducible.
8. **Secrets** live in Password fields (encrypted). Never log tokens, never put secrets in `extra_config`, never commit `.env` files.
9. **Webhooks** must verify the per-account URL token and, where the vendor signs, the signature over the raw body bytes. Answer fast; process in a job.
10. **AI output is a draft.** Nothing from `services/ai.py`, `services/agent.py` or `services/copilot.py` is sent to a client without a person approving it. The agent proposes Agent Actions; Ask Claude tools are read-only and run as the signed-in user.
12. **No Frappe screens for users.** Every user task has a page under `/legalcrm`; never link to `/app/...` or `/crm`. Those paths redirect to the app (`branding.resolve_path`).
11. **Don't invent vendor API details.** If you are not sure of an endpoint or payload, mark the connector `verification = "partner"` and make the value configurable via `extra_config`.

## Adding a connector

Follow `.claude/commands/add-connector.md`. In short: subclass `BaseConnector` in `vouchstone_legalcrm/core/connectors/`, register it in `registry.py`, write unit tests with `responses`, add a section to `docs/connectors/README.md`, run `bench migrate` so the Legal Connector catalog updates.

## Domain words

- **Lead**: an inquiry (CRM Lead). **Deal**: a prospective engagement (CRM Deal). **Matter**: an engaged piece of legal work (Legal Matter).
- **Conflict check**: search for existing relationships that could bar the engagement. Severity is High when an adverse party is an existing client (or the reverse).
- **Ethical wall**: a matter only listed users can see.
- **Engagement letter**: the fee agreement the client signs before work starts.
