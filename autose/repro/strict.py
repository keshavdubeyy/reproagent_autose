"""Stricter reproduction tests: only what the bug report states, values shown on failure, and a failure on the buggy
code that looks like the reported one. Public inputs only (the report and runs on the buggy snapshot).

Why (docs/check-repair-experiment-1.md, Section 6): the gold patch passed only 38% of the kept tests. Values the
model computed itself were often wrong, and weak checks (`is not None`, membership) let wrong patches through.
  with_values   rewrites each assert so a failure says what it got:
                `assert a == b`  ->  `assert (_v0 := a) == (_v1 := b), 'got %r, expected %r' % (_v0, _v1)`
  kinds         what each assert checks: value_from_report, invented_value, weak, no_assert, other
  symptom       on the buggy code, does the test fail as the report says: the error type the report names
                (raised inside the repository), or a value the report shows as observed
"""
from __future__ import annotations

import ast
import re

from autose.patch.check import _appears, _norm

WEAK_CALLS = {"isinstance", "callable", "hasattr", "bool", "len", "type"}


class _Values(ast.NodeTransformer):
    def __init__(self):
        self.n = 0

    def _name(self) -> str:
        self.n += 1
        return f"_v{self.n - 1}"

    def visit_Assert(self, node: ast.Assert):
        if node.msg is not None:
            return node
        t = node.test
        if isinstance(t, ast.Compare) and len(t.ops) == 1:
            a, b = self._name(), self._name()
            t.left = ast.NamedExpr(target=ast.Name(a, ast.Store()), value=t.left)
            t.comparators = [ast.NamedExpr(target=ast.Name(b, ast.Store()), value=t.comparators[0])]
            node.msg = ast.BinOp(ast.Constant("got %r, expected %r"), ast.Mod(),
                                 ast.Tuple([ast.Name(a, ast.Load()), ast.Name(b, ast.Load())], ast.Load()))
        else:
            a = self._name()
            node.test = ast.NamedExpr(target=ast.Name(a, ast.Store()), value=t)
            node.msg = ast.BinOp(ast.Constant("got %r"), ast.Mod(), ast.Tuple([ast.Name(a, ast.Load())], ast.Load()))
        return node


def with_values(code: str) -> str:
    """The test with every bare assert rewritten to report its values when it fails (Python 3.9 syntax)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    return ast.unparse(ast.fix_missing_locations(_Values().visit(tree)))


def _in_report(src: str, text: str) -> bool:
    """Is this assert side written in the report? Spaces are ignored; a short value (6, True) must stand on its
    own there, not inside another number or word (check._appears)."""
    return bool(_norm(src)) and _appears(src, text)


def kinds(code: str, report: str) -> list[str]:
    """One kind per assert: value_from_report (an == / != side written in the report), invented_value (a literal
    the report does not contain), weak (is None / is not None, isinstance and the like, membership), other."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return ["unparsable"]
    out = []
    bare = lambda n: n.value if isinstance(n, ast.NamedExpr) else n     # look through with_values' `(_v0 := ...)`
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assert):
            continue
        t = bare(node.test)
        if isinstance(t, ast.Compare) and len(t.ops) == 1:
            op, right = t.ops[0], bare(t.comparators[0])
            t = ast.Compare(left=bare(t.left), ops=t.ops, comparators=[right])
            if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(right, ast.Constant) and right.value is None:
                out.append("weak")
            elif isinstance(op, (ast.In, ast.NotIn)):
                out.append("weak")
            elif isinstance(op, (ast.Eq, ast.NotEq)):
                sides = [ast.unparse(t.left), ast.unparse(right)]
                out.append("value_from_report" if any(_in_report(s, report) for s in sides) else "invented_value")
            else:
                out.append("other")
        elif isinstance(t, ast.Call) and getattr(t.func, "id", "") in WEAK_CALLS:
            out.append("weak")
        else:
            out.append("other")
    return out or ["no_assert"]


GOT = re.compile(r"got (.+?)(?:, expected (.+))?$", re.S)


def symptom(rec: dict, observed: str, report: str) -> str | None:
    """How a test's failure on the buggy code matches the report, or None if it does not: 'reported_error' (raised
    inside the repository, its type named in the report) or 'reported_value' (the value it got appears in the
    report's observed behaviour)."""
    err = str(rec.get("error") or "")
    if not err:
        return None
    kind = err.split(":", 1)[0].strip()
    if kind != "AssertionError":
        return "reported_error" if rec.get("frames") and kind and kind in report else None
    m = GOT.search(err.split(":", 1)[1].strip() if ":" in err else "")
    if m and observed and _appears(m.group(1).strip(), observed):
        return "reported_value"
    return None
