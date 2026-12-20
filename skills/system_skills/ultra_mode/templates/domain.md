# Domain — {{title}}

The model the code must not violate. If two clients can see each other's rows, fix this file before
writing any query.

## Tenancy

- Tenant root: <fill: org_id>
- Scoping rule: <fill: every table carries org_id; repository refuses queries without it>
- Cross-tenant reads: <fill: none, except anonymised cohorts k ≥ 5>
- Test: <fill: the query that must return zero rows for a foreign org>

## Entities

| Entity | Table | Identity | Tenant column | Retention | Notes |
|---|---|---|---|---|---|
| <fill: worker> | worker | worker_id | org_id | <fill: 7 y> | <fill: soft delete> |

## Relationships

```mermaid
erDiagram
  ORGANISATION ||--o{ CLIENT : owns
  CLIENT ||--o{ SITE : has
  WORKER }o--o{ SHIFT_SLOT : assigned
  <fill: continue the model>
```

## Invariants

Hard rules, each with the point that enforces it. Copy the numbering from `01-brief.md`.

| ID | Invariant | Enforced by | Violation path |
|---|---|---|---|
| I-1 | <fill: …> | AP-<fill> | <fill: rejected / audit + reason code> |

## State machines

<fill: states and legal transitions for each aggregate that has a lifecycle>

## Access matrix

| Role | Read | Write | Export | Notes |
|---|---|---|---|---|
| <fill: worker> | <fill: own> | <fill: swaps> | no | <fill: PII minimised> |
| <fill: manager> | <fill: own org> | <fill: schedules> | yes | <fill: location only inside shift> |
