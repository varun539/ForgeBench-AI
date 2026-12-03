"""The task factory: generate → package → validate → telemetry.

Feature-agnostic. Each feature is described by the same ``Feature``/fixture contract
and flows through the same stages. A task is accepted only when every gate passes:

* the gold patch applies to the pinned baseline and is disjoint from the test patch;
* the feature has fail-to-pass tests (derived by execution, never authored by hand);
* pass-to-pass regression tests were actually collected, pass at the pristine
  baseline (repeated) and pass with the gold applied;
* structure lint passes;
* Harbor oracle scores 1.0 and nop scores 0.0;
* a real mutation of the gold is detected by the feature tests;
* the repository's existing suite is healthy at the pinned baseline.

Infrastructure failures (no Docker daemon, no grading artifact) are reported as
``infra_error`` instead of being converted into a test reward.

Packages that pass every gate move to ``<out>/accepted`` (and mirror to ``<out>``
for the submission layout); failed attempts are preserved under ``<out>/rejected``
with their evidence.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

from pipeline import config, generate, select_p2p
from pipeline.generate import (
    DraftProvider, FixtureDraftProvider, GenerationError, ModelDraftProvider,
)
from pipeline.telemetry import PipelineRun, TaskTelemetry, write_run
from pipeline.validate import base_health, validate_package


class FactoryError(RuntimeError):
    pass


def _load_fixture_feature(fixture_dir: Path):
    """Build a lightweight feature object from feature.json for the fixture provider."""
    data = json.loads((Path(fixture_dir) / "feature.json").read_text(encoding="utf-8"))

    class _F:
        pass

    f = _F()
    f.slug = data["slug"]
    f.category = data.get("category", "")
    f.title = data.get("title", data["slug"])
    f.source_files_to_modify = data.get("source_files_to_modify", [])
    f.source_files_to_add = data.get("source_files_to_add", [])
    f.regression_test_files = data.get("regression_test_files", [])
    f.new_test_file = data.get("new_test_file", "")
    f.instruction_md = (Path(fixture_dir) / "instruction.md").read_text(encoding="utf-8")
    return f


# ─── final task selection ──────────────────────────────────────────

def load_task_selection(path: Path | None = None, *, require: bool = False) -> dict:
    """Load the configurable final task-selection input.

    ``pipeline/task_selection.json`` lists the fixtures that go into the final five,
    the fixtures that are excluded (with the audit reason) and any reserved slot for a
    replacement feature. The file is data, not code: the replacement can be inserted
    after review without touching the factory.
    """
    path = Path(path) if path else config.TASK_SELECTION
    if not path.is_file():
        if require:
            raise FactoryError(f"task selection file not found: {path}")
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise FactoryError(f"invalid task selection {path}: {exc}") from exc
    included = data.get("included") or []
    excluded = data.get("excluded") or []
    excluded_slugs = {e["slug"] if isinstance(e, dict) else e for e in excluded}
    both = sorted(set(included) & excluded_slugs)
    if both:
        raise FactoryError(f"feature(s) both included and excluded: {both}")
    data["excluded_slugs"] = excluded_slugs
    return data


def selected_fixture_dirs(selection: dict, fixture_root: Path | str) -> list[Path]:
    """Fixture directories enabled by the selection, in declared order."""
    root = Path(fixture_root)
    dirs: list[Path] = []
    for slug in selection.get("included") or []:
        d = root / slug
        if not (d / "feature.json").is_file():
            raise FactoryError(f"selected feature has no fixture input: {d}")
        dirs.append(d)
    replacement = selection.get("replacement")
    if replacement:
        d = root / replacement
        if not (d / "feature.json").is_file():
            raise FactoryError(f"replacement feature has no fixture input: {d}")
        dirs.append(d)
    return dirs


def _pick_repo(repo: Path | None) -> Path:
    import subprocess, tempfile
    repo = Path(repo) if repo else (config.ROOT / "repositories" / "click")
    if not (repo / ".git").exists():
        raise FactoryError(f"repository at {repo} is not a git checkout")
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    if head != config.BASE_COMMIT:
        raise FactoryError(f"repository HEAD {head[:12]} != pinned base {config.BASE_COMMIT[:12]}")
    # The shared checkout may carry an uncommitted pre-existing modification (e.g. Task 002).
    # Never touch it: build a clean clone at the pinned commit for generation work instead.
    status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                            capture_output=True, text=True).stdout.strip()
    if status:
        clean = Path(tempfile.mkdtemp(prefix="fb-repo-")) / "repo"
        r = subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", str(repo), str(clean)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise FactoryError(f"clean clone failed: {r.stderr[:200]}")
        r = subprocess.run(["git", "-C", str(clean), "checkout", "--quiet", "--detach", config.BASE_COMMIT],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise FactoryError(f"clean checkout failed: {r.stderr[:200]}")
        return clean
    return repo


def _telemetry_model(fixture_dirs, model: str | None) -> str:
    return "fixture/reused-certified-material" if fixture_dirs else (model or config.GENERATION_MODEL)


def run_factory(
    *,
    out_dir: Path,
    n: int = 5,
    feature_slug: str | None = None,
    max_attempts: int = config.GENERATE_MAX_ATTEMPTS,
    dry_run: bool = False,
    fixture_dirs: list[Path] | None = None,
    repo: Path | None = None,
    model: str | None = None,
    run_id: str | None = None,
    selection_path: Path | None = None,
    check_base_health: bool = True,
    max_tests: int | None = None,
) -> dict:
    """Generate up to ``n`` validated packages. Returns a summary dict.

    When no ``fixture_dirs`` are passed, the fixtures enabled by
    ``pipeline/task_selection.json`` are used, so the final five are decided by that
    configurable selection file rather than by directory order.
    """
    out_dir = Path(out_dir)
    accepted_dir = out_dir / "accepted"
    rejected_dir = out_dir / "rejected"
    for d in (accepted_dir, rejected_dir):
        d.mkdir(parents=True, exist_ok=True)

    selection: dict = {}
    if not fixture_dirs and not run_id:
        selection = load_task_selection(selection_path, require=True)
        fixture_dirs = selected_fixture_dirs(selection, config.ROOT / "fixtures")

    repo_path = _pick_repo(repo)
    features: list = []
    providers: list = []

    if fixture_dirs:
        for fx in fixture_dirs:
            fx = Path(fx)
            features.append(_load_fixture_feature(fx))
            providers.append(FixtureDraftProvider(fx))
    elif run_id:
        from pipeline.coding_common import load_features
        from pipeline.explore import load_run

        workspace, _meta = load_run(run_id)
        provider = ModelDraftProvider(model)
        features = load_features(run_id)
        providers = [provider] * len(features)
        repo_path = (workspace / "repo").resolve()
    else:
        raise FactoryError("provide fixture directory(s), a run id, or a task selection")

    if feature_slug:
        matched = [(f, p) for f, p in zip(features, providers) if f.slug == feature_slug]
        if not matched:
            raise FactoryError(f"no feature named {feature_slug}")
        features, providers = [m[0] for m in matched], [m[1] for m in matched]

    features = features[:n]
    providers = providers[:n]

    # Gate: the baseline repository must build and its existing suite must pass.
    health: dict = {}
    if check_base_health:
        health = base_health(repo_path, config.BASE_COMMIT)
        if not health.get("healthy"):
            raise FactoryError(
                "baseline health gate failed: " + (health.get("error")
                                                   or health.get("summary", "unknown failure")))

    run = PipelineRun(pipeline="forgebench/phase4b-factory")
    summary = {"accepted": [], "rejected": [], "telemetry": [], "gates": {},
               "selection": {"included": [f.slug for f in features],
                             "excluded": sorted(selection.get("excluded_slugs", []))},
               "base_health": health}
    model_name = _telemetry_model(fixture_dirs, model)

    for index, (feature, provider) in enumerate(zip(features, providers), 1):
        telemetry = TaskTelemetry(
            instance_id=f"{config.INSTANCE_ID_PREFIX}-{index:04d}-{feature.slug}",
            model=model_name,
            attempts=0,
        )
        feature_work = rejected_dir / f"{index:04d}-{feature.slug}"
        feature_work.mkdir(parents=True, exist_ok=True)

        last_error = None
        for attempt in range(1, max_attempts + 1):
            telemetry.attempts = attempt
            attempt_dir = feature_work / f"attempt_{attempt}"
            if attempt_dir.exists():
                shutil.rmtree(attempt_dir)
            attempt_dir.mkdir(parents=True)
            started = time.monotonic()
            try:
                draft = generate.generate_draft(
                    feature, index, provider=provider, repo=repo_path,
                    workdir=attempt_dir, telemetry=telemetry,
                )
                summary["gates"].setdefault(feature.slug, {})["fail_to_pass"] = len(draft.fail_to_pass)

                p2p = select_p2p.select_p2p(
                    draft.gold_patch, repo_path,
                    evidence_path=attempt_dir / "p2p_manifest.json",
                    cache_dir=config.P2P_CACHE_DIR,
                    feature_slug=feature.slug,
                    declared_test_files=list(getattr(feature, "regression_test_files", []) or []),
                    fail_to_pass=draft.fail_to_pass,
                    registry_path=config.P2P_REGISTRY,
                    max_tests=max_tests,
                    stability_runs=config.P2P_STABILITY_RUNS,
                )
                (attempt_dir / "p2p.json").write_text(json.dumps(p2p, indent=2), encoding="utf-8")
                if not p2p:
                    raise GenerationError(
                        "gate: no pass-to-pass regression tests were collected "
                        "(see p2p_manifest.json for every rejected candidate)")
                summary["gates"][feature.slug]["pass_to_pass"] = len(p2p)

                pkg = generate.write_package(draft, p2p, attempt_dir / "package", telemetry=telemetry)

                if dry_run:
                    from pipeline.validate import lint, manifest_gates
                    errs = manifest_gates(pkg) + lint(pkg)
                    (attempt_dir / "lint.json").write_text(json.dumps(errs, indent=2), encoding="utf-8")
                    if errs:
                        raise GenerationError("lint: " + "; ".join(errs))
                    result = {"dry_run": True, "instance_id": pkg.name, "lint_ok": True,
                              "fail_to_pass": len(draft.fail_to_pass), "pass_to_pass": len(p2p)}
                else:
                    result = validate_package(pkg, attempt_dir / "validation", repo=repo_path)
                    payload = result.model_dump()
                    (attempt_dir / "validation.json").write_text(json.dumps(payload, indent=2),
                                                                 encoding="utf-8")
                    summary["gates"][feature.slug]["validation"] = {
                        "oracle": result.oracle_reward, "nop": result.nop_reward,
                        "mutation": result.mutation.get("detected") if result.mutation else None,
                        "infra_error": result.infra_error,
                    }
                    if not result.ok:
                        raise GenerationError(
                            "validation failed: " + "; ".join(result.errors or [])
                            + ("" if not result.infra_error else f" [infra: {result.infra_error}]")
                        )
                    (attempt_dir / "mutation.json").write_text(
                        json.dumps(result.mutation, indent=2), encoding="utf-8")

                dest = accepted_dir / pkg.name
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(pkg, dest)
                top = out_dir / pkg.name
                if top.exists():
                    shutil.rmtree(top)
                shutil.copytree(pkg, top)
                summary["accepted"].append({
                    "instance_id": pkg.name, "attempt": attempt,
                    "fail_to_pass": len(draft.fail_to_pass),
                    "pass_to_pass": len(p2p),
                    "mutation": (result.mutation if not dry_run else None),
                })
                last_error = None
                break
            except (GenerationError, ValueError, OSError) as exc:
                last_error = str(exc)
                telemetry.record_rejection(attempt, last_error)
                (attempt_dir / "error.txt").write_text(last_error, encoding="utf-8")
            finally:
                telemetry.wall_seconds += round(time.monotonic() - started, 2)

        if last_error is not None:
            summary["rejected"].append({"feature": feature.slug, "attempts": telemetry.attempts,
                                        "error": last_error})
        summary["telemetry"].append(telemetry.model_dump())
        run.tasks.append(telemetry)

    write_run(run, out_dir / "pipeline_run.json")
    summary["pipeline_run"] = str(out_dir / "pipeline_run.json")
    return summary
