"""Regression tests for telemetry persistence (phase 4B requirement 6).

Covers append/update semantics, rejected-attempt auditing, atomic writes, raw provider
usage preservation and the rule that unreported token/cost values stay unknown rather
than being fabricated as zero.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.telemetry import PipelineRun, TaskTelemetry, load_run, write_run


def _task(instance_id, **kwargs):
    return TaskTelemetry(instance_id=instance_id, model="test-model", **kwargs)


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "results" / "pipeline_run.json"

    def test_second_run_appends_without_losing_the_first(self):
        write_run(PipelineRun(pipeline="forgebench/test", tasks=[_task("task-a")]), self.path)
        write_run(PipelineRun(pipeline="forgebench/test", tasks=[_task("task-b")]), self.path)
        data = json.loads(self.path.read_text())
        ids = [t["instance_id"] for t in data["tasks"]]
        self.assertEqual(ids, ["task-a", "task-b"])

    def test_third_run_updates_in_place_without_duplication(self):
        write_run(PipelineRun(pipeline="forgebench/test", tasks=[_task("task-a", attempts=1)]), self.path)
        write_run(PipelineRun(pipeline="forgebench/test", tasks=[_task("task-b")]), self.path)
        write_run(PipelineRun(pipeline="forgebench/test", tasks=[_task("task-a", attempts=3)]), self.path)
        data = json.loads(self.path.read_text())
        ids = [t["instance_id"] for t in data["tasks"]]
        self.assertEqual(ids, ["task-a", "task-b"], "updating must not duplicate or reorder records")
        self.assertEqual(data["tasks"][0]["attempts"], 3)

    def test_rejected_attempts_are_auditable(self):
        task = _task("task-a")
        task.attempts = 2
        task.record_rejection(1, "gate: no pass-to-pass regression tests were collected")
        task.record_rejection(2, "validation failed: oracle reward is 0.5")
        write_run(PipelineRun(pipeline="forgebench/test", tasks=[task]), self.path)
        stored = json.loads(self.path.read_text())["tasks"][0]
        self.assertEqual(len(stored["rejected_attempts"]), 2)
        self.assertEqual(stored["rejected_attempts"][0]["attempt"], 1)
        self.assertIn("pass-to-pass", stored["rejected_attempts"][0]["error"])

    def test_atomic_write_leaves_previous_document_intact(self):
        write_run(PipelineRun(pipeline="forgebench/test", tasks=[_task("task-a")]), self.path)
        before = self.path.read_bytes()
        with patch.object(Path, "write_text", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                write_run(PipelineRun(pipeline="forgebench/test", tasks=[_task("task-b")]), self.path)
        self.assertEqual(self.path.read_bytes(), before, "a failed write must not corrupt the file")
        self.assertFalse(self.path.with_suffix(".json.tmp").exists(), "temporary file must be cleaned up")
        self.assertIsNotNone(load_run(self.path))

    def test_provider_usage_is_preserved(self):
        task = _task("task-a")
        task.record_call(100, 20, 50, raw={"n_input_tokens": 100, "n_output_tokens": 20,
                                           "cache_read_input_tokens": 50, "model": "haiku"})
        task.record_call(30, 5, 0, raw={"n_input_tokens": 30, "n_output_tokens": 5,
                                        "cache_read_input_tokens": 0})
        self.assertEqual(task.n_input_tokens, 130)
        self.assertEqual(task.n_output_tokens, 25)
        self.assertEqual(task.n_cache_tokens, 50)
        self.assertEqual(task.provider_usage["n_input_tokens"], 130)
        self.assertEqual(task.provider_usage["cache_read_input_tokens"], 50)
        self.assertEqual(task.provider_usage["model"], "haiku")
        self.assertEqual(task.model_calls, 2)

    def test_unreported_usage_is_not_fabricated(self):
        task = _task("task-a")
        task.record_call(None, None, None, note="provider returned no usage")
        self.assertIsNone(task.n_input_tokens)
        self.assertIsNone(task.n_output_tokens)
        self.assertIsNone(task.n_cache_tokens)
        self.assertIn("no usage", task.usage_notes)
        self.assertEqual(task.provider_usage, {})


if __name__ == "__main__":
    unittest.main()
