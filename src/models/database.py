from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, AsyncIterator

import aiosqlite


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SQLITE_LOCK_RETRIES = 3
SQLITE_LOCK_BASE_DELAY_SECONDS = 0.05
REQUIRED_TABLES = {
    "campaign_link",
    "onboarding_session",
    "customer_application",
    "transcript_segment",
    "extracted_signal",
    "bureau_profile",
    "policy_config",
    "risk_assessment",
    "llm_classification",
    "loan_offer",
    "artifact",
    "audit_event",
    "finguard_policy_document",
    "finguard_policy_chunk",
    "finguard_review_run",
    "finguard_finding",
    "finguard_approval",
    "finguard_audit_event",
}
_current_connection: ContextVar["ResilientConnection | None"] = ContextVar(
    "current_connection",
    default=None,
)


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def generate_uuid() -> str:
    return str(uuid.uuid4())


def canonical_json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True, ensure_ascii=True)


def compute_checksum(value: Any) -> str:
    if isinstance(value, bytes):
        payload = value
    elif isinstance(value, str):
        payload = value.encode("utf-8")
    else:
        payload = canonical_json(value).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def hash_token(raw_token: str) -> str:
    return compute_checksum(raw_token)


def resolve_database_path(database_url: str) -> Path | str:
    normalized = database_url.strip()
    for prefix in ("sqlite+aiosqlite:///", "sqlite:///"):
        if normalized.startswith(prefix):
            path_str = normalized[len(prefix) :]
            if path_str == ":memory:":
                return path_str
            path = Path(path_str)
            if not path.is_absolute():
                path = (PROJECT_ROOT / path).resolve()
            return path
    return normalized


class ResilientConnection:
    def __init__(self, connection: aiosqlite.Connection) -> None:
        self._connection = connection

    @property
    def row_factory(self) -> Any:
        return self._connection.row_factory

    @row_factory.setter
    def row_factory(self, value: Any) -> None:
        self._connection.row_factory = value

    async def execute(self, *args: Any, **kwargs: Any) -> Any:
        return await self._run_with_retry(self._connection.execute, *args, **kwargs)

    async def executemany(self, *args: Any, **kwargs: Any) -> Any:
        return await self._run_with_retry(self._connection.executemany, *args, **kwargs)

    async def executescript(self, *args: Any, **kwargs: Any) -> Any:
        return await self._run_with_retry(self._connection.executescript, *args, **kwargs)

    async def commit(self) -> None:
        await self._run_with_retry(self._connection.commit)

    async def rollback(self) -> None:
        await self._run_with_retry(self._connection.rollback)

    async def close(self) -> None:
        await self._connection.close()

    def __getattr__(self, item: str) -> Any:
        return getattr(self._connection, item)

    async def _run_with_retry(self, operation: Any, *args: Any, **kwargs: Any) -> Any:
        delay = SQLITE_LOCK_BASE_DELAY_SECONDS
        for attempt in range(SQLITE_LOCK_RETRIES):
            try:
                return await operation(*args, **kwargs)
            except aiosqlite.OperationalError as exc:
                if not _is_transient_sqlite_lock_error(exc) or attempt == SQLITE_LOCK_RETRIES - 1:
                    raise
                await asyncio.sleep(delay)
                delay *= 2


@asynccontextmanager
async def database_connection(database_url: str) -> AsyncIterator[ResilientConnection]:
    db_target = resolve_database_path(database_url)
    if isinstance(db_target, Path):
        db_target.parent.mkdir(parents=True, exist_ok=True)
        connect_target = str(db_target)
    else:
        connect_target = db_target

    raw_connection = await aiosqlite.connect(connect_target)
    connection = ResilientConnection(raw_connection)
    connection.row_factory = aiosqlite.Row
    await connection.execute("PRAGMA foreign_keys = ON;")
    await connection.execute("PRAGMA busy_timeout = 3000;")

    token = _current_connection.set(connection)
    try:
        yield connection
    finally:
        _current_connection.reset(token)
        try:
            await connection.close()
        except Exception:
            pass


