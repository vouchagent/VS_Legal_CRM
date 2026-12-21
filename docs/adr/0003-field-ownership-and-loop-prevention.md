# ADR 0003: Field ownership and loop prevention for two-way sync

- Status: Accepted
- Date: 2026-12-15

## Decision

- Every mapped field has one owner. The source system owns matter status, numbers, dates and billing data. The CRM owns intake data and notes. Rules default from `core/mapping.DEFAULT_RULES`, and a firm can override them per connector with Sync Mapping records.
- Inbound writes run inside `repository.inbound()`, which sets `frappe.flags.vouchstone_legalcrm_inbound`. Doc hooks skip pushes while the flag is set.
- External Reference stores a SHA-256 hash of the last applied canonical payload. Identical payloads, such as echoes or duplicate deliveries, are skipped.
- Deletes in the source archive the CRM record and never delete it, which keeps conflict checks reproducible.
