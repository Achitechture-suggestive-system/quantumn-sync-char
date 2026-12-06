"""Quantum count (Chapter 4): signals, LLM proposals + guard, three options, reviewer edit + re-verification."""

import json
from pathlib import Path

import pytest

from eqcr.dacn_handoff import parse_dacn_handoff
from eqcr.quantum_count import (CountError, best_with_count, build_request, confirm_selection, decide_count,
                                recheck_selection, reconcile, signals, three_options, validate, verify_partition)
from eqcr.quantum_tradeoff import Architecture, Preferences, analyze

FIXTURE = Path(__file__).parent / "fixtures" / "dacn_clinic_handoff.json"
FACTS = {"max_quanta_without_cutting_sync": 3, "max_quanta_if_unknown_edges_are_sync": 3, "min_quanta": 1}


def clinic(asyncs=()):
    """The clinic package as a reviewed round leaves it: every dependency SYNC except `asyncs`, one NFR allocated."""
    architecture, _ = parse_dacn_handoff(FIXTURE.read_bytes())
    data = architecture.model_dump(mode="json")
    for index, edge in enumerate(data["interactions"]):
        edge["mode"] = "ASYNC" if f"E{index + 1}" in asyncs else "SYNC"
    ids = [item["id"] for item in data["components"]]
    for requirement in data["requirements"]:
        if requirement["kind"] == "NFR":
            requirement["quality_allocations"] = [{"characteristic": "Performance efficiency", "component_ids": ids[:1],
                                                   "source_quote": requirement["text"]}]
            break
    return Architecture.model_validate(data)


def chain(size, asyncs=(), unknown=()):
    ids = [f"C{i}" for i in range(1, size + 1)]
    return Architecture.model_validate({"components": [{"id": item, "name": item} for item in ids], "interactions": [
        {"source": left, "target": right, "mode": "ASYNC" if index in asyncs else "UNKNOWN" if index in unknown else "SYNC"}
        for index, (left, right) in enumerate(zip(ids, ids[1:]))]})


def proposal(k, rule="S69-DEFINITION", ids=("E1",), why="x"):
    return {"quantum_count": k, "rationale": why, "criteria": [{"rule_id": rule, "assessment": "a", "evidence_ids": list(ids)},
                                                               {"rule_id": "S40-GRANULARITY", "assessment": "b", "evidence_ids": []}]}


def test_signals_count_sync_clusters_and_characteristic_sets():
    facts = signals(chain(5, asyncs={1, 3}))
    assert facts["max_quanta_without_cutting_sync"] == 3 and facts["min_quanta"] == 1
    assert facts["sync_clusters"] == [["C1", "C2"], ["C3", "C4"], ["C5"]]
    facts = signals(clinic())
    assert facts["max_quanta_without_cutting_sync"] == 1 and facts["distinct_component_characteristic_sets"] == 2


def test_request_asks_for_several_counts_and_limits_ids_by_schema():
    architecture = clinic()
    request = build_request(architecture)
    items = request["format"]["properties"]["proposals"]
    assert items["minItems"] == 2 and items["maxItems"] == 4
    assert items["items"]["properties"]["quantum_count"]["maximum"] == len(architecture.components)
    criterion = items["items"]["properties"]["criteria"]["items"]["properties"]
    assert "S69-DEFINITION" in criterion["rule_id"]["enum"] and "E1" in criterion["evidence_ids"]["items"]["enum"]
    assert "independently deployable" in request["messages"][1]["content"]


def test_validate_guards_each_proposal_and_drops_bad_ones():
    architecture = clinic()
    rid = architecture.requirements[0].id
    decision, issues = validate(architecture, {"proposals": [
        {"quantum_count": 2, "rationale": "x", "criteria": [
            {"rule_id": "S73-SHARED-DB", "assessment": "Tất cả dùng chung một database.", "evidence_ids": [rid, "R99"]},
            {"rule_id": "NOT-A-RULE", "assessment": "y", "evidence_ids": []}]},
        proposal(1), proposal(1), proposal(99)]})
    assert [row["llm_count"] for row in decision["proposals"]] == [2, 1]
    first = decision["proposals"][0]
    assert first["guarded_count"] == 1 and "S69-DEFINITION" in first["guard_reason"]
    assert first["criteria"][0]["evidence_ids"] == [rid]
    assert any("kho dữ liệu" in item for item in first["checks"])   # claimed a database the package lacks
    assert any("R99" in item for item in issues) and any("trùng" in item for item in issues) and any("99" in item for item in issues)
    with pytest.raises(CountError):
        validate(architecture, {"proposals": [proposal(99)]})


