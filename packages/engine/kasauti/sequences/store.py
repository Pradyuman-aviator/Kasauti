"""In-memory DynamoDB-subset store for stateful sequence replay (§7.12).

Supports what the demo services use: GetItem, PutItem, UpdateItem (SET),
DeleteItem and Query on the partition key, with the condition expressions
`attribute_not_exists(<attr>)` and `<attr> = :v`. Anything else raises
`Unsupported`, which makes the sequence unsupported (excluded as uncertainty),
never silently wrong.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import Any


class Unsupported(Exception):
    pass


class ConditionalCheckFailed(Exception):
    """Same name as DynamoDB's ConditionalCheckFailedException, minus the suffix."""


_NOT_EXISTS = re.compile(r"^attribute_not_exists\((\w+)\)$")
_EQUALS = re.compile(r"^(\w+)\s*=\s*(:\w+)$")


def _cond_ok(item: dict[str, Any] | None, cond: str | None, values: dict[str, Any]) -> bool:
    if not cond:
        return True
    parts = [p.strip() for p in cond.split(" AND ")]
    matches = []
    for p in parts:
        if m := _NOT_EXISTS.match(p):
            matches.append(item is None or m[1] not in item)
        elif m := _EQUALS.match(p):
            if m[2] not in values:
                raise Unsupported(f"condition value is missing: {m[2]}")
            val = values[m[2]]
            matches.append(item is not None and m[1] in item and item[m[1]] == val
                           and isinstance(item[m[1]], bool) == isinstance(val, bool))
        else:
            raise Unsupported(f"condition not modelled: {p}")
    return all(matches)


@dataclass
class Table:
    key: str
    sort: str | None = None
    items: dict[tuple, dict[str, Any]] = field(default_factory=dict)

    def _k(self, item: dict[str, Any]) -> tuple:
        keys = (self.key, self.sort) if self.sort is not None else (self.key,)
        if any(key not in item for key in keys):
            raise Unsupported("primary key attributes are required")
        return tuple(item[key] for key in keys)

    def get_item(self, key: dict[str, Any]) -> dict[str, Any] | None:
        it = self.items.get(self._k(key))
        return copy.deepcopy(it) if it else None

    def put_item(self, item: dict[str, Any], condition: str | None = None, values: dict | None = None) -> None:
        if not _cond_ok(self.items.get(self._k(item)), condition, values or {}):
            raise ConditionalCheckFailed(condition)
        self.items[self._k(item)] = copy.deepcopy(item)

    def update_item(self, key: dict[str, Any], set_: dict[str, Any], condition: str | None = None,
                    values: dict | None = None) -> None:
        if self.key in set_ or (self.sort is not None and self.sort in set_):
            raise Unsupported("cannot update primary key attributes")
        cur = self.items.get(self._k(key))
        if not _cond_ok(cur, condition, values or {}):
            raise ConditionalCheckFailed(condition)
        new = copy.deepcopy(cur) if cur else dict(key)
        new.update(copy.deepcopy(set_))
        self.items[self._k(key)] = new

    def delete_item(self, key: dict[str, Any], condition: str | None = None, values: dict | None = None) -> None:
        if not _cond_ok(self.items.get(self._k(key)), condition, values or {}):
            raise ConditionalCheckFailed(condition)
        self.items.pop(self._k(key), None)

    def query(self, pk_value: Any) -> list[dict[str, Any]]:
        matches = [(key, value) for key, value in self.items.items() if key[0] == pk_value]
        if self.sort is not None:
            try:
                matches.sort(key=lambda pair: pair[0][1])
            except TypeError as error:
                raise Unsupported("inconsistent sort key types") from error
        return [copy.deepcopy(value) for _, value in matches]

    def scan(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(v) for v in self.items.values()]


@dataclass
class Store:
    tables: dict[str, Table] = field(default_factory=dict)

    def table(self, name: str) -> Table:
        if name not in self.tables:
            raise Unsupported(f"table {name} is not declared for this sequence")
        return self.tables[name]
