"""Which config fields a service actually reads during replay.

Replay can only show the effect of a setting that some request reads. A change
to a setting nobody reads (the default fee rate when every recorded payment has
its own category rate, say) replays as "no difference", which is not the same
as "safe". These helpers serve the config as read-recording dict/list views so
the engine can tell the two apart.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from kasauti.verify.local_replay import Handler, run_one, snapshot


class _Reads:
    def __init__(self) -> None:
        self.paths: set[str] = set()   # exact paths read (a leaf or a container)
        self.whole: set[str] = set()   # containers iterated: everything below counts as read

    def exercised(self, leaf: str) -> bool:
        if leaf in self.paths:
            return True
        return any(w == "" or leaf == w or leaf.startswith(w + ".") for w in self.whole)


def _join(base: str, key: Any) -> str:
    return f"{base}.{key}" if base else str(key)


def _wrap(value: Any, path: str, reads: _Reads) -> Any:
    if isinstance(value, dict):
        return _TrackedDict(value, path, reads)
    if isinstance(value, list):
        return _TrackedList(value, path, reads)
    return value


class _TrackedDict(dict):  # noqa: FURB189 (must stay a real dict for the service code)
    def __init__(self, data: dict[Any, Any], path: str, reads: _Reads) -> None:
        super().__init__(data)
        self._path, self._reads = path, reads

    def _child(self, key: Any) -> Any:
        p = _join(self._path, key)
        self._reads.paths.add(p)
        return _wrap(dict.__getitem__(self, key), p, self._reads)

    def __getitem__(self, key: Any) -> Any:
        return self._child(key)

    def get(self, key: Any, default: Any = None) -> Any:
        if dict.__contains__(self, key):
            return self._child(key)
        self._reads.paths.add(_join(self._path, key))
        return default

    def __contains__(self, key: object) -> bool:
        self._reads.paths.add(_join(self._path, key))
        return dict.__contains__(self, key)

    def _all(self) -> None:
        self._reads.whole.add(self._path)

    def __iter__(self):  # type: ignore[no-untyped-def]
        self._all()
        return dict.__iter__(self)

    def items(self):  # type: ignore[no-untyped-def]
        self._all()
        return dict.items(self)

    def values(self):  # type: ignore[no-untyped-def]
        self._all()
        return dict.values(self)

    def keys(self):  # type: ignore[no-untyped-def]
        self._all()
        return dict.keys(self)


class _TrackedList(list):  # noqa: FURB189
    def __init__(self, data: list[Any], path: str, reads: _Reads) -> None:
        super().__init__(data)
        self._path, self._reads = path, reads

    def __getitem__(self, i: Any) -> Any:
        if isinstance(i, slice):
            self._reads.whole.add(self._path)
            return list.__getitem__(self, i)
        p = _join(self._path, i)
        self._reads.paths.add(p)
        return _wrap(list.__getitem__(self, i), p, self._reads)

    def __iter__(self):  # type: ignore[no-untyped-def]
        self._reads.whole.add(self._path)
        return list.__iter__(self)


def read_paths(handler: Handler, profile: str, configs: Iterable[dict[str, Any]],
               corpus: list[dict[str, Any]]) -> _Reads:
    """Replay the corpus once under each config and record every field the handler touched."""
    reads = _Reads()
    for cfg in configs:
        snap = snapshot(profile, _wrap(cfg, "", reads), "read-trace")
        for req in corpus:
            run_one(handler, req, snap)  # outcome is ignored; only the reads matter
    return reads


def changed_existing(base_leaves: list[tuple[str, Any]], cand_leaves: list[tuple[str, Any]]) -> list[str]:
    """Baseline leaves whose value the candidate changes or removes (added keys are not included)."""
    cand = dict(cand_leaves)
    out = []
    for path, old in base_leaves:
        if path not in cand:
            out.append(path)
            continue
        new = cand[path]
        if type(old) is not type(new) and not (_num(old) and _num(new)):
            out.append(path)
        elif old != new:
            out.append(path)
    return sorted(out)


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


__all__: list[str] = ["changed_existing", "read_paths"]
