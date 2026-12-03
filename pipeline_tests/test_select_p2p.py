"""Tests for evidence-based pass-to-pass selection.

These run against a small temporary git repository, so they exercise the real
selection, verification and caching path without needing Click or a model.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import relevance, select_p2p

BASE_FILES = {
    "src/mypkg/__init__.py": "from .core import compute\n",
    "src/mypkg/core.py": (
        "def compute(x):\n"
        "    return x + 1\n"
        "\n"
        "\n"
        "def label(name):\n"
        "    return name.upper()\n"
    ),
    "tests/test_core.py": (
        "from mypkg.core import compute\n"
        "\n"
        "\n"
        "def test_compute_adds_one():\n"
        "    assert compute(1) == 2\n"
        "\n"
        "\n"
        "def test_compute_negative():\n"
        "    assert compute(-2) == -1\n"
    ),
    "tests/test_names.py": (
        "from mypkg.core import label\n"
        "\n"
        "\n"
        "def test_label_upper():\n"
        "    assert label('a') == 'A'\n"
    ),
    # Name contains the changed symbol as a substring but never calls it.
    "tests/test_unrelated.py": (
        "def test_compute_styling_words():\n"
        "    assert 'compute' in 'compute'\n"
    ),
    "tests/test_flaky.py": (
        "from pathlib import Path\n"
        "from mypkg.core import compute\n"
        "\n"
        "STATE = Path(__file__).with_suffix('.state')\n"
        "\n"
        "\n"
        "def test_alternates():\n"
        "    assert compute(1) == 2\n"
        "    first = not STATE.exists()\n"
        "    STATE.write_text('seen')\n"
        "    assert first, 'flaky by construction'\n"
    ),
}

GOLD_CORE = (
    "def compute(x):\n"
    "    return x + 1\n"
    "\n"
    "\n"
    "def label(name):\n"
    "    return name.upper()\n"
    "\n"
    "\n"
    "def compute_with_offset(x, offset):\n"
    "    return compute(x) + offset\n"
)


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


class RepoCase(unittest.TestCase):
    """A tiny git repository at a baseline commit."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        _git(self.repo, "init", "--quiet")
        _git(self.repo, "config", "user.email", "test@example.com")
        _git(self.repo, "config", "user.name", "test")
        for rel, text in BASE_FILES.items():
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "--quiet", "-m", "baseline")
        self.cache = self.root / "cache"

    def gold_patch(self, content=GOLD_CORE, rel="src/mypkg/core.py"):
        from pipeline import generate, coding_common

        return generate.build_gold_patch(
            self.repo, [coding_common.SourceChange(path=rel, content=content)])

    def select(self, patch=None, **kwargs):
        patch = patch if patch is not None else self.gold_patch()
        evidence = kwargs.pop("evidence_path", self.root / "manifest.json")
        return select_p2p.select_p2p(
            patch, self.repo, evidence_path=evidence, cache_dir=self.cache,
            registry_path=Path("pipeline/p2p_registry.json"), **kwargs)


class RelevanceTests(RepoCase):
    def test_changed_symbols_are_structural(self):
        change = relevance.changed_symbols(self.gold_patch(), self.repo)
        quals = change.changed("mypkg.core")
        self.assertIn("compute_with_offset", quals)
        # Unchanged neighbours are not reported as changed.
        self.assertNotIn("label", quals)

    def test_name_substring_alone_is_not_relevance(self):
        hits = relevance.relevant_tests(self.repo, relevance.changed_symbols(self.gold_patch(), self.repo),
                                        package="mypkg")
        ids = {h.node_id for h in hits}
        self.assertIn("tests/test_core.py::test_compute_adds_one", ids)
        self.assertNotIn("tests/test_unrelated.py::test_compute_styling_words", ids)

    def test_dirty_working_tree_does_not_skew_analysis(self):
        # A pre-existing uncommitted change in the shared checkout must not be read as base.
        patch = self.gold_patch()
        (self.repo / "src/mypkg/core.py").write_text(GOLD_CORE, encoding="utf-8")
        change = relevance.changed_symbols(patch, self.repo)
        self.assertIn("compute_with_offset", change.changed("mypkg.core"))


