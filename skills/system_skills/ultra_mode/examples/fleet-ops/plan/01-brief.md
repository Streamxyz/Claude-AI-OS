# Brief — Fleet operations: rotating shifts, carpools, live tracking

- Source brief: `brief.md` (sha256 pinned in `manifest.json`)
- Plan slug: fleet-ops
- Method: `ultra_mode/references/brief-decomposition.md`
- Scale assumption: 6 client organisations, 480 workers, 120 company cars, 40 sites, 3 shift slots/day.

## Purpose

One operating company runs transport for several client organisations. Dispatchers must fill weekly
rotating shifts legally and fairly, turn those shifts into carpool groups and routes, watch the fleet
live, and defend monthly km, fuel and performance numbers to each client. Today this is spreadsheets
plus phone calls: coverage gaps are found on the morning of, carpooling is voluntary and therefore
uneven, and fuel/km reporting is reconstructed monthly by hand and disputed.

Success: a dispatcher publishes next week's schedule, carpools and routes in under an hour; a client
manager reads a number and can drill to the trips behind it; no worker exceeds rest limits; night
load within one shift of equal across a rotation group.

## Domains

| Domain | Question it answers | Owner role |
|---|---|---|
| Scheduling | who works which slot, and is it legal and fair? | dispatcher |
| Carpooling | who rides with whom, in which car, at what detour? | dispatcher |
| Routing | in what order are stops served, and when will each be reached? | dispatcher |
| Telemetry | where is the vehicle now, and how many km did it really do? | fleet admin |
| Fuel & cost | what did the fleet consume, and what does a km cost? | finance |
| Fairness | is undesirable load shared, across clients, over time? | operations manager |
| Identity & tenancy | who may see which client's data? | platform admin |
| Reporting | what do we tell the client, and can we prove it? | account manager |

## Actors and roles

| Actor | Can see | Can change | Never |
|---|---|---|---|
| Worker | own shifts, own rides, own trail | accept/request swap, confirm boarding | see another worker's trail or pay |
| Dispatcher | own org: schedules, routes, live positions | publish schedule, reassign, override with reason | edit client contracts |
| Client manager | own client's sites, KPIs, on-time and cost | request shifts, dispute a trip | see other clients; see raw trails |
| Fleet admin | vehicles, fuel, maintenance, anomalies | edit vehicle data, quarantine fuel rows | publish schedules |
| Operations manager | fairness and utilisation across clients | set fairness weights and caps | see personal location history |
| Platform admin | tenancy, integrations, audit | configure orgs and roles | impersonate a worker silently |

## Entities

| Entity | Identity | Key fields | Tenant | Lifecycle |
|---|---|---|---|---|
| Organisation | org_id | name, timezone, currency, week start | root | active → suspended |
| Client | client_id | org, contract terms, billing code | yes | prospect → active → ended |
| Site | site_id | point, geofence radius, service window | yes | active → closed |
| Worker | worker_id | home point, skills, contract hours, licences | yes | onboarding → active → inactive |
| Contract | contract_id | fairness group, rest min, night cap, weekly hours | yes | active → expired |
| Shift template | template_id | client, site, local start/end, headcount, skills | yes | draft → active → retired |
| Shift slot | slot_id | template version, date, requirements | yes | planned → filled → worked |
| Team | team_id | members, rotation offset, fairness group | yes | active → disbanded |
| Rotation cycle | cycle_id | teams, weeks, seed, version, hash | yes | draft → published → superseded |
| Assignment | assignment_id | worker, slot, role, source, reason code | yes | proposed → published → swapped → worked |
| Vehicle | vehicle_id | plate, seats, class, energy, tank, odometer | yes | active → maintenance → retired |
| Driver profile | driver_id | worker, licence classes, insurance, detour cap | yes | active → suspended |
| Ride request | request_id | worker, pickup, window, seats, luggage | yes | requested → matched → boarded → no-show |
| Carpool group | carpool_id | driver, vehicle, route, seats used | yes | proposed → published → completed |
| Route plan | route_id | carpool, ordered stops, matrix hash, planner | yes | draft → published → superseded |
| Trip | trip_id | vehicle, driver, start/end, km, deadhead flag | yes | started → completed → reconciled |
| Ping | (device_id, recorded_at) | lat, lon, accuracy, speed, source | yes | raw → retained → purged |
| Geofence event | event_id | vehicle, site, enter/exit, dwell | yes | emitted → consumed |
| Fuel transaction | fuel_txn_id | vehicle, litres/kWh, price, odometer, station | yes | imported → matched → quarantined |
| Distance ledger | (vehicle_id, day) | gps_km, odo_km, reconciled_km, deadhead_km | yes | provisional → reconciled |
| Quota ledger | (worker_id, group, period) | nights, weekends, distance, undesirable score | yes | open → closed |
| KPI rollup | (kpi_id, bucket, key) | value, numerator, denominator, n | yes | provisional → final |
| Audit event | audit_id | actor, action, object, before/after, reason | yes | append-only |

## Invariants

