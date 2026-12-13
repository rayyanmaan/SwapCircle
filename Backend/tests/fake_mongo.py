"""A small in-memory stand-in for the Motor database, for tests.

It supports just the query and update operators the app uses, so tests can
exercise real service code (guarded updates, counters) without a MongoDB
server. It is not a general Mongo emulator.
"""

import copy
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pymongo.errors import OperationFailure


def _get_path(doc: Dict[str, Any], path: str):
    cur: Any = doc
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _set_path(doc: Dict[str, Any], path: str, value) -> None:
    parts = path.split(".")
    cur = doc
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value


def _matches_value(actual, cond) -> bool:
    if isinstance(cond, dict) and cond and all(k.startswith("$") for k in cond):
        for op, arg in cond.items():
            if op == "$in" and actual not in arg:
                return False
            if op == "$nin" and actual in arg:
                return False
            if op == "$ne" and (arg in actual if isinstance(actual, list) else actual == arg):
                return False
            if op == "$gt" and not (actual is not None and actual > arg):
                return False
            if op == "$gte" and not (actual is not None and actual >= arg):
                return False
            if op == "$lt" and not (actual is not None and actual < arg):
                return False
            if op == "$exists" and (actual is not None) != bool(arg):
                return False
        return True
    if isinstance(actual, list) and not isinstance(cond, list):
        return cond in actual  # like Mongo: equality matches an array element
    return actual == cond


def matches(doc: Dict[str, Any], query: Optional[Dict[str, Any]]) -> bool:
    for key, cond in (query or {}).items():
        if key == "$or":
            if not any(matches(doc, sub) for sub in cond):
                return False
            continue
        if not _matches_value(_get_path(doc, key), cond):
            return False
    return True


class FakeCursor:
    def __init__(self, docs: List[Dict[str, Any]]):
        self._docs = docs

    def sort(self, key, direction=1):
        if isinstance(key, list):
            for k, d in reversed(key):
                self._docs.sort(key=lambda doc: (_get_path(doc, k) is None, _get_path(doc, k)), reverse=d < 0)
        else:
            self._docs.sort(key=lambda doc: (_get_path(doc, key) is None, _get_path(doc, key)), reverse=direction < 0)
        return self

    def limit(self, n):
        if n:
            self._docs = self._docs[:n]
        return self

    async def to_list(self, length=None):
        docs = self._docs if length is None else self._docs[:length]
        return [copy.deepcopy(d) for d in docs]


class FakeCollection:
    def __init__(self):
        self.docs: List[Dict[str, Any]] = []
        self.indexes: List[Any] = []

    def find(self, query=None, projection=None):
        return FakeCursor([d for d in self.docs if matches(d, query)])

    async def find_one(self, query=None, *args, **kwargs):
        for d in self.docs:
            if matches(d, query):
                return copy.deepcopy(d)
        return None

    async def insert_one(self, doc, *args, **kwargs):
        doc.setdefault("_id", ObjectId())
        self.docs.append(copy.deepcopy(doc))
        return SimpleNamespace(inserted_id=doc["_id"])

    def _apply(self, doc, update) -> bool:
        before = copy.deepcopy(doc)
        for key, value in update.get("$set", {}).items():
            _set_path(doc, key, value)
        for key, value in update.get("$inc", {}).items():
            _set_path(doc, key, (_get_path(doc, key) or 0) + value)
        for key, value in update.get("$push", {}).items():
            _set_path(doc, key, list(_get_path(doc, key) or []) + [value])
        for key, cond in update.get("$pull", {}).items():
            current = _get_path(doc, key)
            if isinstance(current, list):
                if isinstance(cond, dict):
                    keep = [v for v in current if not (isinstance(v, dict) and matches(v, cond))]
                else:
                    keep = [v for v in current if v != cond]
                _set_path(doc, key, keep)
        for key in update.get("$unset", {}):
            parts = key.split(".")
            parent = _get_path(doc, ".".join(parts[:-1])) if len(parts) > 1 else doc
            if isinstance(parent, dict):
                parent.pop(parts[-1], None)
        return doc != before

    async def update_one(self, query, update, upsert=False, *args, **kwargs):
        for d in self.docs:
            if matches(d, query):
                changed = self._apply(d, update)
                return SimpleNamespace(matched_count=1, modified_count=int(changed), upserted_id=None)
        return SimpleNamespace(matched_count=0, modified_count=0, upserted_id=None)

    async def update_many(self, query, update, *args, **kwargs):
        matched = modified = 0
        for d in self.docs:
            if matches(d, query):
                matched += 1
                modified += int(self._apply(d, update))
        return SimpleNamespace(matched_count=matched, modified_count=modified)

    async def find_one_and_update(self, query, update, upsert=False, return_document=None, **kwargs):
        for d in self.docs:
            if matches(d, query):
                self._apply(d, update)
                return copy.deepcopy(d)
        if upsert:
            new_doc = {k: v for k, v in query.items() if not k.startswith("$") and not isinstance(v, dict)}
            self._apply(new_doc, {"$set": update.get("$setOnInsert", {})})
            self._apply(new_doc, {k: v for k, v in update.items() if k != "$setOnInsert"})
            new_doc.setdefault("_id", ObjectId())
            self.docs.append(new_doc)
            return copy.deepcopy(new_doc)
        return None

    def aggregate(self, pipeline, *args, **kwargs):
        """Just enough aggregation for the tests: $match, then $group by a
        field (or None) with {"$sum": 1} or {"$sum": "$field"} accumulators."""
        docs = [copy.deepcopy(d) for d in self.docs]
        for stage in pipeline:
            if "$match" in stage:
                docs = [d for d in docs if matches(d, stage["$match"])]
            elif "$group" in stage:
                spec = stage["$group"]
                key_expr = spec["_id"]
                groups: Dict[Any, Dict[str, Any]] = {}
                for d in docs:
                    key = _get_path(d, key_expr[1:]) if isinstance(key_expr, str) else key_expr
                    group = groups.setdefault(key, {"_id": key})
                    for name, acc in spec.items():
                        if name == "_id":
                            continue
                        value = acc["$sum"]
                        add = _get_path(d, value[1:]) if isinstance(value, str) else value
                        group[name] = group.get(name, 0) + (add or 0)
                docs = list(groups.values())
            else:
                raise NotImplementedError(f"FakeCollection.aggregate: {stage}")
        return FakeCursor(docs)

    async def count_documents(self, query=None, *args, **kwargs):
        return sum(1 for d in self.docs if matches(d, query))

    async def delete_one(self, query, *args, **kwargs):
        for i, d in enumerate(self.docs):
            if matches(d, query):
                del self.docs[i]
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    async def create_index(self, keys, **kwargs):
        self.indexes.append((keys, kwargs))
        return "index"


class _StandaloneClient:
    """Like a local standalone MongoDB: sessions start, transactions don't."""

    async def start_session(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def with_transaction(self, work):
        raise OperationFailure(
            "Transaction numbers are only allowed on a replica set member or mongos", code=20
        )


class FakeDB:
    def __init__(self):
        self._collections: Dict[str, FakeCollection] = {}
        self.client = _StandaloneClient()

    def __getitem__(self, name) -> FakeCollection:
        return self._collections.setdefault(name, FakeCollection())