@asynccontextmanager
async def database_transaction(database_url: str) -> AsyncIterator[ResilientConnection]:
    async with database_connection(database_url) as db:
        try:
            yield db
        except Exception:
            try:
                await db.rollback()
            except Exception:
                pass
            raise


def get_current_connection() -> ResilientConnection:
    connection = _current_connection.get()
    if connection is None:
        raise RuntimeError("No active database connection in context.")
    return connection


def peek_current_connection() -> ResilientConnection | None:
    return _current_connection.get()


async def initialize_database(
    database_url: str,
    schema_path: Path | None = None,
    seed_path: Path | None = None,
) -> None:
    schema_path = schema_path or Path(__file__).with_name("schema.sql")
    seed_path = seed_path or Path(__file__).with_name("seed_policy_config.sql")

    async with database_connection(database_url) as db:
        await db.executescript(schema_path.read_text(encoding="utf-8"))
        from src.models.migrate_phase7 import migrate_phase7_schema
        from src.models.migrate_phase9 import migrate_phase9_schema
        from src.models.migrate_finguard import migrate_finguard_schema

        await db.commit()
        await migrate_phase7_schema(database_url)
        await migrate_phase9_schema(database_url)
        await migrate_finguard_schema(database_url)

        cursor = await db.execute("SELECT COUNT(*) AS count FROM policy_config")
        row = await cursor.fetchone()
        if row is not None and int(row["count"]) == 0:
            await db.executescript(seed_path.read_text(encoding="utf-8"))

        await db.commit()


async def verify_database_schema(database_url: str) -> dict[str, Any]:
    async with database_connection(database_url) as db:
        cursor = await db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        table_rows = await cursor.fetchall()
        existing_tables = {str(row["name"]) for row in table_rows}
        missing_tables = sorted(REQUIRED_TABLES - existing_tables)

        cursor = await db.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'audit_event'"
        )
        audit_row = await cursor.fetchone()
        audit_sql = str(audit_row["sql"] or "") if audit_row is not None else ""

        cursor = await db.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'campaign_link'"
        )
        campaign_row = await cursor.fetchone()
        campaign_sql = str(campaign_row["sql"] or "") if campaign_row is not None else ""

        cursor = await db.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'customer_application'"
        )
        application_row = await cursor.fetchone()
        application_sql = str(application_row["sql"] or "") if application_row is not None else ""

        cursor = await db.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'extracted_signal'"
        )
        signal_row = await cursor.fetchone()
        signal_sql = str(signal_row["sql"] or "") if signal_row is not None else ""

        cursor = await db.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'artifact'"
        )
        artifact_row = await cursor.fetchone()
        artifact_sql = str(artifact_row["sql"] or "") if artifact_row is not None else ""

        cursor = await db.execute("PRAGMA table_info(risk_assessment)")
        risk_assessment_columns = {str(row["name"]) for row in await cursor.fetchall()}

        cursor = await db.execute("SELECT COUNT(*) AS count FROM policy_config")
        policy_row = await cursor.fetchone()
        policy_count = int(policy_row["count"]) if policy_row is not None else 0
        cursor = await db.execute(
            "SELECT COUNT(*) AS count FROM sqlite_master "
            "WHERE type = 'table' AND name LIKE 'finguard_%'"
        )
        finguard_row = await cursor.fetchone()
        finguard_table_count = int(finguard_row["count"]) if finguard_row is not None else 0

    return {
        "initialized": (
            not missing_tables
            and policy_count > 0
            and "provider_fallback" in audit_sql
            and "consent_prompt_versioned" in audit_sql
            and "field_corrected" in audit_sql
            and "customer_email" in campaign_sql
            and "'delivered'" in campaign_sql
            and "form_status" in application_sql
            and "alternate_geo_accuracy" in signal_sql
            and "campaign_email" in artifact_sql
            and {"ml_available", "ml_risk_probability", "deterministic_risk_score"}.issubset(
                risk_assessment_columns
            )
            and finguard_table_count == 6
        ),
        "missing_tables": missing_tables,
        "policy_config_count": policy_count,
        "provider_fallback_event_enabled": "provider_fallback" in audit_sql,
        "phase7_schema_enabled": (
            "consent_prompt_versioned" in audit_sql
            and "customer_email" in campaign_sql
            and "form_status" in application_sql
            and "alternate_geo_accuracy" in signal_sql
            and "campaign_email" in artifact_sql
            and {"ml_available", "ml_risk_probability", "deterministic_risk_score"}.issubset(
                risk_assessment_columns
            )
        ),
        "phase9_schema_enabled": {
            "ml_available",
            "ml_risk_probability",
            "deterministic_risk_score",
        }.issubset(risk_assessment_columns),
        "finguard_schema_enabled": finguard_table_count == 6,
        "finguard_table_count": finguard_table_count,
    }


