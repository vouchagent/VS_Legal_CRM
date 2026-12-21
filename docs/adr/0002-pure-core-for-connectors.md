# ADR 0002: Keep connector and matching logic framework-free

- Status: Accepted
- Date: 2026-12-15

## Context

Connectors are the riskiest code: vendor APIs, signatures, pagination, token refresh. Testing them through a full Frappe site is slow, which leads to fewer tests.

## Decision

`vouchstone_legalcrm/core` contains connectors, the conflict matcher, signature checks, field mapping and the sync engine. It must not import `frappe`. Persistence sits behind a small `Repository` protocol, implemented by `FrappeRepository`.

## Consequences

- The 50 unit tests run in under a second, and any vendor change can be checked with `responses`.
- One extra seam (Repository) between the engine and Frappe.
