"""Meaningful gold mutations for task validation.

``mutation_check`` used to replace ``solution/patch.diff`` with an **empty patch**.
That is not a mutation of the gold — it is the NOP baseline, so the old check only
reproved that the task scores 0 without a solution. It never showed that the feature
tests detect a *wrong* implementation.

This module builds a real mutant: it materializes the gold implementation, picks a
definition the gold patch actually changes, applies a behaviour-breaking edit to that
definition (remove a raised error, invert a branch test, or drop a return value), and
re-diffs the result against the pinned baseline. The caller then runs the task's own
feature tests against the mutant package and requires the fail-to-pass tests to fail.

The mutant is only ever materialized in a temporary copy; the original package and
its gold patch are never modified.
"""
from __future__ import annotations

import ast
import difflib
import hashlib
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pipeline import relevance


@dataclass
class Mutation:
    """One applied mutation, with the behaviour it is expected to break."""

    operator: str
    symbol: str
    path: str
    line: int
    original: str
    replacement: str
    behavior: str
    patch: str  # the mutated gold patch (diff against the pinned baseline)

    def to_json(self) -> dict:
        return {
            "operator": self.operator,
            "symbol": self.symbol,
            "path": self.path,
            "line": self.line,
            "original": self.original,
            "replacement": self.replacement,
            "behavior": self.behavior,
            "mutated_patch_sha256": hashlib.sha256(self.patch.encode("utf-8")).hexdigest(),
        }


class MutationError(RuntimeError):
    """No behaviour-breaking mutation could be produced for this gold patch."""


def _defs(tree: ast.Module) -> dict[str, ast.AST]:
    """Map qualname -> definition node (functions, classes and methods)."""
    out: dict[str, ast.AST] = {}

    def walk(body, prefix: str) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[prefix + node.name] = node
            elif isinstance(node, ast.ClassDef):
                out[prefix + node.name] = node
                walk(node.body, prefix + node.name + ".")

    walk(tree.body, "")
    return out


def _inside_changed(qualname: str, changed: set[str]) -> bool:
    """A definition is a mutation target when it or a parent class changed."""
    parts = qualname.split(".")
    for i in range(1, len(parts) + 1):
        if ".".join(parts[:i]) in changed:
            return True
    return False


def _mutate_source(text: str, changed: set[str]) -> tuple[str, dict] | None:
    """Apply one deterministic behaviour-breaking edit to a changed definition."""
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    for qualname, node in _defs(tree).items():
        if not _inside_changed(qualname, changed) or isinstance(node, ast.ClassDef):
            continue
        # Operator 1: drop a raised error (validation/usage errors are feature behaviour).
        for sub in ast.walk(node):
            if isinstance(sub, ast.Raise):
                indent = " " * (len(lines[sub.lineno - 1]) - len(lines[sub.lineno - 1].lstrip()))
                original = "".join(lines[sub.lineno - 1: sub.end_lineno])
                mutated = list(lines)
                mutated[sub.lineno - 1: sub.end_lineno] = [f"{indent}pass\n"]
                return "".join(mutated), {
                    "operator": "remove_raise",
                    "symbol": qualname,
                    "line": sub.lineno,
                    "original": original.strip(),
                    "replacement": "pass",
                    "behavior": f"the error raised in {qualname} is no longer raised, so the "
                                f"rejection path the feature specifies cannot happen",
                }
        # Operator 2: invert a branch test.
        for sub in ast.walk(node):
            if isinstance(sub, ast.If):
                original_line = lines[sub.lineno - 1]
                stripped = original_line.rstrip("\n")
                if not stripped.rstrip().endswith(":"):
                    continue
                head = stripped.rstrip()[:-1].rstrip()
                space = " " * (len(stripped) - len(stripped.lstrip()))
                indent_inner = " " * (len(stripped) - len(stripped.lstrip()))
                test_src = ast.unparse(sub.test)
                replacement = f"{indent_inner}if not ({test_src}):\n"
                mutated = list(lines)
                mutated[sub.lineno - 1] = replacement
                return "".join(mutated), {
                    "operator": "invert_condition",
                    "symbol": qualname,
                    "line": sub.lineno,
                    "original": head.strip() + ":",
                    "replacement": replacement.strip(),
                    "behavior": f"the branch condition in {qualname} is inverted, so the "
                                f"feature takes the opposite decision for that input",
                }
        # Operator 3: drop a return value.
        for sub in ast.walk(node):
            if isinstance(sub, ast.Return) and sub.value is not None:
                original_line = lines[sub.lineno - 1]
                indent = " " * (len(original_line) - len(original_line.lstrip()))
                mutated = list(lines)
                mutated[sub.lineno - 1: sub.end_lineno] = [f"{indent}return None\n"]
                return "".join(mutated), {
                    "operator": "return_none",
                    "symbol": qualname,
                    "line": sub.lineno,
                    "original": ast.unparse(sub),
                    "replacement": "return None",
                    "behavior": f"{qualname} returns None instead of the value the feature "
                                f"must produce",
                }
    return None


def _diff(base_text: str, new_text: str, rel: str) -> str:
    chunks = [f"diff --git a/{rel} b/{rel}\n"]
    diff = difflib.unified_diff(base_text.splitlines(keepends=True),
                               new_text.splitlines(keepends=True),
                               fromfile=f"a/{rel}", tofile=f"b/{rel}")
    for line in diff:
        chunks.append(line if line.endswith("\n") else line + "\n")
    return "".join(chunks)


def build_mutant(gold_patch: str, repo: Path, *, base_commit: str) -> Mutation:
    """Return a mutant gold patch that breaks one behaviour the patch implements.

    Raises ``MutationError`` when the patch cannot be applied or no behaviour-breaking
    edit can be derived from it — a task whose gold cannot be mutated is not
    automatically accepted.
    """
    repo = Path(repo)
    touched = [p for p in relevance.touched_files(gold_patch) if p.endswith(".py")]
    if not touched:
        raise MutationError("gold patch touches no Python source")

    try:
        after = relevance.apply_patch_to_copy(gold_patch, repo, Path(tempfile.mkdtemp()),
                                              base_commit=base_commit)
    except relevance.PatchError as exc:
        raise MutationError(str(exc)) from exc

    change = relevance.changed_symbols(gold_patch, repo, base_commit=base_commit)

    for rel in touched:
        module = relevance.module_name_for(rel)
        quals = change.changed(module) if module else set()
        if not quals:
            continue
        result = _mutate_source(after[rel], quals)
        if result is None:
            continue
        mutated_text, info = result
        base_text = relevance.git_blob(repo, rel, base_commit)
        patch = _diff(base_text, mutated_text, rel)
        return Mutation(patch=patch, path=rel, **info)
    raise MutationError("no behaviour-breaking mutation could be derived from the gold patch")
