"""Exercise prompt-owned conflict logic and Cypher contracts, not a live database."""
import ast
from copy import deepcopy
from pathlib import Path
import re
import tomllib

import pytest
import yaml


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


@pytest.fixture(params=("claude", "pi", "codex"))
def prompt(request):
    path = AGENT.parents[1] / request.param / AGENT.name
    if request.param == "codex":
        return tomllib.loads(path.with_suffix(".toml").read_text())["developer_instructions"]
    _, metadata, body = path.read_text().split("---\n", 2)
    assert yaml.safe_load(metadata)["name"] == "Knowledge Graph Engineer"
    return body.strip()


def prompt_section(prompt, heading):
    return re.split(r"\n#{2,3} ", prompt.split(heading, 1)[1], maxsplit=1)[0]


def test_prompt_bodies_remain_mirrored(prompt):
    assert prompt == AGENT.read_text().split("---\n", 2)[2].strip()


def test_existing_graph_adoption_boundary_contract():
    warning = section("### Applicability & Adoption Boundary")
    for requirement in (
        "prompt/reference recipes", "fresh graph", "do not upgrade an existing graph",
        "No automatic migration or compatibility guarantee",
        "project-specific audited reversible migration", "snapshot and rollback",
        "Quarantine and reverify existing entities and claims under all new gates",
        "old `needs_review = false` is not proof of new verification",
        "legacy `CONTRADICTS` source/claim arrays lack canonical identity",
        "trusted reconciliation of every legacy conflict", "preserving original evidence",
        "canonical pair mapping", "semantic incompatibility adjudication, not wording-only flags",
        "Do not leave an old unresolved edge alongside a resolved canonical duplicate",
        "Keep the normal retrieval reader disabled until preservation and lifecycle checks pass",
    ):
        assert requirement in warning


def test_new_evidence_is_quarantined_in_the_ingest_transaction_contract(prompt):
    # Static recipe contract only: no Neo4j execution or transaction simulation.
    ingestion = ast.parse(block(prompt_section(prompt, "### MERGE Ingestion"), "python"))
    ingest = next(node for node in ingestion.body if isinstance(node, ast.AsyncFunctionDef))
    write_graph = next(node for node in ingest.body if isinstance(node, ast.AsyncFunctionDef))
    assert write_graph.name == "write_graph"
    queries = [node.value.args[0].value for node in ast.walk(write_graph)
               if isinstance(node, ast.Await) and isinstance(node.value, ast.Call)
               and isinstance(node.value.func, ast.Attribute)
               and node.value.func.attr == "run"]
    assert len(queries) == 2
    assert "MENTIONS" in queries[0] and "RELATES" in queries[1]
    assert "await session.execute_write(write_graph)" in ast.unparse(ingest)


def test_new_source_mention_quarantines_entity_on_create_contract(prompt):
    ingestion = block(prompt_section(prompt, "### MERGE Ingestion"), "python")
    # A new source gives a new mention identity; matching replay must not SET true.
    assert "MERGE (src:Source {sha256: $source.sha256})" in ingestion
    assert re.search(
        r"MERGE \(src\)-\[:MENTIONS \{confidence: ent\.confidence\}\]->\(e\)\s*"
        r"ON CREATE SET e\.needs_review\s*=\s*true\s*"
        r"MERGE \(e\)-\[:DERIVED_FROM\]->\(src\)", ingestion,
    )
    # Existing false survives unchanged replay; existing true stays true.
    assert re.search(
        r"e\.needs_review\s*=\s*CASE WHEN source_count < 2 THEN true\s*"
        r"ELSE coalesce\(e\.needs_review, true\) END", ingestion,
    )


def test_new_same_source_claim_quarantines_both_endpoints_on_create_contract(prompt):
    ingestion = block(prompt_section(prompt, "### MERGE Ingestion"), "python")
    # Claim is part of identity even for the same source/type/endpoints. Only
    # creation flags endpoints; unchanged replay cannot re-quarantine either one.
    assert re.search(
        r"MERGE \(a\)-\[rel:RELATES \{type: r\.type, source_sha: r\.source_sha, "
        r"claim: r\.claim\}\]->\(b\)\s*"
        r"ON CREATE SET rel\.confidence=r\.confidence, rel\.created=date\(\),\s*"
        r"rel\.disposition='pending', a\.needs_review=true, b\.needs_review=true\s*"
        r'""", rels=rels\)', ingestion,
    )


