"""A small, safe expression evaluator for contract invariants.

Contracts are written by people, but they are still data: invariants are
parsed with ``ast`` and only a fixed set of node types is allowed. There is
no attribute access, no calls except a short whitelist, and no subscripts on
anything but plain dicts and lists.

Supported:
  - literals, names, ``and`` / ``or`` / ``not``, comparisons, + - * /
  - ``A implies B``  (rewritten to ``(not (A)) or (B)``)
  - bare UPPERCASE names that are not in the context evaluate to themselves
    as strings, so ``decision == APPROVE`` works without quotes
  - dotted names such as ``device.is_new`` resolve through nested dicts
  - functions: len, min, max, abs, count, sum
  - ``missing(items, *collections)``: the items found in none of the
    collections, sorted (for cross-config references, §7.10)
"""

from __future__ import annotations

import ast
import re
from collections.abc import Mapping
from typing import Any

_IMPLIES = re.compile(r"^(?P<a>.+?)\s+implies\s+(?P<b>.+)$", re.S)



def _missing(items: Any, *collections: Any) -> list[Any]:
    return sorted({item for item in items if not any(item in c for c in collections)}, key=str)


_FUNCS = {"len": len, "min": min, "max": max, "abs": abs, "sum": sum, "missing": _missing}

_ALLOWED = (
    ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub,
    ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn,
    ast.Is, ast.IsNot, ast.BinOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod,
    ast.Name, ast.Load, ast.Constant, ast.Attribute, ast.Call, ast.List, ast.Tuple,
    ast.IfExp, ast.Subscript,
)


class ExprError(ValueError):
    pass


MAX_SIZE = 100_000  # longest string or list an expression may build (a rule is not a memory bomb)


def _sized(n: int) -> None:
    if n > MAX_SIZE:
        raise ExprError(f"result too large ({n} > {MAX_SIZE} items)")


def _rewrite_implies(src: str) -> str:
    src = src.strip()
    m = _IMPLIES.match(src)
    if not m:
        return src
    return f"(not ({_rewrite_implies(m['a'])})) or ({_rewrite_implies(m['b'])})"


def compile_expr(src: str) -> ast.Expression:
    try:
        tree = ast.parse(_rewrite_implies(src), mode="eval")
        nodes = list(ast.walk(tree))
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise ExprError(f"cannot parse contract expression: {type(exc).__name__}: {exc}") from None
    for node in nodes:
        if not isinstance(node, _ALLOWED):
            raise ExprError(f"not allowed in a contract expression: {type(node).__name__}")
        if isinstance(node, ast.Call):
            if not (isinstance(node.func, ast.Name) and node.func.id in _FUNCS):
                raise ExprError("only len, min, max, abs, sum and missing may be called")
            if node.keywords:
                raise ExprError("keyword arguments are not allowed")
    return tree


def _lookup(ctx: Mapping[str, Any], dotted: str) -> Any:
    cur: Any = ctx
    for part in dotted.split("."):
        if isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            raise KeyError(dotted)
    return cur


def _dotted(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


class _Eval:
    def __init__(self, ctx: Mapping[str, Any]):
        self.ctx = ctx

    def ev(self, n: ast.AST) -> Any:
        if isinstance(n, ast.Expression):
            return self.ev(n.body)
        if isinstance(n, ast.Constant):
            if n.value is not None and type(n.value) not in (bool, int, float, str):
                raise ExprError(f"unsupported literal {n.value!r}")  # ..., bytes, complex
            return n.value
        if isinstance(n, (ast.Name, ast.Attribute)):
            name = _dotted(n)
            if name is None:
                raise ExprError("unsupported attribute access")
            try:
                return _lookup(self.ctx, name)
            except KeyError:
                if isinstance(n, ast.Name) and n.id.isupper():
                    return n.id
                if isinstance(n, ast.Name) and n.id in ("true", "false", "null"):
                    return {"true": True, "false": False, "null": None}[n.id]
                raise ExprError(f"unknown name: {name}") from None
        if isinstance(n, ast.BoolOp):
            if isinstance(n.op, ast.And):
                out = True
                for v in n.values:
                    out = self.ev(v)
                    if not out:
                        return out
                return out
            out = False
            for v in n.values:
                out = self.ev(v)
                if out:
                    return out
            return out
        if isinstance(n, ast.UnaryOp):
            v = self.ev(n.operand)
            return (not v) if isinstance(n.op, ast.Not) else -v
        if isinstance(n, ast.BinOp):
            a, b = self.ev(n.left), self.ev(n.right)
            op = n.op
            if isinstance(op, ast.Add):
                return a + b
            if isinstance(op, ast.Sub):
                return a - b
            if isinstance(op, ast.Mult):
                for seq, k in ((a, b), (b, a)):
                    if isinstance(seq, (str, list)) and isinstance(k, int):
                        _sized(len(seq) * max(k, 0))
                return a * b
            if isinstance(op, ast.Div):
                return a / b
            if isinstance(a, str):
                raise ExprError("string formatting with % is not allowed")
            return a % b
        if isinstance(n, ast.Compare):
            left = self.ev(n.left)
            for op, comp in zip(n.ops, n.comparators, strict=True):
                right = self.ev(comp)
                ok = {
                    ast.Eq: lambda x, y: x == y, ast.NotEq: lambda x, y: x != y,
                    ast.Lt: lambda x, y: x < y, ast.LtE: lambda x, y: x <= y,
                    ast.Gt: lambda x, y: x > y, ast.GtE: lambda x, y: x >= y,
                    ast.In: lambda x, y: x in y, ast.NotIn: lambda x, y: x not in y,
                    ast.Is: lambda x, y: x is y, ast.IsNot: lambda x, y: x is not y,
                }[type(op)](left, right)
                if not ok:
                    return False
                left = right
            return True
        if isinstance(n, ast.IfExp):
            return self.ev(n.body) if self.ev(n.test) else self.ev(n.orelse)
        if isinstance(n, (ast.List, ast.Tuple)):
            return [self.ev(e) for e in n.elts]
        if isinstance(n, ast.Subscript):
            base = self.ev(n.value)
            if not isinstance(base, (dict, list)):
                raise ExprError("subscripts only on dicts and lists")
            return base[self.ev(n.slice)]
        if isinstance(n, ast.Call):
            fn = _FUNCS[n.func.id]  # type: ignore[union-attr]
            return fn(*[self.ev(a) for a in n.args])
        raise ExprError(f"unsupported node {type(n).__name__}")


def evaluate(src: str | ast.Expression, ctx: Mapping[str, Any]) -> Any:
    """Evaluate a contract expression. Every failure is an ExprError (a ValueError)."""
    tree = compile_expr(src) if isinstance(src, str) else src
    try:
        return _Eval(ctx).ev(tree)
    except ExprError:
        raise
    except (ArithmeticError, TypeError, LookupError, ValueError, RecursionError, MemoryError) as exc:
        raise ExprError(f"{type(exc).__name__}: {exc}") from None
