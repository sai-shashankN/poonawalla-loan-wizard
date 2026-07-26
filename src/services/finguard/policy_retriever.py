from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from src.models.database import PROJECT_ROOT, canonical_json, compute_checksum
from src.services.finguard.models import PolicyHit


POLICY_PATH = PROJECT_ROOT / "data" / "finguard_policies" / "synthetic_policy_pack.json"


def load_policy_pack(path: Path = POLICY_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def flatten_policy_chunks(pack: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    pack = pack or load_policy_pack()
    chunks: list[dict[str, Any]] = []
    for document in pack["documents"]:
        for section in document["sections"]:
            payload = {
                "chunk_id": compute_checksum(
                    f"{document['policy_id']}:{section['section_ref']}:{document['version']}"
                )[:32],
                "policy_id": document["policy_id"],
                "title": document["title"],
                "version": document["version"],
                "jurisdiction": document["jurisdiction"],
                "effective_from": document["effective_from"],
                "effective_to": document.get("effective_to"),
                "source_uri": document["source_uri"],
                "status": document["status"],
                "section_ref": section["section_ref"],
                "heading": section["heading"],
                "body": section["body"],
                "keywords": section["keywords"],
            }
            payload["checksum"] = compute_checksum(payload)
            chunks.append(payload)
    return chunks


def seed_policy_pack_sync_payload() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pack = load_policy_pack()
    documents = []
    for document in pack["documents"]:
        doc = {key: value for key, value in document.items() if key != "sections"}
        doc["checksum"] = compute_checksum(canonical_json(document))
        documents.append(doc)
    return documents, flatten_policy_chunks(pack)


class PolicyRetriever:
    def __init__(self, chunks: list[dict[str, Any]] | None = None):
        self.chunks = chunks or flatten_policy_chunks()

    @staticmethod
    def _tokens(text: str) -> list[str]:
        return [token for token in re.findall(r"[a-z0-9]+", text.casefold()) if len(token) > 2]

    def search(self, query: str, *, top_k: int = 5, min_score: float = 0.15) -> list[PolicyHit]:
        query_terms = set(self._tokens(query))
        scored: list[tuple[float, dict[str, Any]]] = []
        for chunk in self.chunks:
            title_terms = set(self._tokens(f"{chunk['heading']} {' '.join(chunk['keywords'])}"))
            body_terms = set(self._tokens(chunk["body"]))
            overlap = len(query_terms & title_terms) * 2.0 + len(query_terms & body_terms)
            score = overlap / math.sqrt(max(len(query_terms), 1) * max(len(title_terms | body_terms), 1))
            if score >= min_score:
                scored.append((score, chunk))
        scored.sort(key=lambda item: (-item[0], item[1]["policy_id"], item[1]["section_ref"]))
        return [
            PolicyHit(
                policy_id=chunk["policy_id"],
                section_ref=chunk["section_ref"],
                version=chunk["version"],
                title=chunk["title"],
                heading=chunk["heading"],
                body=chunk["body"],
                score=round(score, 4),
            )
            for score, chunk in scored[: max(1, min(top_k, 10))]
        ]
