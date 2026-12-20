# Execution — Fleet operations

Phases are priorities. A P2 point does not open while a P0 gate is red. Two failures on one point
means the scope gets cut, not the proof.

## Phase P0 — correctness core

Gate: every oracle passes on synthetic data and on the recorded replay corpus, with no network and no
vendor key. Nothing here needs a screen.

| Point | Owner | Evidence | Gate command |
|---|---|---|---|
| AP-001 schema + tenancy kernel | migrator | plan/evidence/AP-001.md | `pytest -q tests/db -k 'schema or tenancy'` |
| AP-002 shift + rotation model | implementer | plan/evidence/AP-002.md | `pytest -q tests/schedule -k model` |
| AP-003 rotation generator | implementer | plan/evidence/AP-003.md | `pytest -q tests/schedule/test_rotation_props.py` |
| AP-004 legality validator | implementer | plan/evidence/AP-004.md | `pytest -q tests/schedule/test_validator_props.py` |
| AP-005 fairness ledger | implementer | plan/evidence/AP-005.md | `pytest -q tests/fairness/test_ledger.py` |
| AP-006 fairness repair | implementer | plan/evidence/AP-006.md | `pytest -q tests/fairness/test_repair_props.py` |
| AP-007 publish gate + diff | implementer | plan/evidence/AP-007.md | `pytest -q tests/schedule/test_publish.py` |
| AP-008 pickup clustering | implementer | plan/evidence/AP-008.md | `pytest -q tests/carpool/test_candidates.py` |
| AP-009 matrix adapter | implementer | plan/evidence/AP-009.md | `pytest -q tests/integration/test_matrix_adapter.py` |
| AP-010 carpool solver | implementer | plan/evidence/AP-010.md | `pytest -q tests/carpool/test_solver_props.py` |
| AP-011 route builder | implementer | plan/evidence/AP-011.md | `pytest -q tests/routing/test_vrp_props.py` |
| AP-012 ping ingest | implementer | plan/evidence/AP-012.md | `pytest -q tests/ingest/test_idempotency.py` |
| AP-013 distance derivation | implementer | plan/evidence/AP-013.md | `pytest -q tests/distance` |
| AP-014 fuel derivation | implementer | plan/evidence/AP-014.md | `pytest -q tests/fuel -k 'tank_to_tank or anomaly'` |
| AP-015 oracles + replay corpus | testsmith | plan/evidence/AP-015.md | `pytest -q tests/property` |

Exit criteria: a 12-week synthetic plan publishes with zero hard violations and a fairness gap ≤ 1;
1 000 carpool instances show zero capacity/detour violations; a 24 h replay reproduces distance
within 0.1%.

## Phase P1 — the system that stays up

Gate: tenancy probe green, API contract tests green, latency drill within budget, reconciliation
zero-drift over 30 days.

| Point | Owner | Evidence | Gate command |
|---|---|---|---|
| AP-016 auth + tenancy | implementer | plan/evidence/AP-016.md | `pytest -q tests/security/test_tenancy.py` |
| AP-017 API surface | implementer | plan/evidence/AP-017.md | `pytest -q tests/api` |
| AP-018 geofence + exceptions | implementer | plan/evidence/AP-018.md | `pytest -q tests/geofence` |
| AP-019 realtime fan-out | implementer | plan/evidence/AP-019.md | `pytest -q tests/realtime -k 'thin or stale or scope'` |
| AP-020 rollups + reconciliation | implementer | plan/evidence/AP-020.md | `make reconcile` |
| AP-021 KPI query API | implementer | plan/evidence/AP-021.md | `pytest -q tests/analytics/test_kpi_api.py` |
| AP-022 audit + override reasons | implementer | plan/evidence/AP-022.md | `pytest -q tests/audit` |
| AP-023 observability | implementer | plan/evidence/AP-023.md | `pytest -q tests/observability` |

Exit criteria: second-org probe returns zero rows and zero counts; p95 ingest→paint ≤ 5 s with 500
simulated vehicles; `make reconcile` reports no drift.

## Phase P2 — surfaces

Gate: for the same window, every number on screen equals the KPI API equals SQL; empty, loading,
error and stale states exist for every panel.

