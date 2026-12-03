import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest
from llp.bootstrap import import_catalog_main
from llp.modules.catalog.adapters.json_catalog import JsonCatalog
from llp.modules.catalog.adapters.obsidian import ObsidianVault
from llp.modules.catalog.adapters.sqlite import SqliteCatalog
from llp.modules.catalog.application.import_vault import CatalogImportError, import_catalog

_WORD = """\
id: bag
type: vocabulary
pair: ru-ja
prompt_ru: сумка
answer_ja: かばん
accepted_ja: [かばん, 鞄, 鞄]
"""
_LESSON = """\
id: lesson
type: lesson
pair: ru-ja
title: Предметы
vocabulary_ids: [bag]
"""
_JSON_DEMO = Path(__file__).resolve().parents[2] / "vaults" / "ru-ja-vault.json"


def _note(vault: Path, relative_path: str, properties: str) -> Path:
    path = vault / "Languages" / "RU-JA" / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{properties}---\n\nMarkdown body.\n", encoding="utf-8")
    return path


def test_import_updates_by_id_after_rename_and_deactivates_removed_notes(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    original = _note(vault, "Vocabulary/bag.md", _WORD)
    removable = _note(vault, "Vocabulary/unused.md", _WORD.replace("id: bag", "id: unused"))
    _note(vault, "Lessons/lesson.md", _LESSON)
    scripts = vault / "Languages" / "Scripts"
    scripts.mkdir()
    (scripts / "not-a-note.md").write_text("outside the import directories", encoding="utf-8")

    database = tmp_path / "catalog.sqlite3"
    store = SqliteCatalog(database)
    assert store.load() is None
    source = ObsidianVault(vault)
    before = import_catalog(source, store)
    assert len(before.vocabulary) == 2
    assert before.vocabulary[0].accepted_ja == ("かばん", "鞄")

    original.rename(original.with_name("renamed.md"))
    _note(vault, "Vocabulary/renamed.md", _WORD.replace("сумка", "портфель"))
    removable.unlink()

    after = import_catalog(source, store)
    assert SqliteCatalog(database).load() == after
    assert len(after.vocabulary) == 1
    assert after.vocabulary[0].id == before.vocabulary[0].id == "bag"
    assert after.vocabulary[0].prompt_ru == "портфель"
    assert after.lessons[0].vocabulary_ids == ("bag",)
    assert import_catalog(source, store) == after


@pytest.mark.parametrize(
    ("path", "properties", "error"),
    [
        ("Lessons/lesson.md", _LESSON.replace("[bag]", "[missing]"), "invalid reference 'missing'"),
        ("Lessons/lesson.md", _LESSON.replace("[bag]", "[lesson]"), "invalid reference 'lesson'"),
        ("Lessons/lesson.md", _LESSON.replace("[bag]", "[bag, bag]"), "repeats 'bag'"),
        ("Vocabulary/duplicate.md", _WORD, "duplicate ID 'bag'"),
        ("Vocabulary/bag.md", _WORD + "id: second\n", "duplicate YAML key 'id'"),
        ("Vocabulary/bag.md", _WORD.replace("[かばん, 鞄, 鞄]", "[123]"), "nonempty string"),
        ("Vocabulary/bag.md", _WORD.replace("[かばん, 鞄, 鞄]", "[かばん"), "while parsing"),
        (
            "Vocabulary/bag.md",
            _WORD.replace("prompt_ru: сумка", "prompt_ru: !!python/object:example.Type {}"),
            "could not determine a constructor",
        ),
    ],
)
def test_invalid_vault_never_replaces_active_snapshot(
    tmp_path: Path, path: str, properties: str, error: str
) -> None:
    _note(tmp_path, "Vocabulary/bag.md", _WORD)
    _note(tmp_path, "Lessons/lesson.md", _LESSON)
    store = SqliteCatalog(tmp_path / "catalog.sqlite3")
    source = ObsidianVault(tmp_path)
    active = import_catalog(source, store)

    _note(tmp_path, path, properties)
    with pytest.raises(CatalogImportError, match=error) as caught:
        import_catalog(source, store)

    assert path in str(caught.value)
    assert store.load() == active


def test_sqlite_write_failure_leaves_previous_catalog_active(tmp_path: Path) -> None:
    _note(tmp_path, "Vocabulary/bag.md", _WORD)
    _note(tmp_path, "Lessons/lesson.md", _LESSON)
    database = tmp_path / "catalog.sqlite3"
    store = SqliteCatalog(database)
    source = ObsidianVault(tmp_path)
    before = import_catalog(source, store)
    with closing(sqlite3.connect(database, autocommit=True)) as conn:
        conn.execute(
            """
            CREATE TRIGGER reject_update BEFORE UPDATE ON active_catalog
            BEGIN
                SELECT RAISE(ABORT, 'write rejected');
            END
            """
        )

    _note(tmp_path, "Vocabulary/bag.md", _WORD.replace("сумка", "портфель"))
    with pytest.raises(sqlite3.IntegrityError, match="write rejected"):
        import_catalog(source, store)
    assert store.load() == before


def test_cli_imports_bundled_lesson(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "catalog.sqlite3"
    monkeypatch.setattr(sys, "argv", ["llp-import-catalog", "--database", str(database)])

    assert import_catalog_main() == 0
    assert "Imported 1 lesson(s), 3 word(s), and 2 grammar rule(s)." in capsys.readouterr().out
    catalog = SqliteCatalog(database).load()
    assert catalog is not None
    assert catalog.vocabulary[0].accepted_ja == ("かばん", "鞄")
    assert catalog.lessons[0].grammar_ids == ("demo-topic-wa-desu", "demo-noun-no-noun")


def test_cli_reports_bad_vault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "catalog.sqlite3"
    monkeypatch.setattr(
        sys, "argv", ["llp-import-catalog", "--database", str(database), "--vault", str(tmp_path)]
    )

    assert import_catalog_main() == 1
    assert "Import failed:" in capsys.readouterr().err
    assert not database.exists()


def test_cli_imports_json_catalog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database = tmp_path / "catalog.sqlite3"
    monkeypatch.setattr(
        sys,
        "argv",
        ["llp-import-catalog", "--database", str(database), "--catalog", str(_JSON_DEMO)],
    )

    assert import_catalog_main() == 0
    active = SqliteCatalog(database).load()
    assert active is not None
    assert len(active.vocabulary) == 4
    assert active.vocabulary[0].accepted_ja == ("雪", "ゆき")
    assert active.lessons[0].vocabulary_ids[0] == active.vocabulary[0].id
    assert sum(len(rule.exercises) for rule in active.grammar) == 2


@pytest.mark.parametrize(
    ("invalid_content", "error"),
    [
        ('{"pair":"ru-ja","pair":"en-ja","lessons":[]}', "duplicate JSON key 'pair'"),
        ('{"pair":"en-ja","lessons":[]}', "Input should be 'ru-ja'"),
        (
            json.dumps(
                {
                    "pair": "ru-ja",
                    "lessons": [{"id": "lesson", "title": "Урок", "vocabulary_ids": ["unknown"]}],
                }
            ),
            "invalid reference 'unknown'",
        ),
    ],
)
def test_invalid_json_keeps_active_catalog(
    tmp_path: Path, invalid_content: str, error: str
) -> None:
    store = SqliteCatalog(tmp_path / "catalog.sqlite3")
    active = import_catalog(JsonCatalog(_JSON_DEMO), store)
    invalid = tmp_path / "invalid.json"
    invalid.write_text(invalid_content, encoding="utf-8")

    with pytest.raises(CatalogImportError, match=error):
        import_catalog(JsonCatalog(invalid), store)

    assert store.load() == active
