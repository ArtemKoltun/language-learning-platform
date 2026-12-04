"""Connect application use cases to their runtime adapters."""

import argparse
import sqlite3
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from importlib.resources import as_file, files
from os import getenv
from pathlib import Path

import uvicorn
from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from llp.modules.catalog.adapters.json_catalog import JsonCatalog
from llp.modules.catalog.adapters.obsidian import ObsidianVault
from llp.modules.catalog.adapters.sqlite import SqliteCatalog
from llp.modules.catalog.application.import_vault import CatalogImportError, import_catalog
from llp.modules.grading.gemini import DEFAULT_MODEL, GeminiGrader
from llp.modules.grading.public import SemanticGrader
from llp.modules.grammar.http import grammar_router
from llp.modules.grammar.native import NativeGrammarChecker
from llp.modules.grammar.practice import GrammarPractice
from llp.modules.statistics.http import statistics_router
from llp.modules.statistics.sqlite import SqliteDailyStatistics
from llp.modules.study.adapters.http import study_router
from llp.modules.study.adapters.native import NativeReviewPolicy
from llp.modules.study.adapters.sqlite import SqliteStudy
from llp.modules.study.application.select_next import SelectNext
from llp.modules.study.application.submit_answer import SubmitAnswer


def import_catalog_main() -> int:
    parser = argparse.ArgumentParser(description="Import an RU-JA catalog")
    parser.add_argument("--database", type=Path, required=True, help="SQLite database path")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--catalog", type=Path, help="JSON catalog file")
    source.add_argument(
        "--vault", type=Path, help="Obsidian vault root (defaults to the demo vault)"
    )
    args = parser.parse_args()
    store = SqliteCatalog(args.database)

    try:
        if args.catalog is not None:
            snapshot = import_catalog(JsonCatalog(args.catalog), store)
        elif args.vault is not None:
            snapshot = import_catalog(ObsidianVault(args.vault), store)
        else:
            demo = files("llp").joinpath("modules", "catalog", "adapters", "demo_vault")
            with as_file(demo) as path:
                snapshot = import_catalog(ObsidianVault(path), store)
    except (CatalogImportError, OSError, sqlite3.Error) as error:
        print(f"Import failed: {error}", file=sys.stderr)
        return 1

    print(
        f"Imported {len(snapshot.lessons)} lesson(s), {len(snapshot.vocabulary)} word(s), "
        f"and {len(snapshot.grammar)} grammar rule(s)."
    )
    return 0


def create_study_app(
    database: Path,
    clock: Callable[[], datetime] | None = None,
    *,
    frontend: Path | None = None,
    grader: SemanticGrader | None = None,
) -> FastAPI:
    def utc_now() -> datetime:
        return datetime.now(UTC)

    now = clock if clock is not None else utc_now
    store = SqliteStudy(database)
    catalog = SqliteCatalog(database)
    app = FastAPI(title="Language Learning Platform")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.include_router(
        study_router(
            SelectNext(catalog, store, now),
            SubmitAnswer(store, NativeReviewPolicy(), now, grader),
        )
    )
    app.include_router(grammar_router(GrammarPractice(catalog, NativeGrammarChecker(), grader)))
    app.include_router(
        statistics_router(
            store,
            SqliteDailyStatistics(database).counts_for_day,
            lambda: now().astimezone(UTC).date(),
        )
    )
    if frontend is not None:
        app.mount("/", StaticFiles(directory=frontend, html=True), name="study-ui")
    return app


def study_main() -> int:
    parser = argparse.ArgumentParser(description="Run the local study API")
    parser.add_argument("--database", type=Path, required=True, help="SQLite database path")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--frontend", type=Path, help="Directory containing the built study UI")
    args = parser.parse_args()
    if args.frontend is not None and not (args.frontend / "index.html").is_file():
        parser.error("--frontend must point to a built UI directory containing index.html")
    settings = dotenv_values(".env", interpolate=False, encoding="utf-8-sig")
    key = getenv("GEMINI_API_KEY", settings.get("GEMINI_API_KEY") or "").strip()
    model = getenv("GEMINI_MODEL", settings.get("GEMINI_MODEL") or DEFAULT_MODEL)
    try:
        grader = GeminiGrader(key, model) if key else None
    except ValueError as error:
        parser.error(str(error))
    app = create_study_app(args.database, frontend=args.frontend, grader=grader)
    uvicorn.run(app, host="127.0.0.1", port=args.port)
    return 0
