"""Stage 3: choose pass-to-pass regression tests for the modules a gold patch touches.

Selection is evidence-backed, not name-similarity-backed:

1. ``relevance.changed_symbols`` compares the AST before/after the gold patch and
   reports the definitions whose implementation actually changed.
2. ``relevance.relevant_tests`` matches existing tests to those definitions through
   real imports and call references (see that module) and ranks them by how direct
   the evidence is. Candidate files are bounded by the reviewed module→test mapping
   in ``pipeline/p2p_registry.json`` and by the feature's declared regression files.
3. Each candidate is executed by its exact pytest node ID against a **pristine clone
   of the pinned baseline**, twice, to detect instability.
4. The survivors are executed by the same node IDs with the gold patch applied.
5. A test is selected only if it passes in every baseline run and with gold, and it
   is never allowed to overlap the fail-to-pass manifest.
6. Every selected test carries a documented reason and its node IDs are cached under
   a fingerprint that includes base commit, test IDs, test/conftest checksums, the
   Python and pytest versions and the effective pytest configuration. A cache entry
   whose fingerprint no longer matches is deleted, never reused.

Nothing here edits the repository: the pinned clone and the gold clone are temporary.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from pipeline import config, relevance
from pipeline.relevance import PatchError, TestHit, touched_files  # re-exported

__all__ = ["select_p2p", "touched_files", "cache_key", "manifest_is_consistent"]

CACHE_SCHEMA = "p2p-cache/2"
MANIFEST_SCHEMA = "p2p-manifest/2"

_STATUSES = ("PASSED", "FAILED", "ERROR", "SKIPPED", "XFAIL", "XPASS")
_PYTEST_ARGS = ["-rA", "--tb=no", "-q", "-p", "no:cacheprovider", "-o", "addopts="]


# ─── small helpers ─────────────────────────────────────────────────

def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          timeout=config.CLONE_TIMEOUT_SEC)


def _base_commit(repo: Path) -> str:
    r = _git(repo, "rev-parse", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else ""


def _pytest_version() -> str:
    try:
        import pytest
        return pytest.__version__
    except ImportError:  # pragma: no cover - pytest is a test dependency
        return "unknown"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(Path(path).read_bytes())


def _pytest_config(repo: Path) -> dict[str, str]:
    """Hashes of the files that can change how pytest collects or runs tests."""
    out: dict[str, str] = {}
    for rel in ("pyproject.toml", "setup.cfg", "pytest.ini", "tox.ini", "conftest.py"):
        p = Path(repo) / rel
        if p.is_file():
            out[rel] = _sha256_file(p)
    for p in sorted((Path(repo) / "tests").rglob("conftest.py")):
        out[p.relative_to(repo).as_posix()] = _sha256_file(p)
    return out


def _test_checksums(repo: Path, test_ids: list[str]) -> dict[str, str]:
    """Checksum every test file the selected IDs live in."""
    out: dict[str, str] = {}
    for path in sorted({tid.split("::", 1)[0] for tid in test_ids}):
        p = Path(repo) / path
        out[path] = _sha256_file(p) if p.is_file() else "missing"
    return out


def _env_fingerprint() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "pytest": _pytest_version(),
        "pytest_args": " ".join(_PYTEST_ARGS),
        "pythonpath": "src",
        "platform": sys.platform,
    }


def cache_key(fingerprint: dict[str, Any]) -> str:
    """Stable cache key from a fully specified fingerprint."""
    payload = json.dumps(fingerprint, sort_keys=True, separators=(",", ":"))
    return _sha256_bytes(payload.encode("utf-8"))[:32]


def _cache_file(cache_dir: Path, namespace: str, key: str) -> Path:
    return Path(cache_dir) / namespace / f"{key}.json"


def _load_cache(cache_dir: Path | None, namespace: str, key: str,
                fingerprint: dict[str, Any]) -> dict[str, str] | None:
    """Return cached results only when the stored fingerprint still matches.

    A stale entry (different commit, tests, source checksums, Python, pytest or
    configuration) is deleted so it can never be reused by accident.
    """
    if not cache_dir:
        return None
    path = _cache_file(cache_dir, namespace, key)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        path.unlink(missing_ok=True)
        return None
    if data.get("schema") != CACHE_SCHEMA or data.get("key") != key \
            or data.get("fingerprint") != fingerprint:
        path.unlink(missing_ok=True)
        return None
    results = data.get("results")
    return results if isinstance(results, dict) else None


def _save_cache(cache_dir: Path | None, namespace: str, key: str,
                fingerprint: dict[str, Any], results: dict[str, str]) -> None:
    if not cache_dir:
        return
    path = _cache_file(cache_dir, namespace, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"schema": CACHE_SCHEMA, "key": key, "fingerprint": fingerprint,
                               "results": results}, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def collect_test_ids(repo: Path, files: list[str], timeout: int = 600) -> list[str]:
    """Exact pytest node IDs (including parametrization) for the given test files."""
    files = sorted(dict.fromkeys(files))
    if not files:
        return []
    env = dict(os.environ)
    src = str((Path(repo) / "src").resolve())
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q",
             "-p", "no:cacheprovider", "-o", "addopts=", *files],
            cwd=str(repo), capture_output=True, text=True, env=env, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return []
    out: list[str] = []
    for line in r.stdout.splitlines():
        line = line.strip()
        # Parametrized IDs can contain spaces: keep the whole line, not the first token.
        if "::" in line and not line.startswith(("=", "_", "no tests")):
            out.append(line)
    return list(dict.fromkeys(out))


def expand_parametrized(node_id: str, collected: list[str]) -> list[str]:
    """Map ``file.py::test_x`` to every collected variant, including parametrized ones."""
    expanded = [cid for cid in collected
                if cid == node_id or cid.startswith(node_id + "[")]
    return expanded or []


def _run_test_ids(repo: Path, test_ids: list[str], timeout: int = 900) -> dict[str, str]:
    """Run exact node IDs and return ``{node_id: status}`` from pytest's report lines."""
    if not test_ids:
        return {}
    env = dict(os.environ)
    src = str((Path(repo) / "src").resolve())
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *test_ids, *_PYTEST_ARGS],
                           cwd=str(repo), capture_output=True, text=True, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {tid: "TIMEOUT" for tid in test_ids}
    wanted = sorted(test_ids, key=len, reverse=True)
    status: dict[str, str] = {}
    for line in r.stdout.splitlines():
        line = line.strip()
        for state in _STATUSES:
            prefix = state + " "
            if not line.startswith(prefix):
                continue
            rest = line[len(prefix):]
            if rest in test_ids:
                status[rest] = state
            else:
                # pytest may append " - <message>"; match the longest known ID.
                for node_id in wanted:
                    if rest.startswith(node_id):
                        status[node_id] = state
                        break
            break
    return status


