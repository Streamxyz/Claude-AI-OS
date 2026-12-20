# Algorithms — On-call rota

Three decision procedures, all pure cores with injected config.

## ALG-001 — Rota constraint solver

```text
for each week w in horizon:
  candidates = assignments within contract caps
  solve CP-SAT: minimise (violations, uncovered_slots, changes_from_previous)
  validate every candidate with the legality rules
publish version with hash(seed, inputs)
```

- ap: AP-003
- problem: fill every on-call slot without breaking rest, night caps or contract hours.
- inputs: slots with windows, contracts with caps, skills, previous published rota, seed.
- constraints: rest 11 h, at most 3 consecutive nights, weekly hours cap, one worker per slot, skill coverage.
- objective: lexicographic — zero violations, full coverage, fewest changes from the previous rota, then worker_id for determinism.
- fairness: feasibility only; the solver must never trade an illegal assignment for a fairer one, so fairness runs after it.
- complexity: O(slots x workers) candidates with a bounded CP-SAT window; under 3 s for 48 pharmacists.
- oracle: 8-week synthetic horizon — zero violations, full coverage, identical output for identical seed.
- fallback: greedy earliest-available fill with a violations report, labelled unrepaired.

## ALG-002 — On-call fairness allocator

```text
score(w) = 3*nights + 2*weekends + 2*holidays + 1*short_notice, decay 0.5/90d
z = (score - mean(group)) / max(1, stdev(group))
swap while max(z) - min(z) > 0.5 and swaps_left > 0:
  choose legal swap minimising max(z); validate before applying
```

- ap: AP-004
- problem: share on-call burden inside a group over a quarter, not just inside one week.
- inputs: published rota, quota ledger, group membership, legality validator, swap budget.
- constraints: swaps only inside a group, every swap validated, published rota superseded not edited.
- objective: minimise the worst-off worker first, then the spread, then the number of swaps.
- fairness: min-max on the normalised score, with Gini 0.15 or less as the secondary bound and decay so history cannot freeze the future.
- complexity: O(candidates log n) per window; bounded swap budget keeps it under 2 s.
- oracle: after allocation, on-call spread 1 or less and Gini 0.15 or less, with zero legality violations.
- fallback: publish legal rota with a fairness warning and the top-5 overloaded staff listed for manual swap.

## ALG-003 — Ticket assignment by skill and load

```text
eligible = holders(skill) and on_shift(now) and under_load_cap
rank by (remaining_window_minutes, current_open_tickets, oncall_score)
assign first; if none: escalate with reason NO_ELIGIBLE
```

- ap: AP-005
- problem: route each ticket to a qualified pharmacist without piling work on one person.
- inputs: open tickets with windows and skills, on-shift staff, current load, fairness score.
- constraints: skill match, one active ticket per pharmacist above priority 1, load cap, shift window.
- objective: protect the SLA first, then balance open counts, then prefer the lower on-call score.
- fairness: on-call score is the final tie-break, so assignment does not quietly undo the rota's fairness.
- complexity: O(tickets log workers) per tick; a heap per skill keeps it under 50 ms at 400 tickets/day.
- oracle: 1000 instances — skill always satisfied, load cap never exceeded, wait p95 no worse than first-available.
- fallback: round-robin over eligible staff with an explicit escalation reason when none are eligible.
