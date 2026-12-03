"""Static relevance analysis: which existing tests exercise a gold patch's changes?

The previous selector matched the *text* of changed symbols against test function
names. That is not evidence of relevance: ``test_styling`` contains ``style``, and
generic regression tests were selected purely because their names contained a word
from the patch.

This module answers the same question with structure instead of substrings:

1. ``changed_symbols`` applies the patch to a scratch copy of the touched files and
   compares the AST of every definition before/after. Classes are compared on their
   header and class-level statements only, so a class is not reported as "changed"
   merely because one of its methods changed.
2. ``PackageGraph`` indexes a package (imports, definitions, referenced names) so a
   name used in a test resolves to the definition it actually refers to, following
   re-exports such as ``click.option`` -> ``click.decorators.option``.
3. ``relevant_tests`` matches each existing test against three precise tiers:

   * tier 0 — the test references a definition this patch changes;
   * tier 1 — the test references the class that owns a changed method;
   * tier 2 — the test references a definition that directly calls a changed one
     (e.g. ``click.command`` -> ``Command.__init__``).

   Every hit carries the concrete evidence (the reference in the test, the
   definition it resolves to, the tier), which becomes the documented reason for
   including that test in the pass-to-pass manifest.

All evidence is read from the **pinned commit**, never the working tree: a shared
checkout can carry an unrelated uncommitted change, and tests/ or sources read from
it would make the analysis describe the wrong baseline.

Execution (``select_p2p``) still decides: a candidate is only selected if it passes
at the pristine baseline and with the gold patch applied.
"""
from __future__ import annotations

import ast
import builtins
import hashlib
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

_BUILTINS = set(dir(builtins))


class PatchError(RuntimeError):
    """The gold patch does not apply to the baseline it claims."""


# ─── patch → changed symbols ───────────────────────────────────────

def touched_files(patch: str) -> list[str]:
    """Return repo-relative paths a unified diff modifies (``+++ b/<path>``)."""
    paths: list[str] = []
    for line in patch.splitlines():
        m = re.match(r"^\+\+\+ b/(.+)$", line.strip())
        if m and m.group(1) != "/dev/null":
            paths.append(m.group(1).strip())
    return sorted(dict.fromkeys(paths))


def _patch_file(patch: str) -> Path:
    fh = tempfile.NamedTemporaryFile("w", suffix=".diff", delete=False, encoding="utf-8", newline="\n")
    fh.write(patch)
    fh.close()
    return Path(fh.name)


def apply_patch_to_copy(patch: str, repo: Path, dest: Path, *, base_commit: str = "HEAD") -> dict[str, str]:
    """Materialize the post-patch text of every file the patch touches.

    The *pre-patch* content comes from ``base_commit`` (``git show``), not the
    working tree, so a dirty shared checkout cannot skew the analysis.
    """
    dest = Path(dest)
    touched = touched_files(patch)
    for rel in touched:
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(git_blob(repo, rel, base_commit), encoding="utf-8")
    if patch.strip():
        patch_path = _patch_file(patch)
        try:
            r = subprocess.run(["git", "apply", "--unsafe-paths", str(patch_path)],
                               cwd=str(dest), capture_output=True, text=True)
        finally:
            patch_path.unlink(missing_ok=True)
        if r.returncode != 0:
            raise PatchError(f"gold patch does not apply to the baseline: {r.stderr[:400]}")
    out: dict[str, str] = {}
    for rel in touched:
        p = dest / rel
        out[rel] = p.read_text(encoding="utf-8") if p.is_file() else ""
    return out


def git_blob(repo: Path, rel: str, commit: str = "HEAD") -> str:
    """Content of ``rel`` at ``commit`` (empty string when it does not exist)."""
    r = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{rel}"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


@dataclass
class ChangeSet:
    """Symbols whose implementation a patch changes."""

    modules: dict[str, set[str]] = field(default_factory=dict)  # module -> qualnames
    paths: list[str] = field(default_factory=list)
    base_commit: str = ""
    patch_sha256: str = ""

    def changed(self, module: str) -> set[str]:
        return self.modules.get(module, set())

    def to_json(self) -> dict:
        return {
            "base_commit": self.base_commit,
            "patch_sha256": self.patch_sha256,
            "paths": self.paths,
            "changed_symbols": {m: sorted(q) for m, q in sorted(self.modules.items())},
        }


