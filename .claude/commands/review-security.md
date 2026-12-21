---
description: Security review of the current diff for a legal CRM
---

Review `git diff` (and new files) for:

- Guest endpoints without `@rate_limit`, input validation or length caps
- `ignore_permissions=True` without a reason, or reads that bypass ethical walls (`frappe.get_all` on matter data in user-facing APIs instead of `frappe.get_list`)
- Webhook handlers that skip the URL token or signature check, or verify against re-serialized JSON instead of raw bytes
- Secrets in logs, `extra_config`, error messages or the front end
- HTML built from user input without escaping (intake answers, client names in letters, `v-html`)
- Writes to external systems that could loop (missing `inbound()` wrapper) or delete client data
- AI output sent to clients without human approval

Report findings by severity with file and line, and the fix.
