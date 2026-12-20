# Domain pack — fleet, rotating shifts, carpools

A reusable specification for the class of brief: *company cars and workers, weekly rotating shifts,
automated carpools and route optimisation, live GPS, fairness across clients and organisations, a km
and fuel dashboard.* Use it as the starting draft for `01-brief.md`, `02-domain.md` and
`04-algorithms.md`; delete what the brief does not need.

Worked example: `examples/fleet-ops/plan/`.

## 1. Entities

| Entity | Identity | Key fields | Tenant-scoped | Lifecycle |
|---|---|---|---|---|
| Organisation | `org_id` | name, plan, timezone, currency | root | active → suspended |
| Client | `client_id` | org, contract terms, sites, billing code | yes | prospect → active → ended |
| Site | `site_id` | geo point, geofence radius, opening windows | yes | active → closed |
| Worker | `worker_id` | org, home point, skills, contract hours, licence classes | yes | onboarding → active → inactive |
| Contract | `contract_id` | fairness group, weekly hours, rest minimum, night cap | yes | active → expired |
| Shift template | `template_id` | client, start/end local time, headcount, skill requirements | yes | draft → active → retired |
| Shift slot | `slot_id` | template, date, site, requirements | yes | planned → filled → worked → cancelled |
| Rotation cycle | `cycle_id` | team set, weeks, seed, published version | yes | draft → published → superseded |
| Team | `team_id` | members, rotation offset, fairness group | yes | active → disbanded |
| Assignment | `assignment_id` | worker, slot, role, source (`auto|manual`), reason code | yes | proposed → published → swapped → worked |
| Vehicle | `vehicle_id` | plate, seats, class, fuel type, tank, odometer | yes | active → maintenance → retired |
| Driver profile | `driver_id` | worker, licence classes, insurance, max detour, opt-ins | yes | active → suspended |
| Ride request | `request_id` | worker, pickup point, earliest/latest, seats, luggage | yes | requested → matched → boarded → no-show |
| Carpool group | `carpool_id` | driver, vehicle, route plan, seats used | yes | proposed → published → completed |
| Route plan | `route_id` | carpool, ordered stops, matrix snapshot, planner (`solver|heuristic`) | yes | draft → published → superseded |
| Trip | `trip_id` | vehicle, driver, start/end, distance, deadhead flag | yes | started → completed → reconciled |
| Ping | `(device_id, recorded_at)` | lat, lon, accuracy, speed, heading, source | yes | raw → thinned → retained → purged |
| Geofence event | `event_id` | vehicle, site, enter/exit, dwell seconds | yes | emitted → consumed |
| Fuel transaction | `fuel_txn_id` | vehicle, litres/kWh, price, odometer, station | yes | imported → matched → quarantined |
| Distance ledger | `(vehicle_id, day)` | gps_km, odo_km, reconciled_km, deadhead_km | yes | provisional → reconciled |
| Quota ledger | `(worker_id, fairness_group, period)` | nights, weekends, distance, undesirable score | yes | open → closed |
| KPI rollup | `(kpi_id, bucket, key)` | value, numerator, denominator, sample count | yes | provisional → final |
| Audit event | `audit_id` | actor, action, object, before/after, reason code | yes | append-only |

Rule of thumb: if a row would change a total on the dashboard, it needs a ledger, not a mutable
field.

## 2. Invariants

Number them in `02-domain.md`; each is one query or one property test.

- **I-1 Tenancy.** No query returns rows across `org_id` without an explicit aggregate role. Enforced
  in the repository layer, tested by a query that must return zero rows.
- **I-2 Rest.** No worker has two assignments with a rest gap under the contract minimum (default 11 h).
- **I-3 Consecutive nights.** No worker exceeds the contract cap (default 3) consecutive night shifts.
- **I-4 Double-booking.** A worker has at most one assignment per slot; a vehicle at most one route
  per overlapping window.
- **I-5 Capability.** An assignment satisfies every required skill; a driver satisfies licence class
  and insurance for the vehicle.
- **I-6 Capacity.** Seats used ≤ seats available; luggage ≤ declared capacity.
- **I-7 Detour.** A rider's ride time does not exceed `max(12 min, 25% of direct)` unless the rider
  accepted a longer ride.
- **I-8 Fairness.** Within a fairness group and period, the spread of undesirable-shift counts is
  ≤ 1, and the Gini of the fairness score is ≤ 0.15.
- **I-9 Immutability.** A published rotation/route version is never mutated; changes create a new
  version with a diff.
- **I-10 Idempotency.** Replaying a ping batch or a solver run produces no duplicate rows and no
  changed totals.