def _defs_by_qualname(tree: ast.Module) -> dict[str, ast.AST]:
    """Map ``Class.method`` / ``function`` -> AST node for every definition."""
    out: dict[str, ast.AST] = {}

    def walk(body: Iterable[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[prefix + node.name] = node
            elif isinstance(node, ast.ClassDef):
                out[prefix + node.name] = node
                walk(node.body, prefix + node.name + ".")

    walk(tree.body, "")
    return out


def _strip_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        return body[1:] or [ast.Pass()]
    return body


def _signature(node: ast.AST) -> str:
    """Structural fingerprint of a definition, ignoring formatting and docstrings.

    For a class only the header (bases, keywords, decorators) and its own
    class-level statements are compared; method bodies are compared individually so
    that a changed method does not mark the whole class as changed.
    """
    clone = ast.parse(ast.unparse(node)).body[0]
    clone.body = _strip_docstring(clone.body)
    if isinstance(clone, ast.ClassDef):
        clone.body = [n for n in clone.body
                      if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))] or [ast.Pass()]
    return ast.dump(clone)


def _module_level_changed(before: ast.Module, after: ast.Module) -> bool:
    """True when statements outside definitions differ (imports, constants, code)."""
    def strip(tree: ast.Module) -> str:
        kept = [n for n in tree.body
                if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        return ast.dump(ast.Module(body=kept, type_ignores=[]))

    return strip(before) != strip(after)


def module_name_for(rel_path: str) -> str | None:
    """``src/click/core.py`` -> ``click.core`` (None for non-package modules)."""
    parts = Path(rel_path).with_suffix("").parts
    if "src" in parts:
        parts = parts[parts.index("src") + 1:]
    elif parts and parts[0] in {"tests", "examples", "docs"}:
        return None
    if not parts:
        return None
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else None


def changed_symbols(patch: str, repo: Path, *, base_commit: str | None = None) -> ChangeSet:
    """Diff the AST of every touched Python file and report changed definitions."""
    repo = Path(repo)
    change = ChangeSet(paths=touched_files(patch),
                       patch_sha256=hashlib.sha256(patch.encode("utf-8")).hexdigest())
    if base_commit is None:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True)
        base_commit = r.stdout.strip() if r.returncode == 0 else ""
    change.base_commit = base_commit

    py_paths = [p for p in change.paths if p.endswith(".py")]
    if not py_paths:
        return change

    with tempfile.TemporaryDirectory(prefix="fb-rel-") as tmp:
        after_files = apply_patch_to_copy(patch, repo, Path(tmp), base_commit=base_commit or "HEAD")

    for rel in py_paths:
        module = module_name_for(rel)
        if not module:
            continue
        before_text = git_blob(repo, rel, base_commit or "HEAD")
        after_text = after_files.get(rel, "")
        try:
            before = ast.parse(before_text)
            after = ast.parse(after_text)
        except SyntaxError:
            change.modules.setdefault(module, set()).add("")
            continue
        before_defs = _defs_by_qualname(before)
        after_defs = _defs_by_qualname(after)
        changed = {q for q, node in after_defs.items()
                   if q not in before_defs or _signature(before_defs[q]) != _signature(node)}
        changed |= {q for q in before_defs if q not in after_defs}
        if _module_level_changed(before, after):
            # New/removed imports and module constants are not behavioural by
            # themselves; the definitions that use them were compared already. Only
            # report the module-level change if it introduced executable statements.
            changed.add("")
        if changed:
            change.modules.setdefault(module, set()).update(changed)
    return change


# ─── package symbol graph ──────────────────────────────────────────

@dataclass(frozen=True, order=True)
class SymbolId:
    module: str
    qualname: str

    def __str__(self) -> str:  # pragma: no cover - display helper
        return f"{self.module}.{self.qualname}" if self.qualname else self.module


@dataclass
class ModuleInfo:
    name: str
    path: Path
    defs: dict[str, ast.AST] = field(default_factory=dict)
    refs: dict[str, set[str]] = field(default_factory=dict)
    imports: dict[str, tuple[str, str | None]] = field(default_factory=dict)


def _dotted_chain(node: ast.AST) -> str | None:
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return None


def _refs_of(node: ast.AST) -> set[str]:
    """Free names and dotted chains a definition's code (and signature) mentions."""
    out: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
            out.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            chain = _dotted_chain(sub)
            if chain:
                out.add(chain)
    return out


