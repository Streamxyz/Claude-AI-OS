# Brief decomposition

A brief arrives as intent, adjectives and ambition. A plan needs nouns with identities, verbs with
owners, and numbers with formulas. This file is the conversion procedure.

## 1. Read the brief three times

| Pass | Look for | Lands in |
|---|---|---|
| 1. Surface | every named thing: roles, places, artefacts, money, vehicles, documents | `01-brief.md` domains + entities |
| 2. Forces | words that constrain: "must", "never", "within", "only if", "fair", "real-time" | invariants + latencies |
| 3. Absences | what the brief implies but never says: auth, retention, timezone, money units, deletion | assumptions + open questions |

The third pass is where the plan earns its keep. A brief that says "real-time GPS" never says who
may see the trail after a shift ends; that is a decision, not a detail.

## 2. Signal table

| Signal in prose | Structured output | Test it must pass |
|---|---|---|
| Noun with a lifecycle ("vehicle", "shift", "route") | entity with identity + state machine | can you name its states and its owner? |
| Verb ("assign", "optimise", "track") | operation, then algorithm candidate | who calls it, how often, how wrong may it be? |
| Adjective ("dynamic", "fair", "optimised") | measurable objective | a formula with a unit, or it is a wish |
| "Real-time" | latency budget p50/p95/p99 + stale threshold | measurable at a named point in the pipeline |
| "Multiple clients / organisations" | tenancy boundary + fairness scoping | a query that cannot cross it |
| "Automated" | trigger + idempotency + human override | what happens on rerun and on conflict |
| Number without a unit ("500 drivers") | volume estimate → capacity decision | rows/s, storage/year, cost/month |
| Superlative ("comprehensive", "seamless") | nothing — delete it | if it cannot be falsified, it is not a requirement |

## 3. Entities

An entity qualifies when it has all three: **identity** (you can point at one), **lifecycle** (it is
created, changed, retired), **owner** (someone is accountable). Otherwise it is an attribute.

For each: identity, tenant scope, retention, and the one field a user would notice if it were wrong.

## 4. Invariants

Invariants are the difference between a demo and a product. Write them as `I-n`, each one testable
in one query or one property test, each with a named exception path (audit record + reason code).

Good: `I-4: a worker is never assigned to two shifts whose rest gap is under 11h.`
Bad: `I-4: shifts should be reasonable.`

Every invariant must appear in `02-domain.md` and be enforced by an action point or an algorithm
constraint. An invariant with no enforcing point is documentation.

## 5. Ambiguity: three questions, then assumptions

Ask only when the answer changes **the schema**, **the objective**, or **the tenancy boundary**.
Everything else is answered by an assumption that is written down and reversible.

| Question shape | Ask it? |
|---|---|
| "Do two organisations ever share a vehicle?" | yes — changes the tenancy model |
| "Is fairness per worker, per team, or per client?" | yes — changes the objective |
| "Should the dashboard be dark mode?" | no — assumption, reversible |
| "Which exact map vendor?" | yes, but it can be deferred behind an adapter |

Assumption ledger entry: `A-n | assumption | if wrong | cost to reverse | expir` — the expiry is the
phase by which it must be confirmed. Expired assumptions become P1 blockers, not surprises.

## 6. The metrics the brief demands

Phrases like "totals of km", "average fuel per km", "fairness" are KPI requests. Convert each into
`07-kpis.json` *before* designing screens: formula, unit, source table, refresh cadence.

If the source table does not exist yet, that is a P0/P1 data point, not a UI point. A dashboard built
before its source can only display invented numbers.

## 7. Output checklist

- [ ] every entity has identity, lifecycle, tenant scope
- [ ] every invariant is testable and assigned to an enforcing point
- [ ] every adjective is either measured or deleted
- [ ] every integration is named, with the data it crosses
- [ ] non-goals are explicit (they prevent scope creep during execution)
- [ ] assumptions are dated, numbered, and expiring
- [ ] open questions ≤ 3 and each one blocks a decision

## Anti-patterns

- **Feature list as plan.** A list of screens is not a plan; it hides every dependency.
- **Everything P0.** If all of it is critical, none of it is scheduled (`priority-ladder.md`).
- **Hidden integration.** "Just add maps" is three integrations: matrix, rendering, geocoding — each
  with its own key, quota and failure mode.
- **Metric-shaped decoration.** Charts with no source table. The number is the product.
- **Silent assumption.** An assumption in chat is re-litigated every session; one in the brief is a
  decision.
