#!/usr/bin/env python3
"""Scaffold an ultra-mode plan directory from the skill's templates.

  ultra_init.py fleet-ops --brief briefs/fleet.md
  ultra_init.py fleet-ops --brief briefs/fleet.md --title "Fleet operations" --dir plan
  ultra_init.py fleet-ops --dir plan --force     # overwrite artifacts (destructive)

Idempotent by design: a second run fills missing artifacts and leaves edited ones alone,
so it is safe to call at the start of every session. Never deletes anything.
Exit codes: 0 scaffolded / already complete · 2 refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = os.path.join(SKILL_DIR, "templates")

# artifact -> template file
ARTIFACTS = {
    "manifest.json": "manifest.json",
    "01-brief.md": "brief.md",
    "02-domain.md": "domain.md",
    "03-action-points.json": "action-points.json",
    "04-algorithms.md": "algorithms.md",
    "05-integrations.json": "integrations.json",
    "06-data-realtime.md": "data-realtime.md",
    "07-kpis.json": "kpis.json",
    "08-execution.md": "execution.md",
}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "plan"


def sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def render(template: str, values: dict[str, str]) -> str:
    out = template
    for key, val in values.items():
        out = out.replace("{{" + key + "}}", val)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scaffold an ultra-mode plan directory.")
    parser.add_argument("slug", help="kebab-case plan slug, e.g. fleet-ops")
    parser.add_argument("--dir", default="plan", help="output directory (default: ./plan)")
    parser.add_argument("--title", default="", help="human title (default: derived from slug)")
    parser.add_argument("--brief", default="", help="brief file; its sha256 is pinned in the manifest")
    parser.add_argument("--force", action="store_true", help="overwrite existing artifacts")
    args = parser.parse_args(argv)

    slug = slugify(args.slug)
    if slug != args.slug:
        print(f"note: slug normalised to '{slug}'")

    root = os.path.abspath(args.dir)
    if os.path.exists(root) and not os.path.isdir(root):
        print(f"refused: {root} exists and is not a directory", file=sys.stderr)
        return 2
    manifest_path = os.path.join(root, "manifest.json")
    exists = os.path.isdir(root)
    existing_manifest = None
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, encoding="utf-8") as fh:
                existing_manifest = json.load(fh)
        except (OSError, json.JSONDecodeError):
            existing_manifest = None
    if not isinstance(existing_manifest, dict):
        existing_manifest = None  # a corrupt or foreign manifest must not crash the scaffold
    if exists and existing_manifest is None and os.listdir(root) and not args.force:
        print(f"refused: {root} exists and is not an ultra-mode plan (use --force)", file=sys.stderr)
        return 2

    digest = "UNSET"
    if args.brief:
        if not os.path.isfile(args.brief):
            print(f"refused: brief not found: {args.brief}", file=sys.stderr)
            return 2
        digest = sha256(args.brief)
    elif existing_manifest:
        digest = str(existing_manifest.get("brief_sha256", "UNSET"))

    title = args.title or slug.replace("-", " ").title()
    values = {
        "slug": slug,
        "title": title,
        "date": time.strftime("%Y-%m-%d", time.gmtime()),
        "brief_path": args.brief or "(not provided)",
        "brief_sha256": digest,
        "skill_version": "1.0.0",
    }

    os.makedirs(root, exist_ok=True)
    created, kept = [], []
    for name, template_name in ARTIFACTS.items():
        target = os.path.join(root, name)
        template_path = os.path.join(TEMPLATES, template_name)
        if os.path.exists(target) and not args.force:
            kept.append(name)
            continue
        if not os.path.exists(template_path):
            print(f"refused: missing template {template_path}", file=sys.stderr)
            return 2
        with open(template_path, encoding="utf-8") as fh:
            body = render(fh.read(), values)
        if name == "manifest.json":
            manifest = {
                "slug": values["slug"],
                "title": values["title"],
                "mode": "ultra",
                "version": 1,
                "created": values["date"],
                "brief_sha256": values["brief_sha256"],
                "brief_path": values["brief_path"],
                "skill": "ultra_mode",
                "skill_version": values["skill_version"],
            }
            if existing_manifest:
                manifest["created"] = existing_manifest.get("created", values["date"])
                manifest["version"] = int(existing_manifest.get("version", 1))
            body = json.dumps(manifest, indent=2) + "\n"
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(body)
        created.append(name)

    print(f"ultra_mode · {slug} · {os.path.relpath(root)}")
    if created:
        print(f"  created  {len(created)}: " + ", ".join(created))
    if kept:
        print(f"  kept     {len(kept)}: " + ", ".join(kept))
    print("  next: fill 01-brief.md and 02-domain.md, then")
    print(f"        python3 {os.path.join(SKILL_DIR, 'scripts', 'check_plan.py')} {args.dir} --strict")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