def test_verifier_persists_eligibility_before_navigation(prompt):
    phase = prompt_section(prompt, "### Phase 4 — Verify")
    assert "verifier owns and persists" in phase
    assert "SET e.needs_review = false" in phase
    for gate in ("integrity gates pass", "source hashes match", "drift/conflict",
                 "domain scope", "two independent sources", "e.contested = false"):
        assert gate in phase
    assert "Unverified or ineligible entities stay fail-closed" in phase
    workflow = prompt_section(prompt, "### Ingest — Full Pipeline")
    verify = next(line for line in workflow.splitlines() if "6. Verify" in line)
    for gate in ("Verifier", "Phase 4", "integrity", "source-hash", "drift/conflict",
                 "scope", ">=2 independent-source", "persist `needs_review = false`",
                 "all others stay `needs_review = true`"):
        assert gate in verify
    assert "all-pass = done" not in prompt
    for heading in ("### Phase 5 — Navigate", "### Ingest — Full Pipeline"):
        assert "decisions are persisted" in prompt_section(prompt, heading)
    assert "Phase 4 gates + persist eligibility before END" in prompt


def test_impact_clear_sets_explicit_false_only_after_verification(prompt):
    for heading in ("## 🌊 Impact Analysis", "### Change Impact — Full Pipeline"):
        clear = next(line for line in prompt_section(prompt, heading).splitlines()
                     if "Clear" in line)
        for requirement in ("verifier", "Phase 4", "independent corroborating sources",
                            "source-hash", "drift", "conflict", "integrity", "scope",
                            "SET affected.needs_review = false", "eligible",
                            "needs_review = true", "refresh navigation", "persisting"):
            assert requirement.lower() in clear.lower()
    # Whole-document guard: no prose, workflow, or code may remove the property.
    assert not re.search(r"(?:remove|clear)\s+`needs_review`|REMOVE\s+\w+\.needs_review",
                         prompt, re.I)
    ingestion = prompt_section(prompt, "### MERGE Ingestion")
    assert "must persist `needs_review = false`" in ingestion
    assert "all\nPhase 4 integrity and scope checks pass" in ingestion


@pytest.fixture
def lifecycle(prompt):
    text = prompt_section(prompt, "### Conflict Resolution & Eligibility")
    namespace = {}
    exec(block(text, "python"), namespace)
    return namespace["eligibility"], text


def verified_gates():
    return dict.fromkeys(("integrity_ok", "hashes_ok", "drift_ok", "scope_ok",
                          "review_ok"), True)


def test_conflict_lifecycle_requires_all_incident_conflicts_resolved(lifecycle):
    eligibility, _ = lifecycle
    # Incident set includes both incoming and outgoing conflicts, not just one pair.
    conflicts = [
        {"subject": "A", "object": "B", "resolved": False,
         "left_source": "a", "left_claim": "Required",
         "right_source": "b", "right_claim": "Forbidden", "detected": "original"},
        {"subject": "C", "object": "A", "resolved": False,
         "left_source": "c", "left_claim": "Required",
         "right_source": "d", "right_claim": "Optional", "detected": "later"},
    ]
    original = deepcopy(conflicts)
    sources = ["independent-1", "independent-2"]
    quarantined = {"contested": True, "needs_review": True}
    assert eligibility(conflicts, sources, **verified_gates()) == quarantined
    for index, conflict in enumerate(conflicts):
        conflict.update(resolved=True, resolved_by="trusted-reviewer",
                        resolved_at="review-time", resolution="Retain left; archive right")
        before = deepcopy(conflicts)
        result = eligibility(conflicts, sources, **verified_gates())
        assert result == (quarantined if index == 0 else
                          {"contested": False, "needs_review": False})
        assert conflicts == before  # The actual prompt helper never mutates evidence.
        assert {key: conflict[key] for key in original[index] if key != "resolved"} == {
            key: value for key, value in original[index].items() if key != "resolved"}
    # Even fully resolved history cannot promote a single-source candidate.
    assert eligibility(conflicts, sources[:1], **verified_gates()) == {
        "contested": False, "needs_review": True}
    assert eligibility(conflicts, ["same", "same"], **verified_gates())["needs_review"]


