# Verification

Ultra mode's claim is not "it was built". It is "it is provably right where it matters". This file
defines what counts as proof at each rung, and how to record it so the next session does not have to
trust prose.

## 1. Definition of done by rung

| Rung | Done means | Evidence file |
|---|---|---|
| P0 | oracle passes on synthetic **and** replayed data; property tests cover the invariants the algorithm can break | `plan/evidence/AP-xxx.md` + CI run |
| P1 | contract tests, tenancy test returns zero cross-tenant rows, latency budget met under drill | trace JSON + query output |
| P2 | UI totals equal SQL totals for the same window; empty/loading/error/stale states exist | reconciliation output + screenshots |
| P3 | budget proven (load, cost), rollback rehearsed, runbook linked | drill report + runbook path |

A rung is not done because the code exists. It is done because the evidence is on disk and a
sceptical reader can rerun it.

## 2. Evidence format

`plan/evidence/<AP-id>.md`, one file per point:

```markdown
# AP-004 — constraint validator

- command: `pytest -q tests/schedule/test_validator_props.py`
- exit: 0
- when: 2026-12-20T10:04:11Z
- tail:
  .... 128 passed in 3.4s
- what this proves: no false negatives on 10k generated assignment sets;
  each violation code fires for its own fixture.
- what it does not prove: multi-tenant isolation (see AP-016).
```

The "does not prove" line is mandatory. It is the cheapest defence against a green board that hides a
red system.

## 3. Oracle patterns

| Pattern | Use for | Shape |
|---|---|---|
| Property-based | scheduling, allocation, routing invariants | generate inputs, assert the invariant holds for all outputs |
| Brute-force comparison | clustering recall, solver optimality on small n | solution ≤ baseline cost, recall ≥ threshold |
| Replay determinism | ingest, distance, ETAs | same input trace twice → identical rows and totals |
| Reconciliation | every KPI | API/rollup total == SQL from raw, within tolerance |
| Golden fixture | fuel, geofence, anomaly rules | hand-checked expected values, ±documented tolerance |
| Latency probe | realtime | synthetic stream at target rate, measure p50/p95/p99 |
| Fault injection | adapters | kill the vendor mid-run, assert fallback engages |

## 4. The tests that catch this class of product

| # | Test | Fails when |
|---|---|---|
| 1 | 12-week rotation fairness bound | night counts spread > 1; the schedule is "fair" only in the average |
| 2 | randomised illegal-assignment fuzz | a validator accepts a rest-gap violation |
| 3 | carpool capacity and detour fuzz (1 000 instances) | any rider over capacity, or a silent drop |
| 4 | VRP time-window feasibility | a stop is missed; route ignores driving-hour limits |
| 5 | double-submit the same ping batch | rows duplicate or totals change |
| 6 | out-of-order ping batch | distance differs from the ordered replay |
| 7 | teleport fixture (200 km in 60 s) | accepted as distance |
| 8 | fuel anomaly fixtures | quarantine rules do not fire |
| 9 | KPI reconciliation over 30 days | dashboard ≠ ledger |
| 10 | tenancy probe with a second org's ids | any row, aggregate or error message leaks |
| 11 | vendor outage drill | build/UI breaks instead of falling back |
| 12 | 500 vehicles @ 15 s for 10 min | ingest p95 > 3 s or fan-out p95 > 5 s |
| 13 | permission matrix test | worker reads another worker's trail |
| 14 | published-version mutation attempt | a published cycle/route changes in place |

## 5. Rejecting false proof

| Claim | Why it is not proof |
|---|---|
| "Screenshot of the dashboard" | shows pixels, not arithmetic |
| "Average is right" | averages hide the worker who took every night |
| "Tests pass" without a command | unverifiable |
| "Works locally with my key" | the CI path is the fallback path; a suite needing a key will be skipped |
| "Algorithm is optimal" | unless compared to a brute-force lower bound on small n |
| "Real-time" without p95 | a feeling |

## 6. Release checklist

- [ ] `check_plan.py --strict` green, board regenerated and checked
- [ ] every P0/P1 point has an evidence file with command, exit code, date
- [ ] reconciliation job scheduled and last run green
- [ ] fallback path exercised in CI (no keys present)
- [ ] latency drill result recorded against the budget
- [ ] tenancy probe green
- [ ] rollback rehearsed: flag off, version superseded, data migration compensating script present
- [ ] runbook names the five things most likely to page a human

## 7. When the plan itself is wrong

The plan is falsifiable too. The first execution phase includes one experiment designed to disprove
the riskiest assumption (usually: "the matrix adapter's accuracy is good enough for carpool detour
decisions"). If it fails, the response is to amend the plan and re-run `check_plan.py` — not to keep
building on a broken premise. Record the amendment in `08-execution.md` with the date and the reason.
