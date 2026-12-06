"""DB × UI variants of the reviewed model, characteristics re-assigned per variant, ranked lowest cost first.

From the initial component model (as the review round left it: modes, the LLM's data stores and user interfaces),
code builds variants that differ in the two decisions that most change which characteristics a quantum must carry:

* Database: the stores as reviewed (DB-AS-REVIEWED), every shared store made splittable so each part can own its
  data behind a sync process (DB-OWN, S75), or one database for everything (DB-ONE, S73: one quantum).
* User interface: kept inside the backend components (UI-IN), split out as its own component that calls the
  backends synchronously (UI-SYNC) or through an asynchronous seam such as a BFF or events (UI-ASYNC). A split UI
  takes the Interaction capability allocations with it: those requirements are about the screen, not the backend.

Each variant is solved with the same cost function (best few partitions), then re-ranked with the characteristic
compatibility of each quantum: two characteristics that the grouping brings together (from different components) and
that support each other (+1 on the relation scale) lower the cost by 1, a conflicting pair (−1) raises it by 1,
unrelated pairs (0) add nothing; a pair one component already carries is inherent and costs nothing extra. A quantum should carry
3 driving characteristics (simplest) and at most 5 (S19-KEEP-SIMPLE). The lowest total is the best variant.
"""

from __future__ import annotations

from itertools import combinations

from .quantum_tradeoff import Architecture, Preferences, analyze, characteristic_sets, component_profiles

SIMPLE_CHARACTERISTICS, MAX_CHARACTERISTICS = 3, 5
UI_CHARACTERISTIC = "Interaction capability"
CANDIDATES_PER_VARIANT = 6

# ISO/IEC 25010:2023 pairs: +1 the two support each other, −1 they trade off. Unlisted pairs are 0.
# Common trade-offs in the quality-attribute literature (security checks and redundancy cost latency; abstraction for
# change costs speed; usability and openness widen the attack surface); dependability attributes reinforce each other.
RELATIONS: dict[frozenset[str], int] = {frozenset(pair): value for pair, value in {
    ("Performance efficiency", "Security"): -1, ("Performance efficiency", "Maintainability"): -1,
    ("Performance efficiency", "Flexibility"): -1, ("Performance efficiency", "Compatibility"): -1,
    ("Performance efficiency", "Reliability"): -1, ("Performance efficiency", "Safety"): -1,
    ("Security", "Interaction capability"): -1, ("Security", "Compatibility"): -1,
    ("Reliability", "Safety"): 1, ("Reliability", "Security"): 1, ("Safety", "Security"): 1,
    ("Maintainability", "Flexibility"): 1, ("Maintainability", "Reliability"): 1,
    ("Compatibility", "Flexibility"): 1, ("Functional suitability", "Interaction capability"): 1,
}.items()}

DB_VARIANTS = {"DB-AS-REVIEWED": "Kho như đã review", "DB-OWN": "Mỗi phần tự giữ dữ liệu (tách kho dùng chung)",
               "DB-ONE": "Một database chung"}
UI_VARIANTS = {"UI-IN": "UI nằm trong backend", "UI-SYNC": "Tách UI, gọi backend SYNC", "UI-ASYNC": "Tách UI, gọi qua ASYNC/BFF"}


def relation(left: str, right: str) -> int:
    return RELATIONS.get(frozenset((left, right)), 0)


def build_variant(architecture: Architecture, interfaces: list[dict], db: str, ui: str) -> tuple[Architecture, list[str]]:
    """The reviewed model with one DB choice and one UI choice applied. Returns it with notes on what was assumed."""
    data, notes = architecture.model_dump(mode="json"), []
    ids = [item["id"] for item in data["components"]]
    if db == "DB-OWN":
        for store in data["stores"]:
            store["policy"] = "SPLITTABLE"
            store["basis"] = (store["basis"] or "Biến thể DB-OWN") + " | tách được nhờ đồng bộ dữ liệu (S75)."
    elif db == "DB-ONE":
        data["stores"] = [{"id": "DB-ALL", "name": "Database chung", "members": ids, "policy": "KEEP_SHARED",
                           "basis": "Biến thể DB-ONE: mọi component dùng một database (S73)."}]
    if ui != "UI-IN":
        screens = [item for item in interfaces if item.get("component_ids")] or [
            {"id": "UI", "name": "Giao diện người dùng", "component_ids": ids}]
        if not interfaces:
            notes.append("Không có giao diện nào được review; giả định một UI gọi mọi component.")
        mode = "SYNC" if ui == "UI-SYNC" else "ASYNC"
        for screen in screens:
            key = f"UI_{screen['id']}"
            data["components"].append({"id": key, "name": screen["name"][:80]})
            data["interactions"] += [{"source": key, "target": target, "mode": mode,
                                      "basis": f"Biến thể {ui}: {screen['name']} gọi {target}."} for target in screen["component_ids"] if target in ids]
        moved = 0
        for requirement in data["requirements"]:
            for allocation in requirement["quality_allocations"]:
                if allocation["characteristic"] == UI_CHARACTERISTIC:
                    allocation["component_ids"] = [f"UI_{screens[0]['id']}"]
                    moved += 1
        if moved:
            notes.append(f"{moved} phân bổ {UI_CHARACTERISTIC} chuyển sang UI.")
    return Architecture.model_validate(data), notes


