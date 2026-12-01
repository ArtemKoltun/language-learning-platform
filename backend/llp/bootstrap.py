"""Wire the catalog import command to its filesystem and database adapters."""

import argparse
import sqlite3
import sys
from importlib.resources import as_file, files
from pathlib import Path

from llp.modules.catalog.adapters.obsidian import ObsidianVault
from llp.modules.catalog.adapters.sqlite import SqliteCatalog
from llp.modules.catalog.application.import_vault import CatalogImportError, import_catalog


def import_catalog_main() -> int:
    parser = argparse.ArgumentParser(description="Import an RU-JA catalog")
    parser.add_argument("--database", type=Path, required=True, help="SQLite database path")
    parser.add_argument(
        "--vault", type=Path, help="Obsidian vault root (defaults to the demo vault)"
    )
    args = parser.parse_args()
    store = SqliteCatalog(args.database)

    try:
        if args.vault is None:
            demo = files("llp").joinpath("modules", "catalog", "adapters", "demo_vault")
            with as_file(demo) as path:
                snapshot = import_catalog(ObsidianVault(path), store)
        else:
            snapshot = import_catalog(ObsidianVault(args.vault), store)
    except (CatalogImportError, OSError, sqlite3.Error) as error:
        print(f"Import failed: {error}", file=sys.stderr)
        return 1

    print(
        f"Imported {len(snapshot.lessons)} lesson(s), {len(snapshot.vocabulary)} word(s), "
        f"and {len(snapshot.grammar)} grammar rule(s)."
    )
    return 0
