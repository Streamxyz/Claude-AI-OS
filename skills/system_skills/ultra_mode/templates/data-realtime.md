# Data and realtime — {{title}}

Contract: `references/realtime-and-analytics.md`. Fill the numbers; "real-time" without p95 is a
feeling, and the checker does not accept feelings.

## Schema

| Table | Purpose | Partition | Indexes | Retention |
|---|---|---|---|---|
| <fill: ping> | <fill: raw telemetry> | by day | (org_id, recorded_at) | <fill: 90 d> |

## Events

Envelope: `event_id · type · schema_version · org_id · subject · recorded_at · received_at ·
idempotency_key · payload`.

| Event | Producer | Consumers | Idempotency key |
|---|---|---|---|
| <fill: ping.recorded> | <fill: device> | <fill: enricher, latest-state, fan-out> | <fill: device_id + recorded_at> |

## Idempotency and ordering

- <fill: duplicate rule>
- <fill: out-of-order buffer window>
- <fill: clock-skew policy>

## Latency budget

Measured end to end, at the named point.

| Hop | p50 | p95 | p99 | Where measured |
|---|---|---|---|---|
| <fill: device → ingest> | <fill> | <fill> | <fill> | <fill: server timer> |
| <fill: ingest → UI paint> | <fill> | <fill> | <fill> | <fill: synthetic probe> |
| <fill: rollup freshness> | <fill> | <fill> | <fill> | <fill: bucket age> |

Stale threshold: <fill: 2× cadence, with a visible marker and an alert>.

## Retention

| Data | Raw | Rollup | Aggregate | Deletion rule |
|---|---|---|---|---|
| <fill: pings> | <fill: 90 d> | <fill: 13 m> | <fill: daily, indefinite> | <fill: GDPR erasure pseudonymises raw> |

## Rollups and reconciliation

- Idempotent by: <fill: (kpi_id, bucket, key)>
- Stored fields: <fill: numerator, denominator, sample count>
- Reconciliation cadence: <fill: nightly>; tolerance <fill: 0.5%>
- Backfill: <fill: command and dry-run behaviour>

## Realtime fan-out

- Transport: <fill: SSE>
- Subscription scope: <fill: viewport bbox or subject ids + org_id from session>
- Thinning: <fill: 1 update / vehicle / 5 s>
- Backpressure and reconnect: <fill: bounded queue, last_event_id replay>

## Failure and staleness

| Situation | Detection | Behaviour |
|---|---|---|
| <fill: feed gap> | <fill: no ping > 2× cadence> | <fill: mark stale, badge, alert> |

## Privacy

- Location visibility: <fill: manager sees shift window + 30 min; worker always>
- Aggregate floor: <fill: k ≥ 5 per cohort>
- Access logging: <fill: every manager query on a worker's trail>
