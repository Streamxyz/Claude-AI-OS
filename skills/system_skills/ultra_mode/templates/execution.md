# Execution — {{title}}

The schedule the board renders. Phases are priorities: do not open a P2 point while a P0 gate is red.

## Phase P0 — correctness core

Gate: <fill: oracles pass on synthetic and replayed data>

| Point | Owner | Evidence file | Gate command |
|---|---|---|---|
| <fill: AP-001> | <fill> | plan/evidence/AP-001.md | <fill: pytest -q tests/…> |

## Phase P1 — the system that stays up

Gate: <fill: contract, tenancy and latency tests green>

| Point | Owner | Evidence file | Gate command |
|---|---|---|---|
| <fill: AP-016> | <fill> | <fill> | <fill> |

## Phase P2 — surfaces

Gate: <fill: UI totals equal SQL totals for the same window>

| Point | Owner | Evidence file | Gate command |
|---|---|---|---|
| <fill: AP-024> | <fill> | <fill> | <fill> |

## Phase P3 — leverage

Gate: <fill: budgets proven, deploy reversible>

| Point | Owner | Evidence file | Gate command |
|---|---|---|---|
| <fill: AP-032> | <fill> | <fill> | <fill> |

## First disproving experiment

- Assumption: <fill: the riskiest one from 01-brief.md>
- Cheapest test: <fill: one command or one day of work>
- If it fails: <fill: what the plan changes — not "we continue anyway">

## Risk register

| Risk | Likelihood | Impact | Mitigation | Trigger to act |
|---|---|---|---|---|
| <fill: vendor quota> | <fill> | <fill> | <fill> | <fill> |

## Rollback

- Deploy: <fill: reversible step, versioned artefact>
- Data: <fill: compensating migration or flag off>
- Published schedules/routes: <fill: supersede with a new version; never mutate>
- Rollback rehearsal: <fill: when and where>

## Operating notes

<fill: the five things most likely to page a human, and where the runbook lives>
