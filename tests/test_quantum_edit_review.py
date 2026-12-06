"""LLM review of a hand-edited quantum grouping: code facts, checked suggestions, and when the edit is raised."""

import json

from eqcr import ollama
from eqcr.quantum_edit_review import change_facts, moved_components, review_edit
from eqcr.quantum_count import verify_partition
from eqcr.quantum_tradeoff import Architecture, Preferences


def chain(size, asyncs=()):
    ids = [f"C{i}" for i in range(1, size + 1)]
    return Architecture.model_validate({"components": [{"id": item, "name": f"Name {item}"} for item in ids], "interactions": [
        {"source": left, "target": right, "mode": "ASYNC" if index in asyncs else "SYNC"}
        for index, (left, right) in enumerate(zip(ids, ids[1:]))]})


def answer(**extra):
    body = {"recognized_change": "C3 tách ra quantum riêng.", "verdict": "reasonable",
            "tradeoff": {"gains": ["C3 triển khai độc lập"], "costs": ["thêm một quantum"]},
            "criteria": [{"rule_id": "S75-ASYNC-SPLIT", "assessment": "Cạnh E2 là ASYNC.", "evidence_ids": ["E2"]}],
            "suggestions": [], "next_step": "proceed_to_handoff", "rationale": "Hợp lý.", **extra}
    calls = []

    def request(path, payload, timeout):
        calls.append(payload)
        return {"done": True, "done_reason": "stop", "message": {"content": json.dumps(body)}, "prompt_eval_count": 900, "eval_count": 120}
    return request, calls


def test_code_names_what_moved_and_what_is_now_cut():
    assert moved_components([["C1", "C2", "C3"]], [["C1", "C2"], ["C3"]]) == ["C3"]
    assert moved_components([["C1", "C2"], ["C3"]], [["C1"], ["C3", "C2"]]) == ["C2"]
    architecture = chain(3)
    edited = [["C1", "C2"], ["C3"]]
    facts = change_facts(architecture, [["C1", "C2", "C3"]], edited, verify_partition(architecture, edited, Preferences()), [])
    assert [m["component"] for m in facts["moved"]] == ["C3"]
    assert facts["dependencies_now_cut"] == [{"id": "E2", "from": "C2", "to": "C3", "mode": "SYNC"}]
    assert facts["k_before"] == 1 and facts["k_after"] == 2


def test_a_sound_edit_along_an_async_seam_may_proceed_to_the_next_handoff():
    request, calls = answer()
    review = review_edit(chain(3, asyncs={1}), [["C1", "C2", "C3"]], [["C1", "C2"], ["C3"]], Preferences(), request=request)
    assert review["decision"] == "OK_TO_PROCEED" and review["flags"] == [] and review["concerns"] == []
    assert review["tradeoff"]["gains"] == ["C3 triển khai độc lập"]
    # The LLM reads what code computed, not a recomputation of its own.
    sent = json.loads(calls[0]["messages"][1]["content"])
    assert sent["change_computed_by_code"]["moved"][0]["component"] == "C3"


def test_an_edit_that_cuts_a_sync_call_is_raised_when_the_llm_calls_it_fine():
    request, _ = answer()
    review = review_edit(chain(3), [["C1", "C2", "C3"]], [["C1", "C2"], ["C3"]], Preferences(), request=request)
    assert review["decision"] == "RAISED"
    assert any(flag.startswith("LLM-OVERLOOKED") for flag in review["flags"])
    assert any(flag.startswith("LLM-PROCEED-WITH-SYNC-CUT") for flag in review["flags"])


def test_suggestions_are_rerun_through_the_guard_and_bad_ones_dropped():
    request, _ = answer(verdict="questionable", next_step="revise_grouping", suggestions=[
        {"component_id": "C3", "to_quantum": 1, "reason": "Giữ C3 cùng C2 vì E2 là SYNC."},
        {"component_id": "C1", "to_quantum": 1, "reason": "Đã ở đó."}])
    review = review_edit(chain(3), [["C1", "C2", "C3"]], [["C1", "C2"], ["C3"]], Preferences(), request=request)
    assert review["decision"] == "REVISE_SUGGESTED"
    assert len(review["suggestions"]) == 1  # moving C1 to where it is is not a suggestion
    first = review["suggestions"][0]
    assert first["groups"] == [["C1", "C2", "C3"]] and first["status"] == "PASSED" and first["score_delta"] <= 0


def test_an_llm_failure_still_returns_code_concerns():
    def broken(path, payload, timeout):
        raise ollama.OllamaError("down")
    review = review_edit(chain(3), [["C1", "C2", "C3"]], [["C1", "C2"], ["C3"]], Preferences(), request=broken)
    assert review["decision"] == "RAISED" and "down" in review["error"]
    assert any("SYNC" in line for line in review["concerns"])