def _pristine_clone(repo: Path, base_commit: str, dest: Path) -> Path:
    """Clone ``repo`` at the pinned baseline without touching the shared checkout."""
    dest = Path(dest)
    r = subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", str(repo), str(dest)],
                       capture_output=True, text=True, timeout=config.CLONE_TIMEOUT_SEC)
    if r.returncode != 0:
        raise RuntimeError(f"baseline clone failed: {r.stderr[:300]}")
    r = subprocess.run(["git", "-C", str(dest), "checkout", "--quiet", "--detach", base_commit],
                       capture_output=True, text=True, timeout=config.CLONE_TIMEOUT_SEC)
    if r.returncode != 0:
        raise RuntimeError(f"baseline checkout failed: {r.stderr[:300]}")
    return dest


def _apply_patch(repo: Path, patch: str) -> None:
    fh = tempfile.NamedTemporaryFile("w", suffix=".diff", delete=False, encoding="utf-8", newline="\n")
    fh.write(patch)
    fh.close()
    try:
        r = subprocess.run(["git", "-C", str(repo), "apply", fh.name],
                           capture_output=True, text=True, timeout=config.CLONE_TIMEOUT_SEC)
    finally:
        os.unlink(fh.name)
    if r.returncode != 0:
        raise ValueError(f"gold patch does not apply: {r.stderr[:400]}")


# ─── reviewed registry ─────────────────────────────────────────────

def _load_registry(repo: Path, path: Path | None = None) -> dict:
    """Reviewed module→test scope plus per-feature include/exclude lists."""
    candidates = [Path(path)] if path else [Path(repo) / "pipeline" / "p2p_registry.json",
                                            config.ROOT / "pipeline" / "p2p_registry.json"]
    for p in candidates:
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return {}
    return {}