1. **I-1 Tenancy.** No response contains rows from another `org_id`; aggregates obey the same rule.
2. **I-2 Rest.** No worker has assignments with a rest gap below their contract minimum (default 11 h).
3. **I-3 Night cap.** No worker exceeds the contract cap of consecutive nights (default 3).
4. **I-4 No double-booking.** One worker per slot; one vehicle per overlapping route window.
5. **I-5 Capability.** Skill and licence/insurance requirements are satisfied by every assignment.
6. **I-6 Capacity.** Seats and luggage never exceed the vehicle's declared capacity.
7. **I-7 Detour.** Ride time ≤ max(12 min, 25% of direct) unless the rider explicitly accepted more.
8. **I-8 Fairness.** Within a fairness group and cycle: undesirable-shift count spread ≤ 1, Gini ≤ 0.15.
9. **I-9 Immutability.** Published cycle and route versions are never mutated; changes create a version.
10. **I-10 Idempotency.** Replayed pings, re-run solvers and repeated publishes create no duplicates.
11. **I-11 Reconciliation.** Dashboard totals equal the ledger within 0.5%; anomalies are quarantined.
12. **I-12 Privacy.** A manager sees a worker's trail only inside the shift window plus 30 minutes.

## Integrations

| Integration | Why | Data crossed | Blocking prompt? |
|---|---|---|---|
| Postgres + PostGIS (`postgres-postgis`) | system of record, geofences, time partitions | all operational data | no — local for dev/CI |
| `firebase-integration-rpc` | sign-in, sessions, claims, storage rules | identity, roles, org | yes — deferred to P1 (AP-016) |
| `frontend_design` | tokens, components, dashboard shell | KPI panel contract | no |
| `google-maps-platform` | travel-time matrix, geocoding, live map | origin/destination, viewport | yes — deferred to P2 (AP-025) |

Rejected on purpose: **Firestore as the ping store.** At ~33 pings/s sustained (480 workers ×
2 devices), write amplification and per-document billing make it the most expensive component, and
"km per client per week" becomes client-side work. Firebase is used for identity and small config
only; Postgres is the record (`05-integrations.json` INT-002 `failure_mode`).

## Metrics the brief demands

| Demand in the brief | Measurable definition | KPI |
|---|---|---|
| "real-time GPS tracking" | p95 device→ingest ≤ 3 s, ingest→UI paint ≤ 5 s, stale marker at 60 s | KPI-015 |
| "totals of km" | reconciled km per vehicle/day, per client/week; 0.5% reconciliation tolerance | KPI-001, KPI-002, KPI-018 |
| "average fuel per km" | tank-to-tank L per 100 km, and L or € per km | KPI-003, KPI-004, KPI-005 |
| "actual tracking" | planned vs driven: route adherence, off-route, deadhead ratio | KPI-007, KPI-017 |
| "fairness in shift distribution" | Gini of undesirable score per fairness group ≤ 0.15; night spread ≤ 1 | KPI-010, KPI-011, KPI-012 |
| "driver performance" | harsh events per 100 km, on-time %, overtime | KPI-013, KPI-009, KPI-016 |
| "fleet efficiency" | utilisation %, deadhead ratio, consumption trend | KPI-006, KPI-007, KPI-004 |
| "across multiple clients" | every KPI is groupable by client with no cross-tenant leakage | KPI-002 + tenancy tests |

## Non-goals

- Payroll, wage calculation, and HR record keeping.
- Tachograph legal certification and driver-card downloads.
- Turn-by-turn navigation and traffic prediction.
- Customer-facing booking or parcel tracking.
- Automatic fines processing; the app flags, a human decides.

## Assumptions

| ID | Assumption | If wrong | Cost to reverse | Confirm by |
|---|---|---|---|---|
| A-1 | Weekly rotation across 3 slots, 4 teams per group | cycle length changes; generator parameterised | low | P0 exit |
| A-2 | 480 workers, 120 cars, ~33 pings/s sustained | partitioning and thinning targets change | medium | P1 latency drill |
| A-3 | Most sites are reachable within 45 min; carpool is viable | carpool value drops; routing dominates | medium | P0 experiment |
| A-4 | Odometer deltas are available monthly per vehicle | GPS becomes the only distance source; tolerance widens | medium | P1 reconciliation |
| A-5 | Fuel data arrives as card transactions + manual fills | tank-to-tank needs manual entry UI earlier | medium | P1 |
| A-6 | One org per deployment, many clients inside it | tenancy becomes multi-org; RLS per org | high | P1 |
| A-7 | Maps quota permits ~50k matrix elements/day | cache TTL and batching redesign | medium | P2 |
| A-8 | Local haversine × 1.25 is within ±20% for detour decisions | carpool oracle threshold relaxes, not the invariant | low | P0 experiment |
| A-9 | Dutch/EU working-time rules are the legal baseline | validator rule set is pluggable per country | medium | P1 |
| A-10 | Client managers read, they do not edit schedules | permissions matrix grows | low | P2 |

## Open questions (max 3, blocking only)

1. Are workers ever employed by the client directly (two orgs, one person)? Changes tenancy and
   fairness scoping — until answered, A-6 stands and fairness groups stay org-scoped.
2. Does a client contract cap nights per worker, or per site? Changes which level the quota ledger
   closes at. Until answered, caps are per worker per contract.

Everything else is an assumption above, with an expiry and a reversal cost.
