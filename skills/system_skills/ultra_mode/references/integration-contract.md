# Integration contract

Ultra mode does not implement vendor layers. It sequences them, names their seams, and guarantees
that a missing vendor never stops the build. This file is the contract with the sibling skills.

## 1. Who owns what

| Layer | Owner skill | Gets from the plan | Produces | Never does |
|---|---|---|---|---|
| Tokens, components, dashboard shell | `frontend_design` | `07-kpis.json` panels, states matrix | design tokens, component library, responsive shell | read vendor SDKs directly; compute KPIs |
| Identity, persistence wiring, storage rules | `firebase-integration-rpc` | tenancy model from `02-domain.md`, retention from `06-data-realtime.md` | sign-in, session, claims, storage rules, repository adapters | own the system of record for high-frequency data |
| Matrix, geocoding, map rendering | `google-maps-platform` | adapter interface and quotas from `05-integrations.json` | travel-time matrix, geocode cache, map component | leak into a P0 algorithm |
| Domain algorithms, schema, API, realtime | ultra mode (with `api-endpoint`, `db-migration`) | everything above | the numbers and the proof they are right | wait on a prompt to start |

Two rules keep the seams honest:

1. **Every vendor call goes through an interface the plan defines.** `TravelMatrix`, `AuthProvider`,
   `BlobStore`, `NotificationSink`. The interface takes plain data; the SDK lives behind it.
2. **The fallback is built first and stays.** It is not a stub — it is the CI path, so tests never
   need a live key.

## 2. Order and why

```
1 datastore ── 2 schema ── 3 algorithms ── 4 API ── 5 ingest ── 6 fan-out
                                                   │
                              7 UI shell ── 8 maps/auth SDK ── 9 analytics ── 10 deploy
```

- **Datastore before schema, schema before algorithms.** An algorithm without a place to persist its
  output is a notebook.
- **UI shell before vendor UI.** Layout, states and empty screens can be built and reviewed with a
  fixture adapter; the map component drops into a slot that already exists.
- **Vendor SDKs after the interface.** The swap is a one-file change with an existing test that
  proves the fallback's shape.
- **Analytics last.** Rollups read events that must already be replayable.

`05-integrations.json` records this as `order`, and `check_plan.py` enforces that an integration
never orders before something it depends on.

## 3. Blocking prompts

A **blocking prompt** is any UI that stops the agent until a human answers: API key pickers, project
selectors, OAuth consent, billing enrolment, demo-key eligibility checks.

Policy:

1. **At most one per turn.** Two open modals in one response is how a build stalls with zero code
   written.
2. **Only prompt when the answer is on the critical path.** If the plan has a fallback, the prompt
   waits for the phase that needs the real vendor.
3. **Write it down before asking.** `blocking_prompt: true` plus `deferred_until: "phase P1 (AP-016)"`.
   The record is what lets the next session resume instead of re-asking.
4. **Say what continues while it is open.** The user must know the build is not blocked:

   > Google Maps needs a key for live traffic. While that is open I am using a local haversine matrix
   > (same interface, ±12% travel time). Everything except the live map renders now; swap in step
   > AP-009 when the key lands.

5. **Never fabricate an answer** — no placeholder keys, no invented quotas, no "demo mode" that
   silently returns zeros.

State machine per integration: `deferred → fallback_active → prompted → resolved | rejected`.
Rejected is a valid end state: the plan keeps the fallback and `failure_mode` documents the ceiling.

## 4. Fallback catalogue

| Need | Vendor | Fallback (deterministic, CI-safe) | Ceiling |
|---|---|---|---|
| Travel times | Maps matrix | haversine × 1.25 road factor, cached in the DB | no traffic, no one-ways; ±20% on urban routes |
| Geocoding | Maps geocoder | seeded site/postcode table maintained by admins | new addresses need manual entry |
| Map render | Maps JS | SVG route sketch + ordered stop list | no pan/zoom/traffic layer |
| Identity | Firebase Auth | `DevAuth` with seeded orgs/roles, same claims shape | no SSO, no MFA |
| System of record | Firebase/Firestore | Postgres/SQLite via repository interface | n/a — Postgres is the intended record for pings |
| Object storage | Firebase Storage | local `uploads/` behind `BlobStore` | no CDN, no signed URLs |
| Notifications | Any provider | outbox table + CLI drain | no push, no SMS |

## 5. Choosing the record store

High-frequency telemetry and a document store are a poor match: every ping write is billed and
fanned out, and cross-entity rollups ("km per client per week") become client-side work. The
default in ultra mode:

- **Postgres** (PostGIS for geofences, time partitioning for pings) is the system of record.
- **Firebase** is used for what it is good at: identity, session, small config documents, storage.
- If the brief demands Firestore anyway, record it as a decision with the write-amplification cost
  and the rollup workaround in `05-integrations.json` `failure_mode`. Do not silently comply.

## 6. Secrets

- Name the environment variable in `05-integrations.json` `secrets[]`; never a value.
- `.env*` is protected. The plan references names only: `GOOGLE_MAPS_API_KEY`, `FIREBASE_PROJECT_ID`.
- Tests read fixtures, never live keys. A suite that needs a key is a suite that will be skipped.
- Rotate at deploy time, not in the plan. The plan records *which* secret, not *what* it is.

## 7. Definition of done for an integration

- [ ] interface exists and is used by the feature that needs it
- [ ] fallback is exercised in CI (tests run with no key set)
- [ ] one real call succeeds in staging, with the response recorded as a fixture
- [ ] failure modes covered: invalid key, quota exhausted, timeout, malformed response
- [ ] `05-integrations.json` updated to `resolved`, with the evidence path

## 8. Failure modes worth designing for

| Failure | Detection | Behaviour |
|---|---|---|
| Quota exhausted | 429 + counter metric | serve cached matrix; degrade ETA labels to "≈" |
| Key invalid at boot | startup probe | fail fast in prod; fall back in dev, with a banner |
| Vendor latency spike | p95 timer | circuit breaker after 5 failures / 30 s; cached results for 7 days |
| Schema drift in vendor payload | contract test on fixture | reject the payload, keep the last good projection |
| Two SDKs fighting over globals | integration test | one script tag, one loader, one map instance |