@pytest.mark.parametrize("state", ({}, {"resolved": False}, {"resolved": None}))
def test_legacy_or_unresolved_conflicts_fail_closed(lifecycle, state):
    eligibility, _ = lifecycle
    assert eligibility([{"resolved": True}, state], ["a", "b"],
                       **verified_gates()) == {"contested": True, "needs_review": True}


@pytest.mark.parametrize("gate", verified_gates())
@pytest.mark.parametrize("value", (False, None, "missing"))
def test_resolved_history_still_requires_every_verifier_gate(lifecycle, gate, value):
    eligibility, _ = lifecycle
    gates = verified_gates()
    if value == "missing":
        del gates[gate]
    else:
        gates[gate] = value
    assert eligibility([{"resolved": True}], ["a", "b"], **gates) == {
        "contested": False, "needs_review": True}


def test_resolved_pair_replay_does_not_reopen_or_requarantine_contract(prompt, lifecycle):
    eligibility, resolution = lifecycle
    detection = prompt_section(prompt, "### Contradiction Detection")
    write = re.findall(r"```cypher\n(.*?)\n```", detection, re.S)[1]
    creation, updates = write.split("WITH DISTINCT a, b, c", 1)
    assert "ON CREATE SET c.detected = datetime(), c.resolved = false" in creation
    assert "ON MATCH" not in creation
    assert "c.resolved" not in updates
    for query in (updates, block(resolution, "cypher")):
        assert "ELSE coalesce(e.needs_review, true) END" in query
    query = block(resolution, "cypher")
    guarded = re.search(r"FOREACH \(_ IN CASE WHEN (.*?) END \|\n(.*?)\)\nWITH",
                        query, re.S)
    assert "coalesce(c.resolved, false) = false THEN [1] ELSE []" in guarded[1]
    assert "a.needs_review = true, b.needs_review = true" in guarded[2]
    # Re-running the real helper over unchanged resolved history is stable;
    # a new pair or a legacy unresolved edge still quarantines it.
    history = [{"resolved": True, "resolution": "trusted decision"}]
    before = deepcopy(history)
    for _ in range(2):
        assert eligibility(history, ["a", "b"], **verified_gates()) == {
            "contested": False, "needs_review": False}
    assert history == before
    for new in ({"resolved": False}, {}):
        assert eligibility(history + [new], ["a", "b"], **verified_gates()) == {
            "contested": True, "needs_review": True}


def test_resolution_preserves_evidence_and_requires_trusted_metadata_contract(lifecycle):
    _, text = lifecycle
    query = block(text, "cypher")
    assert "$trusted_resolution = true" in query
    for field in ("resolved_by", "resolution"):
        assert f"trim(${field}) <> ''" in query
    assert "c.resolved_at = datetime()" in query
    # No original claim/source/detection property may be changed or removed.
    assigned = set(re.findall(r"c\.(\w+)\s*=", query.split("FOREACH", 1)[1]))
    assert assigned == {"resolved", "resolved_by", "resolved_at", "resolution",
                        "left_decision", "right_decision"}
    for side in ("left", "right"):
        assert f"${side}_decision IN ['accepted', 'rejected']" in query
        assert f"{side}.disposition = 'rejected'" in query
        assert f"OR ${side}_decision = 'rejected' THEN 'rejected' ELSE 'pending'" in query
    assert not re.search(r"\b(?:DELETE|REMOVE|MERGE)\b", query)
    assert "application authenticates/authorizes" in text


