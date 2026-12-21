---
description: Add a new legal connector end to end (code, tests, docs, catalog)
argument-hint: <vendor name> [docs URL]
---

Add a connector for **$ARGUMENTS** to Vouchstone LegalCRM.

1. Research first. Find the vendor's official API docs (auth type, base URL and regions, the endpoints for each entity, pagination, webhook registration, webhook signature header and algorithm). Do not guess. If access is partner-only or a detail cannot be confirmed, set `verification = "partner"` and read the uncertain value from `self.option(...)`.
2. Decide the tier with the rules in `docs/connectors/README.md`. Link-only tools go in `vouchstone_legalcrm/core/connectors/links.py` as a `LinkSpec`; stop after step 6 for those.
3. Create `vouchstone_legalcrm/core/connectors/<vendor>.py` subclassing `BaseConnector`:
   - class attributes: `key`, `name`, `category`, `tier`, `auth_type`, `docs_url`, `capabilities`, `entities`, `verification`
   - `api_base()`, `test_connection()`, and the capability methods it supports (`pull`/`fetch`/`push`, `send_for_signature`/`signature_status`/`download_signed`, `ensure_folder`/`list_documents`/`upload`, docket methods)
   - webhooks: `verify_signature` over raw body bytes, `handshake` if the vendor verifies URLs, `parse_webhook` returning `WebhookChange`s, `register_webhooks`/`renew_webhooks`
   - return canonical dicts only (see `core/models.py` and existing connectors for the matter/contact shapes)
   - no `import frappe`
4. Register the class in `vouchstone_legalcrm/core/connectors/registry.py` (`TIER1` tuple).
5. Write `tests/unit/test_<vendor>.py` with `responses`: auth headers, pagination, canonical mapping, push body, signature pass/fail, webhook parsing. Run `python -m pytest`.
6. Add a section to `docs/connectors/README.md`: what syncs, credentials needed, `extra_config` keys, webhook setup, known limits.
7. Run `ruff check . && ruff format .`, then `bench --site <site> migrate` so the Legal Connector catalog picks it up.
8. If it touches matters or signatures, add a flow test to `vouchstone_legalcrm/tests/test_flows.py` and run `bench --site <site> run-tests --app vouchstone_legalcrm`.

Report what was verified against docs and what is marked partner/configurable.
