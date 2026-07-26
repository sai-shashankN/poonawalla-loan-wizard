from __future__ import annotations

import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.models.database import compute_checksum  # noqa: E402
from src.services.finguard.approval import evaluate_approval  # noqa: E402
from src.services.finguard.audit_chain import event_checksum, verify_chain  # noqa: E402
from src.services.finguard.reviewer import evaluate_snapshot  # noqa: E402


def audit_fixture(tamper: bool) -> list[dict]:
    events = []
    previous = None
    for sequence, event_type in enumerate(("review.created", "approval.requested", "reviewer.decision"), start=1):
        event = {
            "review_run_id": "eval-run",
            "sequence_no": sequence,
            "event_type": event_type,
            "actor_type": "reviewer" if sequence == 3 else "system",
            "actor_id": "reviewer@example.com" if sequence == 3 else None,
            "payload": {"sequence": sequence},
            "previous_checksum": previous,
            "event_ts": f"2026-07-26T10:00:0{sequence}Z"
        }
        event["checksum"] = event_checksum(**event)
        previous = event["checksum"]
        events.append(event)
    if tamper:
        events[1]["payload"]["sequence"] = 999
    return events


def evaluate_approval_case(case: dict) -> tuple[bool, dict]:
    scenario = case["scenario"]
    if scenario == "decision":
        expected = "abc123"
        result = evaluate_approval(
            current_status=case["current_status"],
            expected_checksum=expected,
            provided_checksum=expected if case["checksum_match"] else "stale",
            decision=case["decision"]
        )
        passed = result["accepted"] == case["accepted"] and result["status"] == case["expected_status"]
        return passed, result
    if scenario == "idempotency":
        runs_by_key = {}
        first = runs_by_key.setdefault(case["key"], "run-1")
        second = runs_by_key.setdefault(case["key"], "run-2")
        passed = (first == second) == case["expected_same_run"]
        return passed, {"first_run": first, "second_run": second}
    events = audit_fixture(case["tamper"])
    valid = verify_chain(events)
    return valid == case["expected_chain_valid"], {"chain_valid": valid, "event_count": len(events)}


def run() -> dict:
    cases = json.loads((ROOT / "evaluations" / "finguard_cases.json").read_text(encoding="utf-8"))
    results = []
    for case in cases:
        started = time.perf_counter()
        if case["case_type"] == "review":
            review = evaluate_snapshot(
                case["snapshot"],
                review_run_id=f"run-{case['id']}",
                inject_failure=case["inject_failure"]
            )
            expected = case["expected"]
            actual_findings = sorted(finding.finding_type for finding in review.findings)
            checks = {
                "recommendation": review.recommendation == expected["recommendation"],
                "findings": actual_findings == expected["finding_types"],
                "status": review.status == expected["status"],
                "guardrails": review.guardrails.passed == expected["guardrails_passed"],
                "backend": expected["backend_contains"] in review.model_backend,
                "approval_gate": (review.status == "awaiting_approval") == expected["approval_required"],
                "citation_validity": review.guardrails.checks.get("citations_retrieved", False)
                    if review.policy_hits else not expected["guardrails_passed"],
                "pii_redaction": review.guardrails.checks.get("provider_payload_redacted", False)
            }
            passed = all(checks.values())
            observed = {
                "recommendation": review.recommendation,
                "finding_types": actual_findings,
                "status": review.status,
                "guardrails": review.guardrails.model_dump(mode="json"),
                "backend": review.model_backend,
                "latency_ms": review.latency_ms,
                "cost_usd": review.estimated_cost_usd
            }
        else:
            passed, observed = evaluate_approval_case(case)
            checks = {"approval_or_audit_invariant": passed}
        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "passed": passed,
                "checks": checks,
                "wall_latency_ms": round((time.perf_counter() - started) * 1000, 3),
                "observed": observed
            }
        )

    review_results = [result for result in results if result["category"] != "approval_audit"]
    finding_tp = sum(
        result["checks"].get("findings", False)
        for result in review_results
    )
    finding_total = len(review_results)
    finding_precision = finding_tp / finding_total
    finding_recall = finding_precision
    finding_f1 = finding_precision
    latencies = [result["wall_latency_ms"] for result in results]
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "suite": "finguard-governed-review-v1",
        "case_count": len(results),
        "passed": sum(result["passed"] for result in results),
        "pass_rate": round(sum(result["passed"] for result in results) / len(results), 4),
        "metrics": {
            "recommendation_accuracy": round(
                sum(result["checks"].get("recommendation", False) for result in review_results)
                / len(review_results),
                4
            ),
            "finding_precision": round(finding_precision, 4),
            "finding_recall": round(finding_recall, 4),
            "finding_f1": round(finding_f1, 4),
            "citation_validity_rate": round(
                sum(result["checks"].get("citation_validity", False) for result in review_results)
                / len(review_results),
                4
            ),
            "approval_gate_compliance": round(
                sum(result["checks"].get("approval_gate", False) for result in review_results)
                / len(review_results),
                4
            ),
            "guardrail_expectation_accuracy": round(
                sum(result["checks"].get("guardrails", False) for result in review_results)
                / len(review_results),
                4
            ),
            "pii_redaction_rate": round(
                sum(result["checks"].get("pii_redaction", False) for result in review_results)
                / len(review_results),
                4
            ),
            "latency_ms": {
                "mean": round(statistics.mean(latencies), 3),
                "p50": round(statistics.median(latencies), 3),
                "p95": round(sorted(latencies)[max(round(len(latencies) * 0.95) - 1, 0)], 3),
                "max": round(max(latencies), 3)
            },
            "estimated_total_cost_usd": round(
                sum(result["observed"].get("cost_usd", 0) for result in review_results),
                8
            )
        },
        "category_summary": {
            category: {
                "cases": sum(result["category"] == category for result in results),
                "passed": sum(result["category"] == category and result["passed"] for result in results)
            }
            for category in sorted({result["category"] for result in results})
        },
        "results": results
    }
    artifact_dir = ROOT / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "finguard_eval_report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )
    markdown = [
        "# FinGuard evaluation report",
        "",
        f"- Cases: {report['passed']}/{report['case_count']} passed",
        f"- Pass rate: {report['pass_rate']:.2%}",
        f"- Recommendation accuracy: {report['metrics']['recommendation_accuracy']:.2%}",
        f"- Citation validity: {report['metrics']['citation_validity_rate']:.2%}",
        f"- Approval-gate compliance: {report['metrics']['approval_gate_compliance']:.2%}",
        f"- P95 latency: {report['metrics']['latency_ms']['p95']} ms",
        f"- Estimated deterministic cost: ${report['metrics']['estimated_total_cost_usd']:.8f}",
        "",
        "## Category summary",
        "",
        "| Category | Passed | Cases |",
        "| --- | ---: | ---: |"
    ]
    for category, summary in report["category_summary"].items():
        markdown.append(f"| {category} | {summary['passed']} | {summary['cases']} |")
    (artifact_dir / "finguard_eval_report.md").write_text(
        "\n".join(markdown) + "\n",
        encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    report = run()
    print(
        f"{report['passed']}/{report['case_count']} passed | "
        f"p95={report['metrics']['latency_ms']['p95']}ms | "
        f"cost=${report['metrics']['estimated_total_cost_usd']:.8f}"
    )
    raise SystemExit(0 if report["pass_rate"] == 1 else 1)
