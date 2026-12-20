# Realtime and analytics

Two promises get made in almost every brief: "real-time" and "analytics". Both are engineering
contracts with numbers attached. This file supplies the contracts so the plan can be built and
disputed in specifics rather than adjectives.

## 1. Event envelope

Every event that crosses a boundary uses one shape. No exceptions, no per-feature fields at the top.

```json
{
  "event_id": "uuid-v7",
  "type": "ping.recorded | trip.started | route.published | shift.published | fuel.imported",
  "schema_version": 3,
  "org_id": "…",
  "subject": {"kind": "vehicle", "id": "…"},
  "recorded_at": "2026-12-20T08:15:03Z",
  "received_at": "2026-12-20T08:15:05Z",
  "idempotency_key": "device:veh-12:2026-12-20T08:15:03Z",
  "payload": {}
}
```

Rules:

- `recorded_at` is the device's clock; `received_at` is ours. Never overwrite one with the other.
- `idempotency_key` is unique per logical fact. Replays collide, not duplicate.
- `schema_version` is additive-only within a major version; consumers ignore unknown fields.
- `org_id` is mandatory — it is the tenancy guard for every downstream subscription.

## 2. Ping contract

| Field | Rule | Consequence if violated |
|---|---|---|
| cadence | 15–30 s while on shift, or 100 m movement | distance noise, battery drain |
| batch | up to 50 pings per request, gzip | request storm |
| accuracy | drop > 50 m | false distance |
| duplicate | same `(device_id, recorded_at)` → upsert, keep highest accuracy | inflated km |
| out of order | buffer 2 min before closing a segment | wrong ordering, wrong speed |
| clock skew | accept ±5 min, mark outside | negative durations |
| offline | local queue with backoff, survive app restart | gaps |
| transport | HTTPS POST (works everywhere), optional MQTT later | — |

Mobile detail worth planning early: a foreground service or background location task, an OS-level
battery exemption, and a queue that survives airplane mode. If the brief says "live GPS", this is the
part users notice.

## 3. Pipeline

```
device → edge validation → ingest endpoint (idempotent upsert)
       → raw table (partitioned by day, org)
       → enricher (clean, snap, geofence, trip split)
       → latest-state table (one row per vehicle)
       → rollups (1 min → hour → day)
       → fan-out (SSE per viewport/subject)
       → dashboard queries (pre-aggregated only)
```

Each arrow is a failure boundary. Each one gets a metric: accepted/rejected ratio, enrichment lag,
latest-state staleness, rollup lag, fan-out connections, query p95.

## 4. Latency budget

"Real-time" becomes a table. Fill it in `06-data-realtime.md`; the checker requires the section.

| Hop | p50 | p95 | p99 | Measured where |
|---|---|---|---|---|
| device → ingest accepted | 1 s | 3 s | 6 s | server timer, per request |
| ingest → latest state visible | 0.5 s | 2 s | 4 s | timestamp delta in the row |
| latest state → browser paint | 1 s | 3 s | 5 s | client mark vs `received_at` |
| **end to end** | **3 s** | **5 s** | **8 s** | synthetic probe, every minute |
| rollup freshness (1 min bucket) | 60 s | 90 s | 120 s | max(bucket_end − now) |
| dashboard query | 200 ms | 800 ms | 1.5 s | API histogram |

Rules: publish **stale** state at 2× the cadence, with a visible marker; never render a stale
position as if it were live.

## 5. Storage

| Data | Table | Partition | Retention | Notes |
|---|---|---|---|---|
| raw pings | `ping` | by day, `org_id` | 90 d | append-only, compressed |
| latest state | `vehicle_state` | none | current | upserted, small |
| geofence events | `geofence_event` | by month | 13 m | debounced |
| trips | `trip` | by month | 7 y (billing) | reconciled |
| distance ledger | `distance_ledger` | by month | 7 y | one row per vehicle-day |
| fuel transactions | `fuel_txn` | by month | 7 y | quarantine flag |
| KPI rollups | `kpi_daily`, `kpi_hourly` | by month | indefinite | numerator + denominator + n |
| audit | `audit_event` | by month | 2 y | append-only, no PII in payload |

Indexing: `(org_id, recorded_at)` on pings; `(org_id, vehicle_id, day)` on ledger; every KPI query
must be answerable from a rollup, never from raw pings.

## 6. Rollups and reconciliation

- Rollups are **idempotent by `(kpi_id, bucket, key)`**: recompute overwrites, it does not accumulate.
- Each rollup stores numerator, denominator and sample count, so a ratio can be re-aggregated
  correctly (`sum(num)/sum(den)`, not `avg(ratio)`).
- A nightly reconciliation job recomputes from raw and compares. It fails loudly on > 0.5% drift or a
  missing bucket. Drift is a P1 incident, not a rounding note.
- Backfill is a first-class CLI: `backfill --from --to --kpi` with a dry-run diff.

## 7. Fan-out to the UI

- Transport: SSE for read-only feeds (simple, proxy-friendly, auto-reconnect); WebSocket only if the
  UI must send commands at the same cadence.
- Subscription is **scoped**: viewport bbox or subject ids, plus `org_id` from the session. An
  unscoped subscription is a data leak with extra steps.
- Server-side thinning: at most one position update per vehicle per 5 s; coalesce bursts; drop
  updates for off-screen subjects unless pinned.
- Backpressure: bounded per-connection queue, drop-oldest for positions, never for events (route
  changes, exceptions).
- Reconnect: client sends `last_event_id`; server replays from the outbox within a window, else sends
  a snapshot with `resync: true`.

## 8. Analytics API

- Pre-aggregated endpoints only: `/kpis`, `/kpis/{id}/series`, `/kpis/{id}/breakdown`.
- Query params: window, granularity, filters by client/site/vehicle/driver. Every filter maps to an
  indexed column, or it is rejected.
- Response includes `{value, unit, n, window, generated_at, provisional}` — the client never computes
  a KPI.
- Cache: `ETag` + `Cache-Control: private, max-age=60`; long windows cached at the edge per org.
- Exports reuse the same query builder, so a CSV cannot disagree with the screen.

## 9. Failure and privacy

| Situation | Detection | Behaviour |
|---|---|---|
| Feed gap per vehicle | no ping > 2× cadence | mark `stale`, badge in UI, alert if > 10 vehicles |
| Clock skew | `received_at − recorded_at` outside ±5 min | keep both, exclude from latency metrics |
| Duplicate batch | idempotency key hit | 200 with `duplicates: n`, no writes |
| Enricher backlog | queue depth + lag metric | shed geofence enrichment before dropping pings |
| Rollup failure | missing bucket at close | keep previous value, `provisional: true` |
| Location privacy | access log query | manager sees shift window + 30 min; worker always; admin sees aggregates |
| GDPR deletion | worker erasure request | pseudonymise pings > 30 d, keep aggregates |

Aggregates may outlive the rows they came from only if no individual can be re-identified; state that
rule in `06-data-realtime.md` and test the k-anonymity floor (k ≥ 5) on small groups.
