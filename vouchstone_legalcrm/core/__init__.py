"""Framework-free business logic for Vouchstone LegalCRM.

Nothing in this package may import ``frappe``. Code here is pure Python so it
can be unit tested in milliseconds (``pytest tests/unit``) and reasoned about
without a running site. Frappe-specific glue lives in ``vouchstone_legalcrm.integrations``
and ``vouchstone_legalcrm.services``.
"""