| Point | Owner | Evidence | Gate command |
|---|---|---|---|
| AP-024 design system + shell | implementer | plan/evidence/AP-024.md | `pytest -q tests/ui -k shell && npm run test:visual` |
| AP-025 live fleet map | implementer | plan/evidence/AP-025.md | `pytest -q tests/e2e/test_live_map.py` |
| AP-026 KPI cards + trends | implementer | plan/evidence/AP-026.md | `pytest -q tests/e2e/test_kpis.py` |
| AP-027 fairness heatmap + rotation board | implementer | plan/evidence/AP-027.md | `pytest -q tests/e2e/test_fairness.py` |
| AP-028 schedule builder + diff | implementer | plan/evidence/AP-028.md | `pytest -q tests/e2e/test_builder.py` |
| AP-029 carpool + route console | implementer | plan/evidence/AP-029.md | `pytest -q tests/e2e/test_review_console.py` |
| AP-030 admin panel | implementer | plan/evidence/AP-030.md | `pytest -q tests/e2e/test_admin.py` |

Exit criteria: a dispatcher publishes next week's schedule, carpools and routes in the browser in
under 60 minutes on seeded data; a client manager sees only their client.

## Phase P3 — leverage

Gate: load drill passes, exports reconcile with the screen, deploy is reversible and rehearsed.

| Point | Owner | Evidence | Gate command |
|---|---|---|---|
| AP-031 weekly exports | implementer | plan/evidence/AP-031.md | `pytest -q tests/exports` |
| AP-032 alerts + outbox | implementer | plan/evidence/AP-032.md | `pytest -q tests/alerts` |
| AP-033 CO2e reporting | implementer | plan/evidence/AP-033.md | `pytest -q tests/emissions` |
| AP-034 offline mobile queue | implementer | plan/evidence/AP-034.md | `pytest -q tests/mobile -k queue` |
| AP-035 load drill + runbook | implementer | plan/evidence/AP-035.md | `make drill && make runbook-check` |

## First disproving experiment

Runs in parallel with AP-001, before P0 is declared done:

- **Assumption:** A-8 — a local haversine × 1.25 matrix is within ±20% of the vendor matrix for the
  trips that decide carpool detours.
- **Cheapest test:** one day; take 200 real origin/destination pairs, compare the fallback matrix with
  a vendor matrix for the same pairs, report the error distribution per distance band.
- **If it fails:** raise the detour decision threshold to the measured error band and cache vendor
  results for those pairs only; the invariant (I-7) does not move, the planner's tolerance does.
  Record the amendment here with the date.

Second experiment, in P1: A-4 — odometer deltas arrive monthly. If they do not, distance stops being
reconcilable and KPI-001 must ship marked `provisional` from day one.

## Risk register

| Risk | Likelihood | Impact | Mitigation | Trigger to act |
|---|---|---|---|---|
| Fairness repair does not converge on real data | medium | high | min-max with bounded swaps; publish legal-but-unfair with warning band; manual top-10 list | gap > 1 after two solver runs |
| Maps quota or key unavailable | high | medium | adapter with local fallback; cache 7 d; ETAs labelled approximate | adapter error rate > 1% |
| Fuel data quality (card misuse, partial fills) | high | medium | quarantine rules + review queue; report litres without ratio when <2 full fills | >5% rows quarantined |
| Realtime cost grows with fleet | medium | medium | thinning, viewport scoping, 5 s coalescing, partition pruning | ingest cost per vehicle > target |
| Tenancy leak through an aggregate endpoint | low | severe | repository guard + second-org probe on every route; k ≥ 5 floors | any probe failure |
| Worker adoption of the mobile ping | medium | high | offline queue, battery exemption guidance, dispatcher view of silent devices | >10% devices silent in a shift |
| Schedule churn annoys teams | medium | medium | churn minimisation in ALG-001/004; diff preview before publish | >15% assignments changed per week |

## Rollback

- **Deploy:** blue-green with the previous image pinned; switching back is one command and does not
  touch data.
- **Schema:** migrations are additive with `*_down.sql`; destructive changes require a two-step
  deploy (expand → contract) across releases.
- **Published schedules and routes:** never mutated. Rollback is publishing the previous version id,
  which keeps the audit trail intact.
- **Solver regression:** `schedule_engine_v2`, `fairness_repair_off`, `matrix_provider=local` flags are
  independent, so a bad week can revert one decision without unwinding the others.
- **Rehearsal:** in P3, roll back a staging deploy with seeded data and record the time-to-restore.

## Operating notes

The five things most likely to page a human: stale vehicle feed > 10 vehicles; reconciliation drift;
publish gate blocking because of fairness divergence; matrix quota exhaustion; tenancy probe failure
in nightly CI. Each has a runbook section and an owner in `docs/runbook.md` (AP-035).

Evidence convention: `plan/evidence/<AP>.md` with command, exit code, timestamp, output tail, and one
line stating what the evidence does *not* prove.