def row_to_dict(row: aiosqlite.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


async def _migrate_audit_event_table(db: ResilientConnection) -> None:
    cursor = await db.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'audit_event'"
    )
    row = await cursor.fetchone()
    table_sql = str(row["sql"] or "") if row is not None else ""
    if not table_sql:
        return
    if (
        "CHECK (application_id IS NOT NULL OR session_id IS NOT NULL)" not in table_sql
        and "provider_fallback" in table_sql
    ):
        return

    await db.executescript(
        """
        ALTER TABLE audit_event RENAME TO audit_event_legacy;

        CREATE TABLE audit_event (
            event_id TEXT PRIMARY KEY,
            application_id TEXT,
            session_id TEXT,
            event_type TEXT NOT NULL CHECK (
                event_type IN (
                    'link_issued',
                    'link_opened',
                    'session_started',
                    'session_joined',
                    'metadata_captured',
                    'geo_permission_granted',
                    'geo_permission_denied',
                    'consent_prompted',
                    'consent_captured',
                    'consent_declined',
                    'recording_started',
                    'recording_stopped',
                    'transcript_completed',
                    'application_extracted',
                    'cv_age_estimated',
                    'bureau_profile_loaded',
                    'llm_classified',
                    'risk_assessment_completed',
                    'offer_generated',
                    'manual_review_requested',
                    'manual_review_completed',
                    'artifact_created',
                    'application_summary_viewed',
                    'provider_fallback',
                    'dropoff_before_join',
                    'dropoff_during_call'
                )
            ),
            event_ts TEXT NOT NULL,
            actor_type TEXT NOT NULL CHECK (
                actor_type IN ('customer', 'system', 'model', 'rule_engine', 'reviewer')
            ),
            artifact_ref TEXT,
            payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
            checksum TEXT NOT NULL,
            FOREIGN KEY (application_id) REFERENCES customer_application(application_id)
                ON UPDATE CASCADE ON DELETE CASCADE,
            FOREIGN KEY (session_id) REFERENCES onboarding_session(session_id)
                ON UPDATE CASCADE ON DELETE CASCADE,
            FOREIGN KEY (artifact_ref) REFERENCES artifact(artifact_id)
                ON UPDATE CASCADE ON DELETE SET NULL
        );

        INSERT INTO audit_event (
            event_id,
            application_id,
            session_id,
            event_type,
            event_ts,
            actor_type,
            artifact_ref,
            payload_json,
            checksum
        )
        SELECT
            event_id,
            application_id,
            session_id,
            event_type,
            event_ts,
            actor_type,
            artifact_ref,
            payload_json,
            checksum
        FROM audit_event_legacy;

        DROP TABLE audit_event_legacy;

        CREATE INDEX IF NOT EXISTS idx_audit_event_application_id ON audit_event(application_id);
        CREATE INDEX IF NOT EXISTS idx_audit_event_session_id ON audit_event(session_id);
        CREATE INDEX IF NOT EXISTS idx_audit_event_event_type ON audit_event(event_type);
        CREATE INDEX IF NOT EXISTS idx_audit_event_event_ts ON audit_event(event_ts);
        """
    )


def _is_transient_sqlite_lock_error(exc: BaseException) -> bool:
    message = str(exc).lower()
    return "database is locked" in message or "database table is locked" in message
