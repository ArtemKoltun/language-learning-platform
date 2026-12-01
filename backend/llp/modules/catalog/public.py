"""Read contract for consumers of the active catalog."""

from typing import Protocol

from .domain import CatalogSnapshot, GrammarRule, Lesson, Vocabulary

__all__ = ["CatalogReader", "CatalogSnapshot", "GrammarRule", "Lesson", "Vocabulary"]


class CatalogReader(Protocol):
    def load(self) -> CatalogSnapshot | None: ...