- **I-11 Reconciliation.** Dashboard distance equals the distance ledger within 0.5%; anomalies are
  quarantined, never averaged away.
- **I-12 Privacy.** Location history is visible to the worker's manager only inside the shift window
  plus 30 minutes, and to the worker always.

## 3. Algorithms

Each subsection is the required shape of a section in `04-algorithms.md`. The worked example fills
all nine.

### 3.1 Rotation cycle generator (`ALG-001`)

- **Problem.** Assign teams to shift slots over a cycle of W weeks so coverage is complete, the
  rotation is predictable, and night/weekend load is spread.
- **Base.** Round-robin: team `i` takes slot offset `(i + w) mod S` in week `w`. Deterministic,
  trivially fair in aggregate, ignores constraints.
- **Repair.** For each week, a CP-SAT / min-cost repair window over the teams involved fixes rest,
  consecutive-night, skill and contract-hours violations with the smallest number of swaps.
- **Objective (lexicographic).** coverage shortfall → constraint violations → fairness spread →
  number of swaps → tie-break by `team_id`.
- **Determinism.** Seeded; the same inputs and seed produce the same cycle, byte for byte. `cycle_hash`
  is stored on publish.
- **Oracle.** For a 12-week synthetic horizon: every slot filled exactly, zero hard-constraint
  violations, each team's night count within ±1 of the theoretical share.
- **Fallback.** Base round-robin with the repair pass skipped, publishing constraint violations as a
  visible report — never silently.

### 3.2 Constraint validator (`ALG-002`)

- **Problem.** One function decides whether a proposed assignment set is legal; every writer calls it.
- **Shape.** Pure function `validate(assignments, contracts, workers) -> violations[]`. No I/O, so it
  is testable and reusable by the repair pass, the API and the UI.
- **Output.** `{code, severity (hard|soft), subject, slot, detail}` — codes are stable strings
  (`REST_GAP`, `NIGHT_CAP`, `DOUBLE_BOOK`, `SKILL_MISSING`, `HOURS_CAP`).
- **Oracle.** Property test over randomised assignment sets: any set containing a generated violation
  is rejected with the matching code; legal sets are accepted (no false positives).
- **Complexity.** O(n log n) per worker after sorting by start time.

### 3.3 Fairness ledger and score (`ALG-003`)

- **Problem.** Fairness must be measurable before it can be assigned.
- **Score.** `undesirable = Σ w_k · count_k` over nights (w 3), weekends (2), public holidays (3),
  split shifts (2), distant sites (1 per 30 min beyond the median commute), with a decay factor
  (0.5 per 90 days) so historic load does not freeze the future.
- **Normalisation.** `z = (undesirable − mean) / max(1, stdev)` inside the fairness group.
- **Group.** A fairness group is a set of workers under comparable contracts and site clusters.
  Comparing across groups is how organisations game a fairness number.
- **Oracle.** Gini computed on the ledger equals the Gini computed by an independent pandas/SQL
  implementation (fixture), and the ledger is append-only (recompute from events yields the same
  numbers).
- **Anti-gaming.** No manual quota trading across groups; every override carries a reason code and
  appears in the audit trail and on the fairness panel.

### 3.4 Fairness-aware assignment repair (`ALG-004`)

- **Problem.** Turn a legal rotation into an equitable one without breaking legality.
- **Method.** Lexicographic min-max: minimise the maximum normalised undesirable score, then the
  number of changed assignments, subject to legality and contract hours. Solved per week with a
  bounded window (default 2 weeks) so it stays near-linear as the horizon grows.
- **Constraint.** Only swaps within a fairness group; a swap that breaks I-2…I-5 is rejected before
  scoring.
- **Oracle.** After repair: `max_gap ≤ 1` undesirable shift per cycle, Gini ≤ 0.15, and zero hard
  violations. A greedy "lowest score first" baseline must be beaten or matched, never worse.
- **Stability.** Prefer the current owner of a slot; churn is a cost, not a neutral.

### 3.5 Pickup clustering and candidate graph (`ALG-005`)

- **Problem.** 500 workers → 125 000 pairs is too many to cost individually on every run.
- **Method.** Grid/geohash bucketing at ~1 km, union-find or DBSCAN over pickup points, then candidate
  edges only within the same bucket plus adjacent buckets, filtered by shift window overlap (default
  ±20 min) and site equality.
- **Output.** Graph with edge features: direct distance, detour minutes (via matrix adapter), window
  slack, licence compatibility.
