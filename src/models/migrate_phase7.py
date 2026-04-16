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


async def _table_sql(db: aiosqlite.Connection, table_name: str) -> str:
    cursor = await db.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    )
    row = await cursor.fetchone()
    return str(row["sql"] or "") if row is not None else ""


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


async def _rebuild_campaign_link(db: aiosqlite.Connection) -> bool:
    table_sql = await _table_sql(db, "campaign_link")
    required_markers = ("customer_email", "delivery_ref", "'delivered'")
    if all(marker in table_sql for marker in required_markers):
        return False

    await db.executescript(
        """
        ALTER TABLE campaign_link RENAME TO campaign_link_phase7_old;

        CREATE TABLE campaign_link (
            link_id TEXT PRIMARY KEY,
            channel TEXT NOT NULL CHECK (channel IN ('sms', 'whatsapp', 'email', 'campaign')),
            campaign_name TEXT NOT NULL,
            issued_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            customer_ref TEXT,
            customer_name TEXT,
            customer_email TEXT,
            delivered_at TEXT,
            delivery_ref TEXT,
            status TEXT NOT NULL DEFAULT 'issued'
                CHECK (status IN ('issued', 'opened', 'joined', 'expired', 'revoked', 'delivered')),
            CHECK (expires_at > issued_at)
        );

        INSERT INTO campaign_link (
            link_id,
            channel,
            campaign_name,
            issued_at,
            expires_at,
            token_hash,
            customer_ref,
            customer_name,
            customer_email,
            delivered_at,
            delivery_ref,
            status
        )
        SELECT
            link_id,
            channel,
            campaign_name,
            issued_at,
            expires_at,
            token_hash,
            customer_ref,
            customer_name,
            customer_email,
            delivered_at,
            delivery_ref,
            status
        FROM campaign_link_phase7_old;

        DROP TABLE campaign_link_phase7_old;

        CREATE INDEX IF NOT EXISTS idx_campaign_link_status ON campaign_link(status);
        CREATE INDEX IF NOT EXISTS idx_campaign_link_campaign_name ON campaign_link(campaign_name);
        CREATE INDEX IF NOT EXISTS idx_campaign_link_expires_at ON campaign_link(expires_at);
        """
    )
    return True


async def _rebuild_extracted_signal(db: aiosqlite.Connection) -> bool:
    table_sql = await _table_sql(db, "extracted_signal")
    required_markers = (
        "alternate_geo_accuracy",
        "alternate_device_risk",
        "alternate_confidence_stability",
        "alternate_session_behavior",
        "alternate_age_delta",
        "alternate_completeness",
    )
    if all(marker in table_sql for marker in required_markers):
        return False

    await db.executescript(
        """
        ALTER TABLE extracted_signal RENAME TO extracted_signal_phase7_old;

        CREATE TABLE extracted_signal (
            signal_id TEXT PRIMARY KEY,
            application_id TEXT NOT NULL,
            signal_type TEXT NOT NULL CHECK (
                signal_type IN (
                    'income',
                    'employment',
                    'purpose',
                    'consent',
                    'declared_age',
                    'estimated_age',
                    'age_mismatch',
                    'geo_mismatch',
                    'device_risk',
                    'fraud_flag',
                    'llm_red_flag',
                    'bureau_summary',
                    'offer_hint',
                    'alternate_geo_accuracy',
                    'alternate_device_risk',
                    'alternate_confidence_stability',
                    'alternate_session_behavior',
                    'alternate_age_delta',
                    'alternate_completeness'
                )
            ),
            value_json TEXT NOT NULL CHECK (json_valid(value_json)),
            source TEXT NOT NULL CHECK (source IN ('stt', 'cv', 'bureau', 'llm', 'rules', 'frontend', 'system')),
            confidence REAL CHECK (confidence IS NULL OR (confidence BETWEEN 0 AND 1)),
            evidence_ref TEXT,
            FOREIGN KEY (application_id) REFERENCES customer_application(application_id)
                ON UPDATE CASCADE ON DELETE CASCADE
        );

        INSERT INTO extracted_signal (
            signal_id,
            application_id,
            signal_type,
            value_json,
            source,
            confidence,
            evidence_ref
        )
        SELECT
            signal_id,
            application_id,
            signal_type,
            value_json,
            source,
            confidence,
            evidence_ref
        FROM extracted_signal_phase7_old;

        DROP TABLE extracted_signal_phase7_old;

        CREATE INDEX IF NOT EXISTS idx_extracted_signal_application_id ON extracted_signal(application_id);
        CREATE INDEX IF NOT EXISTS idx_extracted_signal_type ON extracted_signal(signal_type);
        CREATE INDEX IF NOT EXISTS idx_extracted_signal_source ON extracted_signal(source);
        """
    )
    return True


