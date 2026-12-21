# Security, privilege and compliance

- **Access control.** Frappe roles: Sales User (staff), Sales Manager (managers, connector setup), System Manager. Clients are Website Users with the Vouchstone LegalCRM Client role and see only matters listed on their Portal Client record.
- **Ethical walls.** `Legal Matter.ethical_wall` limits a matter, and its documents, dockets, deadlines and messages, to listed users plus managers. Enforced in `permission_query_conditions` (lists, reports, search) and `has_permission` (records). Tested in `TestEthicalWalls`.
- **Conflict integrity.** Conflict Checks are submittable: signing off locks them. Clearing requires every hit to be dispositioned. Waiving requires an attached waiver. Deletes in connected systems archive records instead of removing them.
- **Secrets.** Client secrets, API keys, tokens and webhook secrets are Password fields, encrypted with the site key. They are never returned by the API: the UI only learns whether a value is set.
- **Webhooks.** Each account has a random URL token, compared in constant time. Vendor signatures are checked when available: Clio and Dropbox use hex HMAC-SHA256, Docusign base64 HMAC, Box timestamped dual keys, Ironclad RSA. Box deliveries older than 10 minutes are rejected. An optional IP allowlist is in Vouchstone LegalCRM Settings.
- **Public endpoints.** Intake and booking are rate limited (10 and 5 per 10 minutes per IP), validate every field against the form definition, cap lengths and escape values before they reach HTML or PDFs.
- **AI.** Off by default. When on, intake answers go to the Anthropic API under your API account. Output is stored as a summary for staff and never sent to a prospect.
- **Email.** Nurture emails respect Frappe's global unsubscribe list. Add jurisdiction-specific attorney-advertising text to sequence templates as required.
- **Audit.** Track Changes is on for matters, conflict checks and engagement letters. Webhook payloads are trimmed after 90 days and the event rows are kept.
