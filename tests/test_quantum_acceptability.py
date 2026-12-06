from eqcr.quantum_acceptability import (
    UNACCEPTABLE_TAX, acceptability, acceptable_anchors, optimal_options, revise, table_rows,
)
from eqcr.quantum_example import ticket_example
from eqcr.quantum_tradeoff import Architecture, Preferences, analyze
from eqcr.studio_hybrid import combine
from eqcr.studio_quantum_llm import build_request


def edge(source, target, mode):
    return {"source": source, "target": target, "mode": mode}


def architecture(**extra) -> Architecture:
    """A–B SYNC (Security); C (Performance) ASYNC from B; D (Performance) ASYNC from C; F (none) UNKNOWN to C."""
    data = {
        "components": [{"id": "A", "name": "A", "characteristics": ["Security"]}, {"id": "B", "name": "B", "characteristics": ["Security"]},
                       {"id": "C", "name": "C", "characteristics": ["Performance"]}, {"id": "D", "name": "D", "characteristics": ["Performance"]},
                       {"id": "F", "name": "F"}],
        "interactions": [edge("A", "B", "SYNC"), edge("B", "C", "ASYNC"), edge("C", "D", "ASYNC"), edge("F", "C", "UNKNOWN")],
    }
    data.update(extra)
    return Architecture.model_validate(data)


def kinds(arch, groups):
    return [f"{v['kind']}{'!' if v['unacceptable'] else ''}:{v['subject']}" for v in acceptability(arch, groups, Preferences())["violations"]]


def test_one_quantum_for_differing_sets_of_separate_sync_clusters_is_unacceptable():
    arch = architecture()
    verdict = acceptability(arch, [["A", "B", "C", "D", "F"]], Preferences())
    assert verdict["acceptable"] is False and verdict["tax"] == UNACCEPTABLE_TAX
    assert kinds(arch, [["A", "B", "C", "D", "F"]]) == ["ASYNC_KEPT:E2", "ASYNC_KEPT:E3", "AVOIDABLE_MIX!:{Security} + {Performance}"]


def test_a_cut_sync_edge_is_unacceptable_and_a_cut_unknown_edge_is_taxed_as_sync():
    arch = architecture()
    assert kinds(arch, [["A"], ["B"], ["C", "D", "F"]]) == ["SYNC_CUT!:E1", "ASYNC_KEPT:E3"]
    verdict = acceptability(arch, [["A", "B"], ["C", "D"], ["F"]], Preferences())
    assert (verdict["acceptable"], verdict["tax"]) == (True, Preferences().sync)
    assert verdict["taxed_score"] == verdict["tax"] + Preferences().async_seam


def test_a_mix_forced_by_sync_is_a_note_not_a_rejection():
    arch = architecture(interactions=[edge("A", "B", "SYNC"), edge("B", "C", "ASYNC"), edge("C", "D", "ASYNC"),
                                      edge("F", "C", "UNKNOWN"), edge("A", "C", "SYNC")])
    verdict = acceptability(arch, [["A", "B", "C"], ["D"], ["F"]], Preferences())
    assert verdict["acceptable"] is True
    assert [v["kind"] for v in verdict["violations"]] == ["UNKNOWN_CUT", "FORCED_MIX"]


def test_anchors_are_the_sync_clusters_and_one_quantum_per_characteristic_set():
    assert acceptable_anchors(architecture()) == [(("A", "B"), ("C",), ("D",), ("F",)), (("A", "B"), ("C", "D", "F"))]


def test_revised_options_offer_only_acceptable_partitions_and_list_the_rejected_llm_one():
    arch = architecture()
    solver = analyze(arch, Preferences(), ranking="SYNC_FIRST")
    llm_one = next(c for c in solver.feasible if len(c.groups) == 1)
    origins = {c.id: {"origin": "SOLVER", "llm_ids": []} for c in solver.feasible}
    origins[llm_one.id] = {"origin": "BOTH", "llm_ids": ["L1"], "rationale": "all in one"}
    revised = revise(arch, solver.feasible, solver.ranked, origins, Preferences(), "SYNC_FIRST")
    found = optimal_options(revised, Preferences(), {}, origins)
    assert found["top"] and all(row["acceptability"]["acceptable"] for row in found["top"])
    assert found["top"][0]["pareto"] is True
    assert found["top"][0]["groups"] == [["A", "B"], ["C", "F"], ["D"]]
    assert [row["id"] for row in found["rejected"]] == [llm_one.id]
    assert found["acceptance"]["acceptable"] < found["acceptance"]["candidates"]
    assert any(row["Pareto"] == "bị loại" for row in table_rows(revised, Preferences(), {}, origins))


def test_when_nothing_is_acceptable_every_candidate_is_still_ranked():
    arch = architecture(keep_apart=[{"left": "A", "right": "B", "basis": "audit"}])
    solver = analyze(arch, Preferences(), ranking="SYNC_FIRST")
    revised = revise(arch, solver.feasible, solver.ranked, {}, Preferences(), "SYNC_FIRST")
    assert revised.acceptable_count == 0 and revised.rejected == ()
    assert revised.ordered[0][1]["acceptable"] is False


def test_the_ticket_example_leader_stays_and_combine_still_agrees():
    arch = ticket_example()
    solver = analyze(arch, Preferences(), ranking="SYNC_FIRST")
    result = combine(arch, Preferences(), "SYNC_FIRST", solver, None)
    revised = revise(arch, result.analysis.feasible, result.analysis.ranked, result.origins, Preferences(), "SYNC_FIRST")
    assert revised.leader.groups == (("LOGIN", "PROFILE", "CREATE"), ("ROUTE", "COMPLETE"), ("REPORT",))
    assert revised.ordered[0][1]["acceptable"] is True


def test_the_partition_request_carries_the_sync_clusters_and_the_acceptable_baseline():
    import json
    request = build_request(architecture(), Preferences(), "SYNC_FIRST", "m")
    content = json.loads(request["messages"][1]["content"])["acceptability"]
    assert [(c["id"], c["component_ids"], c["characteristic_sets"]) for c in content["sync_clusters"]] == [
        ("S1", ["A", "B"], ["Security"]), ("S2", ["C"], ["Performance"]), ("S3", ["D"], ["Performance"]), ("S4", ["F"], [])]
    assert content["acceptable_baseline_groups"] == [["A", "B"], ["C", "D", "F"]]
    assert "REJECTS two kinds of partition" in request["messages"][0]["content"]