def test_reconcile_caps_counts_that_cut_sync_or_unknown_edges():
    assert reconcile(5, {**FACTS, "max_quanta_without_cutting_sync": 2})[0] == 2
    assert reconcile(3, {**FACTS, "max_quanta_if_unknown_edges_are_sync": 2})[0] == 2
    assert reconcile(1, {**FACTS, "min_quanta": 2})[0] == 2
    assert reconcile(2, FACTS)[0] == 2


def test_best_with_count_matches_exhaustive_search_for_each_k():
    architecture, prefs = clinic(asyncs={"E1"}), Preferences()
    feasible = analyze(architecture, prefs, ranking="SYNC_FIRST").feasible
    for k in range(1, len(architecture.components) + 1):
        best, status = best_with_count(architecture, k, prefs)
        assert status == "EXHAUSTIVE_OPTIMAL" and len(best.groups) == k
        same_k = [item for item in feasible if len(item.groups) == k]
        assert (best.sync, best.async_seam) == min((item.sync, item.async_seam) for item in same_k)


def test_cpsat_path_respects_the_requested_count():
    architecture = chain(10, asyncs={4})
    best, status = best_with_count(architecture, 2, Preferences())
    assert status.startswith("CPSAT") and len(best.groups) == 2 and best.sync == 0   # cut only at the ASYNC seam
    best, _ = best_with_count(architecture, 3, Preferences())
    assert len(best.groups) == 3 and best.sync == 1


def test_code_keeps_three_options_with_an_llm_count_among_them():
    architecture = chain(6, asyncs={1, 3})            # SYNC clusters: C1-2 | C3-4 | C5-6
    record, _ = validate(architecture, {"proposals": [proposal(5), proposal(2)]})
    options = three_options(architecture, record, Preferences(), {}, leader_count=1)
    assert [row["option"] for row in options] == ["A", "B", "C"] and len({row["k"] for row in options}) == 3
    assert options[0]["score"] <= options[1]["score"] <= options[2]["score"] or any("LLM" in s for s in options[2]["sources"])
    assert any(any(source.startswith("LLM") for source in row["sources"]) for row in options)
    assert any("guard k=3" in source for row in options for source in row["sources"])   # LLM's 5 capped to 3 clusters
    assert options[0]["tradeoff"].startswith("Rẻ nhất") and options[1]["tradeoff"].startswith(("So với A", "Cùng chi phí"))
    json.dumps(options)


def test_three_options_still_offered_when_the_guard_collapses_every_count():
    architecture = chain(4)                              # all SYNC: one cluster, every LLM count is capped to 1
    record, _ = validate(architecture, {"proposals": [proposal(3), proposal(2)]})
    assert {row["guarded_count"] for row in record["proposals"]} == {1}
    options = three_options(architecture, record, Preferences(), {}, leader_count=1)
    assert [row["option"] for row in options] == ["A", "B", "C"] and options[0]["k"] == 1 and options[0]["guard_ok"]
    assert not options[1]["guard_ok"] and not options[2]["guard_ok"]
    assert all("Không qua guard" in row["tradeoff"] for row in options[1:])
    assert any("chưa qua guard" in source for row in options[1:] for source in row["sources"])


def test_guard_blocks_broken_edits_and_flags_cut_sync_edges():
    architecture = chain(4, asyncs={1})               # C1-C2 SYNC, C2-C3 ASYNC, C3-C4 SYNC
    record, _ = validate(architecture, {"proposals": [proposal(2), proposal(1)]})
    options = three_options(architecture, record, Preferences(), {})
    base = next(row for row in options if row["k"] == 2)
    assert base["groups"] == [["C1", "C2"], ["C3", "C4"]]
    ok = verify_partition(architecture, base["groups"], Preferences(), options, base["option"])
    assert ok["status"] == "PASSED" and not ok["modified"]
    edited = verify_partition(architecture, [["C1"], ["C2", "C3", "C4"]], Preferences(), options, base["option"])
    assert edited["status"] == "PASSED_WITH_WARNINGS" and edited["modified"] and any("E1" in item and "SYNC" in item for item in edited["warnings"])
    assert edited["delta_vs_base"]
    broken = verify_partition(architecture, [["C1", "C2"], ["C3"]], Preferences(), options, base["option"])
    assert broken["status"] == "BLOCKED" and any("C4" in item for item in broken["blocking"])


