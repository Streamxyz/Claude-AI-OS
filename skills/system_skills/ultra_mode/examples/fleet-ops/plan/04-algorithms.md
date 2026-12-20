# Algorithms — Fleet operations

Nine decision procedures, in P0 order. Each is a pure core plus an adapter: no vendor SDK, no HTTP,
no UI. That is what lets them be tested against oracles before any screen exists.

Ordering rationale: rotation → legality → fairness measurement → fairness repair → carpool
candidates → carpool assignment → routing → distance → fuel. Each step consumes only what the
previous ones produced.

## ALG-001 — Weekly rotation cycle generator

```text
inputs: teams[], slots[] per week, contracts, horizon W weeks, seed
base   : for w in 0..W-1: for team i: slot = slots[(i + w) mod S]
repair : for each week, window = (w-1, w, w+1)
         CP-SAT over team↔slot swaps in window
         minimise lexicographic(coverage_shortfall, violations, fairness_spread, swap_count)
output : cycle{weeks, assignments[], cycle_hash}
```

- ap: AP-003
- problem: assign teams to shift slots across a multi-week cycle so coverage is complete, the pattern is predictable, and undesirable load is spread.
- inputs: teams with fairness group and rotation offset, shift slots per week with skill requirements, contract caps, horizon weeks, deterministic seed.
- constraints: one team per slot per day; contract weekly hours; rest ≥ 11 h between consecutive slots; ≤ 3 consecutive nights; skill coverage per slot; no team changes mid-week.
- objective: lexicographic — cover every slot, then zero hard violations, then minimise fairness spread, then minimise the number of changes from the previous published cycle, then tie-break by team_id.
- fairness: night and weekend counts per team must land within ±1 of the theoretical share per cycle, and the score is recorded in the quota ledger before publish.
- complexity: O(S·T·W) for the round-robin base; the repair window is bounded to 3 weeks so solver time stays under 5 s for 480 workers.
- oracle: 12-week synthetic horizon — every slot filled exactly once, zero validator violations, every team's night count within ±1 of floor(nights·teams/slots), and rerunning with the same seed reproduces the same cycle_hash.
- fallback: publish the round-robin base with a violations report; the UI labels the cycle "unrepaired" and never hides the report.

## ALG-002 — Assignment legality validator

```text
validate(assignments, contracts, workers) -> violations[]
  group by worker; sort by start_at
  for consecutive pairs: rest_gap < min_rest      -> REST_GAP
  count consecutive night slots > night_cap       -> NIGHT_CAP
  overlap of (start,end) for worker or vehicle    -> DOUBLE_BOOK
  required skills ⊄ worker skills                 -> SKILL_MISSING
  driver licence/insurance ⊄ vehicle class        -> LICENCE_MISSING
  weekly hours > contract cap                     -> HOURS_CAP
```

- ap: AP-004
- problem: one pure function decides whether a proposed set of assignments is legal; every writer calls it and no writer reimplements a rule.
- inputs: proposed assignments, contracts with caps, workers with skills and driver profiles, vehicles with class and capacity.
- constraints: the six rules above, each with a stable code; rules are ordered so the least recoverable is reported first; no I/O and no clock reads except an injected `now`.
- objective: return the complete minimal violation set, deterministic order, so a UI can explain exactly why a publish is blocked.
- fairness: not a fairness decision — the validator guarantees only that fairness repair cannot trade a legal assignment for an illegal one; it runs on every candidate swap.
- complexity: O(n log n) per worker after sorting by start_at; the full publish gate is O(n log n) overall for 100k assignments.
- oracle: 10k generated assignment sets — every injected violation is returned with its own code (no false negatives) and legal sets return empty (no false positives); the fuzz corpus includes multi-tenant and timezone-boundary cases.
- fallback: none by design. If the validator is unavailable, publishing is blocked; it is 200 lines and has no dependencies, so unavailability is a bug.

## ALG-003 — Fairness ledger and score

```text
undesirable(worker, period) =
   3·nights + 2·weekends + 3·holidays + 2·split_shifts
   + 1·distant_sites(per 30 min beyond median commute)
   with decay 0.5 per 90 days
z = (undesirable - mean(group)) / max(1, stdev(group))
ledger.append(worker, group, period, components, z)   # append-only
```

- ap: AP-005
- problem: make fairness measurable and auditable before any allocation attempts to optimise it.
- inputs: published assignments, shift attributes (night, weekend, holiday, split, site), worker home points against site points, contract fairness group, decay config.
- constraints: append-only rows; a period closes once and can only be corrected by a compensating entry; scoring never reads a mutable counter; workers serving multiple clients accumulate load before normalisation.
- objective: produce a comparable undesirable score per worker per period inside a fairness group, with components kept so a manager can see why someone scores high.
- fairness: the score itself is the fairness instrument — it normalises within a group (never across groups), bounds the influence of history with decay, and feeds the Gini and quota-gap KPIs.
- complexity: O(n) over assignments per period; a 12-week backfill for 480 workers runs in under a second.
- oracle: recomputing the ledger from raw events reproduces every stored score bit-for-bit, and the Gini computed here equals an independent SQL implementation on the same fixture (±1e-9).
- fallback: if the ledger cannot be built, the cycle publishes as "unscored" and the fairness panels show no data rather than an invented zero.