def test_all_writes_derive_contested_from_all_incident_unresolved_edges(prompt, lifecycle):
    _, resolution = lifecycle
    detection = prompt_section(prompt, "### Contradiction Detection")
    queries = re.findall(r"```cypher\n(.*?)\n```", detection, re.S)[1:]
    queries += re.findall(r"```cypher\n(.*?)\n```", resolution, re.S)[:2]
    assert len(queries) == 3
    for query in queries:
        assert "SET e.contested = EXISTS {" in query
        assert "MATCH (e)-[pending:CONTRADICTS]-()" in query
        assert "WHERE coalesce(pending.resolved, false) = false" in query
    persistence = queries[-1]
    assert "SET e.needs_review = NOT (" in persistence
    assert "NOT e.contested" in persistence
    for gate in verified_gates():
        assert f"coalesce(${gate}, false)" in persistence
    assert "coalesce($corroborating_source_count, 0) >= 2" in persistence
    for obsolete in ("wherever a `(:CONTRADICTS)` edge exists",
                     "iff a `(:CONTRADICTS)` edge exists"):
        assert obsolete not in prompt


def test_all_query_paths_keep_review_material_out_of_normal_answers(prompt):
    query = prompt_section(prompt, "## 🔎 Query & Retrieval")
    for predicate in ("source_count >= 2", "needs_review = false", "contested = false"):
        assert predicate in query
    assert "every entity and path node" in query
    fallback = prompt_section(prompt, "### Fallback Strategy")
    assert "List only eligible entity matches" in fallback
    assert "Exclude from normal answers" in fallback
    for text in (fallback, prompt_section(prompt, "### Query — Full Pipeline"),
                 prompt.split("- **Vector index on source nodes**:", 1)[1].split("\n", 1)[0]):
        assert "only eligible entities" in text
        assert "explicitly requested review mode" in text
        assert "unverified evidence" in text
    # Scan the entire source, including advanced examples, for the old bypasses.
    assert not re.search(r"(?:No match[^\n]*|fallback[^\n]*)→ scan", prompt, re.I)
    assert "then promote hits into the graph on demand" not in prompt
    assert "In explicitly requested review mode only:" in prompt


def test_resolve_verify_retrieve_claim_lifecycle(prompt):
    # Execute the prompt's decisions; model path filtering below, NOT live Neo4j.
    resolution = prompt_section(prompt, "### Conflict Resolution & Eligibility")
    logic = {}
    exec(block(resolution, "python"), logic)
    conflict = {"resolved": False, "left_source": "original-a",
                "left_claim": "Required", "right_source": "original-b",
                "right_claim": "Forbidden", "detected": "original-time"}
    left = {"claim": "Required", "source_sha": "original-a", "disposition": "pending"}
    right = {"claim": "Forbidden", "source_sha": "original-b", "disposition": "pending"}
    original = deepcopy((conflict, left, right))
    review = dict(trusted=True, reviewer="reviewer", rationale="Evidence checked",
                  left_decision="accepted", right_decision="rejected")
    conflict, left, right = logic["resolve_claims"](conflict, left, right, **review)
    assert conflict["left_decision"] == "accepted"
    assert conflict["right_decision"] == "rejected"
    assert left["disposition"] == "pending"  # Resolution alone is not verification.
    assert right["disposition"] == "rejected"
    for current, evidence in zip((conflict, left, right), original):
        for key, value in evidence.items():
            if key not in ("resolved", "disposition"):
                assert current[key] == value

    sources = ["independent-a", "independent-b"]
    entity = {"source_count": 2, **logic["eligibility"]([conflict], sources,
                                                       **verified_gates())}
    assert entity == {"source_count": 2, "contested": False, "needs_review": False}
    assert left["disposition"] == "pending"  # Eligible endpoints do not accept it.
    verify = dict(trusted_accept=True, verified_by="verifier", **verified_gates())
    for claim, side in ((left, "left"), (right, "right")):
        claim["disposition"] = logic["claim_disposition"](
            claim, [(conflict["resolved"], conflict[f"{side}_decision"])],
            sources, **verify)
    assert left["disposition"] == "accepted"
    assert right["disposition"] == "rejected"

    retrieval = block(prompt_section(prompt, "### Subgraph Retrieval"), "cypher")
    assert "[:RELATES*1..2]" in retrieval
    assert "all(r IN relationships(path) WHERE r.disposition = 'accepted')" in retrieval
    assert "all(n IN nodes(path) WHERE n:Entity AND n.source_count >= 2" in retrieval
    assert "AND n.needs_review = false AND n.contested = false)" in retrieval
    assert all(kind not in retrieval for kind in ("CONTRADICTS", "SUPPORTS", "SUPERSEDED_BY"))

    # Model these exact all-node/all-edge predicates, including second-hop edges.
    def normal_path(nodes, edges):
        return (all(n["source_count"] >= 2 and n["needs_review"] is False
                    and n["contested"] is False for n in nodes)
                and all(kind == "RELATES" and r.get("disposition") == "accepted"
                        for kind, r in edges))

    accepted = ("RELATES", left)
    assert normal_path([entity, entity], [accepted])
    for excluded in (("RELATES", right), ("RELATES", {"disposition": "pending"}),
                     ("RELATES", {}), ("CONTRADICTS", conflict),
                     ("SUPPORTS", {"disposition": "accepted"})):
        assert not normal_path([entity] * 3, [accepted, excluded])
    assert not normal_path([entity, {**entity, "needs_review": True}, entity],
                           [accepted, accepted])

    # Replay of a resolved pair cannot change either decision, even with opposite input.
    before = deepcopy((conflict, left, right))
    assert logic["resolve_claims"](conflict, left, right,
                                  **{**review, "left_decision": "rejected",
                                     "right_decision": "accepted"}) == before
    # A later resolution supporting an already rejected claim cannot resurrect it.
    _, _, retained = logic["resolve_claims"]({"resolved": False}, left, right,
                                            **{**review, "right_decision": "accepted"})
    assert retained["disposition"] == "rejected"
    ingestion = block(prompt_section(prompt, "### MERGE Ingestion"), "python")
    claim_merge = ingestion.split("MERGE (a)-[rel:RELATES", 1)[1]
    assert "ON MATCH" not in claim_merge
    assert claim_merge.count("rel.disposition=") == 1
    assert "ON CREATE SET" in claim_merge.split("rel.disposition='pending'", 1)[0]


