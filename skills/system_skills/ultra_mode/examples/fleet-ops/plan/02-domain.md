# Domain — Fleet operations

The model the code may not violate. Every invariant below is enforced by a named point and has a
test that can fail. Worked reference: `ultra_mode/references/logistics-domain-pack.md` §1–2.

## Tenancy

- **Tenant root:** `org_id` on every row, stamped by the repository, never by the caller.
- **Scoping rule:** the repository layer refuses any query without an `org_id` predicate; there is no
  "admin sees all" path in application code, only an explicit aggregate role with its own views.
- **Client is not a tenant.** Clients sit inside an org; a client manager is scoped to `client_id`
  *and* `org_id`. Workers may serve several clients (A-6), which is why fairness is grouped, not
  per-client.
- **Cross-tenant reads:** none. Benchmarking (if ever) is anonymised, opt-in, and k ≥ 5 per cohort.
- **Test:** `tests/security/test_tenancy.py` seeds org B while authenticated as org A and asserts
  every endpoint returns 404 or an empty set — never another org's row or count.

```sql
-- the only shape a repository method may emit
SELECT … FROM <table> WHERE org_id = :org_id AND …;
```

## Entities

| Entity | Table | Identity | Tenant column | Retention | Notes |
|---|---|---|---|---|---|
| Organisation | organisation | org_id | — (root) | indefinite | timezone, currency, week start |
| Client | client | client_id | org_id | 7 y | contract terms, billing code |
| Site | site | site_id | org_id | 7 y | `geography(Point)` + radius |
| Worker | worker | worker_id | org_id | 7 y after leaving | home point is PII |
| Contract | contract | contract_id | org_id | 7 y | rest min, night cap, hours cap |
| Team | team | team_id | org_id | 7 y | rotation offset, fairness group |
| Shift template | shift_template | template_id, version | org_id | 7 y | local start/end, headcount |
| Shift slot | shift_slot | slot_id | org_id | 7 y | materialised per date |
| Rotation cycle | rotation_cycle | cycle_id, version | org_id | 7 y | teams, weeks, seed, hash |
| Assignment | assignment | assignment_id | org_id | 7 y | source, reason code |
| Vehicle | vehicle | vehicle_id | org_id | 7 y after disposal | seats, class, energy, odometer |
| Driver profile | driver_profile | worker_id | org_id | 7 y | licences, insurance, detour cap |
| Ride request | ride_request | request_id | org_id | 13 m | pickup, window, seats |
| Carpool group | carpool_group | carpool_id | org_id | 7 y | driver, vehicle, seats used |
| Route plan | route_plan | route_id, version | org_id | 7 y | stops, matrix hash, planner |
| Trip | trip | trip_id | org_id | 7 y | km, deadhead, reconciliation |
| Ping | ping | (device_id, recorded_at) | org_id | 90 d raw | partitioned by day |
| Geofence event | geofence_event | event_id | org_id | 13 m | enter/exit, dwell |
| Fuel transaction | fuel_transaction | fuel_txn_id | org_id | 7 y | quarantine flag |
| Distance ledger | distance_ledger | (vehicle_id, day) | org_id | 7 y | gps, odo, reconciled |
| Quota ledger | quota_ledger | (worker_id, group, period) | org_id | 7 y | append-only |
| KPI rollup | kpi_hourly / kpi_daily | (kpi_id, bucket, key) | org_id | indefinite | num, den, n |
| Audit event | audit_event | audit_id | org_id | 2 y | before/after, reason |

## Relationships

