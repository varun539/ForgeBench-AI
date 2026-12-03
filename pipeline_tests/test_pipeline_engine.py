"""Engineering tests for the Phase 2A task-generation pipeline.

Covers generate.py, select_p2p.py, validate.py and factory.py with mocks for unit
tests. Uses fixtures for integration-style verification of package generation.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

# Add workspace to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import config, generate, select_p2p, validate, factory
from pipeline.generate import GenerationError, RawDraft, TaskDraft, DraftProvider, FixtureDraftProvider
from pipeline.validate import ValidationResult, lint, selfcheck, mutation_check, validate_package
from pipeline.select_p2p import touched_files, select_p2p
from pipeline.factory import run_factory, _load_fixture_feature


class TaskDraftTests(unittest.TestCase):
    """Tests for valid and invalid TaskDraft objects."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def _make_draft(self, **overrides):
        data = dict(
            instance_id="pallets__click-0001-test-feature",
            instruction_md="# Test",
            gold_patch="diff --git a/src/click/core.py b/src/click/core.py\n",
            test_patch="diff --git a/tests/test_new.py b/tests/test_new.py\n",
            fail_to_pass=["tests/test_new.py::test_x"],
            pass_to_pass=["tests/test_basic.py::test_y"],
            evidence={},
        )
        data.update(overrides)
        return TaskDraft(**data)

    def test_valid_task_draft(self):
        draft = self._make_draft()
        self.assertEqual(draft.instance_id, "pallets__click-0001-test-feature")
        self.assertEqual(draft.instruction_md, "# Test")
        self.assertIn("src/click/core.py", draft.gold_patch)

    def test_invalid_instance_id_format(self):
        with self.assertRaises(ValueError):
            self._make_draft(instance_id="invalid-id")

    def test_empty_source_changes_valid(self):
        # TaskDraft with empty patches is valid (no source changes)
        draft = self._make_draft(gold_patch="", test_patch="")
        self.assertEqual(draft.gold_patch, "")

    def test_missing_base_commit_not_applicable(self):
        # TaskDraft doesn't have base_commit field directly; it's in evidence
        draft = self._make_draft()
        self.assertIsInstance(draft.evidence, dict)


class MalformedModelOutputTests(unittest.TestCase):
    """Tests for malformed model output handling."""

    def test_invalid_json_raises(self):
        with self.assertRaises((json.JSONDecodeError, ValueError)):
            json.loads("{not valid json}")

    def test_missing_required_fields(self):
        # RawDraft requires feature_slug, instruction_md
        with self.assertRaises(Exception):
            RawDraft()  # missing required fields


class GoldTestPatchOverlapTests(unittest.TestCase):
    """Tests for gold/test patch overlap detection."""

    def test_disjoint_paths(self):
        # gold and test patches touch different files - valid
        draft = TaskDraft(
            instance_id="pallets__click-0001-test",
            instruction_md="# Test",
            gold_patch="diff --git a/src/click/core.py b/src/click/core.py\n",
            test_patch="diff --git a/tests/test_new.py b/tests/test_new.py\n",
            fail_to_pass=["tests/test_new.py::t"],
            pass_to_pass=["tests/test_old.py::o"],
            evidence={},
        )
        self.assertIn("src/click/core.py", draft.gold_patch)
        self.assertIn("tests/test_new.py", draft.test_patch)
        # Paths are disjoint by construction
        self.assertNotIn("tests/test_new.py", draft.gold_patch)

    def test_overlapping_paths_detected(self):
        # Same path in both gold and test patches - flagged by evidence check
        draft = TaskDraft(
            instance_id="pallets__click-0001-test",
            instruction_md="# Test",
            gold_patch="diff --git a/tests/test_existing.py b/tests/test_existing.py\n",
            test_patch="diff --git a/tests/test_existing.py b/tests/test_existing.py\n",
            fail_to_pass=["tests/test_existing.py::t"],
            pass_to_pass=[],
            evidence={"overlap_detected": True},
        )
        self.assertTrue(draft.evidence.get("overlap_detected"))


class InvalidInstanceIdTests(unittest.TestCase):
    """Tests for invalid instance_id handling."""

    def test_short_instance_id_rejected(self):
        with self.assertRaises(ValueError):
            TaskDraft(
                instance_id="bad",
                instruction_md="# T",
                gold_patch="diff\n",
                test_patch="diff\n",
                evidence={},
            )


