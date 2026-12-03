"""Stage 4: validate one packaged task.

Gates, in order (stop at the first hard failure):

1. ``lint``          — organizer structure check (``kit/harness/check_structure.py``).
2. ``selfcheck``     — Harbor oracle (expect 1.0) and nop (expect 0.0), read from
                       the actual ``grading_details.json`` artifacts, not the shell
                       summary (which is unreliable on Windows Git Bash).
3. ``mutation_check``— apply a *real* behaviour-breaking mutation to the gold in an
                       isolated copy and confirm the feature tests fail. This is not
                       the NOP run: NOP = no implementation at all, mutation = a
                       wrong implementation. Both are recorded separately.

An infrastructure failure (build/env crash, no grading produced) is represented
distinctly from a genuine non-1.0 reward, so a broken Docker daemon is never
reported as a test failure and a 0.0 oracle is never hidden as "infra".
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pydantic import BaseModel, Field, computed_field

from pipeline import config


class ValidationResult(BaseModel):
    """Outcome of validating one package."""

    instance_id: str
    lint_ok: bool = False
    manifest_ok: bool = False  # F2P/P2P manifests present, disjoint, non-empty
    oracle_reward: float | None = None  # must be 1.0
    nop_reward: float | None = None  # must be 0.0
    mutation_ok: bool | None = None  # True = a real gold mutation was detected
    infra_error: str | None = None  # build/env crash — distinct from a test failure
    errors: list[str] = Field(default_factory=list)
    evidence: dict = Field(default_factory=dict)  # NOP/oracle evidence
    mutation: dict = Field(default_factory=dict)  # mutation evidence, kept separate from NOP

    @computed_field
    @property
    def ok(self) -> bool:
        return (
            self.infra_error is None
            and self.lint_ok
            and self.manifest_ok
            and self.oracle_reward == 1.0
            and self.nop_reward == 0.0
            and self.mutation_ok is True
        )


class InfraError(RuntimeError):
    """A build/environment crash — not a grading result."""


# ─── structure lint ────────────────────────────────────────────────

def lint(task_dir: Path) -> list[str]:
    """Run kit/harness/check_structure.py on ``task_dir``; return its ERROR lines."""
    task_dir = Path(task_dir)
    checker = config.HARNESS_DIR / "check_structure.py"
    if not checker.is_file():
        return [f"harness missing: {checker}"]
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    r = subprocess.run([sys.executable, str(checker), str(task_dir)],
                       capture_output=True, text=True, timeout=120, env=env)
    errors = [line.strip() for line in r.stdout.splitlines() if line.strip().startswith("ERROR")]
    if r.returncode != 0 and not errors:
        errors.append(f"check_structure failed (rc={r.returncode}): {r.stderr.strip()[:300]}")
    return errors


# ─── harbor oracle / nop ───────────────────────────────────────────

def _latest_details(run_dir: Path) -> dict | None:
    best = None
    for gd in Path(run_dir).rglob("grading_details.json"):
        d = json.loads(gd.read_text(encoding="utf-8"))
        mt = gd.stat().st_mtime
        if best is None or mt > best[0]:
            best = (mt, d)
    return best[1] if best else None


def _harbor_run(task_dir: Path, baseline: str, out_dir: Path) -> dict:
    """Run one baseline with the harbor CLI; return its latest grading_details.

    Raises InfraError when the baseline produced no grading artifact.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["harbor", "run", "-p", str(task_dir), "-a", baseline, "-k", "1",
           "-o", str(out_dir), "--no-delete", "-y"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    except FileNotFoundError as exc:
        raise InfraError("harbor CLI not found on PATH") from exc
    details = _latest_details(out_dir)
    if details is None:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
        raise InfraError(f"{baseline}: no grading produced (rc={r.returncode}); " + " | ".join(tail))
    return details


def selfcheck(task_dir: Path, out_dir: Path) -> tuple[float | None, float | None]:
    """Run Harbor oracle and nop baselines; return (oracle_reward, nop_reward)."""
    out_dir = Path(out_dir)
    oracle = _harbor_run(task_dir, "oracle", out_dir / "oracle")
    nop = _harbor_run(task_dir, "nop", out_dir / "nop")
    return float(oracle.get("reward")), float(nop.get("reward"))


# ─── mutation ───────────────────────────────────────────────────────

def mutation_check(task_dir: Path, out_dir: Path, *, repo: Path | None = None,
                   base_commit: str | None = None) -> bool | dict:
    """Confirm the feature tests detect a *wrong* implementation.

    The gold patch is materialized, one behaviour-breaking mutation is applied in an
    isolated copy of the package, and the package's own feature tests are run against
    it. Detection requires at least one fail-to-pass test to stop passing (or a reward
    below 1.0 when the grader reports no per-test detail).

    Returns ``True``/``False`` for backwards compatibility, or a dict with the full
    evidence (``detected``, ``operator``, ``behavior``, rewards, failed tests) when
    ``base_commit`` is supplied.
    """
    from pipeline import mutation as mutation_mod

    task_dir = Path(task_dir)
    base = base_commit or _task_base_commit(task_dir)
    repo = Path(repo) if repo else config.ROOT / "repositories" / "click"
    detailed = base_commit is not None

    gold_patch = (task_dir / "solution" / "patch.diff").read_text(encoding="utf-8")
    try:
        mutant = mutation_mod.build_mutant(gold_patch, repo, base_commit=base)
    except mutation_mod.MutationError as exc:
        raise InfraError(f"mutation could not be built: {exc}") from exc

    tmp = Path(tempfile.mkdtemp(prefix="fb-mut-"))
    try:
        mutant_dir = tmp / task_dir.name
        shutil.copytree(task_dir, mutant_dir)
        (mutant_dir / "solution" / "patch.diff").write_text(mutant.patch, encoding="utf-8")
        details = _harbor_run(mutant_dir, "oracle", Path(out_dir) / "mutant")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    reward = float(details.get("reward"))
    f2p_total = int(details.get("f2p_total") or 0)
    f2p_passed = int(details.get("f2p_passed") or 0)
    detected = reward < 1.0 and (f2p_passed < f2p_total if f2p_total else True)
    if not detailed:
        return detected
    return {
        "detected": detected,
        "operator": mutant.operator,
        "symbol": mutant.symbol,
        "path": mutant.path,
        "line": mutant.line,
        "behavior_broken": mutant.behavior,
        "mutated_patch_sha256": mutant.to_json()["mutated_patch_sha256"],
        "mutant_reward": reward,
        "mutant_f2p_passed": f2p_passed,
        "mutant_f2p_total": f2p_total,
        "mutant_p2p_passed": int(details.get("p2p_passed") or 0),
        "mutant_p2p_total": int(details.get("p2p_total") or 0),
        "gold_restored": True,  # the mutant lives only in a temporary copy
    }


def _task_base_commit(task_dir: Path) -> str:
    toml = Path(task_dir) / "task.toml"
    if toml.is_file():
        m = re.search(r'base_commit\s*=\s*"([0-9a-f]{40})"', toml.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return config.BASE_COMMIT


# ─── manifest and base-health gates ───────────────────────────────

def _diff_paths(diff_path: Path) -> list[str]:
    if not diff_path.is_file():
        return []
    out: list[str] = []
    for line in diff_path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^\+\+\+ b/(.+)$", line.strip())
        if m and m.group(1) != "/dev/null":
            out.append(m.group(1).strip())
    return list(dict.fromkeys(out))


def manifest_gates(task_dir: Path) -> list[str]:
    """Reject a package whose test manifests are missing, empty, or overlapping."""
    task_dir = Path(task_dir)
    tests = task_dir / "tests"
    errors: list[str] = []
    ids: dict[str, list[str]] = {}
    for name in ("fail_to_pass", "pass_to_pass"):
        path = tests / f"{name}.json"
        if not path.is_file():
            errors.append(f"missing tests/{name}.json")
            ids[name] = []
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"tests/{name}.json is not valid JSON: {exc}")
            data = []
        if not isinstance(data, list) or not data:
            errors.append(f"tests/{name}.json is empty: no {name.replace('_', '-')} ids collected")
            data = data if isinstance(data, list) else []
        ids[name] = data
    overlap = sorted(set(ids["fail_to_pass"]) & set(ids["pass_to_pass"]))
    if overlap:
        errors.append(f"fail-to-pass and pass-to-pass overlap: {overlap[:5]}")
    # The organizer parser matches (\S+::\S+) and run_script splits on whitespace, so
    # an id containing whitespace can never match the parsed runner output.
    unrepresentable = [i for i in ids["fail_to_pass"] + ids["pass_to_pass"]
                       if any(ch.isspace() for ch in i)]
    if unrepresentable:
        errors.append(f"test ids contain whitespace and cannot be parsed: {unrepresentable[:3]}")
    gold_paths = set(_diff_paths(task_dir / "solution" / "patch.diff"))
    test_paths = set(_diff_paths(tests / "test_patch.diff"))
    shared = sorted(gold_paths & test_paths)
    if shared:
        errors.append(f"gold and test patches edit the same files: {shared}")
    return errors


def gold_applies(task_dir: Path, repo: Path, base_commit: str | None = None) -> list[str]:
    """The gold patch must apply cleanly to the pinned baseline."""
    from pipeline import relevance

    patch = (Path(task_dir) / "solution" / "patch.diff").read_text(encoding="utf-8")
    try:
        relevance.apply_patch_to_copy(patch, Path(repo), Path(tempfile.mkdtemp(prefix="fb-gold-")),
                                      base_commit=base_commit or _task_base_commit(task_dir))
    except relevance.PatchError as exc:
        return [str(exc)]
    return []

_BASE_HEALTH: dict[str, dict] = {}


def base_health(repo: Path, base_commit: str | None = None, timeout: int = 1800) -> dict:
    """Run the repository's existing suite once at the pinned baseline.

    A broken baseline makes every reward meaningless, so the factory refuses to
    validate tasks against it. The result is cached per (repo, commit) for the run.
    """
    import shutil as _shutil

    from pipeline import select_p2p

    commit = base_commit or config.BASE_COMMIT
    key = f"{Path(repo).resolve()}@{commit}"
    if key in _BASE_HEALTH:
        return _BASE_HEALTH[key]
    try:
        scratch = Path(tempfile.mkdtemp(prefix="fb-basehealth-"))
        try:
            clone = select_p2p._pristine_clone(Path(repo), commit, scratch / "repo")
            env = dict(os.environ)
            env["PYTHONPATH"] = str((clone / "src").resolve())
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                               cwd=str(clone), capture_output=True, text=True, env=env,
                               timeout=timeout)
        finally:
            _shutil.rmtree(scratch, ignore_errors=True)
    except (subprocess.TimeoutExpired, RuntimeError) as exc:
        result = {"healthy": False, "error": f"baseline suite could not run: {exc}",
                  "passed": 0, "failed": 0}
        _BASE_HEALTH[key] = result
        return result
    tail = [ln for ln in r.stdout.splitlines() if ln.strip()][-1:] or [""]
    passed = int(m.group(1)) if (m := re.search(r"(\d+) passed", r.stdout)) else 0
    failed = int(m.group(1)) if (m := re.search(r"(\d+) failed", r.stdout)) else 0
    errors = int(m.group(1)) if (m := re.search(r"(\d+) error", r.stdout)) else 0
    result = {
        "healthy": r.returncode == 0 and failed == 0 and errors == 0 and passed > 0,
        "passed": passed, "failed": failed, "errors": errors,
        "returncode": r.returncode, "summary": tail[0].strip(),
    }
    _BASE_HEALTH[key] = result
    return result


