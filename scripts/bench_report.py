#!/usr/bin/env python3
"""Companion to scripts/bench_all.sh: validate rollouts, preserve the official
trajectory layout, and compute resolve@3.

This is the logic the bench_all.sh TODO asks for. It is deliberately runnable with
synthetic Harbor output (see tests/test_bench_report.py) so the resolve@3 / infra
classification can be verified without spending API budget.

What it does, per submitted package (a dir under <submission>/generated_tasks):

  1. Locate that package's rollouts inside the given Harbor ``-o`` output dirs.
     Preferred layout: <run>/trajectory/<iid>/<model>/rollout_N/result.json
     Fallback: any result.json whose task/trial name references <iid>.
  2. Validate each rollout: agent name, model, reward presence, and that the rollout
     is a *complete* graded attempt (reward not null, no API/rate-limit/truncation).
     A null reward or an API/rate-limit/truncation exception is an INFRASTRUCTURE
     failure: excluded from resolve@3 and listed for rerun. A timeout is a genuine
     miss and counts.
  3. Copy every kept rollout dir to
       <submission>/trajectory/<iid>/<model>/rollout_N/
     preserving result.json, verifier/reward.json, verifier/grading_details.json.
  4. Compute resolve@3 = resolved / (kept valid rollouts) and write RESULTS.md.

Usage:
    python scripts/bench_report.py \
        --submission submission \
        --runs bench/pallets__click-0001-prog-placeholder bench/... \
        --model anthropic/claude-haiku-5-5 --agent terminus-2 --k 3
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROLLOUT_RE = re.compile(r"rollout_(\d+)$")
# Exceptions that mean the model's answer never completed -> infra, rerun, not a miss.
INFRA_RE = re.compile(
    r"(?i)(rate.?limit|api error|overloaded|timeout of|connection|truncat|"
    r"context length|max tokens|internal server error|502|503|429)")


def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def reward_of(result: dict) -> float | None:
    vr = result.get("verifier_result") or {}
    rewards = vr.get("rewards") or {}
    if "reward" in rewards:
        r = rewards["reward"]
        return None if r is None else float(r)
    return None


def model_of(result: dict) -> str | None:
    mi = (result.get("agent_info") or {}).get("model_info")
    if isinstance(mi, dict):
        for k in ("model_name", "name", "model"):
            if mi.get(k):
                return str(mi[k])
    if isinstance(mi, str):
        return mi
    return None


def exception_text(result: dict) -> str:
    exc = result.get("exception_info")
    if not exc:
        return ""
    return json.dumps(exc) if not isinstance(exc, str) else exc


def classify(result: dict, agent: str, model: str) -> tuple[str, str]:
    """Return (status, reason) where status in {resolved, unresolved, infra}."""
    reward = reward_of(result)
    agent_name = (result.get("agent_info") or {}).get("name")
    if agent_name != agent:
        return "infra", f"agent mismatch: {agent_name!r} != {agent!r}"
    if reward is None:
        return "infra", "reward is null (no grading produced)"
    exc = exception_text(result)
    if exc and INFRA_RE.search(exc):
        return "infra", f"incomplete model response: {exc[:160]}"
    if reward >= 1.0:
        return "resolved", "reward 1.0"
    return "unresolved", f"reward {reward}"


def find_rollouts(run_dir: Path, iid: str) -> list[Path]:
    """Rollout directories (those containing result.json) for one package."""
    # Preferred: <run>/trajectory/<iid>/<model>/rollout_N
    preferred = sorted(
        p.parent for p in Path(run_dir).rglob("result.json")
        if iid in p.parts and ROLLOUT_RE.match(p.parent.name))
    if preferred:
        return preferred
    # Fallback: any result.json whose json references the iid.
    out = []
    for p in Path(run_dir).rglob("result.json"):
        try:
            data = load_json(p)
        except Exception:
            continue
        blob = json.dumps(data)
        if iid in blob:
            out.append(p.parent)
    return sorted(out)


def process(submission: Path, runs: list[Path], agent: str, model: str, k: int) -> dict:
    gen = submission / "generated_tasks"
    pkgs = sorted(p for p in gen.iterdir() if (p / "task.toml").is_file())
    traj_root = submission / "trajectory"
    report = {"agent": agent, "model": model, "k": k, "tasks": []}

    for pkg in pkgs:
        iid = pkg.name
        rollouts = []
        for run in runs:
            for rd in find_rollouts(run, iid):
                if rd not in rollouts:
                    rollouts.append(rd)
        rollouts = sorted(rollouts, key=lambda p: (ROLLOUT_RE.match(p.name).group(1)
                                                   if ROLLOUT_RE.match(p.name) else p.name))

        kept = []
        infra = []
        for rd in rollouts:
            result = load_json(rd / "result.json")
            status, reason = classify(result, agent, model)
            rec = {
                "rollout": rd.name,
                "status": status,
                "reason": reason,
                "reward": reward_of(result),
                "task_checksum": result.get("task_checksum"),
                "model_info": model_of(result),
                "tokens": result.get("agent_result") or {},
                "source": str(rd),
            }
            if status == "infra":
                infra.append(rec)
            else:
                kept.append((rd, rec))

        # Copy kept rollouts into the official layout (re-assign rollout_N by kept order).
        checksums = set()
        for idx, (rd, rec) in enumerate(kept, start=1):
            dest = traj_root / iid / model / f"rollout_{idx}"
            if dest.exists():
                shutil.rmtree(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(rd, dest)
            checksums.add(rec["task_checksum"])

        resolved = sum(1 for _, r in kept if r["status"] == "resolved")
        valid = len(kept)
        resolve = (resolved / valid) if valid else None
        report["tasks"].append({
            "instance_id": iid,
            "rollouts_found": len(rollouts),
            "valid": valid,
            "resolved": resolved,
            "resolve_at_k": resolve,
            "infra_failures": infra,
            "task_checksums": sorted(c for c in checksums if c),
            "kept": [r for _, r in kept],
        })
    return report


def render_md(report: dict) -> str:
    lines = ["# Benchmark results (resolve@3)", ""]
    lines.append(f"- model: `{report['model']}`  agent: `{report['agent']}`  k: {report['k']}")
    lines.append("")
    lines.append("| Task | Rollout 1 | Rollout 2 | Rollout 3 | Resolve@3 |")
    lines.append("| --- | --- | --- | --- | --- |")
    dist = {0: 0, 1: 0, 2: 0, 3: 0}
    total_infra = 0
    for t in report["tasks"]:
        cells = []
        for i in range(report["k"]):
            if i < len(t["kept"]):
                r = t["kept"][i]
                cells.append("R" if r["status"] == "resolved" else "U")
            else:
                cells.append("—")
        while len(cells) < report["k"]:
            cells.append("—")
        res = t["resolved"]
        dist[res] = dist.get(res, 0) + 1
        total_infra += len(t["infra_failures"])
        lines.append(f"| {t['instance_id']} | {cells[0]} | {cells[1]} | {cells[2]} | "
                     f"{res}/{t['valid'] if t['valid'] else report['k']} |")
    lines.append("")
    lines.append("R = resolved (reward 1.0), U = unresolved graded miss, — = no valid rollout.")
    lines.append("")
    lines.append("## Distribution")
    for n in range(report["k"] + 1):
        lines.append(f"- {n}/{report['k']}: {dist.get(n, 0)} task(s)")
    lines.append(f"- infrastructure failures (excluded, rerun): {total_infra}")
    lines.append("")
    lines.append("## Infrastructure failures and reruns")
    any_infra = False
    for t in report["tasks"]:
        for f in t["infra_failures"]:
            any_infra = True
            lines.append(f"- {t['instance_id']} {f['rollout']}: {f['reason']}")
    if not any_infra:
        lines.append("- none")
    lines.append("")
    lines.append("## Token usage and cost (benchmark only)")
    tin = tout = tcache = 0
    cost = 0.0
    have_cost = False
    for t in report["tasks"]:
        for r in t["kept"]:
            tk = r.get("tokens") or {}
            tin += int(tk.get("n_input_tokens") or 0)
            tout += int(tk.get("n_output_tokens") or 0)
            tcache += int(tk.get("n_cache_tokens") or 0)
            if tk.get("cost_usd") is not None:
                cost += float(tk["cost_usd"]); have_cost = True
    lines.append(f"- input tokens: {tin}  output tokens: {tout}  cached tokens: {tcache}")
    lines.append(f"- cost: ${cost:.4f}" if have_cost else "- cost: not reported by provider")
    lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Validate rollouts, copy trajectories, compute resolve@3")
    ap.add_argument("--submission", type=Path, required=True)
    ap.add_argument("--runs", nargs="+", type=Path, required=True,
                    help="Harbor -o output dirs (raw run directories)")
    ap.add_argument("--model", default="anthropic/claude-haiku-5-5")
    ap.add_argument("--agent", default="terminus-2")
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--out", type=Path, default=None, help="results json (default <submission>/evidence/benchmark_report.json)")
    args = ap.parse_args(argv)

    runs = [r for r in args.runs if r.exists()]
    if not runs:
        print("error: none of the --runs directories exist", file=sys.stderr)
        return 2
    report = process(args.submission, runs, args.agent, args.model, args.k)
    (args.submission / "RESULTS.md").write_text(render_md(report), encoding="utf-8")
    out = args.out or (args.submission / "evidence" / "benchmark_report.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(render_md(report))
    print(f"wrote {args.submission / 'RESULTS.md'}\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))