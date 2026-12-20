# Data and realtime — Fleet operations

Contract: `ultra_mode/references/realtime-and-analytics.md`. Numbers here are the ones the latency
drill and the reconciliation job will hold the build to.

## Schema

| Table | Purpose | Partition | Indexes | Retention |
|---|---|---|---|---|
| ping | raw telemetry, append-only | day, org_id | (org_id, device_id, recorded_at desc) | 90 d raw |
| vehicle_state | latest position per vehicle | — | pk (org_id, vehicle_id) | current only |
| geofence_event | enter/exit with dwell | month | (org_id, site_id, occurred_at) | 13 m |
| assignment | published shifts | month | (org_id, worker_id, slot_id), (org_id, slot_id) | 7 y |
| rotation_cycle | versioned cycles | — | (org_id, cycle_hash) unique | 7 y |
| carpool_group | driver + riders + vehicle | month | (org_id, shift_slot_id) | 7 y |
| route_plan | versioned stop order + matrix hash | month | (org_id, carpool_id, version) | 7 y |
| trip | executed movement | month | (org_id, vehicle_id, started_at) | 7 y |
| distance_ledger | one row per vehicle-day | month | pk (org_id, vehicle_id, day) | 7 y |
| fuel_transaction | card + manual fills | month | (org_id, vehicle_id, filled_at) | 7 y |
| quota_ledger | fairness accrual, append-only | month | (org_id, worker_id, group_id, period) | 7 y |
| kpi_hourly / kpi_daily | rollups with numerator, denominator, n | month | pk (kpi_id, bucket, key_hash) | indefinite |
| audit_event | actor, action, before/after, reason | month | (org_id, object_type, object_id, at) | 2 y |

```sql
create table ping (
  org_id        uuid not null,
  device_id     uuid not null,
  recorded_at   timestamptz not null,
  received_at   timestamptz not null default now(),
  lat           double precision not null,
  lon           double precision not null,
  accuracy_m    real,
  speed_mps     real,
  heading       real,
  source        text not null default 'mobile',
  primary key (org_id, device_id, recorded_at)
) partition by range (recorded_at);

create index on ping (org_id, device_id, recorded_at desc);

create table vehicle_state (
  org_id uuid not null, vehicle_id uuid not null,
  last_ping_at timestamptz not null, lat double precision, lon double precision,
  accuracy_m real, trip_id uuid, stale boolean not null default false,
  primary key (org_id, vehicle_id)
);
```

Why the split: the firehose is append-only and partitioned; the live map reads a small upserted table
so a 120-vehicle viewport never scans telemetry history.

## Events

Envelope: `event_id · type · schema_version · org_id · subject · recorded_at · received_at ·
idempotency_key · payload`.

| Event | Producer | Consumers | Idempotency key |
|---|---|---|---|
| `ping.recorded` | mobile / telematics | enricher, vehicle_state, fan-out | `device_id:recorded_at` |
| `shift.published` | publisher | quota ledger, notifications, board | `cycle_id:version` |
| `carpool.published` | solver | route builder, notifications | `carpool_id:version` |
| `route.published` | route builder | fan-out, adherence monitor | `route_id:version` |
| `trip.completed` | distance derivation | rollups, KPI, billing | `trip_id` |
| `fuel.imported` | importer | fuel derivation, rollups | `fuel_txn_id` |

## Idempotency and ordering

- Ingest upserts on `(org_id, device_id, recorded_at)` and keeps the row with the smaller
  `accuracy_m`. A replayed batch returns `200 {accepted: 0, duplicates: n}`.
- Out-of-order arrivals are buffered for 2 minutes before a device-day segment is closed; a ping that
  arrives later is written but excluded from that closed segment and lands in the next one.
- Clock skew beyond ±5 minutes is stored, excluded from latency metrics, and flagged on the trip.
- Solver runs are keyed by `(input_hash, seed)`; a re-run returns the stored publish instead of a new
  version.

## Latency budget

Measured end to end, at the named point, during the P3 drill (500 vehicles at 15 s ≈ 33 pings/s).

