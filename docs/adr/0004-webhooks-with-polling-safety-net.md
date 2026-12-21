# ADR 0004: Webhooks first, polling as the safety net

- Status: Accepted
- Date: 2026-12-15

## Decision

One guest endpoint receives every vendor's webhooks. It verifies quickly, stores the raw event and processes it in a background job with retries (1, 5, 30, 120 minutes, then Dead). Scheduled jobs also poll practice-management systems every 15 minutes, dockets every 15 minutes and open envelopes hourly. Missed or delayed webhooks therefore heal without staff action.

## Consequences

- Local development needs a public HTTPS tunnel to receive webhooks; polling still works without one.
- Vendor rate limits apply to polling. The HTTP client honours `Retry-After`.
