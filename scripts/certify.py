#!/usr/bin/env python3
"""Full Harbor certification for a set of task packages, with preserved evidence.

This is the exact command to run once the Docker daemon is available:

    python scripts/certify.py --tasks agent-work/phase4b-run/accepted/*

It refuses to run (exit 2) when the Docker daemon or the Harbor CLI is missing, so a
stopped Docker Desktop can never be reported as a validation result.

Checks per package, in order (see pipeline/validate.py):

1. test manifests: fail-to-pass ids present, pass-to-pass ids present, disjoint;
2. gold/test patch file overlap;
3. organizer structure lint (kit/harness/check_structure.py);
4. gold patch applies to the pinned base commit;
5. Harbor oracle (must be 1.0) and nop (must be 0.0), from grading_details.json;
6. real gold mutation detected by the fail-to-pass tests.

Evidence is written under ``evidence/phase4b/<timestamp>/``:

    docker.json                  daemon + harbor versions
    summary.json                 per-task gate results
    summary.md                   human-readable table
    <task>/validation.json       full ValidationResult (oracle/nop/mutation evidence)
    <task>/harbor/**             raw harbor run directories (grading artifacts)
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import config, validate  # noqa: E402


def _run(cmd: list[str], timeout: int = 60) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or r.stderr).strip()
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)


def preflight() -> dict:
    """Fail fast when Docker or Harbor is unavailable."""
    docker_rc, docker_version = _run(["docker", "info", "--format", "{{.ServerVersion}}"])
    harbor_rc, harbor_path = _run(["harbor", "--version"])
    info = {
        "docker_available": docker_rc == 0,
        "docker_server_version": docker_version if docker_rc == 0 else None,
        "docker_error": None if docker_rc == 0 else docker_version,
        "harbor_available": harbor_rc == 0,
        "harbor_version": harbor_path if harbor_rc == 0 else None,
    }
    if not info["docker_available"]:
        raise SystemExit(
            "Docker daemon is not available; Harbor validation cannot run.\n"
            f"  docker info: {docker_version}\n"
            "Start Docker Desktop and rerun this script. No result has been claimed.")
    if not info["harbor_available"]:
        raise SystemExit(
            "The harbor CLI is not on PATH; install it (kit/harness or pip install harbor) "
            "and rerun. No result has been claimed.")
    return info


def certify(tasks: list[Path], out_root: Path, *, repo: Path, jobs: int = 1) -> dict:
    out_root = Path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    info = preflight()
    (out_root / "docker.json").write_text(json.dumps(info, indent=2), encoding="utf-8")

    health = validate.base_health(Path(repo), config.BASE_COMMIT)
    summary = {
        "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "docker": info,
        "base_health": health,
        "packages": [],
    }
    if not health.get("healthy"):
        summary["blocked"] = "baseline suite is not healthy; no package was certified"
        (out_root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return summary

    for task in tasks:
        task = Path(task)
        name = task.name
        task_out = out_root / name
        task_out.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        result = validate.validate_package(task, task_out / "harbor", repo=Path(repo))
        payload = result.model_dump()
        payload["wall_seconds"] = round(time.monotonic() - started, 1)
        (task_out / "validation.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        summary["packages"].append({
            "instance_id": name,
            "ok": result.ok,
            "lint_ok": result.lint_ok,
            "manifest_ok": result.manifest_ok,
            "oracle": result.oracle_reward,
            "nop": result.nop_reward,
            "mutation_detected": (result.mutation or {}).get("detected", result.mutation_ok),
            "mutation": result.mutation,
            "infra_error": result.infra_error,
            "errors": result.errors,
            "wall_seconds": payload["wall_seconds"],
        })
        status = "PASS" if result.ok else "FAIL"
        print(f"[{status}] {name} oracle={result.oracle_reward} nop={result.nop_reward} "
              f"mutation={(result.mutation or {}).get('detected')} ({payload['wall_seconds']}s)")

    summary["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    summary["all_ok"] = all(p["ok"] for p in summary["packages"])
    (out_root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out_root / "summary.md").write_text(_summary_md(summary), encoding="utf-8")
    return summary


def _summary_md(summary: dict) -> str:
    lines = ["# Harbor certification", ""]
    lines.append(f"- started: {summary.get('started')}  finished: {summary.get('finished')}")
    docker = summary.get("docker") or {}
    lines.append(f"- docker: {docker.get('docker_server_version')}  harbor: {docker.get('harbor_version')}")
    health = summary.get("base_health") or {}
    lines.append(f"- baseline suite: {health.get('passed')} passed, {health.get('failed')} failed "
                 f"(`{health.get('summary')}`)")
    lines.append("")
    lines.append("| task | oracle | nop | mutation | result |")
    lines.append("| --- | --- | --- | --- | --- |")
    for p in summary.get("packages", []):
        lines.append(f"| {p['instance_id']} | {p['oracle']} | {p['nop']} | "
                     f"{p['mutation_detected']} | {'PASS' if p['ok'] else 'FAIL'} |")
    if summary.get("blocked"):
        lines += ["", f"**Blocked:** {summary['blocked']}"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Certify Harbor task packages with evidence")
    parser.add_argument("--tasks", nargs="+", required=True, help="task package directories")
    parser.add_argument("--out", type=Path, default=None,
                        help="evidence directory (default evidence/phase4b/<timestamp>)")
    parser.add_argument("--repo", type=Path, default=config.ROOT / "repositories" / "click",
                        help="pinned repository checkout")
    parser.add_argument("--require-count", type=int, default=None,
                        help="fail unless exactly this many packages are certified")
    args = parser.parse_args(argv)

    tasks = sorted(Path(t) for t in args.tasks if Path(t).is_dir())
    if not tasks:
        print("error: no task directories given", file=sys.stderr)
        return 2
    if args.require_count is not None and len(tasks) != args.require_count:
        print(f"error: {len(tasks)} packages given, {args.require_count} required", file=sys.stderr)
        return 2

    out = args.out or config.EVIDENCE_DIR / time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    summary = certify(tasks, out, repo=args.repo)
    print(f"\nevidence: {out}")
    if summary.get("blocked"):
        print(f"blocked: {summary['blocked']}", file=sys.stderr)
        return 2
    return 0 if summary.get("all_ok") else 1


if __name__ == "__main__":
    sys.exit(main())
