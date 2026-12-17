"""Properties of the contract expression evaluator (kasauti/compare/expr.py).

5. Safety: an arbitrary (short) string never imports, executes code, opens files, reaches a
   dunder attribute or calls anything outside the whitelist. It either evaluates to plain data
   or raises ExprError -- never another exception type -- and it finishes quickly: results are
   size-bounded, so a ten-character rule cannot allocate gigabytes.
"""

from __future__ import annotations

import sys
import time

from hypothesis import example, given, settings
from hypothesis import strategies as st
from prop_support import examples

from kasauti.compare.expr import ExprError, evaluate

_WATCH = {"import", "exec", "open", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "subprocess.Popen",
          "object.__getattr__", "object.__setattr__", "object.__delattr__", "builtins.input", "ctypes.dlopen",
          "socket.connect", "urllib.Request"}  # not "compile": ast.parse raises it, and parsing is not running
_events: list[str] | None = None


def _hook(event: str, args) -> None:
    if _events is None:
        return
    if event == "object.__getattr__":
        # Hypothesis's explain phase traces failing examples and reads frame attributes (tb_frame,
        # f_back...); an escape needs dunders such as __globals__ or __code__
        if str(args[1]).startswith("__"):
            _events.append(f"{event}:{args[1]}")
    elif event in _WATCH or event.startswith(("os.", "subprocess.", "shutil.")):
        _events.append(event)


sys.addaudithook(_hook)

CTX = {
    "decision": "APPROVE", "amount": 120.5, "velocity_1h": 3, "flag": True, "items": [1, 2, 3], "text": "abc",
    "device": {"is_new": False, "txn_count": 4}, "config": {"limit": 6, "cats": {"5411": {"rate": 0.01}}},
}
PLAIN = (type(None), bool, int, float, str, list, dict)

TOKENS = st.sampled_from([
    # names, literals, whitelisted calls
    "decision", "amount", "velocity_1h", "flag", "items", "text", "device.is_new", "config.limit",
    "config.cats", "APPROVE", "true", "null", "unknown", "0", "1", "-1", "2.5", "1e308", "99999999",
    "'a'", '"x"', "[]", "[1, 2]", "(1, 2)", "{}", "len", "min", "max", "abs", "sum", "missing", "count",
    # operators and punctuation
    " and ", " or ", "not ", " implies ", " if ", " else ", "==", "!=", "<", "<=", " in ", " not in ",
    " is ", "+", "-", "*", "/", "%", "**", "//", "(", ")", "[", "]", ",", ".", ":", " ",
    # things that must never work
    "__import__", "__class__", "__subclasses__", "__globals__", "__builtins__", "__dict__", "mro",
    "eval", "exec", "open", "compile", "getattr", "globals", "lambda x: x", "import os", "os.system",
    "().__class__", "[x for x in items]", "{**config}", "f'{text}'", "x := 1", "yield", "await x",
    "items[0:2]", "config['cats']", "text.upper()", "\\", "\x00", "#", "\n",
])
EXPRS = st.lists(TOKENS, max_size=12).map("".join) | st.text(max_size=40)
SLOW_SECONDS = 2.0


@settings(max_examples=examples(1500))
@given(EXPRS)
@example("__import__('os').system('echo pwned')")
@example("().__class__.__base__.__subclasses__()")
@example("text.__class__")
@example("config.__class__.__init__.__globals__")
@example("open('x', 'w')")
@example("getattr(config, 'cats')")
@example("len.__self__")
@example("(lambda: 1)()")
@example("[c for c in ().__class__.__mro__]")
@example("1/0")
@example("'a' + 1")
@example("items[9]")
@example("config['nope']")
@example("1 +")
@example("\x00")
@example("not " * 2000 + "1")
@example("(" * 300 + "1" + ")" * 300)
@example("[0] * 9999 * 9999")              # 100M-element list from 16 characters
@example("[0] * 99999 * 99999 * 99999")     # MemoryError (or swap) territory
@example("'a' * 999999999999")
@example("'%999999999d' % 1")                # printf-style padding: a 1 GB string
@example("text * 99999999")
@example("max(items) * [items] * 99999999")
@example("items * 1e400")
@example("...")                              # found by the stress profile: returned Ellipsis
@example("b'x'")
@example("1j < 2")
def test_evaluate_is_safe(src):
    global _events
    _events = []
    t0 = time.perf_counter()
    try:
        out = evaluate(src, CTX)
    except ExprError:
        out = None
    finally:
        seen, _events = _events, None
    elapsed = time.perf_counter() - t0
    assert seen == [], f"audit events {seen} while evaluating {src!r}"
    assert elapsed < SLOW_SECONDS, f"{src!r} took {elapsed:.1f}s"
    assert _plain(out), f"{src!r} returned {type(out).__name__}"


def _plain(v, depth: int = 0) -> bool:
    if depth > 50 or not isinstance(v, PLAIN):
        return False
    if isinstance(v, (str, list)) and len(v) > 1_000_000:
        return False
    if isinstance(v, dict):
        return all(isinstance(k, str) and _plain(x, depth + 1) for k, x in v.items())
    if isinstance(v, list):
        return all(_plain(x, depth + 1) for x in v)
    return True


@settings(max_examples=examples(200))
@given(st.integers(-(10**6), 10**6), st.integers(-(10**6), 10**6), st.sampled_from(["+", "-", "*", "<", "<=", "==", "!="]))
def test_arithmetic_and_comparisons_match_python(a, b, op):
    assert evaluate(f"x {op} y", {"x": a, "y": b}) == eval(f"a {op} b")


@settings(max_examples=examples(200))
@given(st.booleans(), st.booleans())
def test_implies_is_material_implication(a, b):
    assert evaluate("a implies b", {"a": a, "b": b}) == ((not a) or b)
