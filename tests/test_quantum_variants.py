"""DB × UI variants: build, characteristic re-assignment, pair conflicts from grouping, ranking lowest first."""

from eqcr.quantum_tradeoff import Architecture, Preferences
from eqcr.quantum_variants import build_variant, quantum_characteristics, rank_variants, relation


def model(allocate, shared=()):
    ids = [f"C{i}" for i in range(1, 5)]
    return Architecture.model_validate({
        "components": [{"id": item, "name": item} for item in ids],
        "interactions": [{"source": "C1", "target": "C2", "mode": "SYNC"}, {"source": "C3", "target": "C4", "mode": "ASYNC"}],
        "stores": [{"id": "DB1", "name": "Shared", "members": list(shared), "policy": "KEEP_SHARED", "basis": "x"}] if shared else [],
        "requirements": [{"id": f"N{i}", "kind": "NFR", "text": name, "quality_allocations": [
            {"characteristic": name, "component_ids": comps, "source_quote": name}]} for i, (name, comps) in enumerate(allocate.items())]})


UI = [{"id": "UI1", "name": "Web", "component_ids": ["C1", "C2", "C3", "C4"], "mode": "SYNC"}]


def test_relation_scale_is_symmetric_and_neutral_by_default():
    assert relation("Security", "Performance efficiency") == relation("Performance efficiency", "Security") == -1
    assert relation("Reliability", "Safety") == 1 and relation("Compatibility", "Safety") == 0


def test_split_ui_takes_interaction_capability_and_db_variants_change_store_policy():
    base = model({"Interaction capability": ["C2"], "Security": ["C1"]}, shared=("C3", "C4"))
    split, notes = build_variant(base, UI, "DB-OWN", "UI-ASYNC")
    assert "UI_UI1" in {c.id for c in split.components} and all(e.mode == "ASYNC" for e in split.interactions if e.source == "UI_UI1")
    assert split.requirements[0].quality_allocations[0].component_ids == ["UI_UI1"] and any("chuyển sang UI" in n for n in notes)
    assert split.stores[0].policy == "SPLITTABLE"
    one, _ = build_variant(base, UI, "DB-ONE", "UI-IN")
    assert [s.members for s in one.stores] == [["C1", "C2", "C3", "C4"]]


def test_only_pairs_brought_together_by_grouping_count():
    base = model({"Performance efficiency": ["C1", "C3"], "Security": ["C2", "C3"], "Reliability": ["C4"]})
    [together] = quantum_characteristics(base, [("C1", "C2", "C3", "C4")])
    assert together["conflicts"] == ["Performance efficiency ↔ Reliability"]  # brought together from C1/C3 and C4
    assert together["inherent_conflicts"] == ["Performance efficiency ↔ Security"]
    assert together["supports"] == ["Reliability + Security"]            # brought together from C4 and C2/C3
    q1, q2 = quantum_characteristics(base, [("C1", "C2"), ("C3", "C4")])
    assert q1["conflicts"] == ["Performance efficiency ↔ Security"] and q1["cost"] == 1
    assert [item["name"] for item in together["ranked"]][:2] == ["Performance efficiency", "Security"]  # 2 components each


def test_variants_are_ranked_lowest_total_first_and_a_split_ui_removes_the_conflict():
    base = model({"Interaction capability": ["C2"], "Security": ["C1"]})
    rows = rank_variants(base, UI, Preferences())
    feasible = [row for row in rows if row["feasible"]]
    assert len(feasible) == 9 and [row["rank"] for row in feasible] == list(range(1, 10))
    assert [row["total"] for row in feasible] == sorted(row["total"] for row in feasible)
    inside = next(row for row in feasible if row["id"] == "DB-AS-REVIEWED · UI-IN")
    # C1-C2 are SYNC: keeping the UI inside, either the conflict stays in one quantum or the SYNC call is cut. Both are raised.
    assert any("Interaction capability ↔ Security" in line or "SYNC" in line for line in inside["raised"])
    assert feasible[0]["ui"] == "UI-ASYNC" and not any("xung đột" in line for line in feasible[0]["raised"])
