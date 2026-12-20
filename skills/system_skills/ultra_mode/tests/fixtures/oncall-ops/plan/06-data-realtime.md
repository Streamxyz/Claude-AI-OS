# Data and realtime — On-call rota

## Schema

| Table | Purpose | Partition | Index | Retention |
|---|---|---|---|---|
| rota_version | published versions + hash | none | (org_id, published_at) | 7 y |
| assignment | on-call slots per version | month | (org_id, worker_id, starts_at) | 7 y |
| ticket | work items with SLA windows | month | (org_id, status, window_end) | 3 y |
| sla_event | breach and ack transitions | month | (org_id, ticket_id, at) | 3 y |
| quota_ledger | fairness accrual, append-only | month | (org_id, worker_id, period) | 7 y |
| kpi_hourly | rollups with numerator, denominator, n | month | (kpi_id, bucket, key) | indefinite |

## Events

Envelope: `event_id, type, schema_version, org_id, subject, recorded_at, received_at,
idempotency_key, payload`. Types: `rota.published`, `ticket.created`, `ticket.assigned`,
`ticket.resolved`, `sla.breached`. Idempotency keys are `rota_id:version`, `ticket_id`, `event_id`.

## Latency budget

| Hop | p50 | p95 | p99 | Where measured |
|---|---|---|---|---|
| ticket created -> assigned | 2 s | 10 s | 30 s | server timer |
| breach detected after window end | 5 s | 20 s | 60 s | event timestamp delta |
| KPI query | 150 ms | 500 ms | 1 s | API histogram |

## Retention

Tickets 3 years (regulatory review), rota and quota ledger 7 years, SLA events 3 years, audit 2 years.
Tenant deletion removes rows and rollups; exports retain only aggregates with k >= 5.

## Privacy

Staff see their own rota and tickets only. Managers see group data inside their groups. Patient
detail never enters this system — tickets carry a reference, not clinical content.

## Failure

Duplicate events are suppressed by idempotency key. A missed breach sweep is caught by comparing
`sla_event` counts against tickets past their window; the alert fires above zero.
