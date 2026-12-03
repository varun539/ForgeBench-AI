"""parser.py — parse pytest -rA output into {test_id: STATUS}.

The manifest vocabulary is the runner's own: 'test_file.py::test_name'
(exactly as pytest prints it), so the parser preserves the full id.
"""
import re

_LINE = re.compile(r'^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\s+(\S+::\S+)')


def parse_runner_output(stdout: str, stderr: str = '') -> dict:
    results = {}
    for raw in (stdout or '').splitlines():
        line = raw.strip()
        m = _LINE.match(line)
        if not m:
            continue
        status, test_id = m.group(1), m.group(2)
        results[test_id] = status
    return results
