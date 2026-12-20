# Execution — On-call rota

## Phase P0 — correctness core

Gate: solver and allocator oracles pass on synthetic data.

| Point | Gate command |
|---|---|
| AP-001 | `pytest -q tests/db -k tenancy` |
| AP-002 | `pytest -q tests/rota -k model` |
| AP-003 | `pytest -q tests/rota/test_solver_props.py` |
| AP-004 | `pytest -q tests/fairness/test_allocator.py` |
| AP-005 | `pytest -q tests/tickets/test_assign_props.py` |

## Phase P1 — the system that stays up

Gate: tenancy probe, API contract and reconciliation green.

| Point | Gate command |
|---|---|
| AP-006 | `pytest -q tests/security` |
| AP-007 | `pytest -q tests/api` |
| AP-008 | `pytest -q tests/sla` |
| AP-009 | `make reconcile` |

## Phase P2 — surfaces

Gate: dashboard totals equal the KPI API equals SQL.

| Point | Gate command |
|---|---|
| AP-010 | `pytest -q tests/e2e/test_rota_board.py` |
| AP-011 | `pytest -q tests/e2e/test_dashboard.py` |

## Phase P3 — leverage

Gate: drill and runbook green; deploy reversible.

| Point | Gate command |
|---|---|
| AP-012 | `pytest -q tests/exports` |
| AP-013 | `pytest -q tests/notify` |
| AP-014 | `pytest -q tests/e2e/test_policies.py` |
| AP-015 | `make drill` |

## First disproving experiment

Assumption A-1 (400 tickets/day) — replay one real week. If volume is 3x, the assignment heap and
breach sweep get a load test before P1 exit, not after.

## Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Fairness allocator churns rotas weekly | medium | medium | swap budget and churn term in the objective |
| SLA rules differ per contract | high | medium | rules read from contract, versioned |
| Managers bypass the rota by phone | high | high | assignment reasons + audit on manual override |

## Rollback

Rota rollback is republishing the previous version id. Schema changes are additive with down
migrations. Deploy is blue-green with the previous image pinned.
