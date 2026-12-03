#!/usr/bin/env python3
"""Freeze the final five task packages: record deterministic SHA-256 checksums and
verify the network egress each package needs for the benchmark agent.

A package checksum is the SHA-256 over the sorted (relative_path, file_sha256) pairs of
every file in the package. It is deterministic across runs and platforms and changes if
any byte in the package changes, so it is a safe freeze token. Harbor computes its own
task_checksum at benchmark time; the values here are the pre-benchmark freeze record and
are cross-checked against each rollout's result.json when trajectories are produced.

Outputs (under submission/evidence/):
  FINAL_CHECKSUMS.sha256   per-file "<sha256>  <instance_id>/<relpath>" manifest
  final_freeze.json        per-package aggregate checksum + network_mode + file count

Usage:
    python scripts/freeze_checksums.py [submission_dir]
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

EXPECTED = [
    "pallets__click-0001-prog-placeholder",
    "pallets__click-0002-command-aliases",
    "pallets__click-0001-option-constraints",
    "pallets__click-0004-echo-styles",
    "pallets__click-0005-shell-completion-descriptions",
]
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def package_files(pkg: Path) -> list[Path]:
    out = []
    for dp, dirs, files in os.walk(pkg):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            out.append(Path(dp) / f)
    return sorted(out, key=lambda p: p.relative_to(pkg).as_posix())


def package_checksum(pkg: Path) -> tuple[str, list[tuple[str, str]]]:
    pairs = []
    for fp in package_files(pkg):
        rel = fp.relative_to(pkg).as_posix()
        pairs.append((rel, sha256_file(fp)))
    manifest = "\n".join(f"{digest}  {rel}" for rel, digest in pairs) + "\n"
    return sha256_bytes(manifest.encode("utf-8")), pairs


def read_network_mode(pkg: Path) -> str:
    toml = pkg / "task.toml"
    for line in toml.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("network_mode"):
            return s.split("=", 1)[1].strip().strip('"')
    return "<missing>"


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path("submission")
    gen = root / "generated_tasks"
    evidence = root / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)

    pkgs = [gen / name for name in EXPECTED]
    missing = [p.name for p in pkgs if not (p / "task.toml").is_file()]
    if missing:
        print(f"ERROR missing packages: {missing}", file=sys.stderr)
        return 1

    manifest_lines = []
    summary = {
        "frozen_at": datetime.now(timezone.utc).isoformat(),
        "submission_dir": str(root),
        "algorithm": "sha256 over sorted (relpath, file_sha256) pairs",
        "packages": [],
    }
    for pkg in pkgs:
        agg, pairs = package_checksum(pkg)
        net = read_network_mode(pkg)
        for rel, digest in pairs:
            manifest_lines.append(f"{digest}  {pkg.name}/{rel}")
        summary["packages"].append(
            {
                "instance_id": pkg.name,
                "aggregate_sha256": agg,
                "network_mode": net,
                "file_count": len(pairs),
            }
        )
        print(f"{agg}  {pkg.name}  (network_mode={net}, files={len(pairs)})")

    (evidence / "FINAL_CHECKSUMS.sha256").write_text(
        "\n".join(manifest_lines) + "\n", encoding="utf-8"
    )
    (evidence / "final_freeze.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )

    bad_net = [p["instance_id"] for p in summary["packages"] if p["network_mode"] != "public"]
    if bad_net:
        print(f"WARNING non-public network_mode: {bad_net}", file=sys.stderr)
    print(f"wrote {evidence / 'FINAL_CHECKSUMS.sha256'}")
    print(f"wrote {evidence / 'final_freeze.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))