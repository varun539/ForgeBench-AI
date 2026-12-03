#!/usr/bin/env python3
"""grade.py — organizer grading orchestrator.

Usage: grade.py <tests_dir> <app_dir>

Harbor applies the gold (oracle) or leaves the repo untouched (nop) BEFORE
this runs. grade.py then:
  1. resets the test-patch paths to HEAD (so tests come from the patch),
  2. applies tests/test_patch.diff,
  3. runs tests/run_script.sh (only the manifest-named test files),
  4. parses with tests/parser.py into {test_id: STATUS},
  5. scores against fail_to_pass.json / pass_to_pass.json,
  6. writes /logs/verifier/reward.json + grading_details.json.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

LOG_DIR = Path('/logs/verifier')


def _record(reward, details, note=''):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    payload = {'reward': float(reward), **details}
    if note:
        payload['note'] = note
    (LOG_DIR / 'reward.json').write_text(json.dumps(payload, indent=2))
    (LOG_DIR / 'grading_details.json').write_text(json.dumps(payload, indent=2))
    (LOG_DIR / 'reward.txt').write_text('1' if reward == 1.0 else '0')
    print(json.dumps(payload, indent=2))


def _diff_b_paths(diff_path):
    paths = []
    if not diff_path.is_file():
        return paths
    for ln in diff_path.read_text(encoding='utf-8', errors='replace').splitlines():
        m = re.match(r'^\+\+\+ b/(.+)$', ln.strip())
        if m and m.group(1) != '/dev/null':
            paths.append(m.group(1).strip())
    return list(dict.fromkeys(paths))


def main():
    tests_dir = Path(sys.argv[1]).resolve()
    app = Path(sys.argv[2] if len(sys.argv) > 2 else '/app').resolve()
    empty = {'f2p_passed': 0, 'f2p_total': 0, 'p2p_passed': 0, 'p2p_total': 0,
             'resolved': False}

    f2p = json.loads((tests_dir / 'fail_to_pass.json').read_text())
    p2p = json.loads((tests_dir / 'pass_to_pass.json').read_text())

    # 1. reset test-patch paths so any stale copy is replaced by the patch
    test_diff = tests_dir / 'test_patch.diff'
    for rel in _diff_b_paths(test_diff):
        subprocess.run(['git', '-C', str(app), 'checkout', 'HEAD', '--', rel],
                       capture_output=True, text=True)

    # 2. apply the test patch
    ap = subprocess.run(['git', '-C', str(app), 'apply', str(test_diff)],
                        capture_output=True, text=True)
    if ap.returncode != 0:
        d = dict(empty)
        d['f2p_total'] = len(f2p)
        d['p2p_total'] = len(p2p)
        _record(0.0, d, note='test patch failed: ' + (ap.stderr or '').strip())
        return 0

    # 3. run the suite
    env = dict(**__import__('os').environ)
    env.setdefault('PYTHONPATH', '')
    env['PYTHONPATH'] = str(app / 'src') + (':' + env['PYTHONPATH'] if env['PYTHONPATH'] else '')
    rp = subprocess.run(['bash', str(tests_dir / 'run_script.sh'), str(tests_dir), str(app)],
                        capture_output=True, text=True, cwd=str(app), env=env, timeout=3600)
    stdout = rp.stdout
    (LOG_DIR / 'runner_stdout.log').write_text(stdout)
    (LOG_DIR / 'runner_stderr.log').write_text(rp.stderr)

    # 4. parse
    sys.path.insert(0, str(tests_dir))
    from parser import parse_runner_output
    parsed = parse_runner_output(stdout, rp.stderr)

    # 5. score
    f2p_passed = sum(1 for t in f2p if parsed.get(t) == 'PASSED')
    p2p_passed = sum(1 for t in p2p if parsed.get(t) == 'PASSED')
    f2p_total, p2p_total = len(f2p), len(p2p)
    if p2p_total and p2p_passed != p2p_total:
        reward = 0.0
    elif f2p_total and f2p_passed == f2p_total:
        reward = 1.0
    elif f2p_total:
        reward = f2p_passed / f2p_total
    else:
        reward = 1.0

    details = {'f2p_passed': f2p_passed, 'f2p_total': f2p_total,
               'p2p_passed': p2p_passed, 'p2p_total': p2p_total,
               'resolved': reward == 1.0}
    _record(reward, details)
    return 0


if __name__ == '__main__':
    sys.exit(main())