def quantum_characteristics(architecture: Architecture, groups) -> list[dict]:
    """Per quantum: its characteristics ranked (most requirements, then most components), pairs, and the cost."""
    profiles = component_profiles(architecture)
    sets = characteristic_sets(profiles)
    out = []
    for group in groups:
        support: dict[str, set[str]] = {}
        carriers: dict[str, set[str]] = {}
        for component in group:
            for label, sources in profiles[component].items():
                name = label.split(" · ")[0]
                support.setdefault(name, set()).update(sources or [label])
                carriers.setdefault(name, set()).add(component)
        names = sorted(support, key=lambda name: (-len(support[name]), -len(carriers[name]), name))
        # Only pairs the grouping brings together count: if one component already carries both, the pair is
        # inherent to that component and costs the same in every partition.
        pairs = [(a, b, relation(a, b)) for a, b in combinations(sorted(names), 2)
                 if relation(a, b) and not carriers[a] & carriers[b]]
        inherent = [f"{a} ↔ {b}" for a, b in combinations(sorted(names), 2) if relation(a, b) < 0 and carriers[a] & carriers[b]]
        conflicts, supports = sum(v < 0 for *_, v in pairs), sum(v > 0 for *_, v in pairs)
        over = max(0, len(names) - SIMPLE_CHARACTERISTICS)
        out.append({"components": list(group), "sets": len({sets[c] for c in group}),
                    "ranked": [{"name": name, "requirements": len(support[name]), "components": len(carriers[name]),
                                "role": "driving" if i < SIMPLE_CHARACTERISTICS else "secondary" if i < MAX_CHARACTERISTICS else "too_many"}
                               for i, name in enumerate(names)],
                    "conflicts": [f"{a} ↔ {b}" for a, b, v in pairs if v < 0], "supports": [f"{a} + {b}" for a, b, v in pairs if v > 0],
                    "inherent_conflicts": inherent,
                    "cost": conflicts - supports + over})
    return out


def rank_variants(architecture: Architecture, interfaces: list[dict], preferences: Preferences, ranking: str = "SYNC_FIRST",
                  time_limit_seconds: float = 3.0) -> list[dict]:
    """Every DB × UI variant, its best partition after the characteristic re-rank, lowest total first."""
    rows = []
    for db in DB_VARIANTS:
        for ui in UI_VARIANTS:
            variant, notes = build_variant(architecture, interfaces, db, ui)
            try:
                result = analyze(variant, preferences, ranking=ranking, time_limit_seconds=time_limit_seconds)
            except ValueError as exc:
                rows.append({"id": f"{db} · {ui}", "db": db, "ui": ui, "feasible": False, "notes": [*notes, str(exc)[:200]]})
                continue
            best = None
            for candidate in result.ranked[:CANDIDATES_PER_VARIANT]:
                quanta = quantum_characteristics(variant, candidate.groups)
                characteristic_cost = sum(item["cost"] for item in quanta)
                total = candidate.score(preferences) + preferences.characteristics * characteristic_cost
                if best is None or (total, len(candidate.groups)) < (best["total"], best["k"]):
                    best = {"total": total, "k": len(candidate.groups), "candidate": candidate, "quanta": quanta,
                            "characteristic_cost": characteristic_cost}
            if best is None:
                rows.append({"id": f"{db} · {ui}", "db": db, "ui": ui, "feasible": False, "notes": [*notes, "Không có cách chia thỏa ràng buộc cứng."]})
                continue
            raised = [f"Q{i + 1} mang {len(q['ranked'])} đặc tính (> {MAX_CHARACTERISTICS}, S19-KEEP-SIMPLE)."
                      for i, q in enumerate(best["quanta"]) if len(q["ranked"]) > MAX_CHARACTERISTICS]
            raised += [f"Q{i + 1}: xung đột {', '.join(q['conflicts'])}." for i, q in enumerate(best["quanta"]) if q["conflicts"]]
            candidate = best["candidate"]
            if candidate.sync:
                raised.insert(0, f"Cắt {candidate.sync} đơn vị lời gọi SYNC giữa các quantum (S69-DEFINITION): đổi sang ASYNC hoặc gom lại.")
            rows.append({"id": f"{db} · {ui}", "db": db, "ui": ui, "label": f"{DB_VARIANTS[db]} · {UI_VARIANTS[ui]}", "feasible": True,
                         "k": best["k"], "groups": [list(g) for g in candidate.groups], "solver_score": candidate.score(preferences),
                         "vector": list(candidate.vector), "characteristic_cost": best["characteristic_cost"], "total": best["total"],
                         "quanta": best["quanta"], "raised": raised, "notes": notes})
    feasible = sorted((row for row in rows if row["feasible"]), key=lambda row: (row["total"], row["k"], row["id"]))
    for rank, row in enumerate(feasible, 1):
        row["rank"] = rank
    return feasible + [row for row in rows if not row["feasible"]]
