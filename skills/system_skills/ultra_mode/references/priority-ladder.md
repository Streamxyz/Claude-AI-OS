# Priority ladder and action points

Priority is a claim about **what breaks if this is wrong or late**, not about how exciting the work
is. The ladder is deliberately boring so it can be enforced by a script.

## 1. The four rungs

| Rung | Definition | If missing or wrong | Gate to leave the rung |
|---|---|---|---|
| **P0** | correctness core: the model, the algorithms, the derivation of the numbers | every screen shows a plausible lie | oracle + property tests on synthetic and replayed data |
| **P1** | the system that stays up: tenancy, auth, API, ingest, fan-out, rollups, audit | data leaks, or numbers that cannot be recomputed | contract tests, latency test, tenancy test, reconciliation query |
| **P2** | the surfaces: dashboard, map, builder, console, admin | users cannot reach the value, but it is not lying | UI totals equal SQL totals; empty/error states exist |
| **P3** | leverage: exports, alerts, emissions, offline queue, load test, runbook | operators work harder than they must | budget proven; deploy reversible |

**The blocking test.** Ask: *if a user saw this wrong, would they say "the app is broken" (P0/P1) or
"the app is limited" (P2/P3)?* Broken first.

## 2. Scoring inside a rung

Tie-break in this order:

1. **Unblocks the most dependents.** The critical path is the schedule.
2. **Disproves the riskiest assumption cheapest.** A 20-minute spike beats a 2-day build.
3. **Has the smallest falsifiable proof.** Small proof, early truth.
4. **Reversibility.** Irreversible work (migrations, published schedules) goes earlier, with a
   rollback named.

Record `risk` per point (`low|medium|high`) so the board shows where a second opinion is worth
buying.

## 3. Dependencies run downhill

> For every edge `A → B` (`B` depends on `A`): `rank(A) ≤ rank(B)`.

Why it is non-negotiable: an upward edge means the correctness core is blocked on a surface or a
vendor. That is exactly the failure mode where a dashboard gets built, looks right, and then the
scheduler changes and every chart is rebuilt.

How to fix a violation without lying about priority:

| Tempting | Correct move |
|---|---|
| P0 matcher "depends on" the maps SDK | P0 depends on a **travel-time adapter** with a local haversine implementation; the SDK is swapped in later behind the same interface |
| P0 rotation "depends on" the admin UI | P0 depends on a **config file / seeded fixtures**; the UI edits the same table later |
| P0 ingest "depends on" the live map | nothing about ingest needs a consumer; the map subscribes in P2 |
| P0 fairness "depends on" auth | P0 uses a `tenant_id` column and a request context; auth enforces it in P1 |

The adapter is the general answer: **lower the interface's rung, not the implementation's.**

## 4. Action point schema

`plan/03-action-points.json` — a list of objects:

| Field | Type | Rule |
|---|---|---|
| `id` | string | `AP-001` … unique, stable, never renumbered |
| `title` | string | verb-first, ≥ 8 chars, no "TBD" |
| `kind` | enum | `algorithm · data · api · realtime · ui · integration · analytics · security · ops · test · docs` |
| `domain` | string | matches a domain in `01-brief.md` |
| `priority` | enum | `P0 · P1 · P2 · P3` |
| `depends_on` | string[] | existing ids only; downhill rule applies |
| `owner` | string | one agent or person; never "team" |
| `estimate_h` | number | 0 < h ≤ 16; larger means split it |
| `scope` | string[] | file paths or globs the point may touch |
| `proof` | string | a command that exits non-zero when wrong |
| `oracle` | string | **P0 required** — the property a fake implementation cannot satisfy |
| `rollback` | string | **P0/P1 required** — flag, revert, or compensating migration |
| `risk` | enum | `low · medium · high` |

Rules the checker enforces:

- ids unique, format stable, dependency targets exist, no cycles
- `rank(dep) ≤ rank(point)` on every edge
- at least one `algorithm` point at P0, and every `algorithm` point has an `04-algorithms.md` section
- at least one `realtime` and one `analytics` point in the plan
- no point without a `proof`

## 5. Writing a proof

A proof is a command, not a sentence. It should fail for the *specific* way this point is likely to
be wrong.

| Point | Weak | Strong |
|---|---|---|
| rotation generator | "tested manually" | `pytest -q tests/schedule/test_rotation_props.py` (12-week fairness bound, zero rest violations) |
| fuel derivation | "looks right" | `pytest -q tests/fuel -k "anomaly or tank_to_tank"` |
| live map | "screenshot attached" | `pytest -q tests/realtime -k "thin_and_stale"` and p95 ingest→UI under 5 s in the drill |
| KPI API | "returns numbers" | `make reconcile` → API total equals SQL total for 30 days, 0 rows differ |

## 6. Execution rhythm

- **Phases** are priorities. Do not open a P2 point while a P0 gate is red.
- **WIP limit 1 per owner.** Parallelism comes from owners, not from half-finished points.
- **Two-strike rule:** a point that fails its gate twice is re-scoped by cutting scope, not by
  weakening the proof. Escalate via `state/approvals/pending.json` if the scope cannot be cut.
- **Evidence per point:** `plan/evidence/<AP>.md` holds the command, exit code, output tail, and the
  date. A board with no evidence directory is a wish list.

## 7. Worked counter-example

A team builds the fleet dashboard first because "it is what the client will see". Week 3 they add the
fairness algorithm; it changes which routes exist, so every chart, filter and export is rewritten.
Priority inversion cost: ~60% of the UI work.

Same brief, ladder applied: fairness algorithm (P0, oracles on synthetic data) → KPI contract (P1) →
dashboard (P2, reads a frozen KPI contract). The UI changes zero times because it was never built on
an unstable number.

## 8. Anti-patterns

- **P0 inflation** to win an argument. The checker cannot detect intent, but the oracles will.
- **Priority by politics** ("the client asked for it first"). Map the request to the rung its failure
  lives in; the client's urgency is a deadline, not a rank.
- **Dependency smuggling** — hiding an upward edge in prose. If it is not in `depends_on`, it is not
  scheduled.
- **Board theatre** — a board that is green while `check_plan.py` is red.