# ─── orchestration ─────────────────────────────────────────────────

def validate_package(task_dir: Path, out_dir: Path, *, repo: Path | None = None) -> ValidationResult:
    """Run manifest → lint → gold-apply → selfcheck → mutation gates."""
    task_dir = Path(task_dir)
    out_dir = Path(out_dir)
    result = ValidationResult(instance_id=task_dir.name)

    errors = manifest_gates(task_dir)
    if errors:
        result.errors = errors
        return result
    result.manifest_ok = True

    errors = lint(task_dir)
    if errors:
        result.errors = errors
        return result
    result.lint_ok = True

    if repo is not None:
        errors = gold_applies(task_dir, repo)
        if errors:
            result.errors = errors
            return result

    try:
        oracle, nop = selfcheck(task_dir, out_dir / "selfcheck")
    except InfraError as exc:
        result.infra_error = str(exc)
        return result
    result.oracle_reward, result.nop_reward = oracle, nop
    result.evidence["selfcheck"] = {"oracle": oracle, "nop": nop}
    if oracle != 1.0:
        result.errors.append(f"oracle reward is {oracle}, expected 1.0")
    if nop != 0.0:
        result.errors.append(f"nop reward is {nop}, expected 0.0")
    if result.errors:
        return result

    try:
        mutation = mutation_check(task_dir, out_dir / "mutation", repo=repo,
                                  base_commit=_task_base_commit(task_dir))
    except InfraError as exc:
        result.infra_error = str(exc)
        return result
    if isinstance(mutation, dict):
        result.mutation = mutation
        result.mutation_ok = bool(mutation.get("detected"))
    else:
        result.mutation_ok = bool(mutation)
    if not result.mutation_ok:
        result.errors.append(
            "mutation not detected: the feature tests still pass against a broken gold")
    return result