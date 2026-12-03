"""Stage 2: turn one selected feature into a validated ``TaskDraft``.

Design
------
Generation and validation are kept separate. A provider only *proposes* raw
material (spec text, complete source files, test files). Everything after that —
building unified diffs, checking they apply to the pinned commit, proving the
feature is genuinely missing, and deriving the fail-to-pass manifest by actually
running the tests — is application code that execution confirms.

Two providers implement the same ``DraftProvider`` protocol:

* ``ModelDraftProvider``  — authors the draft with the Claude Agent SDK
  (``pipeline.agent.run_stage``). Needs credentials; not exercised offline.
* ``FixtureDraftProvider`` — reads *structured feature input* from a directory
  (``feature.json`` + ``instruction.md`` + ``gold/<path>`` + ``tests/<path>``).
  Used for the deterministic end-to-end engine demo and tests.

The output is always a validated ``TaskDraft`` (never raw model text). Packaging
is delegated to ``pipeline.package_writer.write_package``.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field, field_validator

from pipeline import config
try:
    from pipeline.coding_common import SourceChange
except ImportError:
    class SourceChange(BaseModel):
        path: str
        content: str
try:
    from pipeline.spec import FeatureSpec
except ImportError:
    FeatureSpec = None
from pipeline.telemetry import TaskTelemetry


# ─── draft schemas ──────────────────────────────────────────────────

class TestFile(BaseModel):
    """A complete test file to add at ``path`` (repo-relative)."""

    path: str
    content: str


class RawDraft(BaseModel):
    """A provider's proposal, before any application-side validation."""

    feature_slug: str
    instruction_md: str
    source_changes: list[SourceChange] = Field(default_factory=list)
    test_files: list[TestFile] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)


class TaskDraft(BaseModel):
    """Everything the engine has *validated* for one task, before packaging."""

    instance_id: str  # pallets__click-0001-<kebab-slug>
    instruction_md: str
    gold_patch: str  # unified diff, source files only
    test_patch: str  # unified diff, test files only (disjoint from gold_patch)
    fail_to_pass: list[str] = Field(default_factory=list)  # derived by execution
    pass_to_pass: list[str] = Field(default_factory=list)  # filled by select_p2p
    evidence: dict = Field(default_factory=dict)  # derivation record kept for audit

    @field_validator("instance_id")
    @classmethod
    def _iid(cls, v: str) -> str:
        if not re.fullmatch(r"[a-z0-9_]+__[a-z0-9_]+-\d{4}-[a-z0-9-]+", v):
            raise ValueError(f"invalid instance_id: {v!r}")
        return v


class GenerationError(RuntimeError):
    """The provider produced material that failed application-side checks."""


# ─── providers ──────────────────────────────────────────────────────

@runtime_checkable
class DraftProvider(Protocol):
    def generate(self, feature, repo: Path, telemetry: TaskTelemetry | None = None) -> RawDraft:  # feature: propose.Feature
        ...


class FixtureDraftProvider:
    """Structured-feature-input provider (offline, deterministic).

    Directory layout::

        feature.json      # Feature.model_dump()  (slug, paths, new_test_file, ...)
        instruction.md    # the spec shown to the solver
        gold/<relpath>    # complete new contents for each modified source file
        tests/<relpath>   # complete new contents for each added test file
    """

    def __init__(self, fixture_dir: Path):
        self.dir = Path(fixture_dir)

    def generate(self, feature, repo: Path, telemetry: TaskTelemetry | None = None) -> RawDraft:
        feature_data = json.loads((self.dir / "feature.json").read_text(encoding="utf-8"))
        instruction = (self.dir / "instruction.md").read_text(encoding="utf-8")
        changes: list[SourceChange] = []
        for path in feature_data.get("source_files_to_modify", []) + feature_data.get("source_files_to_add", []):
            src = self.dir / "gold" / path
            if not src.is_file():
                raise GenerationError(f"fixture missing gold/{path}")
            changes.append(SourceChange(path=path, content=src.read_text(encoding="utf-8")))
        tests: list[TestFile] = []
        tests_dir = self.dir / "tests"
        if tests_dir.is_dir():
            for src in sorted(tests_dir.rglob("*")):
                if src.is_file():
                    rel = src.relative_to(tests_dir).as_posix()
                    tests.append(TestFile(path=rel, content=src.read_text(encoding="utf-8")))
        return RawDraft(
            feature_slug=feature_data["slug"],
            instruction_md=instruction,
            source_changes=changes,
            test_files=tests,
        )


