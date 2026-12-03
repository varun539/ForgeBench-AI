# Phase 11 — Priority 1: Click source vendoring (proof of concept & decision)

## Question
Can each task package bundle a verified Click source snapshot so the Docker build
does not depend on GitHub being reachable, while keeping Harbor 0.25.0 compatibility
and the frozen certification intact?

## What was proven (isolated PoC — no shipped package was modified)
A single self-contained **git bundle** of `pallets/click` reconstructs the **exact**
pinned commit object with no network access:

- Expected base commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (tag `8.5.1`).
- `git clone <bundle>` then `git rev-parse HEAD` returns exactly that commit, and
  `git tag --points-at` reports `8.5.1` (verified locally with `verify_bundle.py`).
- Because the original commit object is preserved (not just a source archive), the
  gold/test `git apply` steps and the `git checkout`-based test reset in `grade.py`
  are unaffected. Provenance and the upstream BSD-3-Clause license are preserved
  (the bundle contains the full tree including `LICENSE.txt`).

Files in this directory:
- `Dockerfile.poc` — offline Dockerfile variant for one task (COPY the bundle, clone
  from it, checkout the pinned commit). Self-contained; needs no network to build.
- `verify_bundle.py` — reconstructs the commit from a bundle and checks the SHA/tag.
- `click-8.5.1.bundle.sha256` — SHA-256 of the bundle used for the PoC, so a reviewer
  can recreate and verify the identical artifact.

Recreate the bundle from the pinned source (no network if the repo is already cloned):
```
git -C repositories/click bundle create click-8.5.1.bundle --all
# verify it is the exact commit:
python verify_bundle.py click-8.5.1.bundle      # -> [OK] exact pinned commit
```

## Decision: RETAIN the pinned `git clone` in the five shipped Dockerfiles
The offline bundle approach is technically sound, but it was **not** applied to the
five certified packages, for two concrete, evidence-based reasons:

1. **No re-certification is possible in this environment.** The Docker daemon is not
   running and Docker Desktop is not installed here, so the mandatory Harbor
   oracle / nop / mutation gates cannot be re-run. The brief requires that any
   Dockerfile change be re-certified; shipping changed Dockerfiles without that
   evidence would break the frozen-certification guarantee.
2. **Duplication / interface-fidelity cost.** The bundle is ~5.65 MB; embedding it in
   all five packages adds ~28 MB of duplicated, already-compressed content to the
   submission and enlarges every image build context, for a benefit (offline build)
   that the pinned clone already satisfies whenever GitHub is reachable.

Per the brief's fallback, the reproducibility risk is instead reduced by documenting
the exact, verified offline recipe above. A reviewer with Docker can switch any task
to the offline build by replacing its `environment/Dockerfile` with `Dockerfile.poc`
and dropping `click-8.5.1.bundle` beside it, then re-running the certification gates.

## Provenance / license
- Source repo: `pallets/click` @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (tag `8.5.1`).
- License: BSD-3-Clause (preserved verbatim in the bundle tree as `LICENSE.txt`).
- No claim is made that a *source-archive-only* snapshot preserves the commit object;
  the chosen bundle does preserve it, which is why `git apply`/`git checkout` keep working.