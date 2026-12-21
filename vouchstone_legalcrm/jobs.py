"""One place to enqueue background work.

Jobs run inline during tests (``frappe.flags.in_test``) or when
``frappe.flags.vouchstone_legalcrm_sync_jobs`` is set, so end-to-end flows are testable.
"""

from __future__ import annotations

import frappe


def enqueue(
	method: str,
	*,
	queue: str = "short",
	job_id: str | None = None,
	after_commit: bool = True,
	timeout: int | None = None,
	**kwargs,
):
	if frappe.flags.in_test or frappe.flags.get("vouchstone_legalcrm_sync_jobs"):
		return frappe.get_attr(method)(**kwargs)
	return frappe.enqueue(
		method,
		queue=queue,
		job_id=job_id,
		deduplicate=bool(job_id),
		enqueue_after_commit=after_commit,
		timeout=timeout,
		**kwargs,
	)


def commit() -> None:
	"""Commit mid-request work (background jobs, guest endpoints). A no-op in tests so they stay isolated."""
	if frappe.flags.in_test:
		return
	frappe.db.commit()  # nosemgrep


def savepoint(name: str = "vouchstone_legalcrm") -> None:
	frappe.db.savepoint(name)


def rollback(name: str = "vouchstone_legalcrm") -> None:
	"""Undo work since the matching savepoint only, never the caller's whole transaction."""
	frappe.db.rollback(save_point=name)
