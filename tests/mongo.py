"""
A MongoDB in memory, with only what `MongoStore` uses, so the tests run the real code that keeps
the users and sessions without a database. Anything else it is asked for fails.
"""

import copy
from types import SimpleNamespace
from typing import Any

from pymongo.errors import DuplicateKeyError

type Document = dict[str, Any]


def _matches(document: Document, query: Document) -> bool:
    for key, wanted in query.items():
        if isinstance(wanted, dict):
            assert list(wanted) == ["$ne"], wanted
            if document.get(key) == wanted["$ne"]:
                return False
        elif key not in document or document[key] != wanted:
            return False
    return True


class Cursor:
    def __init__(self, documents: list[Document]) -> None:
        self._documents = documents

    def sort(self, key: str, direction: int) -> "Cursor":
        self._documents.sort(key=lambda d: d[key], reverse=direction < 0)
        return self

    async def to_list(self) -> list[Document]:
        return self._documents


class Collection:
    def __init__(self) -> None:
        self.documents: list[Document] = []
        # The options of each index, by its fields.
        self.indexes: dict[tuple[tuple[str, int], ...], Document] = {}

    def _found(self, query: Document) -> list[Document]:
        return [d for d in self.documents if _matches(d, query)]

    async def create_index(self, keys: list[tuple[str, int]], **options: Any) -> None:
        self.indexes[tuple(keys)] = options

    async def count_documents(self, query: Document, limit: int = 0) -> int:
        count = len(self._found(query))
        return min(count, limit) if limit else count

    def find(self) -> Cursor:
        return Cursor(copy.deepcopy(self.documents))

    async def find_one(self, query: Document) -> Document | None:
        return copy.deepcopy(next(iter(self._found(query)), None))

    async def insert_one(self, document: Document) -> None:
        unique = [[k for k, _ in keys] for keys, o in self.indexes.items() if o.get("unique")]
        for fields in [["_id"], *unique]:
            if self._found({field: document[field] for field in fields}):
                raise DuplicateKeyError(f"E11000 duplicate key: {fields}")
        self.documents.append(copy.deepcopy(document))

    async def update_one(self, query: Document, update: Document) -> None:
        assert list(update) == ["$set"], update
        for document in self._found(query)[:1]:
            document.update(copy.deepcopy(update["$set"]))

    async def delete_one(self, query: Document) -> None:
        for document in self._found(query)[:1]:
            self.documents.remove(document)

    async def delete_many(self, query: Document) -> None:
        self.documents = [d for d in self.documents if not _matches(d, query)]


class MemoryMongo:
    def __init__(self) -> None:
        self._collections: dict[str, Collection] = {}
        self.client = SimpleNamespace(admin=self)
        self.commands: list[str] = []

    def __getitem__(self, name: str) -> Collection:
        return self._collections.setdefault(name, Collection())

    async def command(self, name: str) -> None:
        self.commands.append(name)