class ModelDraftProvider:
    """Author a draft with the Claude Agent SDK. Needs ANTHROPIC_API_KEY."""

    def __init__(self, model: str | None = None):
        self.model = model or config.GENERATION_MODEL

    def generate(self, feature, repo: Path, telemetry: TaskTelemetry | None = None) -> RawDraft:  # pragma: no cover - needs a live model
        import asyncio

        from pipeline.agent import BASE_RULES, EventLog, run_stage

        system = (
            "You are a senior engineer implementing a new feature for the Python library click. "
            "Return COMPLETE replacement source files and a COMPLETE new test file. Do not edit tests "
            "other than the new test file. Preserve existing behavior.\n\n" + BASE_RULES
        )
        prompt = (
            "Implement this feature against the pinned commit. Repository is ./repo.\n"
            "Return: instruction_md (the spec, already provided — echo it), source_changes (complete "
            "new contents for each modified source file), and test_files (the new pytest file).\n\n"
            "SPEC:\n" + (feature.model_dump_json(indent=2) if hasattr(feature, "model_dump_json") else str(feature))
        )

        class _Out(BaseModel):
            source_changes: list[SourceChange]
            test_files: list[TestFile]

        workspace = Path(repo).parent
        log = EventLog(workspace / "events.jsonl")
        res = asyncio.run(run_stage(
            "generate", workspace, prompt, system, log, model=self.model,
            max_budget_usd=config.GENERATION_MAX_BUDGET_USD, max_turns=config.AGENT_MAX_TURNS,
            schema=_Out, tools=["Read", "Glob", "Grep", "Bash"],
        ))
        if res.status != "ok":
            raise GenerationError(f"model draft failed ({res.status}): {res.error}")
        if telemetry is not None:
            usage = res.usage or {}
            # Unknown usage stays unknown: never record a missing counter as 0.
            telemetry.record_call(
                usage.get("n_input_tokens"), usage.get("n_output_tokens"),
                usage.get("n_cache_tokens"), raw=usage or None,
                note="model provider returned no usage for this session",
            )
            if usage.get("queries"):
                telemetry.model_calls += int(usage["queries"]) - 1
        return RawDraft(
            feature_slug=feature.slug,
            instruction_md="",  # filled by caller from the spec's instruction.md
            source_changes=res.data.source_changes,
            test_files=res.data.test_files,
        )


# ─── helpers: diffs, scratch repos, pytest ─────────────────────────

def _git(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True, timeout=config.CLONE_TIMEOUT_SEC)


def build_gold_patch(repo: Path, changes: list[SourceChange]) -> str:
    """Unified diff from complete source files, anchored on the repo's current content."""
    chunks: list[str] = []
    for change in changes:
        target = repo / change.path
        exists = target.is_file()
        before = target.read_text(encoding="utf-8") if exists else ""
        chunks.append(f"diff --git a/{change.path} b/{change.path}\n")
        if not exists:
            chunks.append("new file mode 100644\n")
        diff = difflib.unified_diff(
            before.splitlines(keepends=True),
            change.content.splitlines(keepends=True),
            fromfile=f"a/{change.path}" if exists else "/dev/null",
            tofile=f"b/{change.path}",
        )
        for line in diff:
            chunks.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
    return "".join(chunks)


def build_test_patch(tests: list[TestFile]) -> str:
    chunks: list[str] = []
    for tf in tests:
        chunks.append(f"diff --git a/{tf.path} b/{tf.path}\nnew file mode 100644\n--- /dev/null\n+++ b/{tf.path}\n")
        lines = tf.content.splitlines()
        chunks.append(f"@@ -0,0 +1,{len(lines)} @@\n")
        for line in lines:
            chunks.append("+" + line + "\n")
    return "".join(chunks)


def patch_paths(patch: str) -> list[str]:
    out: list[str] = []
    for line in patch.splitlines():
        m = re.match(r"^\+\+\+ b/(.+)$", line.strip())
        if m and m.group(1) != "/dev/null":
            out.append(m.group(1).strip())
    return list(dict.fromkeys(out))


def _scratch_clone(repo: Path, base: str, dest: Path) -> Path:
    r = _git("clone", "--quiet", "--no-hardlinks", str(repo), str(dest))
    if r.returncode != 0:
        raise GenerationError(f"scratch clone failed: {r.stderr[:400]}")
    r = _git("-C", str(dest), "checkout", "--quiet", "--detach", base)
    if r.returncode != 0:
        raise GenerationError(f"scratch checkout failed: {r.stderr[:400]}")
    return dest


def _apply_check(repo: Path, patch_text: str) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".diff", delete=False, encoding="utf-8", newline="\n") as fh:
        fh.write(patch_text)
        path = fh.name
    try:
        r = _git("-C", str(repo), "apply", "--check", path)
        if r.returncode != 0:
            raise GenerationError(f"patch does not apply cleanly: {r.stderr[:500]}")
    finally:
        os.unlink(path)


