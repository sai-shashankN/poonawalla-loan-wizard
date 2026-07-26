from __future__ import annotations

from typing import Literal


Decision = Literal["approve", "reject", "request_information"]


def evaluate_approval(
    *,
    current_status: str,
    expected_checksum: str,
    provided_checksum: str,
    decision: Decision,
) -> dict[str, str | bool]:
    if current_status != "awaiting_approval":
        return {
            "accepted": False,
            "error": "review_not_awaiting_approval",
            "status": current_status,
        }
    if expected_checksum != provided_checksum:
        return {
            "accepted": False,
            "error": "stale_evidence_snapshot",
            "status": current_status,
        }
    return {
        "accepted": True,
        "error": "",
        "status": {
            "approve": "approved",
            "reject": "rejected",
            "request_information": "information_requested",
        }[decision],
    }
