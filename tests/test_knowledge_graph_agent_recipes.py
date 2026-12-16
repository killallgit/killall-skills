"""Exercise prompt-owned conflict logic and Cypher contracts, not a live database."""
from pathlib import Path
import re

import pytest


AGENT = Path(__file__).resolve().parents[1] / "agent-definitions/claude/engineering-knowledge-graph-engineer.md"


def section(heading):
    return AGENT.read_text().split(heading, 1)[1].split("\n### ", 1)[0]


def block(text, language):
    return re.search(rf"```{language}\n(.*?)\n```", text, re.S)[1]


def test_ingestion_preserves_existing_review_flags():
    ingestion = block(section("### MERGE Ingestion"), "python")
    # Corroboration cannot resolve an existing drift or contradiction review.
    assert "e.needs_review=true" in ingestion
    assert re.search(
        r"e\.needs_review\s*=\s*CASE WHEN source_count < 2 THEN true\s*"
        r"ELSE coalesce\(e\.needs_review, true\) END", ingestion,
    )


def test_normal_retrieval_filters_root_and_every_path_node():
    retrieval = block(section("### Subgraph Retrieval"), "cypher")
    root, neighborhood = retrieval.split("OPTIONAL MATCH", 1)
    for alias, text in (("e", root), ("n", neighborhood)):
        assert f"{alias}.source_count >= 2" in text
        assert f"{alias}.needs_review = false" in text
        assert f"{alias}.contested = false" in text
    assert "all(n IN nodes(path) WHERE" in neighborhood
    assert "Review-only candidates" in section("### Subgraph Retrieval")


@pytest.fixture
def conflict_logic():
    detection = section("### Contradiction Detection")
    namespace = {}
    exec(block(detection, "python"), namespace)
    return namespace["verified_conflict"], detection


def test_different_wording_without_verified_incompatibility_does_not_flag(conflict_logic):
    verified_conflict, detection = conflict_logic
    first = {"source_sha": "a", "claim": "A calls B with retries"}
    second = {"source_sha": "b", "claim": "A calls B with a timeout"}
    assert verified_conflict("A", "B", "CALLS", first, second,
                             verified_incompatible=False) is None
    candidate_query = block(detection, "cypher")
    assert "MERGE" not in candidate_query
    assert "SET" not in candidate_query


def test_later_conflicts_keep_distinct_evidence_and_replays_are_idempotent(conflict_logic):
    verified_conflict, detection = conflict_logic
    claims = [{"source_sha": str(i), "claim": claim}
              for i, claim in enumerate(("Required", "Forbidden", "Optional"))]
    records = [
        verified_conflict("A", "B", "DEPENDS_ON", left, right,
                          verified_incompatible=True)
        for left, right in ((claims[0], claims[1]), (claims[0], claims[2]),
                            (claims[1], claims[0]))
    ]
    assert records[0] == records[2]
    # Use the recipe's actual persisted MERGE key, not an independently invented one.
    key_map = re.search(r"\[c:CONTRADICTS \{([^}]+)\}\]", detection, re.S)[1]
    fields = re.findall(r"\w+:\s*conflict\.(\w+)", key_map)
    assert fields
    persisted = {
        (record["subject"], record["object"], *(record[field] for field in fields)): record
        for record in records
    }
    assert len(persisted) == 2
    assert {record["right_claim"] for record in persisted.values()} == {"Forbidden", "Optional"}


def test_a_claim_cannot_contradict_itself(conflict_logic):
    verified_conflict, _ = conflict_logic
    claim = {"source_sha": "same-source", "claim": "Required"}
    assert verified_conflict("A", "B", "DEPENDS_ON", claim, claim,
                             verified_incompatible=True) is None
