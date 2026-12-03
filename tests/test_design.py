import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def run_design(config, panel="examples/geo-week.csv"):
    return subprocess.run(
        [sys.executable, "-B", "design.py", "--panel", panel, "--design", config],
        cwd=ROOT, capture_output=True, text=True, timeout=5,
    )


class DesignTests(unittest.TestCase):
    def test_training_pair_and_hand_computed_holdout_error(self):
        run = run_design("examples/design.yaml")
        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(report["status"], "design_passed")
        self.assertEqual(report["excluded_pairs"], [
            {"candidate": "candidate-a", "donor": "donor-0-spill", "reason": "spillover"},
        ])
        for expected, result in zip(("donor-a", "donor-b"), report["candidates"]):
            self.assertEqual(result["donor"], expected)
            self.assertEqual(result["training_rmse"], 0)
            self.assertEqual(result["holdout_rmse"], 2)
            self.assertEqual(result["donor_multiplier"], 1)
            self.assertEqual(result["permutation"]["draws"], 39)
            self.assertEqual(result["permutation"]["seed"], 42)
            self.assertGreater(result["permutation"]["permuted_rmse_median"], 0)
        self.assertEqual(run.stdout, run_design("examples/design.yaml").stdout)

    def test_holdout_rejects_strict_design_without_reselecting_donors(self):
        run = run_design("examples/weak-design.yaml")
        self.assertEqual(run.returncode, 2, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(report["status"], "design_rejected")
        self.assertEqual([row["donor"] for row in report["candidates"]], ["donor-a", "donor-b"])
        self.assertTrue(all(row["status"] == "pair_rejected" for row in report["candidates"]))
        self.assertTrue(all(row["reasons"] == ["holdout_nrmse_above_threshold"]
                            for row in report["candidates"]))

    def test_holdout_perturbation_changes_only_holdout_based_decisions(self):
        normal = run_design("examples/design.yaml")
        shifted = run_design("examples/design.yaml", "examples/holdout-shift.csv")
        self.assertEqual(normal.returncode, 0, normal.stderr)
        self.assertEqual(shifted.returncode, 0, shifted.stderr)
        before, other_before = json.loads(normal.stdout)["candidates"]
        after, other_after = json.loads(shifted.stdout)["candidates"]
        for field in ("donor", "donor_multiplier", "training_rmse", "permutation"):
            self.assertEqual(before[field], after[field])
        self.assertEqual(after["holdout_rmse"], 82)
        self.assertEqual(after["status"], "pair_rejected")
        self.assertEqual(other_before, other_after)

    def test_missing_week_stops_input_instead_of_imputing_zero(self):
        run = run_design("examples/design.yaml", "examples/missing-week.csv")
        self.assertEqual(run.returncode, 1)
        self.assertIn("missing week 2026-02-23 for donor-b", run.stderr)


if __name__ == "__main__":
    unittest.main()
