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


SCHEMA = """
CREATE TABLE IF NOT EXISTS finguard_policy_document (
    policy_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    version TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    source_uri TEXT NOT NULL,
    checksum TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'retired')),
    UNIQUE (title, version, jurisdiction)
);

CREATE TABLE IF NOT EXISTS finguard_policy_chunk (
    chunk_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL,
    section_ref TEXT NOT NULL,
    heading TEXT NOT NULL,
    body TEXT NOT NULL,
    keywords_json TEXT NOT NULL CHECK (json_valid(keywords_json)),
    checksum TEXT NOT NULL,
    FOREIGN KEY (policy_id) REFERENCES finguard_policy_document(policy_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    UNIQUE (policy_id, section_ref)
);

CREATE INDEX IF NOT EXISTS idx_finguard_policy_chunk_policy
    ON finguard_policy_chunk(policy_id);

CREATE TABLE IF NOT EXISTS finguard_review_run (
    review_run_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (
        status IN (
            'running',
            'awaiting_approval',
            'approved',
            'rejected',
            'information_requested',
            'failed'
        )
    ),
    recommendation TEXT NOT NULL CHECK (
        recommendation IN ('clear', 'request_information', 'manual_review', 'reject_recommended')
    ),
    recommendation_confidence REAL NOT NULL CHECK (recommendation_confidence BETWEEN 0 AND 1),
    policy_version_set_json TEXT NOT NULL CHECK (json_valid(policy_version_set_json)),
    evidence_snapshot_json TEXT NOT NULL CHECK (json_valid(evidence_snapshot_json)),
    evidence_snapshot_checksum TEXT NOT NULL,
    retrieval_trace_json TEXT NOT NULL CHECK (json_valid(retrieval_trace_json)),
    guardrail_results_json TEXT NOT NULL CHECK (json_valid(guardrail_results_json)),
    model_backend TEXT NOT NULL,
    model_name TEXT,
    prompt_version TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
    output_tokens INTEGER NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    estimated_cost_usd REAL NOT NULL DEFAULT 0 CHECK (estimated_cost_usd >= 0),
    latency_ms INTEGER NOT NULL CHECK (latency_ms >= 0),
    started_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (application_id) REFERENCES customer_application(application_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_finguard_review_application
    ON finguard_review_run(application_id);
CREATE INDEX IF NOT EXISTS idx_finguard_review_status
    ON finguard_review_run(status);

CREATE TABLE IF NOT EXISTS finguard_finding (
    finding_id TEXT PRIMARY KEY,
    review_run_id TEXT NOT NULL,
    finding_type TEXT NOT NULL CHECK (
        finding_type IN (
            'missing_evidence',
            'identity_mismatch',
            'age_mismatch',
            'income_mismatch',
            'bureau_risk',
            'fraud_signal',
            'policy_exclusion',
            'consent_gap',
            'prompt_injection'
        )
    ),
    severity TEXT NOT NULL CHECK (severity IN ('info', 'low', 'medium', 'high', 'critical')),
    summary TEXT NOT NULL,
    evidence_refs_json TEXT NOT NULL CHECK (json_valid(evidence_refs_json)),
    policy_citations_json TEXT NOT NULL CHECK (json_valid(policy_citations_json)),
    deterministic_check TEXT NOT NULL,
    supported INTEGER NOT NULL CHECK (supported IN (0, 1)),
    FOREIGN KEY (review_run_id) REFERENCES finguard_review_run(review_run_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_finguard_finding_run
    ON finguard_finding(review_run_id);

CREATE TABLE IF NOT EXISTS finguard_approval (
    approval_id TEXT PRIMARY KEY,
    review_run_id TEXT NOT NULL UNIQUE,
    reviewer_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approve', 'reject', 'request_information')),
    notes TEXT NOT NULL,
    evidence_snapshot_checksum TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    FOREIGN KEY (review_run_id) REFERENCES finguard_review_run(review_run_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS finguard_audit_event (
    event_id TEXT PRIMARY KEY,
    review_run_id TEXT NOT NULL,
    sequence_no INTEGER NOT NULL CHECK (sequence_no > 0),
    event_type TEXT NOT NULL,
    actor_type TEXT NOT NULL CHECK (actor_type IN ('system', 'agent', 'rule_engine', 'reviewer')),
    actor_id TEXT,
    payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
    previous_checksum TEXT,
    checksum TEXT NOT NULL,
    event_ts TEXT NOT NULL,
    FOREIGN KEY (review_run_id) REFERENCES finguard_review_run(review_run_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    UNIQUE (review_run_id, sequence_no)
);

CREATE INDEX IF NOT EXISTS idx_finguard_audit_run
    ON finguard_audit_event(review_run_id, sequence_no);
"""


async def migrate_finguard_schema(database_url: str) -> dict[str, Any]:
    db = await aiosqlite.connect(resolve_database_path(database_url))
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = ON;")
    await db.execute("PRAGMA busy_timeout = 3000;")
    try:
        await db.executescript(SCHEMA)
        await db.commit()
        cursor = await db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'finguard_%'"
        )
        tables = sorted(str(row["name"]) for row in await cursor.fetchall())
        return {"tables": tables, "table_count": len(tables)}
    finally:
        await db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply the FinGuard schema migration.")
    parser.add_argument("--database-url", default="sqlite:///./data/app.db")
    args = parser.parse_args()
    print(asyncio.run(migrate_finguard_schema(args.database_url)))


if __name__ == "__main__":
    main()
