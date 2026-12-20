#!/usr/bin/env python3
"""Regression suite for the ultra_mode scripts and the example plan.

  python3 -m unittest discover -s skills/system_skills/ultra_mode/tests -v
  skills/system_skills/ultra_mode/tests/run.sh

Coverage: the example passes strict; the scaffold is idempotent and refuses unsafe targets;
the validator rejects every priority, dependency, algorithm, integration, KPI, execution
and strict-hygiene violation with its own code; the board detects drift and never crashes
on a partial plan. No network, no vendor key, no third-party dependency.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import helpers as H  # noqa: E402


class ExamplePlan(unittest.TestCase):
    """The reference implementation must stay buildable, or every downstream plan is suspect."""

    def test_example_passes_strict_with_brief_hash(self):
        proc = H.check(H.EXAMPLE_PLAN, "--strict", "--brief", H.EXAMPLE_BRIEF)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(H.codes(proc), [])
        self.assertIn("BUILDABLE", proc.stdout)

    def test_example_board_is_current(self):
        proc = H.run(H.BOARD, H.EXAMPLE_PLAN, "--check")
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_example_json_summary(self):
        proc = H.check(H.EXAMPLE_PLAN, "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["artifacts"], "9/9")
        self.assertEqual(data["action_points"], 35)
        self.assertEqual(data["by_priority"], {"P0": 15, "P1": 8, "P2": 7, "P3": 5})
        self.assertEqual(data["algorithms"], 9)
        self.assertEqual(data["integrations"], 4)
        self.assertEqual(data["kpis"], 18)

    def test_example_without_strict_still_passes(self):
        proc = H.check(H.EXAMPLE_PLAN)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(H.codes(proc), [])

    def test_board_names_the_critical_path(self):
        proc = H.run(H.BOARD, H.EXAMPLE_PLAN, "--stdout")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        path_line = next(l for l in proc.stdout.splitlines() if l.startswith("`AP-001`"))
        self.assertIn("`AP-035`", path_line)

    def test_check_output_is_deterministic(self):
        first = H.check(H.EXAMPLE_PLAN, "--strict").stdout
        second = H.check(H.EXAMPLE_PLAN, "--strict").stdout
        self.assertEqual(first, second)

    def test_board_output_is_deterministic(self):
        first = H.run(H.BOARD, H.EXAMPLE_PLAN, "--stdout").stdout
        second = H.run(H.BOARD, H.EXAMPLE_PLAN, "--stdout").stdout
        self.assertEqual(first, second)


class Scaffold(unittest.TestCase):
    def test_init_creates_all_artifacts_and_pins_the_brief(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brief = root / "the brief.md"  # spaces on purpose
            brief.write_text("# Brief\n\nRotating shifts, carpools, GPS.\n", encoding="utf-8")
            proc = H.run(H.INIT, "fleet-ops", "--brief", brief, "--dir", root / "plan")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            plan = root / "plan"
            names = sorted(p.name for p in plan.iterdir())
            self.assertEqual(len(names), 9, names)
            manifest = json.loads((plan / "manifest.json").read_text())
            self.assertEqual(manifest["slug"], "fleet-ops")
            self.assertEqual(manifest["mode"], "ultra")
            self.assertEqual(manifest["brief_sha256"],
                             hashlib.sha256(brief.read_bytes()).hexdigest())
            self.assertEqual(manifest["brief_path"], str(brief))

    def test_init_is_idempotent_and_never_clobbers_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brief = root / "brief.md"
            brief.write_text("# Brief\n\nSome intent.\n", encoding="utf-8")
            self.assertEqual(H.run(H.INIT, "x", "--brief", brief, "--dir", root / "plan").returncode, 0)
            edited = "# Brief — my own words\n\nDo not overwrite this.\n"
            (root / "plan" / "01-brief.md").write_text(edited, encoding="utf-8")
            proc = H.run(H.INIT, "x", "--brief", brief, "--dir", root / "plan")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual((root / "plan" / "01-brief.md").read_text(encoding="utf-8"), edited)
            self.assertIn("kept", proc.stdout)

    def test_init_force_keeps_identity_and_bumps_nothing_it_should_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brief = root / "brief.md"
            brief.write_text("# Brief\n\nSome intent.\n", encoding="utf-8")
            plan = root / "plan"
            self.assertEqual(H.run(H.INIT, "x", "--brief", brief, "--dir", plan).returncode, 0)
            manifest = json.loads((plan / "manifest.json").read_text())
            manifest["version"] = 3
            manifest["created"] = "2020-01-01"
            (plan / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            self.assertEqual(
                H.run(H.INIT, "x", "--brief", brief, "--dir", plan, "--force").returncode, 0)
            after = json.loads((plan / "manifest.json").read_text())
            self.assertEqual(after["version"], 3)
            self.assertEqual(after["created"], "2020-01-01")

    def test_init_refuses_a_foreign_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "not-a-plan"
            root.mkdir()
            (root / "keep.txt").write_text("do not touch", encoding="utf-8")
            proc = H.run(H.INIT, "x", "--dir", root)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("refused", proc.stderr)
            self.assertEqual((root / "keep.txt").read_text(), "do not touch")

    def test_init_refuses_a_target_that_is_a_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "plan"
            target.write_text("not a directory", encoding="utf-8")
            proc = H.run(H.INIT, "x", "--dir", target)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("refused", proc.stderr)
            self.assertEqual(target.read_text(), "not a directory")

    def test_init_survives_a_corrupt_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brief = root / "brief.md"
            brief.write_text("# Brief\n\nIntent.\n", encoding="utf-8")
            plan = root / "plan"
            self.assertEqual(H.run(H.INIT, "x", "--brief", brief, "--dir", plan).returncode, 0)
            (plan / "manifest.json").write_text("[]", encoding="utf-8")
            refused = H.run(H.INIT, "x", "--brief", brief, "--dir", plan)
            self.assertEqual(refused.returncode, 2)
            self.assertNotIn("Traceback", refused.stderr)
            forced = H.run(H.INIT, "x", "--brief", brief, "--dir", plan, "--force")
            self.assertEqual(forced.returncode, 0, forced.stderr)
            self.assertEqual(json.loads((plan / "manifest.json").read_text())["mode"], "ultra")

    def test_init_refuses_a_missing_brief(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = H.run(H.INIT, "x", "--brief", Path(tmp) / "nope.md", "--dir", Path(tmp) / "plan")
            self.assertEqual(proc.returncode, 2)

    def test_fresh_scaffold_is_not_buildable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brief = root / "brief.md"
            brief.write_text("# Brief\n\nIntent only.\n", encoding="utf-8")
            self.assertEqual(H.run(H.INIT, "x", "--brief", brief, "--dir", root / "plan").returncode, 0)
            proc = H.check(root / "plan", "--strict")
            self.assertEqual(proc.returncode, 1)
            found = set(H.codes(proc))
            for code in ("A016", "A017", "G005", "K008", "S006"):
                self.assertIn(code, found, proc.stdout)
            self.assertIn("NOT BUILDABLE", proc.stdout)


class ActionPoints(unittest.TestCase):
    def assert_rejected(self, fixture, code, *extra):
        proc = H.check(fixture.plan, *extra)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn(code, set(H.codes(proc)), proc.stdout)
        return proc

    def test_uphill_dependency_is_rejected(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-005", depends_on=["AP-016"])
            proc = self.assert_rejected(f, "A015")
            self.assertIn("lower the interface's rung", proc.stdout)

    def test_dependency_cycle_is_rejected(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-002", depends_on=["AP-003"])
            self.assert_rejected(f, "A014")

    def test_self_dependency_is_a_cycle(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-001", depends_on=["AP-001"])
            self.assert_rejected(f, "A014")

    def test_duplicate_id_is_rejected(self):
        with H.PlanCase() as f:
            aps = f.aps()
            aps.append(dict(aps[0]))
            f.save_aps(aps)
            self.assert_rejected(f, "A004")

    def test_p0_without_oracle_is_rejected(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-003", oracle=None)
            self.assert_rejected(f, "A010")

    def test_unknown_dependency_is_rejected(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-002", depends_on=["AP-999"])
            self.assert_rejected(f, "A013")

    def test_invalid_priority_is_rejected(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-002", priority="P9")
            self.assert_rejected(f, "A005")

    def test_plan_without_p0_has_no_correctness_core(self):
        with H.PlanCase() as f:
            aps = f.aps()
            for ap in aps:
                if ap["priority"] == "P0":
                    ap["priority"] = "P1"
            f.save_aps(aps)
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            found = set(H.codes(proc))
            self.assertIn("A016", found)
            self.assertIn("A017", found)

    def test_missing_proof_is_rejected(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-020", proof="")
            self.assert_rejected(f, "A009")

    def test_oversized_estimate_is_rejected(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-020", estimate_h=40)
            self.assert_rejected(f, "A007")


class Algorithms(unittest.TestCase):
    def test_algorithm_point_without_section_is_rejected(self):
        with H.PlanCase() as f:
            f.drop_section("04-algorithms.md", "## ALG-009")
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("G006", set(H.codes(proc)))
            self.assertIn("AP-014", proc.stdout)

    def test_section_pointing_at_a_non_algorithm_point_is_rejected(self):
        with H.PlanCase() as f:
            f.replace("04-algorithms.md", "- ap: AP-003", "- ap: AP-007")
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("G005", set(H.codes(H.check(f.plan))))

    def test_missing_field_is_rejected(self):
        with H.PlanCase() as f:
            body = f.text("04-algorithms.md").replace(
                "- complexity: O(n log n) per worker after sorting by start_at; "
                "the full publish gate is O(n log n) overall for 100k assignments.",
                "- complexity:")
            f.write("04-algorithms.md", body)
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("G003", set(H.codes(H.check(f.plan))))

    def test_thin_fairness_rule_is_rejected(self):
        with H.PlanCase() as f:
            import re
            body = re.sub(r"- fairness: [^\n]+", "- fairness: n/a", f.text("04-algorithms.md"), count=1)
            f.write("04-algorithms.md", body)
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("G004", set(H.codes(H.check(f.plan))))


class Integrations(unittest.TestCase):
    def test_order_must_follow_dependencies(self):
        with H.PlanCase() as f:
            items = f.ints()
            items[1]["depends_on"] = ["INT-004"]
            f.save_ints(items)
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("I010", set(H.codes(proc)))

    def test_blocking_prompt_needs_a_deferred_phase(self):
        with H.PlanCase() as f:
            items = f.ints()
            items[1]["deferred_until"] = None
            f.save_ints(items)
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("I007", set(H.codes(H.check(f.plan))))

    def test_duplicate_order_is_rejected(self):
        with H.PlanCase() as f:
            items = f.ints()
            items[3]["order"] = items[0]["order"]
            f.save_ints(items)
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("I004", set(H.codes(H.check(f.plan))))

    def test_secret_must_be_an_env_name(self):
        with H.PlanCase() as f:
            items = f.ints()
            items[3]["secrets"] = ["google-key"]
            f.save_ints(items)
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("I008", set(H.codes(H.check(f.plan))))

    def test_integration_without_fallback_is_rejected(self):
        with H.PlanCase() as f:
            items = f.ints()
            items[0]["fallback"] = ""
            f.save_ints(items)
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("I005", set(H.codes(H.check(f.plan))))


class Kpis(unittest.TestCase):
    def test_missing_required_class_is_rejected(self):
        with H.PlanCase() as f:
            f.save_kpis([k for k in f.kpis() if k["class"] != "fairness"])
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("K008", set(H.codes(proc)))
            self.assertIn("fairness", proc.stdout)

    def test_kpi_referencing_unknown_point_is_rejected(self):
        with H.PlanCase() as f:
            kpis = f.kpis()
            kpis[0]["depends_on_aps"] = ["AP-404"]
            f.save_kpis(kpis)
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("K007", set(H.codes(H.check(f.plan))))

    def test_source_must_be_a_table_name(self):
        with H.PlanCase() as f:
            kpis = f.kpis()
            kpis[0]["source"] = "Distance Ledger"
            f.save_kpis(kpis)
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("K005", set(H.codes(H.check(f.plan))))

    def test_kpi_without_panel_is_rejected(self):
        with H.PlanCase() as f:
            kpis = f.kpis()
            kpis[0]["panels"] = []
            f.save_kpis(kpis)
            self.assertEqual(H.check(f.plan).returncode, 1)
            self.assertIn("K006", set(H.codes(H.check(f.plan))))

    def test_required_classes_are_configurable(self):
        with H.PlanCase() as f:
            f.save_kpis([k for k in f.kpis() if k["class"] != "efficiency"])
            strict = H.check(f.plan)
            self.assertEqual(strict.returncode, 1)
            self.assertIn("K008", set(H.codes(strict)))
            relaxed = H.check(f.plan, "--require-classes", "distance,fairness,utilization")
            self.assertEqual(relaxed.returncode, 0, relaxed.stdout)

    def test_whole_kpi_catalogue_missing_is_an_error(self):
        with H.PlanCase() as f:
            f.save_kpis([])
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            found = set(H.codes(proc))
            self.assertIn("K009", found)
            self.assertIn("K008", found)


class Execution(unittest.TestCase):
    def test_missing_phase_section_is_rejected(self):
        with H.PlanCase() as f:
            f.drop_section("08-execution.md", "## Phase P2")
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("E001", set(H.codes(proc)))

    def test_placeholder_text_fails_only_under_strict(self):
        with H.PlanCase() as f:
            body = f.text("01-brief.md") + "\nTODO: decide the retention window.\n"
            f.write("01-brief.md", body)
            self.assertEqual(H.check(f.plan).returncode, 0)
            strict = H.check(f.plan, "--strict")
            self.assertEqual(strict.returncode, 1)
            self.assertIn("S006", set(H.codes(strict)))

    def test_strict_requires_the_latency_budget_section(self):
        with H.PlanCase() as f:
            f.drop_section("06-data-realtime.md", "## Latency budget")
            self.assertEqual(H.check(f.plan).returncode, 0)
            strict = H.check(f.plan, "--strict")
            self.assertEqual(strict.returncode, 1)
            self.assertIn("S001", set(H.codes(strict)))

    def test_placeholder_fill_markers_fail_strict(self):
        with H.PlanCase() as f:
            f.write("02-domain.md", f.text("02-domain.md") + "\n- <fill: invariant here>\n")
            strict = H.check(f.plan, "--strict")
            self.assertEqual(strict.returncode, 1)
            self.assertIn("S006", set(H.codes(strict)))


class Generality(unittest.TestCase):
    """The contract must hold outside logistics: a plan declares the KPI classes its brief demands."""

    FIXTURE = H.TESTS / "fixtures" / "oncall-ops"

    def test_non_fleet_plan_is_buildable(self):
        proc = H.check(self.FIXTURE / "plan", "--strict", "--brief", self.FIXTURE / "brief.md")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertNotIn("K008", set(H.codes(proc)))
        kpis = json.loads((self.FIXTURE / "plan" / "07-kpis.json").read_text())
        self.assertNotIn("distance", {k["class"] for k in kpis})

    def test_declared_classes_replace_the_defaults(self):
        with H.PlanCase() as f:
            f.save_kpis([k for k in f.kpis() if k["class"] != "distance"])
            # without a declaration the default demands a distance KPI ...
            self.assertIn("K008", set(H.codes(H.check(f.plan))))
            # ... a declaration that matches the brief silences it
            manifest = f.load("manifest.json")
            manifest["required_kpi_classes"] = ["fairness", "efficiency"]
            f.save("manifest.json", manifest)
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertNotIn("K008", set(H.codes(proc)))

    def test_without_a_declaration_the_defaults_apply(self):
        with H.PlanCase() as f:
            manifest = f.load("manifest.json")
            manifest.pop("required_kpi_classes", None)
            f.save("manifest.json", manifest)
            kpis = f.kpis()
            f.save_kpis([k for k in kpis if k["class"] != "distance"])
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("distance", proc.stdout)

    def test_unknown_declared_class_is_rejected(self):
        with H.PlanCase() as f:
            manifest = f.load("manifest.json")
            manifest["required_kpi_classes"] = ["vibes"]
            f.save("manifest.json", manifest)
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("M007", set(H.codes(proc)))

    def test_non_fleet_board_renders(self):
        proc = H.run(H.BOARD, self.FIXTURE / "plan", "--stdout")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("P0", proc.stdout)


class Inputs(unittest.TestCase):
    def test_missing_directory_exits_2(self):
        proc = H.run(H.CHECK, H.SKILL / "does-not-exist")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("not a plan directory", proc.stderr)

    def test_malformed_json_is_a_finding_not_a_traceback(self):
        with H.PlanCase() as f:
            f.write("07-kpis.json", "{ broken")
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("J001", set(H.codes(proc)))
            self.assertNotIn("Traceback", proc.stderr)

    def test_missing_manifest_is_reported(self):
        with H.PlanCase() as f:
            (f.plan / "manifest.json").unlink()
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("M001", set(H.codes(proc)))

    def test_brief_drift_is_reported(self):
        with H.PlanCase() as f:
            f.brief.write_text(f.brief.read_text() + "\nAdded after the plan was pinned.\n")
            proc = H.check(f.plan, "--brief", f.brief)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("M006", set(H.codes(proc)))

    def test_thin_artifact_is_reported(self):
        with H.PlanCase() as f:
            f.write("01-brief.md", "# empty\n")
            proc = H.check(f.plan)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("F002", set(H.codes(proc)))

    def test_json_mode_reports_failure(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-003", oracle=None)
            proc = H.check(f.plan, "--json")
            self.assertEqual(proc.returncode, 1)
            data = json.loads(proc.stdout)
            self.assertFalse(data["ok"])
            self.assertTrue(any(e["code"] == "A010" for e in data["errors"]))


class Board(unittest.TestCase):
    def test_stale_board_is_detected(self):
        with H.PlanCase() as f:
            f.edit_ap("AP-003", title="Weekly rotation generator, renamed")
            stale = H.run(H.BOARD, f.plan, "--check")
            self.assertEqual(stale.returncode, 1)
            f.regenerate_board()
            self.assertEqual(H.run(H.BOARD, f.plan, "--check").returncode, 0)
            self.assertIn("renamed", f.board_file().read_text(encoding="utf-8"))

    def test_board_survives_a_partial_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.json").write_text(json.dumps({"slug": "wip"}), encoding="utf-8")
            proc = H.run(H.BOARD, root, "--stdout")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("still a template", proc.stdout)

    def test_board_writes_nothing_in_stdout_mode(self):
        with H.PlanCase() as f:
            before = f.board_file().read_text(encoding="utf-8")
            H.run(H.BOARD, f.plan, "--stdout")
            self.assertEqual(before, f.board_file().read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)


class CrashSafety(unittest.TestCase):
    """A gate that throws is not a gate. Malformed plans must be reported, never crash."""

    # Deterministic mutation catalogue: each one is a plausible hand-edit mistake.
    def mutations(self):
        def drop_dep(f):
            ap = f.ap("AP-002"); ap.pop("depends_on", None); f.save_aps(f.aps())

        return {
            "dependency is a number": lambda f: f.edit_ap("AP-002", depends_on=5),
            "dependency is a string": lambda f: f.edit_ap("AP-002", depends_on="AP-001"),
            "estimate is text": lambda f: f.edit_ap("AP-002", estimate_h="eight"),
            "estimate is null": lambda f: f.edit_ap("AP-002", estimate_h=None),
            "priority is null": lambda f: f.edit_ap("AP-002", priority=None),
            "action points is an object": lambda f: f.save_aps({"a": 1}),
            "action points contains junk": lambda f: f.save_aps(f.aps() + ["junk", 7, None]),
            "integration dependency is a number": lambda f: self._int(f, depends_on=3),
            "integration order is text": lambda f: self._int(f, order="first"),
            "integration list contains junk": lambda f: f.save_ints([None, 5, "x"]),
            "kpi dependency is a number": lambda f: self._kpi(f, depends_on_aps=7),
            "kpi panels is text": lambda f: self._kpi(f, panels="map"),
            "kpi list is an object": lambda f: f.save_kpis({"kpis": []}),
            "algorithm file truncated": lambda f: f.write(
                "04-algorithms.md", f.text("04-algorithms.md")[:120]),
            "algorithm file emptied": lambda f: f.write("04-algorithms.md", ""),
            "manifest hash is a number": lambda f: self._manifest(f, brief_sha256=42),
            "manifest is an array": lambda f: f.write("manifest.json", "[]"),
            "brief is unicode": lambda f: f.write("01-brief.md", "# ünïcode\n\n" + "… " * 200),
            "execution emptied": lambda f: f.write("08-execution.md", ""),
            "artifact missing": lambda f: (f.plan / "06-data-realtime.md").unlink(),
        }

    def _int(self, f, **fields):
        items = f.ints()
        for key, value in fields.items():
            items[0][key] = value
        f.save_ints(items)

    def _kpi(self, f, **fields):
        items = f.kpis()
        for key, value in fields.items():
            items[0][key] = value
        f.save_kpis(items)

    def _manifest(self, f, **fields):
        manifest = f.load("manifest.json")
        manifest.update(fields)
        f.save("manifest.json", manifest)

    def test_mutated_plans_never_raise(self):
        for name, mutate in self.mutations().items():
            with self.subTest(mutation=name), H.PlanCase() as f:
                mutate(f)
                proc = H.check(f.plan, "--strict")
                self.assertIn(proc.returncode, (0, 1),
                              f"{name}: exit {proc.returncode}\n{proc.stderr}")
                self.assertNotIn("Traceback", proc.stderr, f"{name}: crashed\n{proc.stderr}")
                if proc.returncode == 1:
                    self.assertIn("NOT BUILDABLE", proc.stdout, name)

    def test_board_never_raises(self):
        for name, mutate in self.mutations().items():
            with self.subTest(mutation=name), H.PlanCase() as f:
                mutate(f)
                proc = H.run(H.BOARD, f.plan, "--stdout")
                self.assertEqual(proc.returncode, 0,
                                 f"{name}: board exit {proc.returncode}\n{proc.stderr}")
                self.assertNotIn("Traceback", proc.stderr, name)