```mermaid
erDiagram
  ORGANISATION ||--o{ CLIENT : owns
  ORGANISATION ||--o{ WORKER : employs
  CLIENT ||--o{ SITE : operates
  WORKER ||--|| CONTRACT : holds
  WORKER ||--o| DRIVER_PROFILE : drives
  WORKER }o--o{ TEAM : belongs_to
  TEAM ||--o{ ROTATION_CYCLE : rotates_in
  ROTATION_CYCLE ||--o{ SHIFT_SLOT : fills
  SHIFT_SLOT }o--|| SITE : at
  SHIFT_SLOT ||--o{ ASSIGNMENT : assigned
  WORKER ||--o{ ASSIGNMENT : works
  WORKER ||--o{ RIDE_REQUEST : requests
  RIDE_REQUEST }o--o| CARPOOL_GROUP : rides_in
  CARPOOL_GROUP ||--|| VEHICLE : uses
  CARPOOL_GROUP ||--|| ROUTE_PLAN : follows
  ROUTE_PLAN ||--o{ TRIP : executes
  VEHICLE ||--o{ PING : emits
  VEHICLE ||--o{ FUEL_TRANSACTION : refuels
  VEHICLE ||--o{ DISTANCE_LEDGER : accrues
  WORKER ||--o{ QUOTA_LEDGER : accrues
  KPI_ROLLUP }o--|| DISTANCE_LEDGER : derived_from
```

## Invariants

| ID | Invariant | Enforced by | Violation path |
|---|---|---|---|
| I-1 | No cross-tenant rows in any response | AP-001 (repository guard), AP-016 (claims) | 404, never a partial leak |
| I-2 | Rest gap ≥ contract minimum (11 h) | AP-004 validator, AP-003 generator | assignment rejected `REST_GAP` |
| I-3 | ≤ 3 consecutive nights | AP-004, AP-006 | rejected `NIGHT_CAP`, unless overridden with reason + audit |
| I-4 | No double-booking of worker or vehicle | AP-004, AP-007 (publish gate) | publish blocked |
| I-5 | Skill + licence + insurance satisfied | AP-004, AP-010 | rejected `SKILL_MISSING` / `LICENCE_MISSING` |
| I-6 | Seats and luggage within capacity | AP-010 | rider unassigned with `NO_CAPACITY` |
| I-7 | Detour within cap or explicit consent | AP-010 | rider unassigned with `DETOUR_EXCEEDED` |
| I-8 | Fairness spread ≤ 1, Gini ≤ 0.15 | AP-005 ledger, AP-006 repair | repair must converge or publish is blocked |
| I-9 | Published versions immutable | AP-007 | update raises `ImmutableVersion` |
| I-10 | Replays create no duplicates | AP-012 (upsert), AP-003/10/11 (seed + hash) | 200 with `duplicates: n`, no writes |
| I-11 | Totals reconcile within 0.5% | AP-013, AP-014, AP-020 | reconciliation job fails, dashboard marks provisional |
| I-12 | Location visible only in shift + 30 min | AP-016, AP-019 (scoped subscriptions) | 403 + audit entry |

## State machines

```text
RotationCycle : draft → published → superseded
Assignment    : proposed → published → swapped → worked | cancelled
RoutePlan     : draft → published → superseded   (published is immutable)
Trip          : started → completed → reconciled
Ping          : raw → retained → purged           (no mutation, only retention)
FuelTxn       : imported → matched → quarantined → matched (after human review)
KpiRollup     : provisional → final               (final only after reconciliation)
```

Illegal transitions raise a typed error and are audit-logged; they never silently coerce.

## Access matrix

| Role | Read | Write | Export | Notes |
|---|---|---|---|---|
| Worker | own assignments, rides, trail | swap request, boarding confirm | own history | trail always, including outside shift |
| Dispatcher | own org schedules, routes, live map | publish, reassign with reason | schedule PDF | trail only inside shift + 30 min |
| Client manager | own client's sites, KPIs, disputes | shift request, dispute | client report | no raw trails, no other clients |
| Fleet admin | vehicles, fuel, anomalies | vehicle master data, quarantine | fuel report | no schedules |
| Operations manager | fairness, utilisation, cost across clients | fairness weights, caps | all reports | aggregates only, k ≥ 5 |
| Platform admin | tenancy config, audit | orgs, roles, integrations | audit export | no silent impersonation |

## Why this shape

Fairness, distance and cost are all **ledgers**, not mutable fields. The dashboard reads rollups
derived from ledgers; the ledgers derive from events. That chain is what makes "the number is right"
a testable statement (I-11) instead of a hope, and it is the reason the plan orders algorithms and
derivations (P0) ahead of every screen (P2).
