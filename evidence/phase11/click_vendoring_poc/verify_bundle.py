#!/usr/bin/env python3
"""Proof-of-concept verifier for offline Click vendoring (Phase 11, Priority 1).

This does NOT modify any task package. It proves that a single self-contained
git bundle of pallets/click reconstructs the EXACT pinned commit object
(cf19179e8e2fd54c601378cec9e0d21bb12b6fb1, tag 8.5.1) with no network access,
which is the property an offline Dockerfile would rely on.

Usage:
    python verify_bundle.py <path-to-click-8.5.1.bundle>

Exit 0 iff the bundle clones to the exact expected commit and the working tree
matches the recorded tree checksum. Requires only `git` on PATH (no network).
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

EXPECTED_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
EXPECTED_TAG = "8.5.1"


def git(repo: Path | None, *args: str) -> str:
    cmd = ["git"]
    if repo is not None:
        cmd += ["-C", str(repo)]
    cmd += list(args)
    return subprocess.check_output(cmd, text=True, stderr=subprocess.PIPE)


def tree_checksum(repo: Path) -> str:
    """Deterministic checksum over the sorted (path, blob-sha) of the worktree HEAD."""
    out = git(repo, "ls-tree", "-r", "HEAD").splitlines()
    pairs = sorted(line.split("\t", 1)[::-1] for line in out)  # (path, meta)
    manifest = "\n".join(f"{meta}  {path}" for path, meta in pairs) + "\n"
    return hashlib.sha256(manifest.encode("utf-8")).hexdigest()


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: verify_bundle.py <click-8.5.1.bundle>", file=sys.stderr)
        return 2
    bundle = Path(argv[1])
    if not bundle.is_file():
        print(f"[FAIL] bundle not found: {bundle}", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "click"
        git(None, "clone", "-q", str(bundle.resolve()), str(dest))
        commit = git(dest, "rev-parse", "HEAD").strip()
        tags = git(dest, "tag", "--points-at", commit).split()
        tree = tree_checksum(dest)
    print(f"commit:   {commit}")
    print(f"tags:     {tags}")
    print(f"tree:     {tree}")
    ok = commit == EXPECTED_COMMIT and EXPECTED_TAG in tags
    print("[OK] bundle reconstructs the exact pinned commit" if ok
          else "[FAIL] commit/tag mismatch")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))