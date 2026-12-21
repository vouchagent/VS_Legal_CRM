---
description: Add a DocType to Vouchstone LegalCRM the Frappe way
argument-hint: <DocType name> <purpose>
---

Add the DocType **$ARGUMENTS**.

1. Create it in the desk (`/app/doctype/new`, module **Vouchstone LegalCRM**, developer mode on) or write `vouchstone_legalcrm/vouchstone_legalcrm/doctype/<snake_name>/<snake_name>.json` plus `__init__.py` and a controller class.
2. Permissions: Sales Manager full, Sales User as needed, System Manager full. If it belongs to a matter, add a `matter` Link field and register it in `hooks.py` under `permission_query_conditions` and `has_permission` with the `matter_child_*` functions so ethical walls apply.
3. Run `bench --site <site> migrate`.
4. Add API endpoints in `vouchstone_legalcrm/api/` (type annotated, permission checked) and a page or panel in `frontend/src/` if users need it.
5. Add an integration test in `vouchstone_legalcrm/tests/`.