## ALG-004 — Fairness-aware assignment repair

```text
for each week window w:
  candidates = legal swaps within fairness_group (rejected by ALG-002 otherwise)
  solve min( max_worker(z) , changed_assignments ) lexicographically
  apply best swap set; recompute z from ledger
stop when max_gap <= 1 and gini <= 0.15, or swap budget exhausted
```

- ap: AP-006
- problem: turn a legal rotation into an equitable one without breaking legality and without churning every assignment.
- inputs: current cycle, validator, quota ledger scores, fairness group membership, swap budget, weights.
- constraints: swaps only inside a fairness group; the validator gates every candidate; the maximum changed-assignment count per week is bounded; published cycles are superseded, never edited.
- objective: lexicographic — minimise the worst normalised score, then the spread, then the number of changed assignments, then tie-break by worker_id for determinism.
- fairness: min-max rather than mean: the target is that no worker is more than one undesirable shift away from the best-off in their group, with Gini ≤ 0.15 as the secondary bound.
- complexity: O(candidates · log n) per window with bounded candidate generation; measured under 3 s for 480 workers and 3 slots.
- oracle: after repair, max undesirable-shift gap ≤ 1, Gini ≤ 0.15, zero hard violations, and the result is no worse than the greedy lowest-score-first baseline on total churn; same inputs and seed reproduce the same assignments.
- fallback: publish the unrepaired legal cycle with a fairness report and a warning band, and list the top-10 over-loaded workers for manual swap.

## ALG-005 — Pickup clustering and candidate graph

```text
bucket pickup points on a ~1 km grid (geohash precision 5)
union neighbouring buckets into clusters (DBSCAN eps=1.2 km)
candidate edge (driver d, rider r) if
   cluster(d) == cluster(r) or adjacent
   and |window(d) - window(r)| <= 20 min
   and site(d) == site(r)
features: direct_km, detour_min (ALG via matrix adapter), slack_min, licence_ok
```

- ap: AP-008
- problem: 480 workers means 115k pairs per run; costing every pair through the matrix adapter is both slow and quota-destroying.
- inputs: ride requests with points and windows, worker home points, site coordinates, matrix adapter, shift windows.
- constraints: candidate generation is a recall problem, not a precision one — it may propose implausible pairs but must not miss viable ones; it never calls the vendor for pairs it can reject geometrically.
- objective: reduce the pair set by ≥ 95% while keeping ≥ 98% of the pairs the optimal solution would use, and keep graph construction under 2 s at 1k workers.
- fairness: no allocation here; the graph carries driver-burden features so ALG-006 can spread driving duty rather than piling it on the nearest driver.
- complexity: O(n log n) bucketing plus O(E) feature computation with a cached matrix; E is typically under 4k for 480 workers.
- oracle: recall ≥ 98% against a brute-force all-pairs computation on a 200-worker fixture (the optimal pairing set is a subset of the candidate graph), and a hard cap on matrix calls per GraphBuild recorded in a counter.
- fallback: brute force with a population cap of 300 and an explicit "approximate candidates" warning on the route.

## ALG-006 — Carpool assignment solver

```text
groups = greedy_savings(candidates, capacity, detour_cap)
improve with local search: move, swap, 2-opt over 30% of groups
score = 0.5·vehicle_km + 0.3·ride_minutes + 0.2·driver_burden_spread - 0.1·seats_filled
for each unassigned rider: attach reason code
```

- ap: AP-010
- problem: decide which workers ride together, who drives, and in which vehicle, minimising cost while sharing the driving burden.
- inputs: candidate graph, seat and luggage capacity, licence/insurance compatibility, detour cap, client-mixing policy, driver burden from ALG-003.
- constraints: capacity, detour cap (or explicit rider consent), licence and insurance, max 4 stops per route, no mixing of clients unless the contract allows it, deterministic tie-break.
- objective: weighted score above with weights in config; lexicographic guard first — every hard constraint is a filter, never a penalty that can be outbid.
- fairness: driver burden is a term in the objective and a spread bound afterwards: no driver may be assigned more than one extra group per period than the least-loaded driver in their group.
- complexity: O(E log E) greedy plus bounded local search; measured under 8 s for 480 workers, and capped at 20 s with a timeout that falls back to the greedy solution.
- oracle: 1000 randomised instances — zero capacity or detour violations, every rider either assigned or carrying a reason code, total vehicle-km ≤ the greedy baseline, driver burden spread ≤ 1 group, and identical output for identical seed.
- fallback: greedy nearest-driver with capacity check, routes labelled `planner: heuristic`, and the review console showing the unassigned list first.

