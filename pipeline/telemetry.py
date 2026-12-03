"""Per-task resource telemetry, written to results/pipeline_run.json.

Schema follows kit/SUBMISSION.md section 3b. Three rules matter for honesty:

* **Unknown stays unknown.** Token counts default to ``None``, not ``0``: a provider
  that did not report usage must not look like a free call. ``usage_notes`` records
  why a value is missing.
* **Provider data is preserved verbatim.** ``provider_usage`` keeps the raw counters
  a provider returned, so a later reviewer can re-derive the totals.
* **Writes are atomic and never lose earlier records.** ``write_run`` merges by
  ``instance_id`` (append new, replace same id once) through a temporary file that is
  renamed into place, so a crash cannot leave a partial JSON document.
"""
from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field


class RejectedAttempt(BaseModel):
    """One generate-and-check cycle that did not produce an acceptable task."""

    attempt: int
    error: str


class TaskTelemetry(BaseModel):
    """One row of pipeline_run.json."""

    instance_id: str
    model: str
    wall_seconds: float = 0.0
    model_calls: int = 0
    attempts: int = 0  # generate-and-check cycles needed to land the task
    n_input_tokens: int | None = None  # None = provider did not report usage
    n_output_tokens: int | None = None
    n_cache_tokens: int | None = None
    provider_usage: dict = Field(default_factory=dict)  # raw provider counters, unmodified
    usage_notes: str = ""
    rejected_attempts: list[RejectedAttempt] = Field(default_factory=list)

    def record_call(self, input_tokens: int | None, output_tokens: int | None,
                    cache_tokens: int | None = None, *, raw: dict | None = None,
                    note: str = "") -> None:
        """Add one model call's usage to this task's totals.

        ``None`` means "not reported": the total stays unknown unless a provider
        later reports a number, and the reason is recorded in ``usage_notes``.
        """
        self.model_calls += 1
        if input_tokens is None or output_tokens is None:
            self.usage_notes = (self.usage_notes + "; " if self.usage_notes else "") + (
                note or "provider did not report token usage for at least one call")
            return
        self.n_input_tokens = (self.n_input_tokens or 0) + int(input_tokens)
        self.n_output_tokens = (self.n_output_tokens or 0) + int(output_tokens)
        if cache_tokens is not None:
            self.n_cache_tokens = (self.n_cache_tokens or 0) + int(cache_tokens)
        if raw:
            self.provider_usage = _merge_usage(self.provider_usage, raw)

    def record_rejection(self, attempt: int, error: str) -> None:
        self.rejected_attempts.append(RejectedAttempt(attempt=attempt, error=error))


class PipelineRun(BaseModel):
    """Top-level object of pipeline_run.json."""

    pipeline: str  # "<team>/<version>"
    tasks: list[TaskTelemetry] = Field(default_factory=list)


def _merge_usage(existing: dict, incoming: dict) -> dict:
    """Merge raw provider counters, summing numbers and keeping other values."""
    merged = dict(existing)
    for key, value in incoming.items():
        if isinstance(value, (int, float)) and isinstance(merged.get(key), (int, float)):
            merged[key] = merged[key] + value
        else:
            merged[key] = value
    return merged


def load_run(path: Path) -> PipelineRun | None:
    """Load existing pipeline_run.json if it exists and is valid."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return PipelineRun.model_validate(data)
    except (json.JSONDecodeError, OSError, ValueError):
        return None


def merge_run(existing: PipelineRun | None, run: PipelineRun) -> PipelineRun:
    """Merge two runs by instance_id: new ids append, an existing id updates once."""
    if existing is None:
        return run
    incoming = {t.instance_id: t for t in run.tasks}
    merged: list[TaskTelemetry] = []
    seen: set[str] = set()
    for task in existing.tasks:
        if task.instance_id in seen:
            continue
        merged.append(incoming.get(task.instance_id, task))
        seen.add(task.instance_id)
    for task in run.tasks:
        if task.instance_id in seen:
            continue
        merged.append(task)
        seen.add(task.instance_id)
    return PipelineRun(pipeline=run.pipeline, tasks=merged)


def write_run(run: PipelineRun, path: Path) -> None:
    """Write ``run`` to ``path`` atomically, merging with any existing document."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged = merge_run(load_run(path), run)

    payload = json.dumps(merged.model_dump(), indent=2) + "\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(path)  # atomic on the same filesystem
    finally:
        if tmp.exists():
            tmp.unlink()