- **Oracle.** Candidate recall ≥ 98% against a brute-force all-pairs run on a 200-worker fixture;
  graph build ≤ 2 s for 1 000 workers.
- **Fallback.** Brute force with a cap and a warning when the population exceeds the cap.

### 3.6 Carpool assignment solver (`ALG-006`)

- **Problem.** Choose driver/rider groupings and one driver per group minimising cost while sharing
  the driving burden.
- **Variables.** `x[driver, rider, route]`; driver burden tracked per period.
- **Objective (weighted).** vehicle-km (0.5) + total ride minutes (0.3) + driver-burden spread (0.2)
  − seats filled bonus; weights live in config, not code.
- **Constraints.** capacity (I-6), detour (I-7), licence/insurance (I-5), client-mixing policy,
  no-smoking/opt-ins, vehicle class, max stops (default 4).
- **Method.** Set-partitioning/greedy savings (Clarke-Wright) + local search; deterministic seed;
  solver choice recorded on the route (`solver|heuristic`).
- **Unassigned.** Never silently dropped: each rider gets a reason code (`NO_CAPACITY`,
  `DETOUR_EXCEEDED`, `NO_DRIVER`, `WINDOW_MISMATCH`) surfaced in the review console.
- **Oracle.** No capacity or detour violation in 1 000 randomised instances; every rider either
  assigned or reasoned; total km ≤ the greedy baseline; driver burden spread ≤ 1 group per period.
- **Fallback.** Greedy nearest-driver with capacity check; marked `heuristic` in the UI.

### 3.7 Route builder (`ALG-007`)

- **Problem.** Order stops per vehicle with time windows, shift bounds and driving-hour limits.
- **Inputs.** Stops with windows, matrix snapshot (cached, versioned), vehicle profile, shift bounds,
  max driving hours, site service duration.
- **Objective (lexicographic).** missed windows → driving-hour violations → total km → total minutes
  → per-driver overtime balance.
- **Method.** OR-tools routing with time windows; if unavailable, nearest-neighbour + 2-opt.
  Always store the matrix snapshot hash so a plan can be replayed exactly.
- **ETA revision.** On deviation > 5 min or off-route > 300 m, recompute the remainder from the
  current position and publish a new `route_id` version with a diff; never mutate in place.
- **Oracle.** Zero window misses on feasible fixtures, all rest limits respected, km ≤ heuristic
  baseline, and re-running with the same matrix hash yields the same order.
- **Fallback.** Heuristic planner, flagged, with the km delta shown.

### 3.8 Ping ingest and distance derivation (`ALG-008`)

- **Problem.** Turn a firehose of pings into trustworthy kilometres.
- **Ping.** `(device_id, recorded_at, lat, lon, accuracy_m, speed_mps, heading, source)`; batch
  upload every 30 s or 10 pings; idempotency key = `(device_id, recorded_at)`.
- **Cleaning.** Drop `accuracy > 50 m`; drop implied speed > 200 km/h as teleport; snap to road only
  if a map provider is available (else keep raw geometry); order by `recorded_at` after buffering
  out-of-order arrivals (default 2 min).
- **Distance.** Haversine sum over cleaned segments, with a noise floor (ignore < 15 m segments);
  reconcile against odometer deltas: `|gps − odo| / odo > 5%` → flag, and use odometer for billing
  while flagged.
- **Deadhead.** Segments with no passenger and outside a service window; split `revenue_km` vs
  `deadhead_km` per trip.
- **Oracle.** Replaying a recorded 24 h trace yields the same distance ±0.1%; double-submitting the
  same batch changes nothing; a teleport fixture is rejected; a gap > 10 min is marked `partial`,
  not interpolated silently.
- **Retention.** Raw 90 days, 1-minute rollup 13 months, daily rollup indefinite.

### 3.9 Fuel and efficiency derivation (`ALG-009`)

- **Problem.** "Average fuel per km" is ambiguous until the method is named.
- **Method.** Tank-to-tank: `L/100km = litres_between_full_fills / km_between_full_fills × 100`.
  Partial fills are summed but do not close a window. EV: `kWh/100km` and cost per kWh.
- **Anomaly rules.** litres > tank capacity × 1.05 → quarantine; negative odometer delta →
  quarantine; price outside ±40% of the 30-day median → flag for review; two fills < 5 min apart at
  different stations → suspect card misuse.
- **Cost.** `cost_per_km = (fuel_cost + energy_cost + tolls + lease_day_rate) / reconciled_km`,
  currency from the organisation, monthly FX snapshot.
