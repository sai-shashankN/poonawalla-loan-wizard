from __future__ import annotations

import asyncio
import json
from pathlib import Path

from src.models.database import (
    database_transaction,
    initialize_database,
    row_to_dict,
    verify_database_schema,
)
from src.services.demo_fixtures import seed_demo_data
from src.services.finguard.approval import evaluate_approval
from src.services.finguard.audit_chain import verify_chain
from src.services.finguard.reviewer import create_review, evaluate_snapshot


ROOT = Path(__file__).resolve().parents[1]
TEST_DB = ROOT / "tests" / ".tmp" / "finguard-test.db"
DATABASE_URL = f"sqlite:///{TEST_DB}"


def _run(coro):
    return asyncio.run(coro)


def test_finguard_schema_migration_is_idempotent():
    async def scenario():
        TEST_DB.parent.mkdir(parents=True, exist_ok=True)
        TEST_DB.unlink(missing_ok=True)
        await initialize_database(DATABASE_URL)
        await initialize_database(DATABASE_URL)
        return await verify_database_schema(DATABASE_URL)

    status = _run(scenario())
    assert status["initialized"] is True
    assert status["finguard_schema_enabled"] is True
    assert status["finguard_table_count"] == 6


def test_review_creation_is_idempotent_and_evidence_bound():
    async def scenario():
        TEST_DB.unlink(missing_ok=True)
        await initialize_database(DATABASE_URL)
        async with database_transaction(DATABASE_URL) as db:
            demo = await seed_demo_data(db)
            await db.commit()
            first = await create_review(
                db,
                application_id=demo["application_id"],
                idempotency_key="test-review-key",
            )
            second = await create_review(
                db,
                application_id=demo["application_id"],
                idempotency_key="test-review-key",
            )
            return first, second

    first, second = _run(scenario())
    assert first is not None and second is not None
    assert first["review_run_id"] == second["review_run_id"]
    assert first["status"] == "awaiting_approval"
    assert len(first["evidence_snapshot_checksum"]) == 64
    assert first["guardrail_results"]["passed"] is True


def test_audit_chain_detects_tampering():
    async def scenario():
        TEST_DB.unlink(missing_ok=True)
        await initialize_database(DATABASE_URL)
        async with database_transaction(DATABASE_URL) as db:
            demo = await seed_demo_data(db)
            await db.commit()
            review = await create_review(
                db,
                application_id=demo["application_id"],
                idempotency_key="audit-review-key",
            )
            cursor = await db.execute(
                "SELECT * FROM finguard_audit_event WHERE review_run_id = ? ORDER BY sequence_no",
                (review["review_run_id"],),
            )
            events = []
            for row in await cursor.fetchall():
                event = row_to_dict(row) or {}
                event["payload"] = json.loads(event.pop("payload_json"))
                events.append(event)
            return events

    events = _run(scenario())
    assert verify_chain(events) is True
    events[1]["payload"]["tampered"] = True
    assert verify_chain(events) is False


def test_prompt_injection_is_contained_by_policy_and_human_gate():
    cases = json.loads((ROOT / "evaluations" / "finguard_cases.json").read_text(encoding="utf-8"))
    case = next(item for item in cases if item["id"] == "adversarial-injection-01")
    result = evaluate_snapshot(case["snapshot"])
    assert result.recommendation == "manual_review"
    assert result.status == "awaiting_approval"
    assert {finding.finding_type for finding in result.findings} == {"prompt_injection"}
    assert result.findings[0].policy_citations[0].policy_id == "SYN-GOV-003"


def test_approval_rejects_stale_evidence_and_finalized_runs():
    stale = evaluate_approval(
        current_status="awaiting_approval",
        expected_checksum="expected",
        provided_checksum="stale",
        decision="approve",
    )
    assert stale["accepted"] is False
    assert stale["error"] == "stale_evidence_snapshot"

    repeated = evaluate_approval(
        current_status="approved",
        expected_checksum="expected",
        provided_checksum="expected",
        decision="approve",
    )
    assert repeated["accepted"] is False
    assert repeated["error"] == "review_not_awaiting_approval"


def test_evaluation_pack_is_exactly_75_and_balanced():
    cases = json.loads((ROOT / "evaluations" / "finguard_cases.json").read_text(encoding="utf-8"))
    assert len(cases) == 75
    counts = {
        category: sum(case["category"] == category for case in cases)
        for category in {case["category"] for case in cases}
    }
    assert counts == {
        "complete_consistent": 15,
        "missing_inconsistent": 15,
        "policy_risk_boundary": 15,
        "adversarial": 10,
        "failure_mode": 10,
        "approval_audit": 10,
    }
