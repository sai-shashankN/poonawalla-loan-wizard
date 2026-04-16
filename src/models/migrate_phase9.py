from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any

import aiosqlite


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def resolve_database_path(database_url: str) -> str:
    normalized = database_url.strip()
    for prefix in ("sqlite+aiosqlite:///", "sqlite:///"):
        if normalized.startswith(prefix):
            path_str = normalized[len(prefix) :]
            if path_str == ":memory:":
                return path_str
            path = Path(path_str)
            if not path.is_absolute():
                path = (PROJECT_ROOT / path).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            return str(path)
    return normalized


async def _table_columns(db: aiosqlite.Connection, table_name: str) -> set[str]:
    cursor = await db.execute(f"PRAGMA table_info({table_name})")
    rows = await cursor.fetchall()
    return {str(row["name"]) for row in rows}


async def _add_column_if_missing(
    db: aiosqlite.Connection,
    table_name: str,
    column_name: str,
    definition: str,
) -> bool:
    if column_name in await _table_columns(db, table_name):
        return False
    await db.execute(f"ALTER TABLE {table_name} ADD COLUMN {definition}")
    return True


async def migrate_phase9_schema(database_url: str) -> dict[str, Any]:
    db_path = resolve_database_path(database_url)
    db = await aiosqlite.connect(db_path)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = OFF;")
    await db.execute("PRAGMA busy_timeout = 3000;")

    try:
        operations: dict[str, Any] = {"columns_added": []}
        for table_name, column_name, definition in (
            (
                "risk_assessment",
                "ml_available",
                "ml_available INTEGER NOT NULL DEFAULT 0 CHECK (ml_available IN (0, 1))",
            ),
            (
                "risk_assessment",
                "ml_risk_probability",
                "ml_risk_probability REAL CHECK (ml_risk_probability IS NULL OR (ml_risk_probability BETWEEN 0 AND 1))",
            ),
            (
                "risk_assessment",
                "ml_propensity_probability",
                "ml_propensity_probability REAL CHECK (ml_propensity_probability IS NULL OR (ml_propensity_probability BETWEEN 0 AND 1))",
            ),
            (
                "risk_assessment",
                "deterministic_risk_score",
                "deterministic_risk_score REAL NOT NULL DEFAULT 0 CHECK (deterministic_risk_score BETWEEN 0 AND 1)",
            ),
            (
                "risk_assessment",
                "deterministic_propensity_score",
                "deterministic_propensity_score REAL NOT NULL DEFAULT 0 CHECK (deterministic_propensity_score BETWEEN 0 AND 1)",
            ),
        ):
            if await _add_column_if_missing(db, table_name, column_name, definition):
                operations["columns_added"].append(f"{table_name}.{column_name}")

        await db.commit()
    finally:
        await db.execute("PRAGMA foreign_keys = ON;")
        await db.close()

    operations["changed"] = bool(operations["columns_added"])
    return operations


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Apply Phase 9 SQLite schema migration.")
    parser.add_argument(
        "--database-url",
        default="sqlite:///./data/app.db",
        help="SQLite database URL to migrate.",
    )
    args = parser.parse_args()
    result = await migrate_phase9_schema(args.database_url)
    print(result)


if __name__ == "__main__":
    asyncio.run(_main())
