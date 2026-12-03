"""Tests that mutation validation applies a real mutation to the gold.

The phase 4B requirement is explicit: ``mutation_check`` must not simply re-run the
base repository. These tests prove the mutant patch differs from the gold patch, that
it removes/inverts a behaviour the gold implements, and that a failing feature test is
required for the mutation to count as detected.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import mutation, validate
from pipeline.validate import validate_package

BASE = {
    "src/shop/__init__.py": "from .pricing import price\n",
    "src/shop/pricing.py": (
        "def price(base):\n"
        "    return base\n"
    ),
    "tests/test_pricing.py": (
        "from shop.pricing import price\n\n\n"
        "def test_price_is_base():\n"
        "    assert price(10) == 10\n"
    ),
}
GOLD = (
    "def price(base):\n"
    "    if base < 0:\n"
    "        raise ValueError('price must not be negative')\n"
    "    return base\n"
)


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


class MutationBuilderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        _git(self.repo, "init", "--quiet")
        _git(self.repo, "config", "user.email", "t@example.com")
        _git(self.repo, "config", "user.name", "t")
        for rel, text in BASE.items():
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "--quiet", "-m", "baseline")
        from pipeline import coding_common, generate
        self.patch = generate.build_gold_patch(
            self.repo, [coding_common.SourceChange(path="src/shop/pricing.py", content=GOLD)])

    def test_mutant_patch_differs_from_gold_and_breaks_behaviour(self):
        mutant = mutation.build_mutant(self.patch, self.repo, base_commit="HEAD")
        self.assertNotEqual(mutant.patch, self.patch)
        self.assertIn("src/shop/pricing.py", mutant.patch)
        self.assertOwnMutation(mutant)

    def assertOwnMutation(self, mutant):
        self.assertIn(mutant.operator, {"remove_raise", "invert_condition", "return_none"})
        self.assertTrue(mutant.behavior)
        self.assertNotEqual(mutant.original.strip(), mutant.replacement.strip())
        # The mutant must not contain the original guard.
        self.assertNotIn("raise ValueError('price must not be negative')", mutant.patch)

    def test_mutation_is_materialized_in_a_copy_and_repo_is_untouched(self):
        before = (self.repo / "src/shop/pricing.py").read_text(encoding="utf-8")
        mutation.build_mutant(self.patch, self.repo, base_commit="HEAD")
        self.assertEqual((self.repo / "src/shop/pricing.py").read_text(encoding="utf-8"), before)

    def test_patch_that_does_not_apply_cannot_be_mutated(self):
        with self.assertRaises(mutation.MutationError):
            mutation.build_mutant("diff --git a/nope.py b/nope.py\n", self.repo, base_commit="HEAD")


class MutationGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.pkg = self.root / "shop-task"
        (self.pkg / "solution").mkdir(parents=True)
        (self.pkg / "tests").mkdir(parents=True)
        (self.pkg / "tests" / "fail_to_pass.json").write_text(
            json.dumps(["tests/test_pricing.py::test_negative_rejected"]))
        (self.pkg / "tests" / "pass_to_pass.json").write_text(
            json.dumps(["tests/test_pricing.py::test_price_is_base"]))
        (self.pkg / "solution" / "patch.diff").write_text("gold patch placeholder\n")

    def _run(self, details):
        with patch("pipeline.validate.mutation_check", return_value=details) as mocked:
            result = validate_package(self.pkg, self.root / "out")
        return mocked, result

    def test_feature_tests_must_detect_the_mutation(self):
        details = {"detected": False, "mutant_reward": 1.0, "mutant_f2p_passed": 0,
                   "mutant_f2p_total": 0, "behavior_broken": "guard removed"}
        with patch("pipeline.validate.manifest_gates", return_value=[]), \
             patch("pipeline.validate.lint", return_value=[]), \
             patch("pipeline.validate.selfcheck", return_value=(1.0, 0.0)), \
             patch("pipeline.validate.mutation_check", return_value=details):
            result = validate_package(self.pkg, self.root / "out")
        self.assertFalse(result.mutation_ok)
        self.assertFalse(result.ok)
        self.assertTrue(any("mutation not detected" in e for e in result.errors))

    def test_detected_mutation_is_recorded_separately_from_nop(self):
        details = {"detected": True, "operator": "remove_raise",
                   "behavior_broken": "negative prices are accepted", "mutant_reward": 0.5,
                   "mutant_f2p_passed": 0, "mutant_f2p_total": 1}
        with patch("pipeline.validate.manifest_gates", return_value=[]), \
             patch("pipeline.validate.lint", return_value=[]), \
             patch("pipeline.validate.selfcheck", return_value=(1.0, 0.0)), \
             patch("pipeline.validate.mutation_check", return_value=details):
            result = validate_package(self.pkg, self.root / "out")
        self.assertTrue(result.ok)
        self.assertEqual(result.nop_reward, 0.0)
        self.assertEqual(result.mutation["operator"], "remove_raise")
        self.assertEqual(result.mutation["mutant_reward"], 0.5)

    def test_structural_manifest_gates_reject_missing_ids(self):
        (self.pkg / "tests" / "pass_to_pass.json").write_text("[]")
        errors = validate.manifest_gates(self.pkg)
        self.assertTrue(any("empty" in e for e in errors))

    def test_whitespace_ids_are_rejected(self):
        # The organizer parser matches (\S+::\S+); such an id can never be parsed.
        (self.pkg / "tests" / "pass_to_pass.json").write_text(
            json.dumps(["tests/test_pricing.py::test_x[  -a-  ]"]))
        errors = validate.manifest_gates(self.pkg)
        self.assertTrue(any("whitespace" in e for e in errors))

    def test_overlapping_patches_are_rejected(self):
        (self.pkg / "tests" / "test_patch.diff").write_text(
            "diff --git a/src/shop/pricing.py b/src/shop/pricing.py\n"
            "--- /dev/null\n+++ b/src/shop/pricing.py\n@@ -0,0 +1 @@\n+x\n")
        (self.pkg / "solution" / "patch.diff").write_text(
            "diff --git a/src/shop/pricing.py b/src/shop/pricing.py\n"
            "--- a/src/shop/pricing.py\n+++ b/src/shop/pricing.py\n@@ -1 +1 @@\n-x\n+y\n")
        errors = validate.manifest_gates(self.pkg)
        self.assertTrue(any("same files" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