def _apply(repo: Path, patch_text: str) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".diff", delete=False, encoding="utf-8", newline="\n") as fh:
        fh.write(patch_text)
        path = fh.name
    try:
        r = _git("-C", str(repo), "apply", path)
        if r.returncode != 0:
            raise GenerationError(f"patch failed to apply: {r.stderr[:500]}")
    finally:
        os.unlink(path)


_PASS_LINE = re.compile(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\s+(\S+::\S+)")


def _run_pytest(repo: Path, test_files: list[str], timeout: int = 900) -> dict[str, str]:
    env = dict(os.environ)
    src = str((repo / "src").resolve())
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    present = [t for t in test_files if (repo / t).is_file()]
    print(f"DEBUG _run_pytest: repo={repo}, test_files={test_files}, present={present}", file=sys.stderr)
    if not present:
        print(f"DEBUG _run_pytest: no present files", file=sys.stderr)
        return {}
    r = subprocess.run(
        [sys.executable, "-m", "pytest", *present, "-rA", "--tb=short",
         "-p", "no:cacheprovider", "-o", "addopts="],
        cwd=str(repo), capture_output=True, text=True, env=env, timeout=timeout,
    )
    print(f"DEBUG _run_pytest: returncode={r.returncode}, stdout={r.stdout[:500] if r.stdout else ''}", file=sys.stderr)
    print(f"DEBUG _run_pytest: stderr={r.stderr[:500] if r.stderr else ''}", file=sys.stderr)
    results: dict[str, str] = {}
    for line in r.stdout.splitlines():
        m = _PASS_LINE.match(line.strip())
        if m:
            results[m.group(2)] = m.group(1)
    print(f"DEBUG _run_pytest: results={results}", file=sys.stderr)
    return results


# ─── core: materialize + validate + derive F2P ─────────────────────

def _validate_raw(raw: RawDraft, feature, repo: Path) -> None:
    errors: list[str] = []
    if raw.blockers:
        errors.append("provider reported blockers: " + "; ".join(raw.blockers))
    if not raw.instruction_md.strip():
        errors.append("instruction_md is empty")
    if not raw.source_changes:
        errors.append("no source changes")
    if not raw.test_files:
        errors.append("no test files")
    allowed = set(getattr(feature, "source_files_to_modify", [])) | set(getattr(feature, "source_files_to_add", []))
    if allowed:
        bad = [c.path for c in raw.source_changes if allowed and c.path not in allowed]
        if bad:
            errors.append(f"source changes outside the declared files: {bad}")
    seen = set()
    for c in raw.source_changes:
        if c.path in seen:
            errors.append(f"duplicate source path: {c.path}")
        seen.add(c.path)
        if not c.content.endswith("\n"):
            errors.append(f"source must end with a newline: {c.path}")
        if c.path.endswith(".py"):
            try:
                compile(c.content, c.path, "exec")
            except SyntaxError as exc:
                errors.append(f"invalid Python in {c.path}: {exc}")
    for tf in raw.test_files:
        if not tf.content.endswith("\n"):
            errors.append(f"test file must end with a newline: {tf.path}")
    if errors:
        raise GenerationError("; ".join(errors))


def generate_draft(
    idea: FeatureSpec | object,
    index: int,
    *,
    provider: DraftProvider,
    repo: Path,
    workdir: Path,
    telemetry: TaskTelemetry | None = None,
) -> TaskDraft:
    """Generate, validate, and manifest one task from ``idea``.

    ``idea`` must expose ``slug`` (a kebab-case feature slug). ``repo`` is a
    checkout of the pinned base commit. ``workdir`` receives artifacts/evidence.

    Raises GenerationError if the proposal cannot be materialized into a package
    whose gold patch applies and whose feature is genuinely absent at base.
    """
    started = time.monotonic()
    repo = Path(repo)
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    slug = getattr(idea, "slug", None) or getattr(idea, "feature_slug")
    instance_id = f"{config.INSTANCE_ID_PREFIX}-{index:04d}-{slug}"

    raw = provider.generate(idea, repo, telemetry=telemetry)
    if not raw.instruction_md.strip():
        # structured feature input supplies instruction.md; model provider may not echo it
        instr = getattr(idea, "instruction_md", "")
        raw.instruction_md = instr
    _validate_raw(raw, idea, repo)

    gold_patch = build_gold_patch(repo, raw.source_changes)
    test_patch = build_test_patch(raw.test_files)

    # gold and test patches must touch disjoint files
    shared = set(patch_paths(gold_patch)) & set(patch_paths(test_patch))
    if shared:
        raise GenerationError(f"gold and test patches edit the same file(s): {sorted(shared)}")

    base = _git("-C", str(repo), "rev-parse", "HEAD").stdout.strip()
    print(f"DEBUG: repo={repo}, base={base[:12]}", file=sys.stderr)
    print(f"DEBUG: gold_patch paths={patch_paths(gold_patch)}", file=sys.stderr)
    print(f"DEBUG: test_patch paths={patch_paths(test_patch)}", file=sys.stderr)
    print(f"DEBUG: test_rel={[tf.path for tf in raw.test_files]}", file=sys.stderr)

    # verify both patches apply to a fresh clone at base
    scratch = Path(tempfile.mkdtemp(prefix="fb-gen-"))
    try:
        clone = _scratch_clone(repo, base, scratch / "repo")
        print(f"DEBUG: clone HEAD={_git('-C', str(clone), 'rev-parse', 'HEAD').stdout.strip()[:12]}", file=sys.stderr)
        _apply_check(clone, gold_patch)
        _apply_check(clone, test_patch)

        test_rel = [tf.path for tf in raw.test_files]
        # base (nop): test patch only
        _apply(clone, test_patch)
        print(f"DEBUG: after test apply, test file exists={(clone / test_rel[0]).is_file() if test_rel else 'no test_rel'}", file=sys.stderr)
        base_status = _run_pytest(clone, test_rel)
        print(f"DEBUG: base_status={base_status}", file=sys.stderr)
        # gold (oracle): apply gold on top
        _apply(clone, gold_patch)
        print(f"DEBUG: after gold apply, test file exists={(clone / test_rel[0]).is_file() if test_rel else 'no test_rel'}", file=sys.stderr)
        gold_status = _run_pytest(clone, test_rel)
        print(f"DEBUG: gold_status={gold_status}", file=sys.stderr)
    finally:
        import shutil
        shutil.rmtree(scratch, ignore_errors=True)

    if not gold_status:
        raise GenerationError("no tests were collected/run against the gold implementation")

    fail_to_pass = sorted(
        tid for tid, st in gold_status.items()
        if st == "PASSED" and base_status.get(tid) != "PASSED"
    )
    if not fail_to_pass:
        raise GenerationError(
            "no fail-to-pass tests: the feature tests already pass at base (feature not genuinely missing)"
        )

    evidence = {
        "base_commit": base,
        "gold_patch_paths": patch_paths(gold_patch),
        "test_patch_paths": patch_paths(test_patch),
        "base_status": base_status,
        "gold_status": gold_status,
        "fail_to_pass": fail_to_pass,
    }
    (workdir / "derivation.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    (workdir / "gold.patch").write_text(gold_patch, encoding="utf-8")
    (workdir / "test.patch").write_text(test_patch, encoding="utf-8")

    if telemetry is not None:
        telemetry.instance_id = instance_id
        telemetry.wall_seconds += round(time.monotonic() - started, 2)

    return TaskDraft(
        instance_id=instance_id,
        instruction_md=raw.instruction_md,
        gold_patch=gold_patch,
        test_patch=test_patch,
        fail_to_pass=fail_to_pass,
        pass_to_pass=[],
        evidence=evidence,
    )


# ─── packaging (delegates to the reusable writer) ──────────────────

def write_package(
    draft: TaskDraft,
    pass_to_pass: list[str],
    out_dir: Path,
    telemetry: TaskTelemetry | None = None,
) -> Path:
    """Materialize an organizer-compatible Harbor package for ``draft``.

    Delegates to :func:`pipeline.package_writer.write_package`, which validates
    metadata, checks gold/test patch disjointness, and writes every required file
    atomically. This is the single packaging entry point used by the factory.
    """
    from pipeline.package_writer import PackageInputs, write_package as _write_harbor_package

    draft = draft.model_copy(update={"pass_to_pass": list(pass_to_pass)})
    inputs = PackageInputs(
        instance_id=draft.instance_id,
        source_repo=config.SOURCE_REPO,
        base_commit=config.BASE_COMMIT,
        license=config.LICENSE,
        programming_language=config.PROGRAMMING_LANGUAGE,
        feature_name=draft.instance_id.rsplit("-", 1)[-1],
        instruction_md=draft.instruction_md,
        gold_patch=draft.gold_patch,
        test_patch=draft.test_patch,
        fail_to_pass=draft.fail_to_pass,
        pass_to_pass=draft.pass_to_pass,
        telemetry=telemetry.model_dump() if telemetry else None,
    )
    return _write_harbor_package(inputs, out_dir)