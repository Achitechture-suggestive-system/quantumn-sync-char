"""Revised Pareto: which partitions are unacceptable, what is taxed, and the options that remain.

Port of DACN_new `src/steps/11-quantum/costs.ts` (`acceptability`) and `solver.ts` (`optimalOptions`).
A SYNC cluster is a set of components joined by SYNC edges, local transactions or KEEP_SHARED stores.

- UNACCEPTABLE: a SYNC edge across quanta (SYNC_CUT, against S69-DEFINITION), or one quantum joining SYNC
  clusters whose characteristic sets differ (AVOIDABLE_MIX, against S69-DIFFERING; keeping each SYNC cluster
  whole and apart never cuts SYNC, so that mix is always avoidable). Each unit costs UNACCEPTABLE_TAX.
- Taxed but acceptable: an UNKNOWN edge across quanta (UNKNOWN_CUT), weight × SYNC weight, as if it were SYNC.
- Notes, already in the score: FORCED_MIX (SYNC itself joins different sets) and ASYNC_KEPT (an ASYNC seam
  between two SYNC clusters kept inside one quantum).

A component without characteristics adds no set: it may join any quantum. `analyze`, `combine` and `options`
stay unchanged (DACN parity fixtures); the revised order is computed here on top of their pool.
"""

from __future__ import annotations

from dataclasses import dataclass

from .quantum_tradeoff import (
    Architecture, Candidate, Preferences, _cost_drivers, characteristic_sets, component_profiles, dominance_vector,
    group_index, hard_constraints,
)

UNACCEPTABLE_TAX = 1000
AXIS_KEYS = ("sync_cross", "data_split", "async_shared", "characteristic_spread", "characteristic_mix")
KIND_LABELS = {"SYNC_CUT": "Cắt SYNC", "AVOIDABLE_MIX": "Trộn đặc tính tránh được", "UNKNOWN_CUT": "Cắt UNKNOWN (thuế như SYNC)",
               "FORCED_MIX": "Trộn do SYNC buộc", "ASYNC_KEPT": "Giữ ASYNC bên trong"}


def edge_id(index: int) -> str:
    return f"E{index + 1}"


def sync_clusters(architecture: Architecture) -> list[list[str]]:
    """SYNC clusters, members and clusters in component input order."""
    parent = {item.id: item.id for item in architecture.components}

    def root(item: str) -> str:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def join(a: str, b: str) -> None:
        parent[root(b)] = root(a)

    for edge in architecture.interactions:
        if edge.mode == "SYNC" or edge.local_transaction:
            join(edge.source, edge.target)
    for rule in hard_constraints(architecture):
        if rule.kind != "KEEP_APART":
            for other in rule.components[1:]:
                join(rule.components[0], other)
    groups: dict[str, list[str]] = {}
    for item in architecture.components:
        groups.setdefault(root(item.id), []).append(item.id)
    return list(groups.values())


def cluster_sets(members, sets: dict[str, tuple[str, ...]]) -> list[str]:
    """The non-empty characteristic sets the members carry, as sorted keys `"A, B"`."""
    return sorted({", ".join(sets[item]) for item in members if sets[item]})


def acceptability(architecture: Architecture, groups, preferences: Preferences, score: int | None = None) -> dict:
    """Verdict, tax and violations of one partition (groups of component ids)."""
    where = group_index(tuple(tuple(group) for group in groups))
    sets = characteristic_sets(component_profiles(architecture))
    clusters = sync_clusters(architecture)
    cluster_of = {item: index for index, cluster in enumerate(clusters) for item in cluster}
    out: list[dict] = []

    def add(kind: str, unacceptable: bool, subject: str, components, quanta, units: int, tax: int) -> None:
        out.append({"kind": kind, "unacceptable": unacceptable, "subject": subject, "components": list(components),
                    "quanta": list(quanta), "units": units, "tax": tax})

    for index, edge in enumerate(architecture.interactions):
        a, b = where[edge.source], where[edge.target]
        units = max(edge.weight, 1)
        pair = (edge.source, edge.target)
        if a != b and edge.mode == "SYNC":
            add("SYNC_CUT", True, edge_id(index), pair, (a, b), units, units * UNACCEPTABLE_TAX)
        if a != b and edge.mode == "UNKNOWN":
            add("UNKNOWN_CUT", False, edge_id(index), pair, (a, b), units, units * preferences.sync)
        if a == b and edge.mode == "ASYNC" and cluster_of[edge.source] != cluster_of[edge.target]:
            add("ASYNC_KEPT", False, edge_id(index), pair, (a,), 1, 0)
    for number, group in enumerate(groups, 1):
        keyed: dict[str, list[str]] = {}
        for ci in sorted({cluster_of[item] for item in group}):
            inside = [item for item in clusters[ci] if where[item] == number]
            found = cluster_sets(inside, sets)
            if len(found) > 1:
                add("FORCED_MIX", False, " + ".join(f"{{{s}}}" for s in found), inside, (number,), len(found) - 1, 0)
            if found:
                keyed.setdefault(" | ".join(found), []).extend(inside)
        if len(keyed) > 1:
            units = len(keyed) - 1
            add("AVOIDABLE_MIX", True, " + ".join(f"{{{k}}}" for k in keyed), [i for m in keyed.values() for i in m], (number,),
                units, units * UNACCEPTABLE_TAX)
    tax = sum(item["tax"] for item in out)
    if score is None:
        totals = [0] * 5
        for driver in _cost_drivers(architecture, component_profiles(architecture), where):
            totals[driver.axis] += driver.units
        score = sum(u * w for u, w in zip(totals, preferences.vector, strict=True))
    return {"acceptable": not any(item["unacceptable"] for item in out), "tax": tax, "taxed_score": score + tax, "violations": out}