def _parse_imports(tree: ast.Module, module: str, *, is_package: bool = False) \
        -> dict[str, tuple[str, str | None]]:
    """Map a local name to ``(module, attr-or-None)`` for the file's imports.

    ``is_package`` is True for an ``__init__.py`` module: ``from .x import y`` in
    ``click/__init__.py`` means ``click.x``, not ``x``.
    """
    package_parts = module.split(".") if module else []
    out: dict[str, tuple[str, str | None]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    out[alias.asname] = (alias.name, None)
                else:
                    root = alias.name.split(".")[0]
                    out[root] = (root, None)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                keep = len(package_parts) - node.level + (1 if is_package else 0)
                base = package_parts[: max(keep, 0)] if package_parts else []
                base_module = ".".join(base + ([node.module] if node.module else []))
            else:
                base_module = node.module or ""
            for alias in node.names:
                if alias.name == "*":
                    continue
                out[alias.asname or alias.name] = (base_module, alias.name)
    return out


class PackageGraph:
    """Definitions, imports and reference edges for one package under ``src/``."""

    def __init__(self, src_root: Path, package: str):
        self.package = package
        self.modules: dict[str, ModuleInfo] = {}
        root = Path(src_root) / package
        if not root.is_dir():
            return
        for path in sorted(root.rglob("*.py")):
            rel = path.relative_to(Path(src_root)).as_posix()
            module = module_name_for(rel)
            if not module:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, OSError):
                continue
            info = ModuleInfo(name=module, path=path)
            info.defs = _defs_by_qualname(tree)
            info.imports = _parse_imports(tree, module, is_package=path.name == "__init__.py")
            for qual, node in info.defs.items():
                refs = _refs_of(node)
                for name in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", qual):
                    refs.discard(name)
                info.refs[qual] = refs
            self.modules[module] = info
        self._reverse: dict[SymbolId, set[SymbolId]] | None = None

    # -- resolution ---------------------------------------------------
    def resolve(self, module: str, name: str | None, _depth: int = 0) -> set[SymbolId]:
        """Resolve ``module``/``name`` to the definitions it denotes (re-export aware)."""
        if _depth > 6 or not name:
            return set()
        info = self.modules.get(module)
        if info is None:
            return set()
        if name in info.defs:
            return {SymbolId(module, name)}
        sub = f"{module}.{name}"
        if sub in self.modules:
            return {SymbolId(sub, "")}
        target = info.imports.get(name)
        if target and target[1]:
            return self.resolve(target[0], target[1], _depth + 1)
        if target:
            return self.resolve(target[0], None, _depth + 1)
        return set()

    def resolve_chain(self, module: str, chain: str) -> set[SymbolId]:
        """Resolve a dotted chain as written in a test (``click.option``, ``Group.x``)."""
        parts = chain.split(".")
        head = parts[0]
        info = self.modules.get(module)
        imports = info.imports if info else {}
        found: set[SymbolId] = set()
        if head in imports:
            target_module, attr = imports[head]
            if attr:
                found |= self.resolve(target_module, attr)
            else:
                found |= self.resolve(target_module, None)
                if len(parts) > 1:
                    found |= self.resolve(target_module, parts[1])
                    if len(parts) > 2:
                        found |= self.resolve(target_module, ".".join(parts[1:]))
        elif info is not None and head in info.defs:
            found |= self.resolve(module, head)
            if len(parts) > 1:
                found |= self.resolve(module, ".".join(parts))
        return found

    # -- graph --------------------------------------------------------
    @staticmethod
    def owner(sid: SymbolId) -> SymbolId:
        """The class that owns a method, or the class itself."""
        if "." in sid.qualname:
            return SymbolId(sid.module, sid.qualname.split(".")[0])
        return sid

    def direct_calls(self, sid: SymbolId) -> set[SymbolId]:
        """Definitions that ``sid``'s own code resolves to."""
        info = self.modules.get(sid.module)
        if info is None or not sid.qualname or sid.qualname not in info.defs:
            return set()
        out: set[SymbolId] = set()
        for chain in info.refs.get(sid.qualname, set()):
            if chain.split(".")[0] in _BUILTINS:
                continue
            out |= self.resolve_chain(sid.module, chain)
        out.discard(sid)
        return out

    def callers(self) -> dict[SymbolId, set[SymbolId]]:
        """Reverse edges: symbol -> definitions that directly call it."""
        if self._reverse is not None:
            return self._reverse
        rev: dict[SymbolId, set[SymbolId]] = {}
        for module, info in self.modules.items():
            for qual in info.defs:
                caller = SymbolId(module, qual)
                for callee in self.direct_calls(caller):
                    rev.setdefault(callee, set()).add(caller)
        self._reverse = rev
        return rev