- **CO₂e.** Litres × factor by fuel type (diesel 2.68, petrol 2.31, LPG 1.64 kg/L), kWh × grid factor
  from config with a dated source.
- **Oracle.** Tank-to-tank on a fixture with known fills returns the expected L/100km ±0.01;
  quarantine rules fire on each anomaly fixture; totals equal the sum of trip-level values.

## 4. KPI catalogue (starting set)

| Class | KPI | Formula | Unit | Source | Refresh |
|---|---|---|---|---|---|
| distance | Total distance | `sum(reconciled_km)` | km | distance_ledger | hourly |
| distance | Distance per client | `sum(reconciled_km) group by client` | km | distance_ledger | daily |
| efficiency | Fuel per km | `sum(litres)/nullif(sum(km),0)` | L/km | fuel_txn, distance_ledger | daily |
| efficiency | Consumption | `litres/km*100` | L/100km | fuel_txn | daily |
| cost | Fuel cost per km | `sum(cost)/nullif(sum(km),0)` | €/km | fuel_txn | daily |
| utilization | Vehicle utilisation | `booked_hours/available_hours` | % | trip, vehicle | daily |
| utilization | Deadhead ratio | `deadhead_km/sum(km)` | % | distance_ledger | daily |
| utilization | Carpool fill | `riders/seat_km` | seats used | carpool, trip | daily |
| timeliness | On-time arrival | `on_time_stops/total_stops` | % | trip, route | hourly |
| fairness | Fairness Gini | Gini of `undesirable` per group | index | quota_ledger | weekly |
| fairness | Quota gap | `max(count) − min(count)` | shifts | quota_ledger | weekly |
| fairness | Driving burden spread | `max(driver_groups) − min(...)` | groups | carpool | weekly |
| safety | Harsh events per 100 km | `events/km*100` | events | ping, trip | daily |
| emissions | CO₂e per trip | `litres*factor` | kg | fuel_txn | daily |
| reliability | Ping freshness p95 | `p95(now − last_ping)` | s | ping | 1 min |

Every KPI names its **numerator and denominator** where it is a ratio, and its **sample count** so a
panel can show "n=4" instead of pretending.

## 5. Dashboard panels

| Panel | Question | Data | States to design |
|---|---|---|---|
| Live fleet map | where is everyone, who is late | latest positions + route | empty, stale feed > 2 min, 500+ markers |
| Today's board | what is running, what is unassigned | routes, carpools, exceptions | loading, partial, all-clear |
| Fleet efficiency | are we burning more per km | KPI-003..006 trends | insufficient data |
| Fuel anomalies | what needs a human | quarantined transactions | none, many |
| Fairness heatmap | who is carrying nights | quota_ledger per group | no cycle published |
| Driver scorecards | who needs coaching | harsh events, on-time, km | new driver |
| Cost & km totals | what this costs, by client | rollups | FX missing |
| Rotation builder | what changes next week | versions + diff | conflict, draft |
| Exceptions feed | what broke | geofence, late, no-show | empty |

## 6. Multi-client fairness

- Fairness is computed **inside a fairness group**, reported **per group**, and aggregated upward only
  as counts — never as a global score that hides a bad group.
- A worker may serve several clients; their undesirable load is summed across clients **before**
  normalisation, otherwise two casually-scheduled clients each look fair.
- Contracts are the source of caps (nights, weekends, hours). Client requests cannot override a cap;
  they can only request, and the request is rejected with the invariant code.
- Cross-tenant aggregates (benchmarking) are opt-in, anonymised, and k ≥ 5 per cohort.
- Every manual assignment carries `reason_code`; the fairness panel shows manual overrides beside the
  auto result, so the number that matters is "post-override".

## 7. Test data and oracles

- **Synthetic generator** (seeded): N workers with home points on a grid, K sites, S shifts, W weeks,
  contracts with caps, vehicles with capacities. Emits fixtures for every property test.
- **Replay corpus:** one anonymised 24 h ping trace, one week of assignments, one month of fuel
  transactions. Store under `tests/fixtures/replay/` with a README stating provenance and PII status.
- **Reconciliation job:** recompute every KPI from raw tables and compare to rollups; the job fails on
  any difference above 0.5% or any missing bucket.
- **Latency drill:** simulate 500 vehicles at 15 s pings (≈33 pings/s sustained), measure ingest p95,
  fan-out p95, and DB write latency; fail the phase above budget.

## 8. Non-goals (unless the brief says otherwise)

Payroll, HR records, tachograph legal certification, live traffic prediction, driver-facing
navigation turn-by-turn, customer-facing booking. Each is a product of its own; naming them keeps the
plan honest.