def _scope_for(registry: dict, change: relevance.ChangeSet) -> list[str]:
    scope: list[str] = []
    mapping = registry.get("module_test_scope", {})
    for module in change.modules:
        scope.extend(mapping.get(module, []))
    return sorted(dict.fromkeys(scope))


def _reviewed(registry: dict, feature_slug: str | None) -> tuple[list[dict], list[dict]]:
    includes: list[dict] = list(registry.get("reviewed_includes", {}).get("*", []))
    excludes: list[dict] = list(registry.get("reviewed_excludes", {}).get("*", []))
    if feature_slug:
        includes += registry.get("reviewed_includes", {}).get(feature_slug, [])
        excludes += registry.get("reviewed_excludes", {}).get(feature_slug, [])
    return includes, excludes


def manifest_is_consistent(manifest: dict) -> list[str]:
    """Check a P2P manifest's internal consistency. Returns the problems found."""
    problems: list[str] = []
    selected = manifest.get("selected") or []
    entries = {e["node_id"]: e for e in manifest.get("candidates", [])}
    for node_id in selected:
        entry = entries.get(node_id)
        if entry is None:
            problems.append(f"selected test missing from candidates: {node_id}")
            continue
        if not entry.get("reason"):
            problems.append(f"selected test has no documented reason: {node_id}")
        baseline = entry.get("baseline_status") or []
        if not baseline or any(st != "PASSED" for st in baseline):
            problems.append(f"selected test does not pass every baseline run: {node_id}")
        if entry.get("gold_status") != "PASSED":
            problems.append(f"selected test does not pass with gold: {node_id}")
    if set(selected) & set(manifest.get("fail_to_pass_overlap") or []):
        problems.append("selected P2P overlaps the fail-to-pass manifest")
    collected = set(manifest.get("collected_test_ids") or [])
    for node_id in selected:
        if node_id not in collected:
            problems.append(f"selected test was never collected: {node_id}")
    return problems


# ─── entry point ───────────────────────────────────────────────────

