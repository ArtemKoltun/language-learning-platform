from collections.abc import Callable
from datetime import datetime
from uuid import uuid4

from llp.modules.catalog.public import CatalogReader, Lesson

from ..domain import Presentation
from .ports import StudyStore


class MissingLesson(LookupError):
    """The requested lesson is absent from the active catalog."""


class SelectNext:
    def __init__(
        self,
        catalog: CatalogReader,
        store: StudyStore,
        clock: Callable[[], datetime],
        new_cards_per_day: int = 10,
    ) -> None:
        self._catalog = catalog
        self._store = store
        self._clock = clock
        self._new_cards_per_day = new_cards_per_day

    def lessons(self) -> tuple[Lesson, ...]:
        catalog = self._catalog.load()
        return catalog.lessons if catalog is not None else ()

    def execute(self, lesson_id: str) -> Presentation | None:
        catalog = self._catalog.load()
        if catalog is None:
            raise MissingLesson(lesson_id)
        lesson = next((lesson for lesson in catalog.lessons if lesson.id == lesson_id), None)
        if lesson is None:
            raise MissingLesson(lesson_id)

        materials = {word.id: word for word in catalog.vocabulary}
        word_ids = lesson.vocabulary_ids
        with self._store.transaction() as txn:
            now = self._clock()
            progress = txn.progress_for(word_ids)
            pending = txn.open_presentation(lesson_id)
            if pending is not None:
                state = progress.get(pending.word_id)
                version = state.version if state is not None else 0
                if pending.word_id in word_ids and pending.card_version == version:
                    return pending
                txn.close(pending.id)

            due_word = min(
                (
                    word_id
                    for word_id in word_ids
                    if word_id in progress and progress[word_id].due_at <= now
                ),
                key=lambda word_id: progress[word_id].due_at,
                default=None,
            )
            if due_word is None:
                day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
                seen = txn.new_words_since(day_start)
                has_budget = len(seen) < self._new_cards_per_day
                due_word = next(
                    (
                        word_id
                        for word_id in word_ids
                        if word_id not in progress and (has_budget or word_id in seen)
                    ),
                    None,
                )
            if due_word is None:
                return None

            word = materials[due_word]
            state = progress.get(word.id)
            card = Presentation(
                uuid4(),
                lesson_id,
                word.id,
                word.prompt_ru,
                word.answer_ja,
                word.accepted_ja,
                now,
                state.version if state is not None else 0,
                required_script=word.required_script,
            )
            txn.issue(card)
            return card
