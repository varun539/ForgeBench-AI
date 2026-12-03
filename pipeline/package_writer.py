"""Package writer — materializes Harbor task packages from the canonical template.

This is the reusable adapter that the pipeline calls to turn structured task data
into organizer-compatible Harbor packages. It is NOT hardcoded for individual
feature names; it works for any task given the right inputs.

See kit/docs/harbor_task_interface.md for the authoritative contract.

Runtime model (shared verifier, Harbor 0.25.x):
  - environment/Dockerfile builds /app = source repo at base_commit.
  - For the oracle baseline Harbor applies solution/solve.sh first; for nop it
    leaves /app untouched. grade.py therefore does NOT apply the gold itself.
  - tests/test.sh is the verifier entry. It locates its own directory, sets
    PYTHONPATH to /app/src, and runs grade.py with (tests_dir, app_dir).
  - grade.py resets the test-patch paths to HEAD, applies tests/test_patch.diff,
    runs tests/run_script.sh (which runs only the manifest-named test files),
    parses with tests/parser.py, scores against F2P/P2P, and writes
    /logs/verifier/reward.json + grading_details.json.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel
from pydantic import Field
from pydantic import validator


# ─── schema for the package writer's inputs ──────────────────────────

class PackageInputs(BaseModel):
    """Input data for writing one Harbor task package."""

    instance_id: str = Field(
        ..., description="e.g. pallets__click-0001-prog-placeholder"
    )
    source_repo: str = Field(..., description="e.g. pallets/click")
    base_commit: str = Field(
        ..., description="40-char sha of the pinned commit"
    )
    license: str = Field(..., description="e.g. BSD-3-Clause")
    programming_language: str = Field(
        ..., description="e.g. python; must match repo + gold file extensions"
    )
    feature_name: str = Field(
        ..., description="Human-readable feature name"
    )
    instruction_md: str = Field(
        ..., description="The spec in instruction.md"
    )
    gold_patch: str = Field(
        ..., description="Unified diff, source files only"
    )
    test_patch: str = Field(
        ..., description="Unified diff, test files only (disjoint from gold_patch)"
    )
    fail_to_pass: list[str] = Field(
        default_factory=list,
        description="pytest IDs that fail at base, pass with gold (F2P)",
    )
    pass_to_pass: list[str] = Field(
        default_factory=list,
        description="pytest IDs that pass at base and with gold (P2P)",
    )
    telemetry: dict | None = Field(
        default=None, description="Generation telemetry dict"
    )

    @validator("base_commit")
    def _validate_base_commit(cls, v: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{40}", v):
            raise ValueError("base_commit must be a 40-char hex sha")
        return v

    @validator("programming_language")
    def _validate_plang(cls, v: str) -> str:
        return v.lower()

    @validator("instance_id")
    def _validate_instance_id(cls, v: str) -> str:
        if not v:
            raise ValueError("instance_id must not be empty")
        return v


# ─── required files from the organizer interface contract ────────────

_REQUIRED_FILES = [
    "task.toml",
    "instruction.md",
    "solution/solve.sh",
    "solution/patch.diff",
    "tests/test.sh",
    "tests/run_script.sh",
    "tests/parser.py",
    "tests/test_patch.diff",
    "tests/fail_to_pass.json",
    "tests/pass_to_pass.json",
    "environment/Dockerfile",
]


# ─── core writer ────────────────────────────────────────────────────

def write_package(inputs: PackageInputs, out_dir: Path) -> Path:
    """Write a complete Harbor package for *inputs* under *out_dir*.

    Returns the path to the created instance_id directory.

    Package layout written to:
        out_dir / inputs.instance_id /

    Every required file from the organizer interface is populated.
    """
    iid = inputs.instance_id
    task_dir = (Path(out_dir) / iid) if out_dir is not None else Path(iid)
    task_dir.mkdir(parents=True, exist_ok=True)

    _validate_inputs(inputs, task_dir)

    _write_task_toml(task_dir, inputs.instance_id, inputs.source_repo,
                     inputs.base_commit, inputs.license,
                     inputs.programming_language)

    _write_atomic(task_dir / "instruction.md", inputs.instruction_md)

    solution_dir = task_dir / "solution"
    solution_dir.mkdir(parents=True, exist_ok=True)

    solve_sh = solution_dir / "solve.sh"
    solve_content = (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "# apply the gold reference implementation into the repo at /app\n"
        'APP="${APP_DIR:-/app}"\n'
        'git -C "$APP" apply --verbose "$(dirname "$0")/patch.diff"\n'
        'echo "Gold patch applied"\n'
    )
    _write_atomic(solve_sh, solve_content)
    os.chmod(str(solve_sh), 0o755)

    _write_atomic(solution_dir / "patch.diff", inputs.gold_patch)

    tests_dir = task_dir / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)

    _write_atomic(tests_dir / "test.sh", _test_sh_content())
    os.chmod(str(tests_dir / "test.sh"), 0o755)

    _write_atomic(tests_dir / "grade.py", _grade_py_content())
    os.chmod(str(tests_dir / "grade.py"), 0o755)

    _write_atomic(tests_dir / "run_script.sh", _run_script_sh_content())
    os.chmod(str(tests_dir / "run_script.sh"), 0o755)

    _write_atomic(tests_dir / "parser.py", _parser_py_content())

    _write_atomic(tests_dir / "test_patch.diff", inputs.test_patch)

    _write_json(tests_dir / "fail_to_pass.json", inputs.fail_to_pass)
    _write_json(tests_dir / "pass_to_pass.json", inputs.pass_to_pass)

    env_dir = task_dir / "environment"
    env_dir.mkdir(parents=True, exist_ok=True)
    dockerfile_content = _dockerfile_content(
        inputs.programming_language, inputs.source_repo, inputs.base_commit
    )
    _write_atomic(env_dir / "Dockerfile", dockerfile_content)

    return task_dir


# ─── validation ─────────────────────────────────────────────────────

def _validate_inputs(inputs: PackageInputs, task_dir: Path) -> None:
    """Validate package metadata and reject missing or invalid fields."""
    errors: list[str] = []

    if inputs.instance_id != task_dir.name:
        errors.append(
            f"instance_id ({inputs.instance_id}) != folder name ({task_dir.name})"
        )

    if not re.fullmatch(r"[0-9a-f]{40}", inputs.base_commit):
        errors.append(f"base_commit ({inputs.base_commit}) is not a 40-char sha")

    _check_language_consistency(inputs, errors)
    _check_patch_disjointness(inputs, errors)

    if not isinstance(inputs.fail_to_pass, list):
        errors.append("fail_to_pass must be a JSON-compatible list")
    if not isinstance(inputs.pass_to_pass, list):
        errors.append("pass_to_pass must be a JSON-compatible list")

    if errors:
        raise ValueError("; ".join(errors) + f" in instance_id={inputs.instance_id}")


def _check_language_consistency(
    inputs: PackageInputs, errors: list[str]
) -> None:
    ext_to_lang = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "javascript",
        ".tsx": "javascript",
        ".cpp": "cpp",
        ".cc": "cpp",
        ".cxx": "cpp",
        ".h": "cpp",
        ".hpp": "cpp",
    }
    gold_exts: dict[str, int] = {}
    for line in inputs.gold_patch.splitlines():
        m = re.match(r"^\+\+\+ b/(.+)$", line.strip())
        if m:
            _, ext = os.path.splitext(m.group(1))
            if ext in ext_to_lang:
                lang = ext_to_lang[ext]
                gold_exts[lang] = gold_exts.get(lang, 0) + 1
    plang = (inputs.programming_language or "").lower()
    if plang and gold_exts:
        dom = max(gold_exts, key=gold_exts.get)
        if dom != plang:
            errors.append(
                f"programming_language={plang} but gold patch is mostly {dom}"
            )


def _check_patch_disjointness(inputs: PackageInputs, errors: list[str]) -> None:
    gold_paths: set[str] = set()
    test_paths: set[str] = set()
    for line in inputs.gold_patch.splitlines():
        m = re.match(r"^\+\+\+ b/(.+)$", line.strip())
        if m:
            gold_paths.add(m.group(1).strip())
    for line in inputs.test_patch.splitlines():
        m = re.match(r"^\+\+\+ b/(.+)$", line.strip())
        if m:
            test_paths.add(m.group(1).strip())
    shared = gold_paths & test_paths
    if shared:
        errors.append(
            f"gold and test patch edit the same file(s): {sorted(shared)}"
            " (gold gets reverted on test-path reset)"
        )


# ─── file writing helpers ───────────────────────────────────────────

def _write_atomic(path: Path, content: str) -> None:
    _mkdir_parents(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(content, encoding="utf-8", newline="\n")
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _mkdir_parents(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def _write_json(path: Path, data: list | dict) -> None:
    _write_atomic(path, json.dumps(data, indent=2) + "\n")


# ─── task.toml generation ───────────────────────────────────────────

def _write_task_toml(
    task_dir: Path,
    instance_id: str,
    source_repo: str,
    base_commit: str,
    license_str: str,
    programming_language: str,
) -> None:
    toml_content = (
        "# Generated by pipeline/package_writer.py\n"
        "[metadata]\n"
        f'name = "{instance_id}"\n'
        f'instance_id = "{instance_id}"\n'
        'task = "swe-feature-implementation"\n'
        f'source_repo = "{source_repo}"\n'
        f'base_commit = "{base_commit}"\n'
        f'license = "{license_str}"\n'
        f'programming_language = "{programming_language}"\n'
        "\n"
        "[environment]\n"
        'docker_image = ""\n'
        '# Harbor 0.25.0 Docker provider rejects "no-network" unless the provider\n'
        '# advertises disable_internet; the Dockerfile also clones the repo at build\n'
        '# time, so a networked build is required. "public" passes check_structure.\n'
        'network_mode = "public"\n'
        "\n"
        "[agent]\n"
        'timeout_sec = 3600.0\n'
        "\n"
        "[verifier]\n"
        'environment_mode = "shared"\n'
        'timeout_sec = 3600.0\n'
        "\n"
        "[rollout_baseline.oracle]\n"
        "reward = 1.0\n"
        "\n"
        "[rollout_baseline.nop]\n"
        "reward = 0.0\n"
    )
    _write_atomic(task_dir / "task.toml", toml_content)


# ─── tests/test.sh ──────────────────────────────────────────────────

def _test_sh_content() -> str:
    return (
        "#!/usr/bin/env bash\n"
        "set -uo pipefail\n"
        'HERE="$(cd "$(dirname "$0")" && pwd)"\n'
        "mkdir -p /logs/verifier\n"
        'export PYTHONPATH="/app/src${PYTHONPATH:+:$PYTHONPATH}"\n'
        'python3 "$HERE/grade.py" "$HERE" "${APP_DIR:-/app}"\n'
    )


# ─── tests/grade.py ─────────────────────────────────────────────────

def _grade_py_content() -> str:
    return (
        "#!/usr/bin/env python3\n"
        '"""grade.py — organizer grading orchestrator.\n'
        "\n"
        "Usage: grade.py <tests_dir> <app_dir>\n"
        "\n"
        "Harbor applies the gold (oracle) or leaves the repo untouched (nop) BEFORE\n"
        "this runs. grade.py then:\n"
        "  1. resets the test-patch paths to HEAD (so tests come from the patch),\n"
        "  2. applies tests/test_patch.diff,\n"
        "  3. runs tests/run_script.sh (only the manifest-named test files),\n"
        "  4. parses with tests/parser.py into {test_id: STATUS},\n"
        "  5. scores against fail_to_pass.json / pass_to_pass.json,\n"
        "  6. writes /logs/verifier/reward.json + grading_details.json.\n"
        '"""\n'
        "import json\n"
        "import re\n"
        "import subprocess\n"
        "import sys\n"
        "from pathlib import Path\n"
        "\n"
        "LOG_DIR = Path('/logs/verifier')\n"
        "\n"
        "\n"
        "def _record(reward, details, note=''):\n"
        "    LOG_DIR.mkdir(parents=True, exist_ok=True)\n"
        "    payload = {'reward': float(reward), **details}\n"
        "    if note:\n"
        "        payload['note'] = note\n"
        "    (LOG_DIR / 'reward.json').write_text(json.dumps(payload, indent=2))\n"
        "    (LOG_DIR / 'grading_details.json').write_text(json.dumps(payload, indent=2))\n"
        "    (LOG_DIR / 'reward.txt').write_text('1' if reward == 1.0 else '0')\n"
        "    print(json.dumps(payload, indent=2))\n"
        "\n"
        "\n"
        "def _diff_b_paths(diff_path):\n"
        "    paths = []\n"
        "    if not diff_path.is_file():\n"
        "        return paths\n"
        "    for ln in diff_path.read_text(encoding='utf-8', errors='replace').splitlines():\n"
        "        m = re.match(r'^\\+\\+\\+ b/(.+)$', ln.strip())\n"
        "        if m and m.group(1) != '/dev/null':\n"
        "            paths.append(m.group(1).strip())\n"
        "    return list(dict.fromkeys(paths))\n"
        "\n"
        "\n"
        "def main():\n"
        "    tests_dir = Path(sys.argv[1]).resolve()\n"
        "    app = Path(sys.argv[2] if len(sys.argv) > 2 else '/app').resolve()\n"
        "    empty = {'f2p_passed': 0, 'f2p_total': 0, 'p2p_passed': 0, 'p2p_total': 0,\n"
        "             'resolved': False}\n"
        "\n"
        "    f2p = json.loads((tests_dir / 'fail_to_pass.json').read_text())\n"
        "    p2p = json.loads((tests_dir / 'pass_to_pass.json').read_text())\n"
        "\n"
        "    # 1. reset test-patch paths so any stale copy is replaced by the patch\n"
        "    test_diff = tests_dir / 'test_patch.diff'\n"
        "    for rel in _diff_b_paths(test_diff):\n"
        "        subprocess.run(['git', '-C', str(app), 'checkout', 'HEAD', '--', rel],\n"
        "                       capture_output=True, text=True)\n"
        "\n"
        "    # 2. apply the test patch\n"
        "    ap = subprocess.run(['git', '-C', str(app), 'apply', str(test_diff)],\n"
        "                        capture_output=True, text=True)\n"
        "    if ap.returncode != 0:\n"
        "        d = dict(empty)\n"
        "        d['f2p_total'] = len(f2p)\n"
        "        d['p2p_total'] = len(p2p)\n"
        "        _record(0.0, d, note='test patch failed: ' + (ap.stderr or '').strip())\n"
        "        return 0\n"
        "\n"
        "    # 3. run the suite\n"
        "    env = dict(**__import__('os').environ)\n"
        "    env.setdefault('PYTHONPATH', '')\n"
        "    env['PYTHONPATH'] = str(app / 'src') + (':' + env['PYTHONPATH'] if env['PYTHONPATH'] else '')\n"
        "    rp = subprocess.run(['bash', str(tests_dir / 'run_script.sh'), str(tests_dir), str(app)],\n"
        "                        capture_output=True, text=True, cwd=str(app), env=env, timeout=3600)\n"
        "    stdout = rp.stdout\n"
        "    (LOG_DIR / 'runner_stdout.log').write_text(stdout)\n"
        "    (LOG_DIR / 'runner_stderr.log').write_text(rp.stderr)\n"
        "\n"
        "    # 4. parse\n"
        "    sys.path.insert(0, str(tests_dir))\n"
        "    from parser import parse_runner_output\n"
        "    parsed = parse_runner_output(stdout, rp.stderr)\n"
        "\n"
        "    # 5. score\n"
        "    f2p_passed = sum(1 for t in f2p if parsed.get(t) == 'PASSED')\n"
        "    p2p_passed = sum(1 for t in p2p if parsed.get(t) == 'PASSED')\n"
        "    f2p_total, p2p_total = len(f2p), len(p2p)\n"
        "    if p2p_total and p2p_passed != p2p_total:\n"
        "        reward = 0.0\n"
        "    elif f2p_total and f2p_passed == f2p_total:\n"
        "        reward = 1.0\n"
        "    elif f2p_total:\n"
        "        reward = f2p_passed / f2p_total\n"
        "    else:\n"
        "        reward = 1.0\n"
        "\n"
        "    details = {'f2p_passed': f2p_passed, 'f2p_total': f2p_total,\n"
        "               'p2p_passed': p2p_passed, 'p2p_total': p2p_total,\n"
        "               'resolved': reward == 1.0}\n"
        "    _record(reward, details)\n"
        "    return 0\n"
        "\n"
        "\n"
        "if __name__ == '__main__':\n"
        "    sys.exit(main())\n"
    )