def acceptable_anchors(architecture: Architecture) -> list[tuple[tuple[str, ...], ...]]:
    """Every SYNC cluster alone, and one quantum per characteristic set (a cluster without characteristics joins
    the group it shares most edge weight with). A merge that would break KEEP_APART is skipped."""
    rules = hard_constraints(architecture)
    apart = [rule.components for rule in rules if rule.kind == "KEEP_APART"]
    sets = characteristic_sets(component_profiles(architecture))
    clusters = sync_clusters(architecture)

    def can_join(a, b) -> bool:
        return not any((x in a and y in b) or (y in a and x in b) for x, y in apart)

    merged: list[tuple[str, list[str]]] = []
    loose: list[list[str]] = []
    for cluster in clusters:
        key = " | ".join(cluster_sets(cluster, sets))
        if not key:
            loose.append(cluster)
            continue
        into = next((members for k, members in merged if k == key and can_join(members, cluster)), None)
        if into is not None:
            into.extend(cluster)
        else:
            merged.append((key, list(cluster)))
    groups = [members for _, members in merged]
    for cluster in loose:
        inside = set(cluster)

        def weight_to(group) -> int:
            return sum(max(e.weight, 1) for e in architecture.interactions
                       if (e.source in inside and e.target in group) or (e.target in inside and e.source in group))

        best = max(((index, weight_to(g) if can_join(g, cluster) else 0) for index, g in enumerate(groups)),
                   key=lambda pair: pair[1], default=None)
        if best and best[1] > 0:
            groups[best[0]].extend(cluster)
        else:
            groups.append(list(cluster))
    order = {item.id: index for index, item in enumerate(architecture.components)}
    out = []
    for option in (clusters, groups):
        assignment = group_index(tuple(tuple(g) for g in option))
        if any(rule.violated_by(assignment) for rule in rules):
            continue
        out.append(tuple(sorted((tuple(sorted(g, key=order.__getitem__)) for g in option), key=lambda g: order[g[0]])))
    return out


def taxed_key(candidate: Candidate, verdict: dict, ranking: str) -> tuple:
    """Acceptable first, then the ranking's prefix with the weighted score replaced by score + tax."""
    tail = (verdict["taxed_score"], len(candidate.groups), candidate.id)
    head = 0 if verdict["acceptable"] else 1
    if ranking == "SYNC_FIRST":
        return (head, candidate.sync, candidate.async_seam, *tail)
    if ranking == "CHARACTERISTIC_FIRST":
        return (head, candidate.characteristic_spread, candidate.characteristic_mix, *tail)
    if ranking == "QUALITY_TARGETS" and candidate.goal_excess_bp is not None:
        return (head, max(candidate.goal_excess_bp), sum(candidate.goal_excess_bp), *tail)
    return (head, *tail)


@dataclass(frozen=True)
class Revised:
    ordered: tuple[tuple[Candidate, dict], ...]
    frontier_ids: frozenset[str]
    rejected: tuple[tuple[Candidate, dict], ...]
    acceptable_count: int
    candidate_count: int

    @property
    def leader(self) -> Candidate | None:
        return self.ordered[0][0] if self.ordered else None


def _key(groups) -> tuple:
    return tuple(sorted(tuple(sorted(group)) for group in groups))


