# Example — fleet operations

A complete plan produced by `ultra_mode` for the brief in `brief.md`: company cars and workers on
weekly rotating shifts, automated carpools and route optimisation, live GPS, fairness across clients,
and a km/fuel/performance dashboard.

It exists for three reasons: to show what "comprehensive plan" means when it is written down rather
than described, to seed a real project's `plan/` directory, and to keep the checker honest — if the
validator changes, this example must still pass.

## Verify it

```bash
cd skills/system_skills/ultra_mode/examples/fleet-ops
python3 ../../scripts/check_plan.py plan --strict --brief brief.md   # 0 = buildable
python3 ../../scripts/board.py plan --check                          # 0 = board is current
```

## What the plan says

| Artifact | Content |
|---|---|
| `plan/01-brief.md` | 8 domains, 6 roles, 24 entities, 12 invariants, 10 assumptions, 2 blocking questions |
| `plan/02-domain.md` | tenancy rules, ER diagram, invariant → enforcing point table, state machines, access matrix |
| `plan/03-action-points.json` | 35 points — P0 15 · P1 8 · P2 7 · P3 5, ≈275 h, each with a runnable proof |
| `plan/04-algorithms.md` | 9 algorithms: rotation, validator, fairness ledger, fairness repair, clustering, carpool, routing, distance, fuel |
| `plan/05-integrations.json` | 4 integrations with order, fallbacks, secrets and deferred blocking prompts |
| `plan/06-data-realtime.md` | partitions, indexes, event envelope, idempotency, latency budget, retention, privacy |
| `plan/07-kpis.json` | 18 KPIs with formula, unit, source table, refresh and consuming panel |
| `plan/08-execution.md` | phases and gates, first disproving experiment, risk register, rollback |
| `plan/BOARD.md` | generated board: summary, critical path, per-phase tables, what waits on a human |

The critical path is `AP-001 → AP-008 → AP-010 → AP-011 → AP-017 → AP-019 → AP-023 → AP-035`
(8 points, 69 h). The first thing built is the schema and tenancy kernel; the first thing *proven* is
the rotation oracle.

## The decisions worth arguing about

- **Algorithms before screens.** The dashboard reads a frozen KPI contract. Building it first would
  mean rebuilding it when fairness changes which routes exist — the counter-example in
  `references/priority-ladder.md` §7.
- **Firestore is not the ping store.** At ~33 pings/s sustained, document writes and per-operation
  billing dominate cost, and "km per client per week" becomes client-side work. Firebase keeps
  identity and small config; Postgres holds the record. The rejection is recorded in `INT-002`.
- **The map vendor arrives last.** `AP-009` ships a travel-time adapter with a local haversine
  implementation, so carpool and routing oracles run in CI with no key. `INT-004` stays a deferred
  blocking prompt until the live map (P2) actually needs it.
- **Fairness is min-max, not average.** Gini ≤ 0.15 plus "no worker more than one undesirable shift
  from the best-off in their group" — an average hides the person who took every night.
- **Distance is reconciled, never inferred.** GPS and odometer must agree within 5%, otherwise the
  row is flagged and billing falls back to the odometer. A gap over 10 minutes is marked partial with
  zero interpolated kilometres.

## Reusing it

1. Copy `plan/` next to your own brief (do not copy `BOARD.md`).
2. Replace `manifest.json` via `ultra_init.py <slug> --brief <your-brief> --dir plan --force`, or edit
   the slug and hash by hand.
3. Keep the structure, delete what your brief does not need, and re-run `check_plan.py --strict`
   until it is green — the checker will tell you which artifact is now inconsistent.