# ─── tests/run_script.sh ────────────────────────────────────────────

def _run_script_sh_content() -> str:
    return (
        "#!/usr/bin/env bash\n"
        "set -uo pipefail\n"
        "# Usage: run_script.sh <tests_dir> <app_dir>\n"
        'TESTS_DIR="${1:-$(cd "$(dirname "$0")" && pwd)}"\n'
        'APP="${2:-/app}"\n'
        "mkdir -p /logs/verifier\n\n"
        "# Derive the unique test files named in the F2P/P2P manifests and run ONLY\n"
        "# the ones that are present in the current tree. Naming a missing path makes\n"
        "# pytest abort before running anything -- including the tests that exist.\n"
        'FILES=$(python3 - "$TESTS_DIR" <<\\PY\n'
        "import json, sys\n"
        "from pathlib import Path\n"
        "tests_dir = Path(sys.argv[1])\n"
        "ids = []\n"
        "for name in ('fail_to_pass.json', 'pass_to_pass.json'):\n"
        "    p = tests_dir / name\n"
        "    if p.is_file():\n"
        "        ids.extend(json.loads(p.read_text()))\n"
        "files = []\n"
        "for tid in ids:\n"
        "    f = tid.split('::', 1)[0]\n"
        "    if f not in files:\n"
        "        files.append(f)\n"
        "print(' '.join(files))\n"
        "PY\n"
        ")\n\n"
        "PRESENT_FILES=\"\"\n"
        'for f in $FILES; do\n'
        '  if [ -f "$APP/$f" ]; then\n'
        '    PRESENT_FILES="$PRESENT_FILES $f"\n'
        '  else\n'
        '    echo "SKIP missing: $f" >&2\n'
        "  fi\n"
        "done\n\n"
        'if [ -z "$PRESENT_FILES" ]; then\n'
        '  echo "no manifest test files present" >&2\n'
        "  exit 0\n"
        "fi\n\n"
        'cd "$APP"\n'
        '# -o addopts= clears repo-configured addopts (e.g. coverage) that would\n'
        "# otherwise interfere with a targeted run.\n"
        'python3 -m pytest $PRESENT_FILES -rA --tb=short -p no:cacheprovider -o addopts= 2>/logs/verifier/stderr.log\n'
    )


