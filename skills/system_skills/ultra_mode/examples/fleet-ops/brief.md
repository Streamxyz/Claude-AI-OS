# Brief — fleet operations for rotating workers

Source: product owner, 2026-12-19. Transcribed from the request, not edited for feasibility.

## The ask

Build an app for organising the transportation and logistics of **company cars and workers**. The
working schedule is dynamic: workers rotate shifts weekly, and the system must produce **automated
carpool assignments** and **route optimisation** for them.

Deliver a comprehensive plan, organise the work as prioritised action points, and prioritise the core
scheduling algorithms. Focus on **real-time GPS tracking** and on **fairness in shift distribution
across multiple clients and organisations**.

Visualise the totals of **km, average fuel per km, and actual tracking**. Build the full dashboard
with real-time analytics and reporting: an admin panel with analytical models for monitoring fleet
efficiency and driver performance.

## Context

- Several client organisations share one operating company; some workers serve more than one client.
- Shifts rotate weekly across day / evening / night, including weekends.
- Company cars are shared between workers; some workers drive their own car with a mileage allowance.
- Dispatchers need to see where every vehicle is, who is late, and who is unassigned.
- Management needs monthly numbers per client and per driver, and must be able to defend them.

## Constraints stated or implied

- A worker cannot be double-booked, and cannot work without legal rest.
- A driver must be licensed and insured for the vehicle they drive.
- A rider must not be dragged far out of their way.
- Night and weekend load must be shared, not dumped on whoever accepts it.
- Location history is personal data; managers see it during a shift, not forever.
- Numbers on the dashboard must match the underlying records.

## Integrations named

- Maps for travel times, geocoding and the live map.
- Identity/sign-in for workers, dispatchers, client managers.
- Persistence for schedules, routes, telemetry and reporting.
