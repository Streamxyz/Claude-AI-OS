# Domain — On-call rota and tickets

## Tenancy

Every table carries `org_id`; the repository refuses a query without it. A group manager is scoped to
`org_id` + `group_id`. Cross-tenant benchmarking is opt-in, anonymised and k >= 5. Test: a second-org
token gets 404 or an empty set from every endpoint, never a count.

## Entities

| Entity | Table | Identity | Tenant | Retention |
|---|---|---|---|---|
| Worker | worker | worker_id | org_id | 7 y after leaving |
| Group | group | group_id | org_id | 7 y |
| Contract | contract | contract_id | org_id | 7 y |
| Slot | slot | slot_id | org_id | 7 y |
| Assignment | assignment | assignment_id | org_id | 7 y |
| Ticket | ticket | ticket_id | org_id | 3 y |
| SlaEvent | sla_event | event_id | org_id | 3 y |
| QuotaLedger | quota_ledger | (worker_id, group_id, period) | org_id | 7 y |
| KpiRollup | kpi_hourly | (kpi_id, bucket, key) | org_id | indefinite |
| AuditEvent | audit_event | audit_id | org_id | 2 y |

## Invariants

| ID | Invariant | Enforced by | Violation path |
|---|---|---|---|
| I-1 | no cross-tenant rows | AP-001, AP-006 | 404, never a partial leak |
| I-2 | rest >= 11 h | AP-003 solver | slot rejected REST_GAP |
| I-3 | <= 3 consecutive nights | AP-003 | rejected NIGHT_CAP |
| I-4 | skill match | AP-003, AP-005 | rejected SKILL_MISSING |
| I-5 | fairness spread <= 1, Gini <= 0.15 | AP-004 | publish blocked |
| I-6 | published rota immutable | AP-002 | update raises |
| I-7 | replays change nothing | AP-008 | duplicate suppressed |

## State machines

```text
Rota       : draft -> published -> superseded
Assignment : proposed -> published -> swapped -> worked
Ticket     : open -> assigned -> resolved | breached
SlaEvent   : raised -> acknowledged -> closed
```

## Access matrix

| Role | Read | Write | Export | Notes |
|---|---|---|---|---|
| Pharmacist | own rota, own tickets | swap request | own history | no other group |
| Shift lead | group rota, queue | reassign with reason | no | audit on reassign |
| Operations lead | fairness, SLA across groups | weights, caps | yes | aggregates only |