async def _rebuild_artifact(db: aiosqlite.Connection) -> bool:
    table_sql = await _table_sql(db, "artifact")
    required_markers = ("video_recording", "application_form_pdf", "campaign_email")
    if all(marker in table_sql for marker in required_markers):
        return False

    await db.executescript(
        """
        ALTER TABLE artifact RENAME TO artifact_phase7_old;

        CREATE TABLE artifact (
            artifact_id TEXT PRIMARY KEY,
            application_id TEXT,
            session_id TEXT,
            artifact_type TEXT NOT NULL CHECK (
                artifact_type IN (
                    'recording',
                    'transcript',
                    'screenshot',
                    'model_input',
                    'model_output',
                    'report',
                    'video_recording',
                    'application_form_pdf',
                    'campaign_email'
                )
            ),
            storage_uri TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            created_at TEXT NOT NULL,
            retention_class TEXT NOT NULL CHECK (
                retention_class IN ('demo_temp', 'audit_30d', 'audit_90d', 'audit_1y', 'legal_hold')
            ),
            checksum TEXT NOT NULL,
            FOREIGN KEY (application_id) REFERENCES customer_application(application_id)
                ON UPDATE CASCADE ON DELETE CASCADE,
            FOREIGN KEY (session_id) REFERENCES onboarding_session(session_id)
                ON UPDATE CASCADE ON DELETE CASCADE,
            CHECK (application_id IS NOT NULL OR session_id IS NOT NULL)
        );

        INSERT INTO artifact (
            artifact_id,
            application_id,
            session_id,
            artifact_type,
            storage_uri,
            mime_type,
            created_at,
            retention_class,
            checksum
        )
        SELECT
            artifact_id,
            application_id,
            session_id,
            artifact_type,
            storage_uri,
            mime_type,
            created_at,
            retention_class,
            checksum
        FROM artifact_phase7_old;

        DROP TABLE artifact_phase7_old;

        CREATE INDEX IF NOT EXISTS idx_artifact_application_id ON artifact(application_id);
        CREATE INDEX IF NOT EXISTS idx_artifact_session_id ON artifact(session_id);
        CREATE INDEX IF NOT EXISTS idx_artifact_type ON artifact(artifact_type);
        """
    )
    return True


async def _rebuild_audit_event(db: aiosqlite.Connection) -> bool:
    table_sql = await _table_sql(db, "audit_event")
    required_markers = (
        "link_delivery_requested",
        "consent_prompt_versioned",
        "form_confirmed",
        "application_submitted",
        "video_uploaded",
    )
    if all(marker in table_sql for marker in required_markers):
        return False

    await db.executescript(
        """
        ALTER TABLE audit_event RENAME TO audit_event_phase7_old;

        CREATE TABLE audit_event (
            event_id TEXT PRIMARY KEY,
            application_id TEXT,
            session_id TEXT,
            event_type TEXT NOT NULL CHECK (
                event_type IN (
                    'link_issued',
                    'link_opened',
                    'link_delivery_requested',
                    'link_delivered',
                    'link_delivery_failed',
                    'session_started',
                    'session_joined',
                    'metadata_captured',
                    'geo_permission_granted',
                    'geo_permission_denied',
                    'consent_prompted',
                    'consent_prompt_versioned',
                    'consent_captured',
                    'consent_declined',
                    'recording_started',
                    'recording_stopped',
                    'video_uploaded',
                    'transcript_completed',
                    'application_extracted',
                    'cv_age_estimated',
                    'bureau_profile_loaded',
                    'llm_classified',
                    'risk_assessment_completed',
                    'offer_generated',
                    'form_opened',
                    'field_corrected',
                    'form_confirmed',
                    'application_submitted',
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
        FROM audit_event_phase7_old;

        DROP TABLE audit_event_phase7_old;

        CREATE INDEX IF NOT EXISTS idx_audit_event_application_id ON audit_event(application_id);
        CREATE INDEX IF NOT EXISTS idx_audit_event_session_id ON audit_event(session_id);
        CREATE INDEX IF NOT EXISTS idx_audit_event_event_type ON audit_event(event_type);
        CREATE INDEX IF NOT EXISTS idx_audit_event_event_ts ON audit_event(event_ts);
        """
    )
    return True


async def migrate_phase7_schema(database_url: str) -> dict[str, Any]:
    db_path = resolve_database_path(database_url)
    db = await aiosqlite.connect(db_path)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = OFF;")
    await db.execute("PRAGMA busy_timeout = 3000;")

    try:
        operations: dict[str, Any] = {
            "columns_added": [],
            "tables_rebuilt": [],
        }

        for table_name, column_name, definition in (
            ("campaign_link", "customer_name", "customer_name TEXT"),
            ("campaign_link", "customer_email", "customer_email TEXT"),
            ("campaign_link", "delivered_at", "delivered_at TEXT"),
            ("campaign_link", "delivery_ref", "delivery_ref TEXT"),
            (
                "customer_application",
                "form_status",
                "form_status TEXT NOT NULL DEFAULT 'draft' CHECK (form_status IN ('draft', 'confirmed', 'submitted'))",
            ),
            ("customer_application", "confirmed_at", "confirmed_at TEXT"),
            ("customer_application", "submitted_at", "submitted_at TEXT"),
        ):
            if await _add_column_if_missing(db, table_name, column_name, definition):
                operations["columns_added"].append(f"{table_name}.{column_name}")

        if await _rebuild_campaign_link(db):
            operations["tables_rebuilt"].append("campaign_link")
        if await _rebuild_extracted_signal(db):
            operations["tables_rebuilt"].append("extracted_signal")
        if await _rebuild_artifact(db):
            operations["tables_rebuilt"].append("artifact")
        if await _rebuild_audit_event(db):
            operations["tables_rebuilt"].append("audit_event")

        await db.commit()
    finally:
        await db.execute("PRAGMA foreign_keys = ON;")
        await db.close()

    operations["changed"] = bool(
        operations["columns_added"] or operations["tables_rebuilt"]
    )
    return operations


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Apply Phase 7 SQLite schema migration.")
    parser.add_argument(
        "--database-url",
        default="sqlite:///./data/app.db",
        help="SQLite database URL to migrate.",
    )
    args = parser.parse_args()
    result = await migrate_phase7_schema(args.database_url)
    print(result)


if __name__ == "__main__":
    asyncio.run(_main())