def select_p2p(
    gold_patch: str,
    repo: Path,
    *,
    max_tests: int | None = None,
    evidence_path: Path | None = None,
    cache_dir: Path | None = None,
    feature_slug: str | None = None,
    declared_test_files: list[str] | None = None,
    fail_to_pass: list[str] | None = None,
    registry_path: Path | None = None,
    stability_runs: int = 2,
) -> list[str]:
    """Return existing regression test IDs that pass at baseline **and** with gold.

    Every returned ID has a documented reason in the manifest written to
    ``evidence_path``. Returns an empty list (with an explanatory manifest) when the
    repository cannot be analysed, when no existing test is relevant, or when the
    gold patch does not apply — the caller decides whether that blocks the task.
    """
    repo = Path(repo)
    max_tests = int(max_tests or config.P2P_MAX_TESTS)
    evidence_path = Path(evidence_path) if evidence_path else None

    base_commit = _base_commit(repo)
    if not base_commit:
        _write_manifest(evidence_path, {
            "schema": MANIFEST_SCHEMA, "status": "not_a_repository",
            "selected": [], "candidates": [], "fail_to_pass_overlap": [],
            "error": f"{repo} is not a git checkout",
        })
        return []

    try:
        change = relevance.changed_symbols(gold_patch, repo, base_commit=base_commit)
    except PatchError as exc:
        _write_manifest(evidence_path, {
            "schema": MANIFEST_SCHEMA, "status": "gold_does_not_apply",
            "base_commit": base_commit, "selected": [], "candidates": [],
            "fail_to_pass_overlap": [], "error": str(exc),
        })
        raise ValueError(str(exc)) from exc

    registry = _load_registry(repo, registry_path)
    scope = _scope_for(registry, change)
    includes, excludes = _reviewed(registry, feature_slug)
    excluded_ids = {e["node_id"]: e.get("reason", "") for e in excludes}

    if not change.modules:
        _write_manifest(evidence_path, {
            "schema": MANIFEST_SCHEMA, "status": "no_python_changes",
            "base_commit": base_commit, "change": change.to_json(),
            "selected": [], "candidates": [], "fail_to_pass_overlap": [],
        })
        return []

    # The package under analysis is the common root of the changed modules.
    roots = {m.split(".")[0] for m in change.modules if m}
    package = roots.pop() if len(roots) == 1 else (roots.pop() if roots else "click")

    scratch = Path(tempfile.mkdtemp(prefix="fb-p2p-"))
    try:
        baseline_repo = _pristine_clone(repo, base_commit, scratch / "base")
        hits = relevance.relevant_tests(
            baseline_repo, change, package=package,
            declared_files=declared_test_files, scope_files=scope,
        )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    seen = {h.node_id for h in hits}
    for entry in includes:
        if entry["node_id"] in seen:
            continue
        hits.append(TestHit(
            node_id=entry["node_id"], path=entry["node_id"].split("::", 1)[0],
            test_name=entry["node_id"].split("::", 1)[1],
            reason=f"reviewed mapping: {entry.get('reason', 'listed by a maintainer review')}",
            tier=0, declared_scope=True, matches=1,
            evidence={"source": "pipeline/p2p_registry.json",
                      "reviewed_reason": entry.get("reason", "")},
        ))
        seen.add(entry["node_id"])

    hits = [h for h in hits if h.node_id not in excluded_ids]

    # Resolve the static test functions to exact pytest node IDs (parametrization
    # included) in the pristine baseline, so every verified ID is a real test case.
    with tempfile.TemporaryDirectory(prefix="fb-p2p-collect-") as collect_tmp:
        collect_repo = _pristine_clone(repo, base_commit, Path(collect_tmp) / "base")
        collected = collect_test_ids(collect_repo, sorted({h.path for h in hits}))

    # The organizer parser reads ``(PASSED|...)\s+(\S+::\S+)`` and run_script splits
    # the file list on whitespace, so an ID whose parametrization contains a space is
    # truncated and can never match the manifest. Such IDs cannot be represented in
    # the package, so they are excluded here with an explicit reason.
    unrepresentable: list[dict] = []

    expanded: list[TestHit] = []
    for hit in hits:
        variants = expand_parametrized(hit.node_id, collected)
        if not variants:
            expanded.append(hit)  # will be rejected as not collected at execution
            continue
        for node_id in variants:
            if any(ch.isspace() for ch in node_id):
                unrepresentable.append({
                    "node_id": node_id,
                    "reason": "parametrized id contains whitespace; the organizer parser "
                              "and run_script treat the id as multiple tokens, so it cannot "
                              "match the manifest",
                })
                continue
            suffix = node_id[len(hit.node_id):] or ""
            reason = hit.reason if not suffix else f"{hit.reason} (parametrized variant {suffix})"
            expanded.append(TestHit(
                node_id=node_id, path=hit.path, test_name=hit.test_name, reason=reason,
                tier=hit.tier, declared_scope=hit.declared_scope, matches=hit.matches,
                evidence=hit.evidence,
            ))
    # Diversity: do not let one heavily parametrized test fill the whole manifest.
    per_function: dict[str, int] = {}
    diverse: list[TestHit] = []
    for hit in expanded:
        base_id = hit.node_id.split("[", 1)[0]
        if per_function.get(base_id, 0) >= config.P2P_MAX_VARIANTS_PER_TEST:
            continue
        per_function[base_id] = per_function.get(base_id, 0) + 1
        diverse.append(hit)
    hits = diverse
    pool = hits[: max(max_tests * 3, max_tests)]

    pool_ids = [h.node_id for h in pool]
    environment = _env_fingerprint()
    config_hashes = _pytest_config(repo)
    checksums = _test_checksums(repo, pool_ids)

    scratch = Path(tempfile.mkdtemp(prefix="fb-p2p-"))
    try:
        baseline_repo = _pristine_clone(repo, base_commit, scratch / "base")
        base_fingerprint = {
            "namespace": "baseline", "schema": CACHE_SCHEMA, "base_commit": base_commit,
            "test_ids": pool_ids, "test_sources": checksums,
            "pytest_config": config_hashes, "environment": environment,
        }
        base_key = cache_key(base_fingerprint)
        first = _load_cache(cache_dir, "baseline", base_key, base_fingerprint)
        cache_used = first is not None
        if first is None:
            first = _run_test_ids(baseline_repo, pool_ids)
            _save_cache(cache_dir, "baseline", base_key, base_fingerprint, first)
        repeated = [_run_test_ids(baseline_repo, pool_ids) for _ in range(max(stability_runs - 1, 0))]

        stable = [tid for tid in pool_ids
                  if first.get(tid) == "PASSED" and all(r.get(tid) == "PASSED" for r in repeated)]
        dropped_unstable = [tid for tid in pool_ids if tid not in stable
                            and first.get(tid) == "PASSED"]

        # Gold run: the same node IDs, with the gold patch applied to a fresh clone.
        gold_repo = _pristine_clone(repo, base_commit, scratch / "gold")
        _apply_patch(gold_repo, gold_patch)
        gold_checksums = _test_checksums(gold_repo, stable)
        gold_fingerprint = {
            "namespace": "gold", "schema": CACHE_SCHEMA, "base_commit": base_commit,
            "gold_patch_sha256": _sha256_bytes(gold_patch.encode("utf-8")),
            "test_ids": stable, "test_sources": gold_checksums,
            "pytest_config": _pytest_config(repo), "environment": environment,
        }
        gold_key = cache_key(gold_fingerprint)
        gold_status = _load_cache(cache_dir, "gold", gold_key, gold_fingerprint)
        if gold_status is None:
            gold_status = _run_test_ids(gold_repo, stable)
            _save_cache(cache_dir, "gold", gold_key, gold_fingerprint, gold_status)
        gold_consistent = not _module_import_failure(gold_repo, stable, gold_status)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    f2p = set(fail_to_pass or [])
    overlap = sorted(set(stable) & f2p)

    candidates: list[dict] = []
    survivors: list[str] = []
    for hit in pool:
        entry = hit.to_json()
        entry["baseline_status"] = [first.get(hit.node_id, "NOT_RUN")] + \
                                   [r.get(hit.node_id, "NOT_RUN") for r in repeated]
        entry["gold_status"] = gold_status.get(hit.node_id, "NOT_RUN")
        if hit.node_id in f2p:
            entry["decision"] = "rejected: also a fail-to-pass test"
            entry["reason"] += " (overlaps fail-to-pass)"
        elif hit.node_id not in stable:
            entry["decision"] = ("rejected: unstable at baseline" if hit.node_id in dropped_unstable
                                 else f"rejected: baseline status {entry['baseline_status'][0]}")
        elif entry["gold_status"] != "PASSED":
            entry["decision"] = f"rejected: gold status {entry['gold_status']}"
        elif not gold_consistent:
            entry["decision"] = "rejected: gold run could not execute tests"
        elif len(survivors) >= max_tests:
            entry["decision"] = f"rejected: relevance cap ({max_tests} tests) reached"
        else:
            entry["decision"] = "selected"
            survivors.append(hit.node_id)
        candidates.append(entry)

    manifest = {
        "schema": MANIFEST_SCHEMA,
        "status": "ok" if survivors else "no_relevant_tests",
        "base_commit": base_commit,
        "feature_slug": feature_slug,
        "change": change.to_json(),
        "declared_test_files": sorted(declared_test_files or []),
        "scope_test_files": scope,
        "reviewed_includes": [e["node_id"] for e in includes],
        "reviewed_excludes": sorted(excluded_ids),
        "environment": environment,
        "pytest_config": config_hashes,
        "test_source_checksums": checksums,
        "collected_test_ids": pool_ids,
        "baseline_runs": 1 + len(repeated),
        "cache": {"baseline_key": base_key, "gold_key": gold_key, "baseline_hit": cache_used},
        "selected": survivors,
        "candidates": candidates,
        "excluded_unrepresentable": unrepresentable,
        "fail_to_pass_overlap": overlap,
        "counts": {
            "candidates": len(pool),
            "selected": len(survivors),
            "rejected_unstable": len(dropped_unstable),
            "rejected_baseline_not_passed": sum(1 for c in candidates
                                                if c["decision"].startswith("rejected: baseline")),
            "rejected_gold_not_passed": sum(1 for c in candidates
                                            if c["decision"].startswith("rejected: gold")),
        },
    }
    problems = manifest_is_consistent(manifest)
    manifest["consistency_problems"] = problems
    manifest["warnings"] = ([] if survivors else
                            ["no pass-to-pass test survived relevance, stability and gold execution"])
    # Preserve the evidence before refusing the task.
    _write_manifest(evidence_path, manifest, repo=repo, selected=survivors)
    if problems:
        raise ValueError("inconsistent P2P manifest: " + "; ".join(problems))
    if overlap:
        raise ValueError(f"P2P ids overlap fail-to-pass ids: {overlap[:5]}")
    return survivors