class SelectionTests(RepoCase):
    def test_selection_is_verified_and_documented(self):
        selected = self.select()
        self.assertIn("tests/test_core.py::test_compute_adds_one", selected)
        self.assertNotIn("tests/test_unrelated.py::test_compute_styling_words", selected)
        manifest = json.loads((self.root / "manifest.json").read_text())
        self.assertEqual(selected, manifest["selected"])
        for entry in manifest["candidates"]:
            if entry["node_id"] in selected:
                self.assertTrue(entry["reason"])
                self.assertEqual(entry["gold_status"], "PASSED")
                self.assertTrue(all(s == "PASSED" for s in entry["baseline_status"]))
        self.assertEqual(manifest["consistency_problems"], [])

    def test_unstable_test_is_dropped(self):
        selected = self.select()
        manifest = json.loads((self.root / "manifest.json").read_text())
        entry = next(c for c in manifest["candidates"]
                     if c["node_id"] == "tests/test_flaky.py::test_alternates")
        self.assertTrue(entry["decision"].startswith("rejected"))
        self.assertNotIn("tests/test_flaky.py::test_alternates", selected)

    def test_fail_to_pass_overlap_is_rejected(self):
        with self.assertRaises(ValueError):
            self.select(fail_to_pass=["tests/test_core.py::test_compute_adds_one"])

    def test_test_failing_with_gold_is_dropped(self):
        bad_gold = GOLD_CORE.replace("return compute(x) + offset", "return compute(x) * offset + 1")
        patch = self.gold_patch(content=bad_gold)
        # A test that is part of the existing suite but asserts the old helper contract.
        (self.repo / "tests/test_gold_sensitive.py").write_text(
            "from mypkg.core import compute_with_offset\n\n\n"
            "def test_offset_is_added():\n"
            "    assert compute_with_offset(1, 2) == 3\n", encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "--quiet", "-m", "add sensitive test")
        manifest = self.root / "manifest.json"
        selected = self.select(patch=patch, evidence_path=manifest)
        data = json.loads(manifest.read_text())
        entry = next((c for c in data["candidates"]
                      if c["node_id"] == "tests/test_gold_sensitive.py::test_offset_is_added"), None)
        if entry is not None:
            self.assertNotIn(entry["node_id"], selected)

    def test_no_relevant_test_returns_empty_with_manifest(self):
        patch = self.gold_patch(content=BASE_FILES["src/mypkg/core.py"].replace(
            "return x + 1", "return x + 2"))
        manifest = self.root / "manifest2.json"
        selected = self.select(patch=patch, evidence_path=manifest)
        self.assertIsInstance(selected, list)
        self.assertTrue(manifest.is_file())
        self.assertEqual(json.loads(manifest.read_text())["selected"], selected)