# ─── tests/parser.py ────────────────────────────────────────────────

def _parser_py_content() -> str:
    return (
        '"""parser.py — parse pytest -rA output into {test_id: STATUS}.\n'
        "\n"
        "The manifest vocabulary is the runner's own: 'test_file.py::test_name'\n"
        "(exactly as pytest prints it), so the parser preserves the full id.\n"
        '"""\n'
        "import re\n"
        "\n"
        "_LINE = re.compile(r'^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\\s+(\\S+::\\S+)')\n"
        "\n"
        "\n"
        "def parse_runner_output(stdout: str, stderr: str = '') -> dict:\n"
        "    results = {}\n"
        "    for raw in (stdout or '').splitlines():\n"
        "        line = raw.strip()\n"
        "        m = _LINE.match(line)\n"
        "        if not m:\n"
        "            continue\n"
        "        status, test_id = m.group(1), m.group(2)\n"
        "        results[test_id] = status\n"
        "    return results\n"
    )


# ─── environment/Dockerfile ─────────────────────────────────────────

def _dockerfile_content(language: str, source_repo: str, base_commit: str) -> str:
    py_vers = "python:3.12-slim"
    return (
        f"FROM {py_vers}\n"
        "\n"
        "ENV PYTHONDONTWRITEBYTECODE=1 \\\n"
        "    PYTHONUNBUFFERED=1 \\\n"
        "    PIP_DISABLE_PIP_VERSION_CHECK=1\n"
        "\n"
        "RUN apt-get update && apt-get install -y --no-install-recommends \\\n"
        "    git \\\n"
        "    ca-certificates \\\n"
        "    && rm -rf /var/lib/apt/lists/*\n"
        "\n"
        "WORKDIR /app\n"
        "\n"
        f"RUN git clone https://github.com/{source_repo}.git . \\\n"
        f"    && git checkout --detach {base_commit}\n"
        "\n"
        "RUN python -m pip install --no-cache-dir pytest==8.4.1 \\\n"
        "    && python -m pip install --no-cache-dir -e .\n"
    )