| Hop | p50 | p95 | p99 | Where measured |
|---|---|---|---|---|
| device → ingest accepted | 1 s | 3 s | 6 s | server timer per request |
| ingest → vehicle_state visible | 0.5 s | 2 s | 4 s | `now() - received_at` on the row |
| vehicle_state → browser paint | 1 s | 3 s | 5 s | client mark vs `received_at` |
| **end to end** | **3 s** | **5 s** | **8 s** | synthetic probe every minute |
| 1-min rollup freshness | 60 s | 90 s | 120 s | bucket end vs now |
| KPI query | 200 ms | 800 ms | 1.5 s | API histogram |

Stale threshold: `max(60 s, 2 × device cadence)` → `vehicle_state.stale = true`, badge on the map,
alert when more than 10 vehicles are stale at once.

## Retention

| Data | Raw | Rollup | Aggregate | Deletion rule |
|---|---|---|---|---|
| pings | 90 d | 13 m (1-min) | daily, indefinite | GDPR erasure pseudonymises `device_id` after 30 d |
| trails (rendered) | 90 d | — | — | derived from pings, deleted with them |
| assignments | 7 y | — | — | legal retention; worker reference pseudonymised on request |
| fuel transactions | 7 y | — | — | financial record |
| quota ledger | 7 y | — | — | fairness disputes need history |
| audit | 2 y | — | — | append-only |

## Rollups and reconciliation

- Idempotent by `(kpi_id, bucket, key_hash)`; recomputation overwrites, it never accumulates.
- Stored fields: `numerator, denominator, n, provisional` so ratios re-aggregate as
  `sum(num)/sum(den)`, never `avg(ratio)`.
- Nightly reconciliation recomputes every KPI from raw and compares to the rollup; tolerance 0.5% and
  zero missing buckets. Drift turns the panel `provisional` and pages the owner.
- Backfill: `python -m jobs.rollup backfill --from --to --kpi KPI-003 --dry-run` prints the diff
  before writing.

```sql
-- reconciliation shape: ledger vs rollup for one bucket
select r.kpi_id, r.value, l.value
from kpi_daily r
join (select sum(reconciled_km) as value from distance_ledger
      where org_id = :org and day = :day) l on true
where r.kpi_id = 'KPI-001' and r.bucket = :day
  and abs(r.value - l.value) / nullif(l.value, 0) > 0.005;
```

## Realtime fan-out

- Transport: SSE (proxy-friendly, auto-reconnect); WebSocket only if dispatch commands need the same
  channel later.
- Subscription scope: `org_id` from the session plus either a viewport bbox or an explicit subject
  list. A subscription without `org_id` is refused at the edge.
- Thinning: at most one position update per vehicle per 5 s; bursts are coalesced; off-screen
  vehicles are dropped unless pinned by the dispatcher.
- Backpressure: bounded per-connection queue (1k messages), drop-oldest for positions, never for
  route changes or exceptions.
- Reconnect: `Last-Event-ID` replay from an outbox for 5 minutes, otherwise a fresh snapshot with
  `resync: true`.

## Failure and staleness

| Situation | Detection | Behaviour |
|---|---|---|
| vehicle feed gap | no ping > 2× cadence | `stale` badge, alert at >10 vehicles |
| duplicate batch | idempotency key hit | 200 with `duplicates: n`, no writes |
| enricher backlog | queue depth and lag metric | shed geofence enrichment before dropping pings |
| rollup failure | missing bucket at close | keep previous value, `provisional: true` |
| matrix outage | adapter error rate | cached matrix, ETA labelled approximate |
| clock skew | `received_at - recorded_at` outside ±5 min | stored, excluded from latency, flagged |

## Privacy

- A manager sees a worker's trail only inside the shift window plus 30 minutes; the worker always
  sees their own. Every manager query on a trail writes an audit row.
- Client managers see aggregates only — never a raw trail, never another client's rows.
- Aggregate floors: any cohort report requires k ≥ 5 people and k ≥ 3 vehicles, else suppressed.
- Erasure: pseudonymise the device and worker reference after 30 days for leavers; aggregates stay,
  raw pings for that worker are deleted at 90 days or on request, whichever comes first.
