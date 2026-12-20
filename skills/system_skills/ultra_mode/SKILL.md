---
name: ultra_mode
description: Use when a brief spans a whole product — several domains, vendor integrations, live data and UI at once — and must become one prioritized build plan before any code. Do not use for a single-file fix, one endpoint, one component, or work that already has an approved plan.
argument-hint: "<brief | plan-dir>"
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, Agent
---

# Ultra mode

A **planning-first build mode**. It turns a sprawling brief into a validated plan directory, then
executes that plan point by point with evidence. Code written before the plan passes
`check_plan.py` is rework, not progress.

## Invariants

1. **Plan before prompt.** No blocking UI prompt, key, or credential request until the plan exists.
   A vendor that blocks is recorded as deferred, and the build continues on its fallback.
2. **Algorithms before UI.** Screens render numbers; the numbers are the product.
3. **Persistence before realtime.** A stream you cannot replay is a demo.
4. **Realtime before analytics.** Rollups read events; they never invent them.
5. **Dependencies run downhill.** A P0 action point may never depend on a P1+ one. When it seems to,
   the P0 needs an adapter, not the vendor SDK (`references/priority-ladder.md`).
6. **Every action point has a proof** — a command that fails when the work is wrong. P0 points also
   carry an oracle: the property a wrong algorithm cannot fake.
7. **State on disk beats state in chat.** The plan directory is the record; a decision not in it did
   not happen.

## Steps

1. Scaffold: `python3 ${CLAUDE_SKILL_DIR}/scripts/ultra_init.py <slug> --brief <file>`
   → `plan/` with `manifest.json` and eight artifacts. Re-running fills gaps, never overwrites.
2. **Intake** → `01-brief.md`. Domains, actors, entities, invariants, integrations, the metrics the
   brief actually demands, non-goals, assumptions (`references/brief-decomposition.md`).
   Cap open questions at three, and only those that change the schema or the objective.
3. **Domain** → `02-domain.md`. Entities, tenant boundaries, state machines, and the invariants the
   code must never violate. If two clients can see each other's rows, stop here and fix this file.
4. **Action points** → `03-action-points.json`. 15–40 points, each independently provable, priority
   P0–P3, dependencies named (`references/priority-ladder.md`).
5. **Algorithms** → `04-algorithms.md`. One section per hard problem: inputs, constraints, objective,
   **fairness rule**, complexity, oracle, fallback. P0 is the scheduling/allocation core plus the
   travel-time and distance/fuel derivation — never the dashboard.
6. **Integrations** → `05-integrations.json`. Order, owning skill, secrets, failure mode, fallback,
   and whether the integration needs a human prompt (`references/integration-contract.md`).
7. **Data & realtime** → `06-data-realtime.md`. Schema, event envelope, idempotency, latency budget,
   retention, PII scope (`references/realtime-and-analytics.md`).
8. **KPIs** → `07-kpis.json`. Formula, unit, source table, refresh, panel. A KPI without a formula
   is a vibe. If the brief has none of the default classes, declare its own in
   `manifest.json → required_kpi_classes`.
9. **Execution** → `08-execution.md`. Phases by priority, gates per phase, risk register, rollback,
   and the first experiment that could disprove the plan.
10. **Validate**: `check_plan.py --strict` exits 0. Only then execute, point by point, gates green,
    evidence in `plan/evidence/<AP>.md`.
11. **Rebalance**: two failures on one point → cut its scope. Never demote a P0 to make the board
    look green.

## Priority ladder

| Priority | Content | Ships when |
|---|---|---|
| P0 | domain model, rotation + allocation + routing, ping ingest, distance/fuel derivation, oracles | oracles pass on synthetic and replayed data |
| P1 | tenancy/auth, API surface, geofences, realtime fan-out, rollups, audit | contract, property and latency tests green |
| P2 | dashboard, live map, schedule builder, review console, admin panel | reconciliation: UI totals equal SQL totals |
| P3 | exports, alerts, CO₂e, offline queue, load test, runbook | budgets proven, deploy reversible |

## Integration order

`domain → datastore + schema → algorithms (adapters only) → API → ingest → fan-out → UI shell →
vendor SDKs (maps, auth, storage) → analytics → deploy`

- Sibling skills own their layer and never reach across it: `frontend_design` owns tokens and
  components, `firebase-integration-rpc` owns identity and persistence wiring,
  `google-maps-platform` owns matrix, geocoding and map rendering. Ultra mode owns the plan and the
  order.
- **One blocking prompt per turn, never two.** Decide which vendor prompt is actually on the
  critical path, ask once, and keep building on fallbacks while it is unanswered.
- A missing key is a configuration state, not an exception: every vendor call sits behind an adapter
  with a deterministic local fallback.

## Boundaries

- Not a licence to write code during intake. Nothing is built until `check_plan.py` is green.
- Not for one endpoint, one component, or a schema tweak — use the engineering skills.
- Do not invent credentials, demo keys, quotas, or vendor limits; declare them as deferred.
- Do not put a vendor SDK inside a P0 algorithm. Adapter in, SDK out.

## Verify

```bash
python3 ${CLAUDE_SKILL_DIR}/scripts/check_plan.py plan --strict   # 0 = plan is buildable
python3 ${CLAUDE_SKILL_DIR}/scripts/board.py plan --check         # 0 = board matches the plan
${CLAUDE_SKILL_DIR}/tests/run.sh                                  # 0 = every rule still enforced
```