def test_confirmation_needs_a_fresh_passing_guard_and_is_rechecked_after_changes():
    architecture = chain(4, asyncs={1})
    groups = [["C1", "C2"], ["C3", "C4"]]
    guard = verify_partition(architecture, groups, Preferences())
    with pytest.raises(ValueError, match="guard lại"):
        confirm_selection(architecture, guard, [["C1"], ["C2", "C3", "C4"]], actor="Sang", rationale="r")   # edited after the guard
    with pytest.raises(ValueError):
        confirm_selection(architecture, guard, groups, actor="", rationale="r")
    blocked = verify_partition(architecture, [["C1", "C2"], ["C3"]], Preferences())
    with pytest.raises(ValueError, match="Guard chặn"):
        confirm_selection(architecture, blocked, [["C1", "C2"], ["C3"]], actor="Sang", rationale="r")
    selection = confirm_selection(architecture, guard, groups, actor="Sang", rationale="Tách ở chỗ ASYNC.")
    assert selection["provenance"] == "HUMAN_DECISION" and selection["guard_status"] == "PASSED"
    assert recheck_selection(architecture, selection, Preferences())["status"] == "CURRENT"
    # The reviewer comes back from a later round where E2 became SYNC: the old choice now cuts a SYNC call.
    changed = chain(4)
    again = recheck_selection(changed, selection, Preferences())
    assert again["status"] == "STALE" and again["guard"]["status"] == "PASSED_WITH_WARNINGS"
    assert any("E2" in item for item in again["guard"]["warnings"])


def test_decide_count_records_provenance_and_rejects_unfinished_answers():
    architecture = clinic()
    body = {"proposals": [proposal(1, "S69-SCOPE", ["C1"]), proposal(2)]}
    ok = lambda path, payload, timeout: {"done": True, "done_reason": "stop", "eval_count": 10, "message": {"content": json.dumps(body)}}
    record = decide_count(architecture, request=ok)
    assert record["provenance"] == "LLM_PROPOSAL" and len(record["proposals"]) == 2 and record["input_digest"] and record["prompt_chars"]
    cut = lambda path, payload, timeout: {"done": True, "done_reason": "length", "message": {"content": "{"}}
    with pytest.raises(CountError):
        decide_count(architecture, request=cut)


def traits(architecture, by_component):
    """Give components characteristics via an NFR allocation each (what step 6 records)."""
    data = architecture.model_dump(mode="json")
    data["requirements"] = [*data.get("requirements", []), *({"id": f"N{i}", "kind": "NFR", "text": name, "quality_allocations": [
        {"characteristic": name, "component_ids": comps, "source_quote": name}]} for i, (name, comps) in enumerate(by_component.items()))]
    return Architecture.model_validate(data)


def test_characteristics_set_the_count_first_and_sync_blocking_it_is_raised():
    architecture = traits(chain(3), {"Performance efficiency": ["C1"], "Security": ["C3"]})   # all SYNC: one cluster
    facts = signals(architecture)
    assert facts["quanta_needed_by_characteristics"] == 3 and facts["quanta_reachable_by_characteristics"] == 1
    [conflict] = facts["characteristic_conflicts"]
    assert conflict["components"] == ["C1", "C2", "C3"] and set(conflict["links"]) == {"E1", "E2"}
    answer = {"characteristic_analysis": {"characteristic_sets_needed": 3, "sync_blocks_split": False, "explanation": "x", "evidence_ids": ["E1"]},
              "proposals": [proposal(3), proposal(1)]}
    decision, _ = validate(architecture, answer)
    three, one = decision["proposals"]
    assert three["guarded_count"] == 1 and three["status"] == "RAISED" and any("SYNC đang chặn" in item for item in three["raised"])
    assert one["status"] == "RAISED" and any("< 3 bộ đặc tính" in item for item in one["raised"])
    assert any("Xung đột đặc tính ↔ SYNC" in item and "E1" in item for item in decision["raised"])
    assert any("bỏ sót xung đột" in item for item in decision["raised"])          # the LLM said SYNC does not block
    options = three_options(architecture, decision, Preferences(), {})
    assert any("3 bộ đặc tính" in source and "chưa qua guard" in source for row in options for source in row["sources"])


def test_no_raise_when_async_lets_each_quantum_keep_one_characteristic_set():
    architecture = traits(chain(3, asyncs=(0, 1)), {"Performance efficiency": ["C1"], "Security": ["C3"]})
    facts = signals(architecture)
    assert facts["characteristic_conflicts"] == [] and facts["quanta_reachable_by_characteristics"] == 3
    answer = {"characteristic_analysis": {"characteristic_sets_needed": 3, "sync_blocks_split": False, "explanation": "x", "evidence_ids": []},
              "proposals": [proposal(3), proposal(2)]}
    decision, _ = validate(architecture, answer)
    assert decision["raised"] == [] and decision["proposals"][0]["status"] == "OK" and decision["proposals"][1]["status"] == "RAISED"
    options = three_options(architecture, decision, Preferences(), {})
    assert any("Code: 3 bộ đặc tính cần thỏa" in source for row in options for source in row["sources"])


def test_request_asks_for_the_characteristics_first_analysis():
    request = build_request(clinic())
    schema = request["format"]
    assert schema["required"] == ["characteristic_analysis", "proposals"]
    assert "characteristics BEFORE coupling" in request["messages"][0]["content"]
