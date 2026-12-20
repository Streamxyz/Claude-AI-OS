#!/usr/bin/env python3
"""Shared fixtures for the ultra_mode test suite.

Every test starts from the validated example plan and mutates exactly one thing, so a
failure names one rule rather than a pile of them. Stdlib only: the suite must run
wherever the skill runs, with no network and no vendor key.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SKILL = TESTS.parent
SCRIPTS = SKILL / "scripts"
EXAMPLE = SKILL / "examples" / "fleet-ops"
EXAMPLE_PLAN = EXAMPLE / "plan"
EXAMPLE_BRIEF = EXAMPLE / "brief.md"

CHECK = SCRIPTS / "check_plan.py"
BOARD = SCRIPTS / "board.py"
INIT = SCRIPTS / "ultra_init.py"

CODE = re.compile(r"^(?:ERROR|WARN)\s+([A-Z]\d{3})\b", re.M)


def run(script: Path, *args, cwd=None) -> subprocess.CompletedProcess:
    """Run a skill script with the current interpreter and capture everything."""
    return subprocess.run(
        [sys.executable, str(script), *map(str, args)],
        cwd=cwd, capture_output=True, text=True, timeout=120,
    )


def codes(proc: subprocess.CompletedProcess) -> list[str]:
    """Finding codes from human output, in order."""
    return CODE.findall(proc.stdout or "")


def check(plan: Path, *extra, cwd=None) -> subprocess.CompletedProcess:
    return run(CHECK, plan, *extra, cwd=cwd)


class PlanCase:
    """Context manager giving a disposable copy of the example plan."""

    def __init__(self, brief: bool = True):
        self.brief = brief

    def __enter__(self) -> "PlanFixture":
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        plan = root / "plan"
        shutil.copytree(EXAMPLE_PLAN, plan)
        brief = None
        if self.brief:
            brief = root / "brief.md"
            shutil.copy2(EXAMPLE_BRIEF, brief)
        return PlanFixture(root, plan, brief)

    def __exit__(self, *exc) -> None:
        self._tmp.cleanup()


class PlanFixture:
    def __init__(self, root: Path, plan: Path, brief):
        self.root = root
        self.plan = plan
        self.brief = brief

    # -- json artifacts -----------------------------------------------------
    def _load(self, name: str):
        with open(self.plan / name, encoding="utf-8") as fh:
            return json.load(fh)

    def _save(self, name: str, obj) -> None:
        with open(self.plan / name, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, indent=2)

    def load(self, name: str):
        return self._load(name)

    def save(self, name: str, obj) -> None:
        self._save(name, obj)

    def aps(self):
        return self._load("03-action-points.json")

    def save_aps(self, aps) -> None:
        self._save("03-action-points.json", aps)

    def ap(self, aid: str) -> dict:
        return next(a for a in self.aps() if a["id"] == aid)

    def edit_ap(self, aid: str, **fields) -> None:
        aps = self.aps()
        for ap in aps:
            if ap["id"] == aid:
                for key, value in fields.items():
                    if value is None:
                        ap.pop(key, None)
                    else:
                        ap[key] = value
        self.save_aps(aps)

    def ints(self):
        return self._load("05-integrations.json")

    def save_ints(self, items) -> None:
        self._save("05-integrations.json", items)

    def kpis(self):
        return self._load("07-kpis.json")

    def save_kpis(self, items) -> None:
        self._save("07-kpis.json", items)

    def text(self, name: str) -> str:
        return (self.plan / name).read_text(encoding="utf-8")

    def write(self, name: str, body: str) -> None:
        (self.plan / name).write_text(body, encoding="utf-8")

    def replace(self, name: str, old: str, new: str) -> None:
        body = self.text(name)
        assert old in body, f"fixture drift: {old!r} not in {name}"
        self.write(name, body.replace(old, new))

    def drop_section(self, name: str, heading_prefix: str) -> None:
        """Remove a markdown section and everything up to the next same-level heading."""
        body = self.text(name)
        lines = body.splitlines()
        out, skipping, level = [], False, None
        for line in lines:
            if line.startswith(heading_prefix):
                skipping = True
                level = len(line) - len(line.lstrip("#"))
                continue
            if skipping and re.match(rf"^#{{1,{level}}}\s", line):
                skipping = False
            if not skipping:
                out.append(line)
        self.write(name, "\n".join(out) + "\n")

    def board_file(self) -> Path:
        return self.plan / "BOARD.md"

    def regenerate_board(self) -> None:
        proc = run(BOARD, self.plan)
        assert proc.returncode == 0, proc.stderr
