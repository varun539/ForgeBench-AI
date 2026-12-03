"""Tests for scripts/bench_report.py (trajectory copy + resolve@3 + infra classification).

Uses synthetic Harbor output so the resolve rate and the rule that infrastructure
failures are excluded (not counted as model misses) are verified without API spend.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bench_report  # noqa: E402

MODEL = "anthropic/claude-haiku-5-5"
AGENT = "terminus-2"


def _result(reward, *, agent=AGENT, model_info="claude-haiku-5-5", exc=None, checksum="abc123"):
    return {
        "task_checksum": checksum,
        "agent_info": {"name": agent, "model_info": {"model_name": model_info} if model_info else None},
        "agent_result": {"n_input_tokens": 10, "n_output_tokens": 5, "n_cache_tokens": 0, "cost_usd": 0.01},
        "verifier_result": {"rewards": {"reward": reward}},
        "exception_info": exc,
    }


def _write_rollout(run: Path, iid: str, n: int, result: dict):
    d = run / "trajectory" / iid / MODEL / f"rollout_{n}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "result.json").write_text(json.dumps(result), encoding="utf-8")
    (d / "verifier").mkdir(exist_ok=True)
    (d / "verifier" / "reward.json").write_text(json.dumps({"reward": result["verifier_result"]["rewards"]["reward"]}), encoding="utf-8")
    (d / "verifier" / "grading_details.json").write_text(json.dumps({"reward": result["verifier_result"]["rewards"]["reward"]}), encoding="utf-8")
    return d


class BenchReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sub = self.root / "submission"
        pkg = self.sub / "generated_tasks" / "pallets__click-0001-prog-placeholder"
        pkg.mkdir(parents=True)
        (pkg / "task.toml").write_text("[metadata]\nname='x'\n", encoding="utf-8")
        self.iid = pkg.name
        self.run = self.root / "bench" / self.iid
        self.run.mkdir(parents=True)

    def test_resolve_and_infra_classification(self):
        # rollout 1 resolved, 2 unresolved (timeout counts as miss), 3 infra (null reward)
        _write_rollout(self.run, self.iid, 1, _result(1.0))
        _write_rollout(self.run, self.iid, 2, _result(0.0, exc="agent timeout after 3600s"))
        _write_rollout(self.run, self.iid, 3, _result(None))

        report = bench_report.process(self.sub, [self.run], AGENT, MODEL, 3)
        t = report["tasks"][0]
        self.assertEqual(t["valid"], 2)            # infra excluded from denominator
        self.assertEqual(t["resolved"], 1)
        self.assertAlmostEqual(t["resolve_at_k"], 0.5)
        self.assertEqual(len(t["infra_failures"]), 1)
        self.assertEqual(t["infra_failures"][0]["rollout"], "rollout_3")

        # trajectories copied for the two valid rollouts, renumbered 1..2
        copied = sorted((self.sub / "trajectory" / self.iid / MODEL).iterdir())
        self.assertEqual([c.name for c in copied], ["rollout_1", "rollout_2"])
        for c in copied:
            self.assertTrue((c / "result.json").is_file())
            self.assertTrue((c / "verifier" / "reward.json").is_file())
            self.assertTrue((c / "verifier" / "grading_details.json").is_file())

    def test_agent_mismatch_is_infra(self):
        _write_rollout(self.run, self.iid, 1, _result(1.0, agent="nop"))
        report = bench_report.process(self.sub, [self.run], AGENT, MODEL, 3)
        t = report["tasks"][0]
        self.assertEqual(t["valid"], 0)
        self.assertEqual(len(t["infra_failures"]), 1)
        self.assertIn("agent mismatch", t["infra_failures"][0]["reason"])

    def test_render_md_has_table(self):
        _write_rollout(self.run, self.iid, 1, _result(1.0))
        report = bench_report.process(self.sub, [self.run], AGENT, MODEL, 3)
        md = bench_report.render_md(report)
        self.assertIn("| Task | Rollout 1 | Rollout 2 | Rollout 3 | Resolve@3 |", md)
        self.assertIn("1/3", md)


if __name__ == "__main__":
    unittest.main()