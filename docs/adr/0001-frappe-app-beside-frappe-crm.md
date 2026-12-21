# ADR 0001: Build Vouchstone LegalCRM as a Frappe app beside Frappe CRM

- Status: Accepted
- Date: 2026-12-15

## Context

The firm wants a legal CRM on Frappe CRM. Forking Frappe CRM would make every upstream release a merge project.

## Decision

Ship a separate app, `vouchstone_legalcrm`, with `required_apps = ["crm"]`. Reuse CRM Lead, CRM Deal, Contact and CRM Organization. Add fields through Custom Field records with a `vl_` prefix, created in `install.py`. Add behaviour through `doc_events`. Never edit files in `apps/crm`.

Vouchstone LegalCRM has its own Vue SPA at `/legalcrm` for legal workflows. Frappe CRM's UI at `/crm` keeps working on the same data.

## Consequences

- Frappe CRM upgrades with `bench update` and no merge conflicts.
- Two UIs exist. Legal staff use `/legalcrm`; CRM's UI stays available for email, calls and WhatsApp.
- UI-level extensions inside `/crm` itself are out of scope.
