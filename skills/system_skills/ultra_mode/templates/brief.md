# Brief — {{title}}

Filled during ultra-mode intake. Everything here is an input to the plan; nothing is decoration.
Method: `references/brief-decomposition.md`. Delete the angle-bracket prompts as you answer them.

## Source

- brief: {{brief_path}}
- sha256: {{brief_sha256}}
- date: {{date}}
- slug: {{slug}}

## Purpose

<fill: one paragraph — who uses this, what decision it changes, what breaks today>

## Domains

| Domain | Question it answers | Owner role |
|---|---|---|
| <fill: scheduling> | <fill: who works which shift, and is it legal and fair?> | <fill: ops manager> |

## Actors and roles

| Actor | Can see | Can change | Never |
|---|---|---|---|
| <fill: worker> | <fill: own shifts, own rides> | <fill: accept a swap> | <fill: see other tenants> |

## Entities

Nouns that deserve an identity, a lifecycle and an owner.

| Entity | Identity | Key fields | Tenant-scoped | Lifecycle |
|---|---|---|---|---|
| <fill: worker> | worker_id | <fill: skills, home point> | yes | <fill: active → inactive> |

## Invariants

Numbered, testable, violated only with an audit record. Each one gets an enforcing point.

1. I-1: <fill: statement a query or property test can falsify>
2. I-2: <fill: …>

## Integrations

| Integration | Why | Data crossed | Blocking prompt? |
|---|---|---|---|
| <fill: maps> | <fill: travel times for detours> | <fill: origin/destination pairs> | <fill: yes — deferred to P1> |

## Metrics the brief demands

Convert every adjective into a formula before designing a screen.

| Demand in the brief | Measurable definition | KPI |
|---|---|---|
| <fill: "real-time"> | <fill: p95 ingest → UI ≤ 5 s> | <fill: KPI-019> |
| <fill: "fair"> | <fill: Gini of undesirable shifts ≤ 0.15> | <fill: KPI-012> |

## Non-goals

- <fill: what this explicitly will not do>

## Assumptions

| ID | Assumption | If wrong | Cost to reverse | Confirm by |
|---|---|---|---|---|
| A-1 | <fill: …> | <fill: …> | <fill: low/medium/high> | <fill: phase> |

## Open questions (max 3, blocking only)

1. <fill: only if it changes schema, objective or tenancy>
