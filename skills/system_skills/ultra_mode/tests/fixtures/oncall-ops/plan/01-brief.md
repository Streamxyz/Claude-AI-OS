See brief.md at the fixture root; this copy exists so the plan directory follows the contract.

# Brief — Pharmacy on-call rota and ticket allocation

Night and weekend on-call for a hospital pharmacy across three sites. Rotas are built weekly by
hand; tickets (prescription checks, urgent consults) are assigned by phone. Overtime is uneven,
SLA breaches are discovered the next morning, and nobody can defend the fairness of the rota to
staff or to the regulator.

## Purpose

Publish a legal, fair on-call rota a week ahead; route tickets to a qualified on-call pharmacist by
skill and current load; surface SLA breaches while they are still recoverable; give the manager one
number per group that survives a complaint.

## Domains

| Domain | Question | Owner |
|---|---|---|
| Rota | who is on call, and is it legal? | rota manager |
| Fairness | is on-call load shared over a quarter? | operations lead |
| Tickets | who gets this ticket, and by when? | shift lead |
| SLA | what is late, and how late? | shift lead |
| Reporting | what do we tell staff and the regulator? | operations lead |

## Actors and roles

| Actor | Can see | Can change | Never |
|---|---|---|---|
| Pharmacist | own rota, own tickets | swap request, availability | see another group's rota |
| Shift lead | group rota, ticket queue, SLA | reassign ticket with reason | edit contract caps |
| Operations lead | fairness and SLA across groups | weights, caps | see patient-level detail |

## Entities

Worker, Group (fairness unit), Contract (caps), Slot (on-call window), Assignment, Ticket, SlaEvent,
QuotaLedger, KpiRollup, AuditEvent — each with an id, a lifecycle and a tenant.

## Invariants

1. I-1 Tenancy: no row crosses `org_id`; group managers are scoped to their groups.
2. I-2 Rest: at least 11 h between on-call windows.
3. I-3 Consecutive nights: at most 3, per contract.
4. I-4 Capability: a ticket only goes to a pharmacist holding the required skill.
5. I-5 Fairness: within a group and quarter, on-call spread ≤ 1 and Gini ≤ 0.15.
6. I-6 Immutability: a published rota version is never mutated.
7. I-7 Idempotency: replayed events change no totals.

## Integrations

| Integration | Why | Data crossed | Blocking prompt? |
|---|---|---|---|
| Postgres | system of record | all operational data | no |
| firebase-integration-rpc | sign-in and claims | identity, role, group | yes — deferred to P1 (AP-006) |

## Metrics the brief demands

| Demand | Measurable definition | KPI |
|---|---|---|
| "fair" | Gini of on-call score ≤ 0.15 per group per quarter | KPI-002 |
| "SLA" | % tickets resolved inside their window, hourly | KPI-001 |
| "load" | busy minutes / available minutes | KPI-003 |
| "cost" | overtime hours × hourly rate | KPI-004 |
| "recoverable" | p95 wait of open tickets, measured every minute | KPI-005 |

## Non-goals

Payroll, clinical decision support, patient records, rostering of doctors (different contract set).

## Assumptions

| ID | Assumption | If wrong | Cost to reverse | Confirm by |
|---|---|---|---|---|
| A-1 | Three groups, 48 pharmacists, ~400 tickets/day | load caps and partitioning change | medium | P1 drill |
| A-2 | SLA windows live in the contract, not the ticket | rule changes; window becomes ticket data | low | P0 exit |
| A-3 | Swaps stay inside a group | cross-group fairness needs a new scope | medium | P2 |

## Open questions (max 3, blocking only)

1. Does a pharmacist ever belong to two groups? Until answered, membership is exclusive (A-3).
