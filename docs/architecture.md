# Architecture

Vouchstone LegalCRM is one Frappe app installed on the same site as Frappe CRM. It reuses CRM's records for the sales side and adds legal records, a connector hub and its own web app.

```
 Prospects ──► /intake, /book ─┐
 Staff ──────► /legalcrm (Vue) ─┼──► Frappe site ──────────────────────────────────────────┐
 Clients ────► /client-portal ──┘    │ Frappe CRM (unchanged): Lead, Deal, Contact, Org    │
                                     │ vouchstone_legalcrm: matters, conflicts, letters, portal, ...  │
                                     │ connector hub: OAuth, webhooks, sync engine         │──► Clio / MyCase / Filevine / LawVu
                                     │ MariaDB · Redis · RQ workers · scheduler            │──► Docusign / SignNow / DocuSeal / Ironclad / Juro
                                     └─────────────────────────────────────────────────────┘──► Box / Dropbox · CourtListener
```

## Layers

| Layer | Path | Depends on | Tested by |
| --- | --- | --- | --- |
| Core | `vouchstone_legalcrm/core` | Python stdlib, `requests` | `tests/unit` (pytest, no site) |
| Integrations | `vouchstone_legalcrm/integrations` | core, frappe | `vouchstone_legalcrm/tests` |
| Services | `vouchstone_legalcrm/services` | integrations, frappe | `vouchstone_legalcrm/tests` |
| API | `vouchstone_legalcrm/api` | services | `vouchstone_legalcrm/tests`, front end |
| UI | `frontend/`, `vouchstone_legalcrm/www` | API | build + screenshots |

Keeping vendor logic in `core` means a connector can be developed and tested without a database, and the same code serves webhooks, polling and pushes.

## Data model

Reused from Frappe CRM: **CRM Lead** (inquiry), **CRM Deal** (prospective engagement), **Contact**, **CRM Organization**, **CRM Task**, **FCRM Note**. Vouchstone LegalCRM adds `vl_` custom fields to them (practice area, adverse parties, referrer, conflict status, engagement letter, legal matter).

New DocTypes, in module Vouchstone LegalCRM:

- Legal work: Legal Matter (+ Matter Party, Matter Wall User), Practice Area, Legal Deadline, Matter Document, Court Case, Docket Entry
- Intake: Intake Form Template (+ Intake Question), Intake Submission, Consultation, Referrer
- Conflicts: Conflict Check (submittable; sign-off = submit) + Conflict Hit
- Engagement: Engagement Template, Engagement Letter
- Nurture: Nurture Sequence (+ Nurture Step), Nurture Enrollment
- Portal: Portal Client (+ Portal Client Matter), Portal Message
- Connectors: Legal Connector (catalog), Connector Account, Sync Mapping (+ Sync Mapping Field), External Reference, Webhook Event, Sync Log
- Vouchstone LegalCRM Settings (single)

## Key flows

**Inquiry → matter**

1. A lead arrives from an intake form, booking, staff entry or CRM channels (email, WhatsApp, calls).
2. `events.lead_after_insert` enqueues a conflict check, enrolls the lead in the inquiry sequence and creates a call-back task.
3. Staff qualify the lead and Frappe CRM's `convert_to_deal` creates the deal. Vouchstone LegalCRM copies the legal fields and checks conflicts again.
4. A lawyer reviews hits and signs off. Clear or Waived unlocks the engagement letter; the API refuses to send while a conflict is open.
5. The letter is rendered from a template, turned into a PDF and sent through the chosen e-signature connector, with a webhook callback.
6. The signed webhook (or the hourly status poll) marks it Signed, attaches the PDF and moves the deal to Engaged.
7. `deal_on_update` opens a Legal Matter, then `provision_matter` creates the client and matter in the practice-management system, plus a document folder with a webhook watch.

**Webhooks**

`/api/method/vouchstone_legalcrm.api.webhook.receive?account=…&token=…` handles every vendor. It checks the account token and optional IP allowlist, answers vendor handshakes (Clio `X-Hook-Secret`, Dropbox `challenge`), verifies signatures over the raw body, stores a Webhook Event (deduplicated by hash), enqueues processing and replies 200. Processing routes each change: matters and contacts go to the sync engine, envelopes to the engagement service, documents to the folder refresh, dockets to the court service. Failures retry at 1, 5, 30 and 120 minutes, then go Dead.

**Sync**

`SyncEngine.pull_entity` pages until caught up and stores a per-entity cursor. Each record is applied through `FrappeRepository`, and External Reference keeps the external ID and a payload hash. An identical payload is skipped. Inbound writes run inside `inbound()`, so doc hooks do not push them back. Field ownership decides which side may write each field.

## Security

See [security.md](security.md).