def _module_import_failure(gold_repo: Path, ids: list[str], status: dict[str, str]) -> bool:
    """True when gold could not even import the module under test."""
    if not ids or not status:
        return False
    if not any(st == "PASSED" for st in status.values()):
        # Verify the failure is not a broken environment by importing click directly.
        env = dict(os.environ)
        env["PYTHONPATH"] = str((Path(gold_repo) / "src").resolve())
        r = subprocess.run([sys.executable, "-c", "import click"], cwd=str(gold_repo),
                           capture_output=True, text=True, env=env, timeout=120)
        return r.returncode != 0
    return False


def _write_manifest(path: Path | None, manifest: dict, *, repo: Path | None = None,
                    selected: list[str] | None = None) -> None:
    if path is None:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=False), encoding="utf-8")
    md = manifest_markdown(manifest, selected or [])
    path.with_suffix(".md").write_text(md, encoding="utf-8")


def manifest_markdown(manifest: dict, selected: list[str]) -> str:
    """Human-readable P2P manifest and overlap report."""
    lines = [f"# Pass-to-pass manifest ({manifest.get('schema')})", ""]
    lines.append(f"- status: `{manifest.get('status')}`")
    lines.append(f"- base commit: `{manifest.get('base_commit')}`")
    if manifest.get("feature_slug"):
        lines.append(f"- feature: `{manifest['feature_slug']}`")
    change = manifest.get("change") or {}
    lines.append("- changed symbols:")
    for module, quals in (change.get("changed_symbols") or {}).items():
        lines.append(f"  - `{module}`: {', '.join(f'`{q}`' for q in quals)}")
    env = manifest.get("environment") or {}
    if env:
        lines.append(f"- environment: Python {env.get('python')}, pytest {env.get('pytest')}, "
                     f"args `{env.get('pytest_args')}`")
    lines.append(f"- baseline runs: {manifest.get('baseline_runs')}")
    cache = manifest.get("cache") or {}
    if cache:
        lines.append(f"- cache keys: baseline `{cache.get('baseline_key')}` "
                     f"(hit: {cache.get('baseline_hit')}), gold `{cache.get('gold_key')}`")
    counts = manifest.get("counts") or {}
    if counts:
        lines.append(f"- counts: {json.dumps(counts, sort_keys=True)}")
    overlap = manifest.get("fail_to_pass_overlap") or []
    lines.append(f"- fail-to-pass overlap: {'none' if not overlap else ', '.join(overlap)}")
    lines += ["", "## Selected tests", ""]
    entries = {c["node_id"]: c for c in manifest.get("candidates", [])}
    if not selected:
        lines.append("_None._")
    for node_id in selected:
        entry = entries.get(node_id, {})
        lines.append(f"- `{node_id}` — {entry.get('reason', '')}")
        lines.append(f"  - tier {entry.get('tier')}: {entry.get('tier_label')}")
        lines.append(f"  - baseline: {', '.join(entry.get('baseline_status') or [])}; "
                     f"gold: {entry.get('gold_status')}")
    unrepresentable = manifest.get("excluded_unrepresentable") or []
    if unrepresentable:
        lines += ["", "## Excluded before execution", ""]
        for entry in unrepresentable:
            lines.append(f"- `{entry['node_id']}` — {entry['reason']}")
    rejected = [c for c in manifest.get("candidates", []) if c.get("decision") != "selected"]
    if rejected:
        lines += ["", "## Rejected candidates", ""]
        for c in rejected:
            lines.append(f"- `{c['node_id']}` — {c['decision']} ({c.get('reason', '')})")
    problems = manifest.get("consistency_problems") or []
    lines += ["", f"## Consistency: {'ok' if not problems else 'FAILED'}", ""]
    for p in problems:
        lines.append(f"- {p}")
    return "\n".join(lines) + "\n"