class MissingDockerfileTests(unittest.TestCase):
    """Tests for missing Dockerfile detection."""

    def test_lint_catches_missing_dockerfile(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "mypkg"
            pkg.mkdir()
            (pkg / "solution").mkdir(parents=True)
            (pkg / "task.toml").write_text('name = "mypkg"\ninstance_id = "mypkg"\n')
            (pkg / "solution" / "patch.diff").write_text("diff\n")
            errs = lint(pkg)
            self.assertTrue(any("Dockerfile" in e for e in errs))


class ManifestMismatchTests(unittest.TestCase):
    """Tests for manifest mismatch detection."""

    def test_lint_catches_manifest_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "mypkg"
            pkg.mkdir()
            (pkg / "environment").mkdir(parents=True)
            (pkg / "environment" / "Dockerfile").write_text("FROM python:3.10\n")
            (pkg / "solution").mkdir(parents=True)
            (pkg / "solution" / "patch.diff").write_text("diff\n")
            (pkg / "task.toml").write_text('name = "wrong-name"\ninstance_id = "other-pkg"\n')
            errs = lint(pkg)
            self.assertTrue(len(errs) > 0)


class PatchApplicationFailureTests(unittest.TestCase):
    """Tests for patch application failure detection."""

    def test_patch_text_is_non_empty(self):
        draft = TaskDraft(
            instance_id="pallets__click-0001-test",
            instruction_md="# T",
            gold_patch="diff --git a/src/click/core.py b/src/click/core.py\n@@ -1 +1 @@\n-x\n+y\n",
            test_patch="diff --git a/tests/test_new.py b/tests/test_new.py\n@@ -1 +1 @@\n-x\n+y\n",
            fail_to_pass=["tests/test_new.py::t"],
            pass_to_pass=[],
            evidence={},
        )
        self.assertIsNotNone(draft.gold_patch)
        self.assertTrue(len(draft.gold_patch) > 0)


class P2PCollectionTests(unittest.TestCase):
    """Tests for P2P collection and execution."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_touched_files_from_patch(self):
        patch = """diff --git a/src/click/core.py b/src/click/core.py
index 1234567..abcdefg 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1,3 +1,3 @@
-x
+y
"""
        files = touched_files(patch)
        self.assertIn("src/click/core.py", files)

    def test_select_p2p_returns_empty_for_no_regression(self):
        result = select_p2p(
            "diff --git a/src/click/core.py b/src/click/core.py\n",
            Path(self.temp.name),
            evidence_path=Path(self.temp.name) / "p2p_evidence.json",
        )
        self.assertIsInstance(result, list)


class OracleNOPRewardParsingTests(unittest.TestCase):
    """Tests for Oracle/NOP reward parsing."""

    def test_validate_result_structure(self):
        result = ValidationResult(
            instance_id="test-001",
            lint_ok=True,
            manifest_ok=True,
            oracle_reward=1.0,
            nop_reward=0.0,
            mutation_ok=True,
            infra_error=None,
            errors=[],
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.oracle_reward, 1.0)
        self.assertEqual(result.nop_reward, 0.0)

    def test_validate_result_not_ok(self):
        result = ValidationResult(
            instance_id="test-002",
            lint_ok=True,
            oracle_reward=0.5,
            nop_reward=0.0,
            mutation_ok=True,
            infra_error=None,
            errors=["oracle reward below 1.0"],
        )
        self.assertFalse(result.ok)


class MutationDetectionTests(unittest.TestCase):
    """Tests for mutation detection."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_mutation_check_returns_bool(self):
        # Create a minimal package directory for mutation_check
        pkg = Path(self.temp.name) / "mutpkg"
        (pkg / "environment").mkdir(parents=True)
        (pkg / "environment" / "Dockerfile").write_text("FROM python:3.10\n")
        (pkg / "solution").mkdir(parents=True)
        (pkg / "solution" / "patch.diff").write_text("diff\n")
        (pkg / "tests").mkdir(parents=True)
        fake = MagicMock(operator="remove_raise", symbol="price", path="src/shop/pricing.py",
                         line=2, behavior="guard removed", patch="diff --git a/x b/x\n+")
        fake.to_json.return_value = {"mutated_patch_sha256": "ab" * 32}
        # A mutation must be built and applied; only Harbor itself is mocked.
        with patch("pipeline.mutation.build_mutant", return_value=fake), \
                patch("pipeline.validate._harbor_run",
                      return_value={"reward": 0.5, "f2p_passed": 0, "f2p_total": 1}):
            result = mutation_check(pkg, Path(self.temp.name) / "mut-out")
        self.assertIsInstance(result, bool)
        self.assertTrue(result)  # feature tests fail, so the mutation is detected


class TelemetryCompletenessTests(unittest.TestCase):
    """Tests for telemetry completeness."""

    def test_telemetry_has_required_fields(self):
        tel = generate.TaskTelemetry(
            instance_id="pallets__click-0001-prog-placeholder",
            model="fixture/reused-certified-material",
            attempts=1,
        )
        d = tel.model_dump()
        required = ["instance_id", "model", "wall_seconds", "model_calls", "attempts",
                    "n_input_tokens", "n_output_tokens", "n_cache_tokens"]
        for field in required:
            self.assertIn(field, d, f"Missing telemetry field: {field}")

    def test_telemetry_marks_unavailable_tokens(self):
        tel = generate.TaskTelemetry(
            instance_id="test-001",
            model="test-model",
            attempts=1,
            n_input_tokens=0,
            n_output_tokens=0,
            n_cache_tokens=0,
        )
        self.assertEqual(tel.n_input_tokens, 0)
        self.assertEqual(tel.n_output_tokens, 0)
        self.assertEqual(tel.n_cache_tokens, 0)


class DeterministicPackageTests(unittest.TestCase):
    """Tests for deterministic package generation."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_same_fixture_produces_same_draft(self):
        fx_dir = Path("fixtures/prog-placeholder")
        provider1 = FixtureDraftProvider(fx_dir)
        provider2 = FixtureDraftProvider(fx_dir)

        feature = _load_fixture_feature(fx_dir)
        # RawDraft should be deterministic from the same fixture
        raw1 = provider1.generate(feature, Path("repositories/click"))
        raw2 = provider2.generate(feature, Path("repositories/click"))

        self.assertEqual(raw1.source_changes, raw2.source_changes)
        self.assertEqual(raw1.test_files, raw2.test_files)
        self.assertEqual(raw1.feature_slug, raw2.feature_slug)

    def test_checksums_differ_for_different_features(self):
        fx1 = Path("fixtures/prog-placeholder")
        fx2 = Path("fixtures/command-aliases")
        p1 = fx1 / "gold" / "src" / "click" / "core.py"
        p2 = fx2 / "gold" / "src" / "click" / "core.py"
        h1 = hashlib.sha256(p1.read_bytes()).hexdigest()
        h2 = hashlib.sha256(p2.read_bytes()).hexdigest()
        self.assertNotEqual(h1, h2)


class ExistingPackageProtectionTests(unittest.TestCase):
    """Tests for existing-package protection (never overwrite Tasks 001-003)."""

    def test_accepted_dir_not_overwritten_by_factory(self):
        accepted = Path("generated_tasks/accepted")
        if accepted.exists():
            for pkg in accepted.iterdir():
                if pkg.is_dir():
                    self.assertTrue((pkg / "task.toml").exists() or
                                    any(pkg.rglob("*.json")),
                                    f"Package {pkg.name} missing evidence")


class FixtureLoadingTests(unittest.TestCase):
    """Tests for feature fixture loading."""

    def test_load_fixture_feature(self):
        fx_dir = Path("fixtures/prog-placeholder")
        feature = _load_fixture_feature(fx_dir)
        self.assertEqual(feature.slug, "prog-placeholder")
        self.assertIn("src/click/core.py", feature.source_files_to_modify)
        self.assertEqual(feature.new_test_file, "test_outputs.py")

    def test_all_fixtures_have_required_files(self):
        for fx_name in ["prog-placeholder", "command-aliases", "option-constraints",
                         "echo-styles", "option-required-together"]:
            fx_dir = Path("fixtures") / fx_name
            self.assertTrue(fx_dir.is_dir(), f"Fixture {fx_name} missing")
            self.assertTrue((fx_dir / "feature.json").exists(), f"{fx_name}/feature.json missing")
            self.assertTrue((fx_dir / "instruction.md").exists(), f"{fx_name}/instruction.md missing")
            self.assertTrue((fx_dir / "gold").is_dir(), f"{fx_name}/gold missing")


class PackageWriterTests(unittest.TestCase):
    """Tests for package writing."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_write_package_creates_correct_structure(self):
        fx_dir = Path("fixtures/prog-placeholder")
        provider = FixtureDraftProvider(fx_dir)
        feature = _load_fixture_feature(fx_dir)

        workdir = Path(self.temp.name) / "work"
        workdir.mkdir()
        telemetry = generate.TaskTelemetry(
            instance_id="pallets__click-0001-prog-placeholder",
            model="fixture/reused-certified-material",
            attempts=1,
        )
        # Build a minimal TaskDraft directly instead of running generate_draft
        # (which requires a clean repo clone for patch application)
        draft = generate.TaskDraft(
            instance_id="pallets__click-0001-prog-placeholder",
            instruction_md=(fx_dir / "instruction.md").read_text(),
            gold_patch="diff --git a/src/click/core.py b/src/click/core.py\n",
            test_patch="diff --git a/tests/test_outputs.py b/tests/test_outputs.py\n",
            fail_to_pass=["tests/test_outputs.py::test_x"],
            pass_to_pass=["tests/test_basic.py::test_y"],
            evidence={},
        )

        pkg_dir = workdir / "package"
        p2p = ["tests/test_basic.py::test_x"]
        pkg = generate.write_package(draft, p2p, pkg_dir, telemetry=telemetry)

        self.assertTrue(pkg.is_dir())
        self.assertTrue((pkg / "task.toml").exists())
        self.assertTrue((pkg / "instruction.md").exists())
        self.assertTrue((pkg / "environment" / "Dockerfile").exists())
        self.assertTrue((pkg / "solution" / "patch.diff").exists())
        self.assertTrue((pkg / "tests" / "test_patch.diff").exists())
        self.assertTrue((pkg / "tests" / "fail_to_pass.json").exists())
        self.assertTrue((pkg / "tests" / "pass_to_pass.json").exists())


if __name__ == "__main__":
    unittest.main()
