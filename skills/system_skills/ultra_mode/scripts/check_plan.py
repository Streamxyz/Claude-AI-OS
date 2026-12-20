#!/usr/bin/env python3
"""Validate an ultra-mode plan directory *before* any code is written.

  check_plan.py plan                 # human summary, exit 0 = buildable
  check_plan.py plan --json          # machine findings for hooks and CI
  check_plan.py plan --strict        # delivery hygiene: owners, evidence, states
  check_plan.py plan --brief b.md    # also verify the manifest's brief hash

The plan contract is documented in references/priority-ladder.md and
references/integration-contract.md. This script enforces it and nothing else:
stdlib only, deterministic, no network, safe to run on every edit.

Exit codes: 0 valid · 1 findings at ERROR · 2 unusable input (no plan dir).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

PRIORITIES = ("P0", "P1", "P2", "P3")
RANK = {p: i for i, p in enumerate(PRIORITIES)}
KINDS = {
    "algorithm", "data", "api", "realtime", "ui", "integration",
    "analytics", "security", "ops", "test", "docs",
}
RISKS = {"low", "medium", "high"}
KPI_CLASSES = {
    "distance", "efficiency", "fairness", "utilization",
    "cost", "timeliness", "safety", "emissions", "reliability",
}
DEFAULT_REQUIRED_CLASSES = ("distance", "efficiency", "fairness", "utilization")
ALG_FIELDS = (
    "ap", "problem", "inputs", "constraints", "objective",
    "fairness", "complexity", "oracle", "fallback",
)
KPI_FORMULA = re.compile(r"[()/*+]|sum\(|count\(|avg\(|p95|percentile|ratio|gini|mean\(", re.I)
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")
AP_ID = re.compile(r"^AP-\d{3}$")
ALG_ID = re.compile(r"^ALG-\d{3}$")
INT_ID = re.compile(r"^INT-\d{3}$")
KPI_ID = re.compile(r"^KPI-\d{3}$")
SOURCE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){0,2}$")
PLACEHOLDER = re.compile(r"\b(TBD|TODO|FIXME|lorem ipsum|XXX)\b|<fill:", re.I)

ARTIFACTS = (
    ("manifest.json", 40),
    ("01-brief.md", 300),
    ("02-domain.md", 300),
    ("03-action-points.json", 0),
    ("04-algorithms.md", 200),
    ("05-integrations.json", 0),
    ("06-data-realtime.md", 300),
    ("07-kpis.json", 0),
    ("08-execution.md", 200),
)


class Report:
    def __init__(self) -> None:
        self.findings: list[dict] = []

    def add(self, level: str, code: str, where: str, message: str) -> None:
        self.findings.append({"level": level, "code": code, "where": where,
                              "message": message})

    def error(self, code: str, where: str, message: str) -> None:
        self.add("ERROR", code, where, message)

    def warn(self, code: str, where: str, message: str) -> None:
        self.add("WARN", code, where, message)

    @property
    def errors(self) -> list[dict]:
        return [f for f in self.findings if f["level"] == "ERROR"]

    @property
    def warnings(self) -> list[dict]:
        return [f for f in self.findings if f["level"] == "WARN"]


# --------------------------------------------------------------------------- io
def as_list(value) -> list:
    """Artifacts are hand-edited; a wrong type must become a finding, never a traceback."""
    return value if isinstance(value, list) else []


def as_hours(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def read_json(path: str, rel: str, rep: Report):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        rep.error("J001", rel, f"not valid JSON: {exc}")
        return None


def find_cycles(edges: dict[str, list[str]]) -> list[list[str]]:
    colour = {n: 0 for n in edges}
    stack: list[str] = []
    cycles: list[list[str]] = []

    def dfs(n: str) -> None:
        colour[n] = 1
        stack.append(n)
        for dep in edges.get(n, []):
            if dep not in colour:
                continue
            if colour[dep] == 1:
                cycles.append(stack[stack.index(dep):] + [dep])
            elif colour[dep] == 0:
                dfs(dep)
        stack.pop()
        colour[n] = 2

    for node in edges:
        if colour[node] == 0:
            dfs(node)
    seen, out = set(), []
    for cyc in cycles:
        key = frozenset(cyc)
        if key not in seen:
            seen.add(key)
            out.append(cyc)
    return out


# ------------------------------------------------------------------- manifest
def check_manifest(obj, rep: Report) -> str:
    rel = "manifest.json"
    if obj is None:
        rep.error("M001", rel, "missing — the plan has no identity")
        return ""
    if not isinstance(obj, dict):
        rep.error("M001", rel, "root must be an object")
        return ""
    for field in ("slug", "title", "mode", "version", "created", "brief_sha256"):
        if field not in obj or obj[field] in ("", None):
            rep.error("M002", rel, f"missing field '{field}'")
    if not SLUG.match(str(obj.get("slug", ""))):
        rep.error("M003", rel, "slug must be kebab-case, 2–49 chars")
    if obj.get("mode") != "ultra":
        rep.error("M003", rel, "mode must be 'ultra'")
    declared = obj.get("required_kpi_classes")
    if declared is not None:
        if not isinstance(declared, list) or not declared:
            rep.error("M007", rel, "required_kpi_classes must be a non-empty list")
        else:
            for klass in declared:
                if klass not in KPI_CLASSES:
                    rep.error("M007", rel, f"required_kpi_classes: '{klass}' is not a KPI class")
    digest = str(obj.get("brief_sha256", ""))
    if digest == "UNSET":
        rep.warn("M005", rel, "brief_sha256 is UNSET — pass --brief to ultra_init.py")
    elif not re.fullmatch(r"[0-9a-f]{64}", digest):
        rep.error("M004", rel, "brief_sha256 must be 64 hex chars or 'UNSET'")
    return str(obj.get("slug", ""))


# --------------------------------------------------------------- action points
def check_action_points(aps, rep: Report) -> dict:
    rel = "03-action-points.json"
    info = {"count": 0, "by_priority": {p: 0 for p in PRIORITIES},
            "by_kind": {}, "ids": {}, "algorithm_ids": []}
    if aps is None:
        return info
    if not isinstance(aps, list):
        rep.error("A001", rel, "root must be a list of action points")
        return info
    if len(aps) < 15:
        rep.warn("A002", rel, f"only {len(aps)} points — 15–40 is the useful range")
    if len(aps) > 40:
        rep.warn("A002", rel, f"{len(aps)} points — split the plan or merge points")

    for i, ap in enumerate(aps):
        where = f"{rel}[{i}]"
        if not isinstance(ap, dict):
            rep.error("A003", where, "point must be an object")
            continue
        aid = str(ap.get("id", ""))
        if not AP_ID.match(aid):
            rep.error("A003", where, f"id '{aid}' must match AP-000")
        if aid in info["ids"]:
            rep.error("A004", where, f"duplicate id {aid}")
        prio = str(ap.get("priority", ""))
        if prio not in RANK:
            rep.error("A005", where, f"{aid}: priority '{prio}' not in P0–P3")
            continue
        kind = str(ap.get("kind", ""))
        if kind not in KINDS:
            rep.error("A005", where, f"{aid}: kind '{kind}' unknown")
        if not str(ap.get("domain", "")).strip():
            rep.error("A006", where, f"{aid}: domain is required")
        if len(str(ap.get("title", "")).strip()) < 8:
            rep.error("A006", where, f"{aid}: title too short to be actionable")
        if ap.get("risk") not in RISKS:
            rep.error("A006", where, f"{aid}: risk must be low|medium|high")
        if not str(ap.get("owner", "")).strip():
            rep.error("A007", where, f"{aid}: owner is required (one agent or person)")
        est = ap.get("estimate_h")
        if not isinstance(est, (int, float)) or not 0 < est <= 16:
            rep.error("A007", where, f"{aid}: estimate_h must be 0 < h <= 16")
        deps = ap.get("depends_on", [])
        if not isinstance(deps, list):
            rep.error("A008", where, f"{aid}: depends_on must be a list")
            deps = []
        ap["depends_on"] = deps
        for dep in deps:
            if not AP_ID.match(str(dep)):
                rep.error("A008", where, f"{aid}: dependency '{dep}' is not an AP id")
        proof = str(ap.get("proof", "")).strip()
        if len(proof) < 8:
            rep.error("A009", where, f"{aid}: proof must be a runnable command")
        if prio == "P0" and len(str(ap.get("oracle", "")).strip()) < 12:
            rep.error("A010", where, f"{aid}: P0 needs an oracle a fake cannot satisfy")
        if prio in ("P0", "P1") and len(str(ap.get("rollback", "")).strip()) < 3:
            rep.error("A010", where, f"{aid}: {prio} needs a rollback")
        scope = ap.get("scope", [])
        if kind != "docs" and (not isinstance(scope, list) or not scope):
            rep.error("A011", where, f"{aid}: scope must list the files it may touch")
        if PLACEHOLDER.search(str(ap.get("title", ""))):
            rep.warn("A012", where, f"{aid}: placeholder text in title")

        info["count"] += 1
        info["by_priority"][prio] += 1
        info["by_kind"][kind] = info["by_kind"].get(kind, 0) + 1
        info["ids"][aid] = ap
        if kind == "algorithm":
            info["algorithm_ids"].append(aid)

    # referential integrity, cycles, downhill rule
    edges = {}
    for aid, ap in info["ids"].items():
        deps = [str(d) for d in ap["depends_on"] if str(d) in info["ids"]]
        edges[aid] = deps
        for dep in ap["depends_on"]:
            if str(dep) not in info["ids"]:
                rep.error("A013", rel, f"{aid}: depends on unknown point {dep}")
    for cyc in find_cycles(edges):
        rep.error("A014", rel, "dependency cycle: " + " -> ".join(cyc))
    for aid, deps in edges.items():
        for dep in deps:
            rp = RANK[info["ids"][dep]["priority"]]
            ra = RANK[info["ids"][aid]["priority"]]
            if rp > ra:
                rep.error(
                    "A015", rel,
                    f"{aid} ({info['ids'][aid]['priority']}) depends on {dep} "
                    f"({info['ids'][dep]['priority']}) — lower the interface's rung, "
                    "not the implementation's (see references/priority-ladder.md)",
                )

    if not info["by_priority"]["P0"]:
        rep.error("A016", rel, "no P0 point — the plan has no correctness core")
    if "algorithm" not in info["by_kind"]:
        rep.error("A017", rel, "no algorithm point — screens would render unproven numbers")
    elif not any(info["ids"][a]["priority"] == "P0" for a in info["algorithm_ids"]):
        rep.error("A017", rel, "no algorithm point at P0 — algorithms run before UI")
    for needed in ("realtime", "analytics"):
        if needed not in info["by_kind"]:
            rep.warn("A018", rel, f"no '{needed}' point — the brief may demand it")
    for prio in PRIORITIES:
        if not info["by_priority"][prio]:
            rep.warn("A019", rel, f"no {prio} point — the ladder is incomplete")
    return info


# -------------------------------------------------------------------- algorithms
def parse_algorithms(text: str) -> list[dict]:
    algos, cur, fence = [], None, False
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        m = re.match(r"^##\s+(ALG-\d{3})\b[\s—:–-]*(.*)$", line)
        if m:
            cur = {"id": m.group(1), "name": m.group(2).strip(), "fields": {}}
            algos.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^-\s+([a-z][a-z_]*):\s*(.*)$", line)
        if m:
            cur["fields"][m.group(1)] = m.group(2).strip()
    return algos


def check_algorithms(text: str, ap_info: dict, rep: Report) -> int:
    rel = "04-algorithms.md"
    algos = parse_algorithms(text)
    if not algos:
        rep.error("G001", rel, "no '## ALG-000 — name' sections found")
        return 0
    seen_ids, covered = set(), []
    for alg in algos:
        where = f"{rel} {alg['id']}"
        if not ALG_ID.match(alg["id"]):
            rep.error("G002", where, "id must match ALG-000")
        if alg["id"] in seen_ids:
            rep.error("G002", where, "duplicate algorithm id")
        seen_ids.add(alg["id"])
        if len(alg["name"]) < 4:
            rep.error("G002", where, "section needs a name after the id")
        missing = [f for f in ALG_FIELDS if not alg["fields"].get(f)]
        if missing:
            rep.error("G003", where, "missing fields: " + ", ".join(missing))
        if len(alg["fields"].get("oracle", "")) < 12:
            rep.error("G004", where, "oracle too thin — name the property a fake cannot satisfy")
        if len(alg["fields"].get("fairness", "")) < 8:
            rep.error("G004", where, "fairness rule required (write 'n/a — <reason>' if truly none)")
        if len(alg["fields"].get("constraints", "")) < 8:
            rep.error("G004", where, "constraints must list the hard limits")
        for ap_ref in re.findall(r"AP-\d{3}", alg["fields"].get("ap", "")):
            covered.append(ap_ref)
            ap = ap_info["ids"].get(ap_ref)
            if ap is None:
                rep.error("G005", where, f"references unknown point {ap_ref}")
            elif ap.get("kind") != "algorithm":
                rep.error("G005", where, f"{ap_ref} is kind '{ap.get('kind')}', not algorithm")
    for aid in ap_info["algorithm_ids"]:
        if aid not in covered:
            rep.error("G006", rel, f"{aid} is an algorithm point with no ALG section")
    return len(algos)


# ------------------------------------------------------------------ integrations
def check_integrations(items, rep: Report) -> int:
    rel = "05-integrations.json"
    if items is None:
        return 0
    if not isinstance(items, list):
        rep.error("I001", rel, "root must be a list of integrations")
        return 0
    ids, orders = {}, {}
    for i, it in enumerate(items):
        where = f"{rel}[{i}]"
        if not isinstance(it, dict):
            rep.error("I001", where, "integration must be an object")
            continue
        iid = str(it.get("id", ""))
        if not INT_ID.match(iid):
            rep.error("I001", where, f"id '{iid}' must match INT-000")
        if iid in ids:
            rep.error("I002", where, f"duplicate id {iid}")
        ids[iid] = it
        for field in ("name", "skill", "owns"):
            if not str(it.get(field, "")).strip():
                rep.error("I003", where, f"{iid}: '{field}' is required")
        order = it.get("order")
        if not isinstance(order, int) or order < 1:
            rep.error("I004", where, f"{iid}: order must be an integer >= 1")
        elif order in orders:
            rep.error("I004", where, f"{iid}: order {order} already used by {orders[order]}")
        else:
            orders[order] = iid
        if len(str(it.get("fallback", "")).strip()) < 4:
            rep.error("I005", where, f"{iid}: every integration needs a fallback")
        if len(str(it.get("failure_mode", "")).strip()) < 4:
            rep.error("I006", where, f"{iid}: failure_mode is required")
        blocking = it.get("blocking_prompt")
        if not isinstance(blocking, bool):
            rep.error("I007", where, f"{iid}: blocking_prompt must be true or false")
        elif blocking and len(str(it.get("deferred_until") or "").strip()) < 4:
            rep.error("I007", where,
                      f"{iid}: blocking_prompt true needs deferred_until (a plan phase)")
        elif not blocking and it.get("deferred_until"):
            rep.warn("I007", where, f"{iid}: deferred_until set but not blocking")
        secrets = it.get("secrets", [])
        if not isinstance(secrets, list):
            rep.error("I008", where, f"{iid}: secrets must be a list of env names")
            secrets = []
        it["secrets"] = secrets
        for name in secrets:
            if not ENV_NAME.match(str(name)):
                rep.error("I008", where, f"{iid}: '{name}' is not an ENV_VAR name")
        if blocking and not secrets:
            rep.warn("I008", where, f"{iid}: blocks for input but declares no secret")
        deps = it.get("depends_on", [])
        if not isinstance(deps, list):
            rep.error("I009", where, f"{iid}: depends_on must be a list")
            deps = []
        it["depends_on"] = deps
    for iid, it in ids.items():
        for dep in it["depends_on"]:
            other = ids.get(str(dep))
            if other is None:
                rep.error("I009", rel, f"{iid}: depends on unknown integration {dep}")
            elif isinstance(other.get("order"), int) and isinstance(it.get("order"), int):
                if other["order"] >= it["order"]:
                    rep.error("I010", rel,
                              f"{iid} (order {it['order']}) depends on {dep} "
                              f"(order {other['order']}) — order must follow dependencies")
    edges = {i: [str(d) for d in it["depends_on"]] for i, it in ids.items()}
    for cyc in find_cycles(edges):
        rep.error("I011", rel, "integration dependency cycle: " + " -> ".join(cyc))
    if not ids:
        rep.warn("I012", rel, "no integrations declared — every product has a datastore")
    return len(ids)


# ------------------------------------------------------------------------- kpis
def check_kpis(items, ap_info: dict, required_classes, rep: Report) -> int:
    rel = "07-kpis.json"
    if items is None:
        return 0
    if not isinstance(items, list):
        rep.error("K001", rel, "root must be a list of KPIs")
        return 0
    ids, classes, names = set(), set(), set()
    for i, kpi in enumerate(items):
        where = f"{rel}[{i}]"
        if not isinstance(kpi, dict):
            rep.error("K001", where, "KPI must be an object")
            continue
        kid = str(kpi.get("id", ""))
        if not KPI_ID.match(kid):
            rep.error("K001", where, f"id '{kid}' must match KPI-000")
        if kid in ids:
            rep.error("K002", where, f"duplicate id {kid}")
        ids.add(kid)
        name = str(kpi.get("name", "")).strip()
        if len(name) < 3:
            rep.error("K002", where, f"{kid}: name is required")
        elif name.lower() in names:
            rep.warn("K002", where, f"{kid}: duplicate KPI name '{name}'")
        names.add(name.lower())
        klass = str(kpi.get("class", ""))
        if klass not in KPI_CLASSES:
            rep.error("K003", where, f"{kid}: class '{klass}' not in {sorted(KPI_CLASSES)}")
        classes.add(klass)
        formula = str(kpi.get("formula", ""))
        if len(formula) < 5:
            rep.error("K004", where, f"{kid}: formula is required — a KPI without one is a vibe")
        elif not KPI_FORMULA.search(formula):
            rep.warn("K004", where, f"{kid}: formula '{formula}' has no operator or aggregate")
        if not str(kpi.get("unit", "")).strip():
            rep.error("K004", where, f"{kid}: unit is required")
        source = str(kpi.get("source", ""))
        if not SOURCE.match(source):
            rep.error("K005", where, f"{kid}: source must be a table name, got '{source}'")
        if not str(kpi.get("refresh", "")).strip():
            rep.error("K005", where, f"{kid}: refresh cadence is required")
        panels = kpi.get("panels", [])
        if not isinstance(panels, list) or not panels:
            rep.error("K006", where, f"{kid}: at least one panel must consume it")
            panels = as_list(panels)
        kpi["panels"] = panels
        deps = kpi.get("depends_on_aps", [])
        if not isinstance(deps, list):
            rep.error("K007", where, f"{kid}: depends_on_aps must be a list")
            deps = []
        kpi["depends_on_aps"] = deps
        for aid in deps:
            if str(aid) not in ap_info["ids"]:
                rep.error("K007", where, f"{kid}: depends on unknown point {aid}")
    for klass in required_classes:
        if klass not in classes:
            rep.error("K008", rel,
                      f"no '{klass}' KPI — the brief's totals cannot be proven without it")
    if not items:
        rep.error("K009", rel, "no KPIs — the dashboard would invent its numbers")
    return len(items)


# --------------------------------------------------------------------- narrative
def check_execution(text: str, ap_info: dict, rep: Report) -> None:
    rel = "08-execution.md"
    for prio in PRIORITIES:
        if ap_info["by_priority"].get(prio) and not re.search(
            rf"(?im)^#{{1,4}}[^\n]*\b{prio}\b", text
        ):
            rep.error("E001", rel, f"{prio} has points but no '{prio}' phase section")


def check_strict(docs: dict, ap_info: dict, kpis, ints, manifest, rep: Report) -> None:
    brief = docs.get("01-brief.md", "")
    domain = docs.get("02-domain.md", "")
    data = docs.get("06-data-realtime.md", "")
    execution = docs.get("08-execution.md", "")

    for heading, text, rel in (
        ("assumptions", brief, "01-brief.md"),
        ("non-goals", brief, "01-brief.md"),
        ("invariant", domain, "02-domain.md"),
        ("tenancy|tenant", domain, "02-domain.md"),
        ("latency budget", data, "06-data-realtime.md"),
        ("retention", data, "06-data-realtime.md"),
        ("rollback", execution, "08-execution.md"),
        ("risk", execution, "08-execution.md"),
    ):
        if not re.search(rf"(?im)^#{{1,6}}[^\n]*({heading})", text):
            rep.error("S001", rel, f"strict: missing a section matching /{heading}/")

    for aid, ap in ap_info["ids"].items():
        for field in ("owner", "estimate_h"):
            if ap.get(field) in ("", None):
                rep.error("S002", "03-action-points.json", f"strict: {aid} needs {field}")
    if isinstance(kpis, list):
        for kpi in kpis:
            if isinstance(kpi, dict) and len(as_list(kpi.get("panels"))) < 1:
                rep.error("S003", "07-kpis.json",
                          f"strict: {kpi.get('id')} has no consuming panel")
    if isinstance(ints, list):
        for it in ints:
            if isinstance(it, dict) and not str(it.get("failure_mode", "")).strip():
                rep.error("S004", "05-integrations.json",
                          f"strict: {it.get('id')} has no failure_mode")
    if isinstance(manifest, dict) and str(manifest.get("brief_sha256")) == "UNSET":
        rep.error("S005", "manifest.json", "strict: brief hash must be real (pass --brief)")
    for rel, text in docs.items():
        m = PLACEHOLDER.search(text)
        if m:
            line = text[: m.start()].count("\n") + 1
            rep.error("S006", rel, f"strict: placeholder '{m.group(0)}' at line {line}")


# ------------------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate an ultra-mode plan directory.")
    parser.add_argument("plan_dir", help="directory holding manifest.json and the plan artifacts")
    parser.add_argument("--strict", action="store_true", help="delivery-hygiene checks")
    parser.add_argument("--json", action="store_true", help="machine-readable findings")
    parser.add_argument("--brief", help="brief file to verify against manifest.brief_sha256")
    parser.add_argument("--require-classes", default=None,
                        help="comma-separated KPI classes that must exist "
                             "(default: manifest required_kpi_classes, else "
                             + ",".join(DEFAULT_REQUIRED_CLASSES) + ")")
    parser.add_argument("--max-findings", type=int, default=40)
    args = parser.parse_args(argv)

    root = os.path.abspath(args.plan_dir)
    if not os.path.isdir(root):
        print(f"not a plan directory: {root}", file=sys.stderr)
        return 2

    rep = Report()
    docs: dict[str, str] = {}

    present = 0
    for name, min_chars in ARTIFACTS:
        path = os.path.join(root, name)
        if not os.path.exists(path):
            rep.error("F001", name, "missing artifact (run ultra_init.py)")
            continue
        present += 1
        if name.endswith(".md"):
            text = read_text(path)
            docs[name] = text
            if len(text.strip()) < min_chars:
                rep.error("F002", name, f"too thin ({len(text.strip())} chars) to be buildable")

    manifest = read_json(os.path.join(root, "manifest.json"), "manifest.json", rep)
    slug = check_manifest(manifest, rep)

    if args.brief and isinstance(manifest, dict):
        try:
            with open(args.brief, "rb") as fh:
                digest = hashlib.sha256(fh.read()).hexdigest()
        except OSError as exc:
            rep.error("M006", "manifest.json", f"cannot read brief: {exc}")
        else:
            if str(manifest.get("brief_sha256")) != digest:
                rep.error("M006", "manifest.json",
                          "brief hash does not match manifest — intake drifted, re-run --force")

    aps = read_json(os.path.join(root, "03-action-points.json"), "03-action-points.json", rep)
    ap_info = check_action_points(aps, rep)
    n_alg = check_algorithms(docs.get("04-algorithms.md", ""), ap_info, rep)
    ints = read_json(os.path.join(root, "05-integrations.json"), "05-integrations.json", rep)
    n_int = check_integrations(ints, rep)
    kpis = read_json(os.path.join(root, "07-kpis.json"), "07-kpis.json", rep)
    if args.require_classes:
        required = tuple(c.strip() for c in args.require_classes.split(",") if c.strip())
    elif isinstance(manifest, dict) and isinstance(manifest.get("required_kpi_classes"), list):
        required = tuple(str(c).strip() for c in manifest["required_kpi_classes"])
    else:
        required = DEFAULT_REQUIRED_CLASSES
    n_kpi = check_kpis(kpis, ap_info, required, rep)
    check_execution(docs.get("08-execution.md", ""), ap_info, rep)
    if args.strict:
        check_strict(docs, ap_info, kpis, ints, manifest, rep)

    ok = not rep.errors
    summary = {
        "plan": root,
        "slug": slug,
        "ok": ok,
        "artifacts": f"{present}/{len(ARTIFACTS)}",
        "action_points": ap_info["count"],
        "by_priority": ap_info["by_priority"],
        "algorithms": n_alg,
        "integrations": n_int,
        "kpis": n_kpi,
        "errors": rep.errors,
        "warnings": rep.warnings,
    }

    if args.json:
        print(json.dumps(summary, indent=2))
        return 0 if ok else 1

    print(f"ultra_mode · {slug or 'unidentified plan'} · {os.path.relpath(root)}")
    print(f"  artifacts    {present}/{len(ARTIFACTS)}")
    if ap_info["count"]:
        breakdown = " · ".join(
            f"{p} {ap_info['by_priority'][p]}" for p in PRIORITIES if ap_info["by_priority"][p]
        )
        print(f"  action pts   {ap_info['count']}  ({breakdown})")
    print(f"  algorithms   {n_alg} · integrations {n_int} · kpis {n_kpi}")
    print(f"  findings     {len(rep.errors)} error · {len(rep.warnings)} warning")

    shown = 0
    for finding in rep.findings:
        if shown >= args.max_findings:
            break
        print(f"{finding['level']:<5} {finding['code']:<5} {finding['where']:<22} "
              f"{finding['message']}")
        shown += 1
    hidden = len(rep.findings) - shown
    if hidden > 0:
        print(f"… {hidden} more findings omitted (--max-findings)")

    print("BUILDABLE — proceed to execution" if ok else "NOT BUILDABLE — fix errors first")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