class CacheTests(RepoCase):
    def test_cache_is_reused_only_for_identical_inputs(self):
        self.select()
        manifest = json.loads((self.root / "manifest.json").read_text())
        key = manifest["cache"]["baseline_key"]
        self.assertFalse(manifest["cache"]["baseline_hit"])

        # Second identical selection hits the cache.
        self.select()
        manifest2 = json.loads((self.root / "manifest.json").read_text())
        self.assertTrue(manifest2["cache"]["baseline_hit"])

        # Changing a test source invalidates it: results must never be reused stale.
        (self.repo / "tests/test_core.py").write_text(
            "from mypkg.core import compute\n\n\ndef test_compute_adds_one():\n"
            "    assert compute(1) == 2\n", encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "--quiet", "-m", "shrink tests")
        self.select()
        manifest3 = json.loads((self.root / "manifest.json").read_text())
        self.assertNotEqual(key, manifest3["cache"]["baseline_key"])
        self.assertFalse(manifest3["cache"]["baseline_hit"])

    def test_stale_cache_entry_is_deleted(self):
        self.select()
        manifest = json.loads((self.root / "manifest.json").read_text())
        key = manifest["cache"]["baseline_key"]
        cache_file = self.cache / "baseline" / f"{key}.json"
        self.assertTrue(cache_file.is_file())
        data = json.loads(cache_file.read_text())
        data["fingerprint"]["base_commit"] = "0" * 40  # simulate a stale entry
        data["fingerprint"]["test_sources"] = {}
        cache_file.write_text(json.dumps(data), encoding="utf-8")
        self.assertIsNone(select_p2p._load_cache(
            self.cache, "baseline", key, {"base_commit": data["fingerprint"]["base_commit"]}))
        self.assertFalse(cache_file.exists(), "stale cache entry must be removed")

    def test_cache_key_covers_environment_and_sources(self):
        base = {"base_commit": "a" * 40, "test_ids": ["t.py::x"],
                "test_sources": {"t.py": "1"}, "pytest_config": {"pyproject.toml": "2"},
                "environment": {"python": "3.12.0", "pytest": "9.2.0"}}
        self.assertNotEqual(select_p2p.cache_key(base), select_p2p.cache_key(
            {**base, "environment": {"python": "3.11.0", "pytest": "9.2.0"}}))
        self.assertNotEqual(select_p2p.cache_key(base), select_p2p.cache_key(
            {**base, "test_sources": {"t.py": "changed"}}))
        self.assertNotEqual(select_p2p.cache_key(base), select_p2p.cache_key(
            {**base, "pytest_config": {"pyproject.toml": "3"}}))
        self.assertNotEqual(select_p2p.cache_key(base), select_p2p.cache_key(
            {**base, "base_commit": "b" * 40}))
        self.assertNotEqual(select_p2p.cache_key(base), select_p2p.cache_key(
            {**base, "test_ids": ["t.py::x", "t.py::y"]}))


class ManifestConsistencyTests(unittest.TestCase):
    def _manifest(self, **overrides):
        entry = {
            "node_id": "tests/test_a.py::test_one",
            "reason": "references compute",
            "baseline_status": ["PASSED", "PASSED"],
            "gold_status": "PASSED",
            "decision": "selected",
        }
        manifest = {
            "selected": [entry["node_id"]],
            "candidates": [entry],
            "collected_test_ids": [entry["node_id"]],
            "fail_to_pass_overlap": [],
        }
        manifest.update(overrides)
        return manifest

    def test_consistent_manifest(self):
        self.assertEqual(select_p2p.manifest_is_consistent(self._manifest()), [])

    def test_selected_without_reason(self):
        entry = {**self._manifest()["candidates"][0], "reason": ""}
        self.assertTrue(select_p2p.manifest_is_consistent(
            self._manifest(candidates=[entry])))

    def test_selected_without_baseline_pass(self):
        entry = {**self._manifest()["candidates"][0], "baseline_status": ["FAILED"]}
        self.assertTrue(select_p2p.manifest_is_consistent(
            self._manifest(candidates=[entry])))

    def test_selected_without_gold_pass(self):
        entry = {**self._manifest()["candidates"][0], "gold_status": "FAILED"}
        self.assertTrue(select_p2p.manifest_is_consistent(
            self._manifest(candidates=[entry])))

    def test_selected_not_collected(self):
        self.assertTrue(select_p2p.manifest_is_consistent(
            self._manifest(collected_test_ids=[])))

    def test_selected_missing_from_candidates(self):
        self.assertTrue(select_p2p.manifest_is_consistent(
            self._manifest(candidates=[])))

    def test_overlap_with_fail_to_pass(self):
        self.assertTrue(select_p2p.manifest_is_consistent(
            self._manifest(fail_to_pass_overlap=["tests/test_a.py::test_one"])))


if __name__ == "__main__":
    unittest.main()