def revise(architecture: Architecture, feasible, ranked, origins: dict, preferences: Preferences, ranking: str) -> Revised:
    """Revised frontier over acceptable candidates (dominance vector plus tax), ranked by `taxed_key`; the
    acceptable anchors join the pool. `rejected`: unacceptable candidates Studio's ranking or the LLM offered."""
    if not feasible:
        return Revised((), frozenset(), (), 0, 0)
    pool: dict[tuple, Candidate] = {}
    for candidate in feasible:
        pool.setdefault(_key(candidate.groups), candidate)
    profiles = component_profiles(architecture)
    for name, groups in zip(("X-SYNC", "X-CHAR"), acceptable_anchors(architecture)):
        if _key(groups) not in pool:
            totals = [0] * 5
            for driver in _cost_drivers(architecture, profiles, group_index(groups)):
                totals[driver.axis] += driver.units
            pool[_key(groups)] = Candidate(name, groups, *totals)
    rows = [(c, acceptability(architecture, c.groups, preferences, c.score(preferences))) for c in pool.values()]
    acceptable = [row for row in rows if row[1]["acceptable"]]
    scope = acceptable or rows
    has_goals = ranking == "QUALITY_TARGETS" and all(c.goal_excess_bp is not None for c, _ in scope)
    point = {c.id: (*(dominance_vector(c, ranking) if has_goals else c.vector), v["tax"]) for c, v in scope}
    unique = set(point.values())
    kept = {p for p in unique if not any(o != p and all(a <= b for a, b in zip(o, p, strict=True)) for o in unique)}
    on = frozenset(c.id for c, _ in scope if point[c.id] in kept)
    order = sorted(scope, key=lambda row: (row[0].id not in on, taxed_key(row[0], row[1], ranking)))
    by_id = {c.id: (c, v) for c, v in rows}
    offered = [c.id for c in ranked] + [i for i, o in origins.items() if o.get("origin") != "SOLVER"]
    rejected = tuple(by_id[i] for i in dict.fromkeys(offered) if i in by_id and not by_id[i][1]["acceptable"])[:3] if acceptable else ()
    return Revised(tuple(order), on, rejected, len(acceptable), len(rows))


def _row(rank: int, candidate: Candidate, verdict: dict, pareto: bool, preferences: Preferences, names: dict, origins: dict) -> dict:
    origin = origins.get(candidate.id, {"origin": "SOLVER"})
    return {
        "rank": rank, "id": str(candidate.id)[:80], "origin": origin["origin"], "pareto": pareto,
        "groups": [[str(c)[:80] for c in group] for group in candidate.groups][:60],
        "group_names": [[str(names.get(c, c))[:120] for c in group] for group in candidate.groups][:60],
        "score": candidate.score(preferences), "vector": dict(zip(AXIS_KEYS, candidate.vector, strict=True)),
        "rationale": (origin.get("rationale") or "")[:400] or None, "tradeoff": (origin.get("tradeoff") or "")[:400] or None,
        "acceptability": verdict,
    }


def optimal_options(revised: Revised, preferences: Preferences, names: dict, origins: dict, limit: int = 5) -> dict:
    """JSON-safe options for DACN: the revised top `limit`, the rejected ones, and the acceptable count."""
    return {
        "top": [_row(i, c, v, c.id in revised.frontier_ids, preferences, names, origins) for i, (c, v) in enumerate(revised.ordered[:limit], 1)],
        "rejected": [_row(i, c, v, False, preferences, names, origins) for i, (c, v) in enumerate(revised.rejected, 1)],
        "acceptance": {"acceptable": revised.acceptable_count, "candidates": revised.candidate_count},
    }


def verdict_text(verdict: dict) -> str:
    """One line for a table cell: verdict, tax and the violations that count."""
    head = ("Chấp nhận được" if verdict["acceptable"] else "Không chấp nhận") + (f" · thuế {verdict['tax']}" if verdict["tax"] else "")
    shown = [f"{KIND_LABELS[v['kind']]} {v['subject']}" for v in verdict["violations"] if v["unacceptable"] or v["tax"]]
    return "; ".join([head, *shown])


def table_rows(revised: Revised, preferences: Preferences, names: dict, origins: dict, limit: int = 8) -> list[dict]:
    """Studio table: the revised order, then the rejected ones, each with its verdict."""
    from .studio_hybrid import AXES  # imported here: studio_hybrid → studio_quantum_llm → this module

    label = {"SOLVER": "Bộ giải", "LLM": "LLM", "BOTH": "Bộ giải + LLM"}
    out = []
    for candidate, verdict in [*revised.ordered[:limit], *revised.rejected]:
        origin = origins.get(candidate.id, {"origin": "SOLVER"})
        out.append({
            "Phương án": candidate.id, "Nguồn": label[origin["origin"]],
            "Nhóm Quantum": " | ".join(", ".join(names.get(c, c) for c in group) for group in candidate.groups),
            "Điểm": candidate.score(preferences), "Điểm + thuế": verdict["taxed_score"],
            "Pareto": "✓" if candidate.id in revised.frontier_ids else ("bị loại" if not verdict["acceptable"] else "ngoài biên"),
            "Đánh giá": verdict_text(verdict),
            **dict(zip(AXES, candidate.vector, strict=True)),
            "LLM giải thích": (origin.get("rationale") or "")[:240],
        })
    return out
