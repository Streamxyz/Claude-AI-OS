# Skills — the capability set

Skills are the only durable way this repo tells an agent *how* work is done. Everything else is
state. The layout follows the three-level progressive-disclosure rule from `.claude/rules/skills.md`:
metadata is always in context, `SKILL.md` loads on a trigger match, and `references/`, `scripts/` and
`templates/` are read or executed **by path only**.

```
skills/
  README.md                       ← you are here
  system_skills/                  ← OS-level modes and workflows
    ultra_mode/                   ← whole-product planning-first build mode
      SKILL.md                    ← the contract (≤120 lines)
      references/                 ← long-form method, read by path
      scripts/                    ← deterministic steps (init / check / board)
      templates/                  ← the plan contract, as fillable artifacts
      examples/fleet-ops/         ← a complete, validated plan (the reference implementation)
```

## Tiers

| Tier | Directory | What belongs | Load policy |
|---|---|---|---|
| System | `system_skills/` | modes that change *how* the agent works across a whole task: plan, orchestrate, build, audit | trigger phrase, always available |
| Engineering | `engineering_skills/` (when added) | one-domain capabilities: endpoint, migration, component, observability | trigger phrase, loaded on demand |
| Product | `product_skills/` (when added) | conventions for a specific generated product | path-scoped, loaded on match |

The project keeps an equivalent flat tree at `.claude/skills/`. This `skills/` tree is the
category-first mirror: it is what you read when you want to know *what the system can do*, and it is
where a mode that spans several engineering skills belongs.

## Using `ultra_mode`

```bash
# 1. scaffold a plan next to the brief it came from
python3 skills/system_skills/ultra_mode/scripts/ultra_init.py fleet-ops \
        --brief briefs/fleet.md --dir plan

# 2. fill the artifacts (the SKILL.md steps say what goes where)

# 3. refuse to write code until this is green
python3 skills/system_skills/ultra_mode/scripts/check_plan.py plan --strict

# 4. render the board the work is actually executed from
python3 skills/system_skills/ultra_mode/scripts/board.py plan
```

Try it on the worked example:

```bash
cd skills/system_skills/ultra_mode/examples/fleet-ops
python3 ../../scripts/check_plan.py plan --strict
python3 ../../scripts/board.py plan --check
```

If a brief has none of the default KPI classes (`distance`, `efficiency`, `fairness`,
`utilization`), declare its own in `manifest.json → required_kpi_classes`; the checker then enforces
those instead. The fleet example uses the defaults; the on-call fixture declares
`fairness, utilization, timeliness, cost` and has no distance KPI at all.

## Tests

The skill's rules are enforced by code, so the code is tested like product code.

```bash
skills/system_skills/ultra_mode/tests/run.sh                      # 60 tests, stdlib only
python3 -m unittest discover -s skills/system_skills/ultra_mode/tests -p 'test_*.py'
```

| Suite | What it holds down |
|---|---|
| `ExamplePlan` | the reference plan still passes strict, JSON counts, board current, output deterministic |
| `Scaffold` | 9 artifacts, brief hash pinned, idempotent, `--force` identity, refuses foreign dirs and missing briefs |
| `ActionPoints` | uphill edges, cycles, self-edges, duplicate ids, missing oracles/proofs/estimates, unknown deps |
| `Algorithms` | AP without a section, section pointing at a non-algorithm point, missing fields, thin fairness rule |
| `Integrations` | order vs dependencies, blocking prompt without a deferred phase, duplicate order, bad secret names |
| `Kpis` | required classes, unknown point refs, non-table sources, missing panels, empty catalogue |
| `Execution` | missing phase sections, placeholders and strict-only sections |
| `Inputs` | missing dir → 2, malformed JSON, missing manifest, brief drift, thin artifacts |
| `Board` | stale detection, partial plans, stdout purity, determinism |
| `CrashSafety` | 20 malformed-plan mutations must be reported, never raise (`check` and `board`) |
| `Generality` | a non-logistics plan is buildable; declared KPI classes replace the defaults |

The suite uses fixtures rather than mocks: `tests/fixtures/oncall-ops/` is a complete, independent
plan in a different domain. If the contract drifts, both plans break.

## Wiring it into the AI OS

Two small edits make a project treat this tree as first-class. Both are additive and safe to skip —
the scripts work from any cwd.

**1. Let the skill indexer see categorised skills.** `scripts/index.py :: build_skills()` currently
lists one level under each root, so `skills/system_skills/ultra_mode/` is invisible. Replace the
iteration with a depth-limited walk:

```python
def build_skills() -> str:
    rows = []
    for base in homes(".claude/skills", "skills"):
        for root, dirs, files in os.walk(base):
            depth = root[len(base):].count(os.sep)
            if depth > 2:
                dirs[:] = []
                continue
            if "SKILL.md" not in files:
                continue
            p = os.path.join(root, "SKILL.md")
            fm = frontmatter(p)
            where = "project" if base.startswith(ROOT) else "plugin"
            rows.append(f"- `{fm.get('name', os.path.basename(root))}` ({where}) — "
                        f"{fm.get('description', '')[:150]}")
    ...
```

**2. Route whole-product intents to it.** In `scripts/router.py`, add one hint ahead of the
per-domain ones:

```python
    (r"\b(build|design|ship|create)\b.{0,40}\b(app|application|platform|system|dashboard)\b",
     "ultra_mode"),
```

Then `bin/aios index --skills` and `bin/aios doctor` should list `ultra_mode` alongside the
engineering skills.

## Sibling skills referenced by `ultra_mode`

`ultra_mode` names three layer owners: `frontend_design`, `firebase-integration-rpc` and
`google-maps-platform`. They are **contracts**, not bundled implementations: if a sibling skill is
present, it owns its layer; if it is absent, the contract's fallback is what ships, and the plan says
so in `05-integrations.json`. That is deliberate — the plan must be buildable on the day a vendor key
does not exist.

## Adding a system skill

- Metadata is the routing layer: start the description with `Use when …` and name a negative case.
- `SKILL.md` ≤ 120 lines. Anything deterministic becomes a script in `scripts/`.
- End with `## Verify` naming a command that exits 0/1.
- No two skills share a trigger. Overlap is a routing bug, not a feature.
- Reference bundled files by path (`references/foo.md`, `${CLAUDE_SKILL_DIR}/scripts/foo.py`).

The project's fuller checklist lives in `docs/adding-a-skill.md` inside the AI OS tree.