@pytest.mark.parametrize("case", ("untrusted", "no-reviewer", "pending", "rejected",
                                  "unresolved", "legacy", "one-source", *verified_gates()))
@pytest.mark.parametrize("initial", ("pending", "accepted", None))
def test_claim_acceptance_requires_positive_claim_specific_verification(prompt, case, initial):
    text = prompt_section(prompt, "### Conflict Resolution & Eligibility")
    logic = {}
    exec(block(text, "python"), logic)
    claim, incidents, sources = {"disposition": initial}, [(True, "accepted")], ["a", "b"]
    gates = dict(trusted_accept=True, verified_by="verifier", **verified_gates())
    if case == "untrusted":
        gates["trusted_accept"] = False
    elif case == "no-reviewer":
        gates["verified_by"] = ""
    elif case in ("pending", "rejected", "legacy"):
        incidents = [(True, None if case == "legacy" else case)]
    elif case == "unresolved":
        incidents = [(False, "accepted")]
    elif case == "one-source":
        sources = ["a", "a"]
    else:
        gates[case] = False
    assert logic["claim_disposition"](claim, incidents, sources, **gates) == "pending"
    query = re.findall(r"```cypher\n(.*?)\n```", text, re.S)[-1]
    assert "coalesce(r.disposition, 'pending') <> 'rejected'" in query
    assert "$trusted_accept = true AND trim($verified_by) <> ''" in query
    assert "coalesce($corroborating_source_count, 0) >= 2" in query
    assert "SET r.disposition = CASE WHEN" in query
    assert "THEN 'accepted' ELSE 'pending' END" in query
    assert "SET r.verified_by = $verified_by, r.verified_at = datetime()" in query
    for gate in verified_gates():
        assert f"coalesce(${gate}, false)" in query
    for side in ("left", "right"):
        assert f"c.{side}_source = r.source_sha AND c.{side}_claim = r.claim" in query
        assert f"coalesce(c.{side}_decision, 'pending') <> 'accepted'" in query
    assert "AND NOT EXISTS" in query
    assert "coalesce(c.resolved, false) = false" in query