## ALG-007 — Route builder with time windows

```text
for each carpool:
  stops = ordered by solver (OR-tools, TW + capacity + driving hours)
  objective lexicographic: missed_windows, hour_violations, km, minutes, overtime_spread
  snapshot matrix_hash; publish route version
on deviation > 5 min or off_route > 300 m:
  recompute remainder from current position; new route_id version + diff
```

- ap: AP-011
- problem: order the stops of each carpool so every pickup and site window is met without breaking driving-hour limits, and make the result reproducible.
- inputs: stops with windows, matrix snapshot, vehicle profile, shift bounds, site service durations, maximum driving hours.
- constraints: window feasibility, rest and driving-hour limits, vehicle access restrictions, no stop added that violates detour caps, matrix snapshot immutable per route version.
- objective: lexicographic — zero missed windows, zero hour violations, then total km, then total minutes, then overtime spread across drivers.
- fairness: overtime and driving minutes are spread across drivers rather than concentrated on the earliest-starting route; the spread is reported per period and bounded by the same quota ledger.
- complexity: NP-hard; solved with OR-tools under a 10 s per-route budget, heuristic fallback O(n²) for construction plus 2-opt; route count dominates, stop count per route is ≤ 6.
- oracle: feasible fixtures produce zero missed windows, all rest limits respected, km ≤ heuristic baseline, and rebuilding from the stored matrix hash reproduces the same stop order byte-for-byte.
- fallback: nearest-neighbour + 2-opt with the km delta shown in the review console and `planner: heuristic` on the route.

## ALG-008 — Ping cleaning and distance derivation

```text
ingest: upsert on (device_id, recorded_at); keep highest accuracy
clean : drop accuracy > 50 m; drop implied speed > 200 km/h
        buffer 2 min for out-of-order; sort by recorded_at
segments: haversine over consecutive points, ignore < 15 m
reconcile: |gps_km - odo_delta| / odo_delta > 5% -> flag, bill on odometer
label : deadhead when no passenger and outside service window
```

- ap: AP-013
- problem: convert a noisy firehose into kilometres that survive a client dispute.
- inputs: raw pings, trip boundaries, passenger state, odometer readings, site geofences.
- constraints: idempotent by (device_id, recorded_at); no interpolation across gaps over 10 min; accuracy floor; monotonic timestamps per device after buffering; raw rows immutable.
- objective: maximise agreement with odometer over a month while keeping per-segment noise out of billing, and mark anything uncertain as partial instead of guessing.
- fairness: distance drives mileage allowance and client billing, so the rule is identical for every worker and vehicle — no per-driver tolerance, no manual smoothing without an audit entry.
- complexity: O(pings) streaming per device-day; 33 pings/s at fleet scale is ~2.9M rows/day, partitioned by day and org.
- oracle: replaying a recorded 24 h trace yields the same distance ±0.1%; double-submitting a batch changes nothing; a teleport fixture is rejected; a 30 min gap is marked partial with zero interpolated km.
- fallback: bill on odometer deltas when GPS coverage for a vehicle-day is under 80%, and flag the ledger row; never blend the two silently.

## ALG-009 — Fuel, cost and emissions derivation

```text
tank_to_tank: L100 = litres_between_full_fills / km_between_full_fills * 100
partial fills: summed, do not close a window
anomalies: litres > tank*1.05 | odo_delta < 0 | price out of ±40% median
           | two fills < 5 min apart at different stations
cost_per_km = (fuel + energy + tolls + lease_day_rate) / reconciled_km
co2e = litres * factor(fuel) + kwh * grid_factor
```

- ap: AP-014
- problem: make "average fuel per km" unambiguous, auditable and anomaly-resistant.
- inputs: fuel card transactions, manual fills, odometer deltas, energy type and tank capacity per vehicle, FX snapshot, emission factors with source dates.
- constraints: only full fills close a window; quarantined rows never enter a total; FX and emission factors are versioned configuration, not constants in code; partial data is labelled.
- objective: a consumption series that reconciles with the distance ledger and can be defended line by line against receipts.
- fairness: cost per km uses one rate card per client contract and one FX snapshot for all workers, so no driver or client gets a favourable denominator.
- complexity: O(fills log fills) per vehicle-year; the whole derivation is a batch job over ~120 vehicles.
- oracle: a fixture with known full fills returns L/100km within ±0.01; every anomaly fixture is quarantined with its code; the sum of trip-level costs equals the monthly total and the reconciliation job reports zero drift.
- fallback: report litres and cost without a per-km ratio when fewer than two full fills exist in the window, and say so on the panel.