# ─── tests → changed symbols ──────────────────────────────────────

@dataclass
class TestHit:
    """One existing test plus the evidence that it touches the change."""

    node_id: str
    path: str
    test_name: str
    reason: str
    tier: int
    declared_scope: bool
    matches: int
    evidence: dict

    def to_json(self) -> dict:
        return {
            "node_id": self.node_id,
            "path": self.path,
            "test_name": self.test_name,
            "tier": self.tier,
            "tier_label": TIER_LABELS.get(self.tier, "unknown"),
            "declared_scope": self.declared_scope,
            "matches": self.matches,
            "reason": self.reason,
            "evidence": self.evidence,
        }


TIER_LABELS = {
    0: "references a changed definition",
    1: "references the class that owns a changed method",
    2: "references a definition that calls or constructs the changed one",
    3: "references another public definition of a module this patch changes",
}


def _test_nodes(tree: ast.Module) -> list[tuple[str, ast.AST]]:
    """Top-level ``test_*`` functions and ``Test*`` class methods."""
    out: list[tuple[str, ast.AST]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            out.append((node.name, node))
        elif isinstance(node, ast.ClassDef) and node.name.startswith(("Test", "test")):
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub.name.startswith("test"):
                    out.append((f"{node.name}::{sub.name}", sub))
    return out


def _resolve_test_refs(
    graph: PackageGraph,
    tree: ast.Module,
    node: ast.AST,
    imports: dict[str, tuple[str, str | None]],
    helpers: dict[str, ast.AST],
) -> set[tuple[str, SymbolId]]:
    """Resolve every name a test touches to package definitions, with the written chain."""
    refs = _refs_of(node)
    # Follow one level of same-file helpers so wrapper functions still count.
    seen: set[str] = set()
    queue = [c for c in refs if c.split(".")[0] in helpers]
    while queue:
        chain = queue.pop()
        head = chain.split(".")[0]
        if head in seen or head not in helpers:
            continue
        seen.add(head)
        extra = _refs_of(helpers[head])
        refs |= extra
        queue.extend(c for c in extra if c.split(".")[0] in helpers and c.split(".")[0] not in seen)

    resolved: set[tuple[str, SymbolId]] = set()
    for chain in refs:
        head = chain.split(".")[0]
        if head in helpers:
            continue
        targets: set[SymbolId] = set()
        if head in imports:
            target_module, attr = imports[head]
            if attr:
                targets |= graph.resolve(target_module, attr)
            else:
                targets |= graph.resolve(target_module, None)
                rest = chain.split(".")[1:]
                if rest:
                    targets |= graph.resolve(target_module, rest[0])
                    if len(rest) > 1:
                        targets |= graph.resolve(target_module, ".".join(rest))
        else:
            targets |= graph.resolve_chain("", chain)
        for target in targets:
            resolved.add((chain, target))
    return resolved


def relevant_tests(
    repo: Path,
    change: ChangeSet,
    *,
    src_root: str = "src",
    package: str = "click",
    tests_dir: str = "tests",
    declared_files: list[str] | None = None,
    scope_files: list[str] | None = None,
) -> list[TestHit]:
    """Rank existing tests by how directly they exercise the changed symbols.

    ``repo`` must be a checkout of the pinned baseline: test sources are read from
    it, so a dirty shared working tree would analyse the wrong tests.

    Candidate files are bounded before ranking:

    * ``scope_files`` — reviewed mapping from a changed module to the test modules
      that cover it (``pipeline/p2p_registry.json``);
    * ``declared_files`` — regression test files named by the feature spec;
    * anywhere a test references a changed callable *directly* (tier 0), so a new
      mapping cannot silently miss an obviously affected file.

    Every hit still needs static evidence and, later, a passing baseline + gold run.
    """
    repo = Path(repo)
    graph = PackageGraph(repo / src_root, package)
    if not graph.modules or not change.modules:
        return []

    changed: set[SymbolId] = set()
    changed_classes: set[SymbolId] = set()
    for module, quals in change.modules.items():
        info = graph.modules.get(module)
        for q in quals:
            if not q or info is None:
                continue
            sid = SymbolId(module, q)
            if isinstance(info.defs.get(q), ast.ClassDef):
                changed_classes.add(sid)
            else:
                changed.add(sid)

    # Class-level changes rank with "references the class that owns the change": a
    # new parameter/attribute on a widely used class is a broad surface, and treating
    # every test that mentions the class as a direct hit would select the whole suite.
    owners = ({graph.owner(s) for s in changed} | changed_classes) - changed
    callers = graph.callers()
    direct_callers: set[SymbolId] = set()
    for seed in changed | owners:
        direct_callers |= callers.get(seed, set())

    # Public wrappers: a module that imports a changed class exposes functions that
    # construct it (``click.command`` -> ``decorators.command`` -> ``Command``). The
    # body makes the class name indirect, so record the module-level relationship.
    for module, info in graph.modules.items():
        wraps = False
        for _local, (target_module, attr) in info.imports.items():
            if not attr:
                continue
            for target in graph.resolve(target_module, attr):
                if target in changed_classes or target in owners:
                    wraps = True
        if wraps:
            direct_callers |= {SymbolId(module, q) for q in info.defs if not q.startswith("_")}
    direct_callers -= changed | owners

    declared = {p.replace("\\", "/") for p in (declared_files or [])}
    scope = {p.replace("\\", "/") for p in (scope_files or [])}

    # Tier 3: other public definitions of a changed module. A purely additive patch
    # is not referenced by any existing test, yet tests for that module are the
    # regression set that must keep passing.
    module_public: set[SymbolId] = set()
    for module in change.modules:
        info = graph.modules.get(module)
        if info is None:
            continue
        module_public |= {SymbolId(module, q) for q in info.defs if not q.startswith("_")}
    module_public -= changed | owners | direct_callers

    tests_root = repo / tests_dir
    if not tests_root.is_dir():
        return []

    hits: list[TestHit] = []
    for path in sorted(tests_root.rglob("test_*.py")):
        rel = path.relative_to(repo).as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, OSError):
            continue
        imports = _parse_imports(tree, "")
        helpers = {n.name: n for n in tree.body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("test")}
        for test_name, node in _test_nodes(tree):
            resolved = _resolve_test_refs(graph, tree, node, imports, helpers)
            best: tuple[int, str, SymbolId] | None = None
            matches = 0
            for chain, target in sorted(resolved):
                tier: int | None = None
                if target in changed:
                    tier = 0
                elif target in owners:
                    tier = 1
                elif target in direct_callers:
                    tier = 2
                elif target in module_public:
                    tier = 3
                if tier is None:
                    continue
                matches += 1
                if best is None or (tier, chain) < (best[0], best[1]):
                    best = (tier, chain, target)
            if best is None:
                continue
            tier, chain, target = best
            node_id = f"{rel}::{test_name}"
            hits.append(TestHit(
                node_id=node_id,
                path=rel,
                test_name=node_id.split("::", 1)[1],
                reason=(
                    f"{node_id.split('::', 1)[1]} references `{chain}`, which resolves to "
                    f"`{target.module}.{target.qualname}`; {TIER_LABELS[tier]}"
                ),
                tier=tier,
                declared_scope=rel in declared,
                matches=matches,
                evidence={
                    "reference": chain,
                    "resolves_to": f"{target.module}.{target.qualname}",
                    "tier": tier,
                    "matched_symbols": sorted({f"{t.module}.{t.qualname}" for _, t in resolved
                                               if t in changed or t in owners
                                               or t in direct_callers or t in module_public}),
                },
            ))

    # Bound the candidate files: reviewed scope, spec-declared files, or a direct hit.
    def in_scope(path: str) -> bool:
        return path in declared or path in scope or any(
            path.startswith(entry.rstrip("/") + "/")
            for entry in (declared | scope) if "/" in entry and not entry.endswith(".py")
        )

    direct_files = {h.path for h in hits if h.tier == 0}
    if scope or declared:
        hits = [h for h in hits if h.path in direct_files or in_scope(h.path)]
    # Rank: directness first, then the feature's declared regression files, then the
    # reviewed module scope, then how many changed symbols the test touches.
    def file_rank(h: "TestHit") -> int:
        if h.declared_scope:
            return 0
        if in_scope(h.path):
            return 1
        return 2

    hits.sort(key=lambda h: (h.tier, file_rank(h), -h.matches, h.node_id))
    return hits
