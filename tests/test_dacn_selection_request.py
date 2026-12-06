"""DACN stage 4.5 step 6: a grouping dragged on the DACN diagram → requests/<id>.json → Studio guard → selection."""

import json

from eqcr.dacn_bridge import read_selection_request
from eqcr.quantum_count import apply_request
from eqcr.quantum_tradeoff import Architecture, Preferences

HANDOFF = "clinic__run__rev2__abcd1234"


def chain(size, asyncs=()):
    ids = [f"C{i}" for i in range(1, size + 1)]
    return Architecture.model_validate({"components": [{"id": item, "name": item} for item in ids], "interactions": [
        {"source": left, "target": right, "mode": "ASYNC" if index in asyncs else "SYNC"}
        for index, (left, right) in enumerate(zip(ids, ids[1:]))]})


def request(**extra):
    return {"id": "req-1", "handoff_id": HANDOFF, "groups": [["C1", "C2"], ["C3"]], "base_option": "A",
            "actor": "Reviewer", "rationale": "C3 is called asynchronously.", "package_sha256": "f" * 64, **extra}


def write(tmp_path, body):
    folder = tmp_path / "requests"
    folder.mkdir(exist_ok=True)
    (folder / f"{HANDOFF}.json").write_text(json.dumps(body), encoding="utf-8")


def test_reads_a_well_formed_request_and_ignores_others(tmp_path):
    write(tmp_path, request())
    read = read_selection_request(HANDOFF, tmp_path)
    assert read["groups"] == [["C1", "C2"], ["C3"]] and read["base_option"] == "A" and read["actor"] == "Reviewer"
    write(tmp_path, request(handoff_id="other"))
    assert read_selection_request(HANDOFF, tmp_path) is None
    write(tmp_path, request(groups=[["C1", 3]]))
    assert read_selection_request(HANDOFF, tmp_path) is None
    assert read_selection_request("../x", tmp_path) is None


def test_a_passing_grouping_becomes_the_confirmed_selection():
    architecture = chain(3, asyncs={1})  # C2 → C3 is ASYNC, so it may be cut
    selection, outcome = apply_request(architecture, request(), Preferences())
    assert outcome["status"] == "PASSED" and outcome["k"] == 2
    assert selection["groups"] == [["C1", "C2"], ["C3"]] and selection["actor"] == "Reviewer" and selection["source"] == "DACN_DIAGRAM"


def test_cutting_a_sync_call_warns_but_is_recorded_and_a_broken_grouping_is_not():
    architecture = chain(3)
    selection, outcome = apply_request(architecture, request(), Preferences())
    assert outcome["status"] == "PASSED_WITH_WARNINGS" and selection is not None
    assert any("SYNC" in line for line in outcome["warnings"])
    selection, outcome = apply_request(architecture, request(groups=[["C1"], ["C3"], []]), Preferences())
    assert selection is None and outcome["status"] == "BLOCKED" and "C2" in outcome["blocking"][0]


def test_a_request_without_a_reason_is_not_recorded():
    selection, outcome = apply_request(chain(3, asyncs={1}), request(rationale=" "), Preferences())
    assert selection is None and outcome["status"] == "BLOCKED"
