"""Characteristics first, SYNC second: how many quanta the characteristic sets need, and where SYNC prevents it.

Slide 69: a quantum is the scope of one set of architecture characteristics (S69-SCOPE); differing sets need
more than one quantum (S69-DIFFERING). So the count starts from the number of distinct characteristic sets the
components carry. Synchronous coupling (S69-DEFINITION) then decides whether that split is possible: components
joined by SYNC calls, a local transaction or a KEEP_SHARED store must share a quantum. When such a cluster joins
components with different sets, the split the characteristics ask for is impossible as the model stands. That is
a conflict to RAISE, not to settle silently: the reviewer either makes the joining calls ASYNC (S75-ASYNC-SPLIT)
or accepts one quantum that carries the union of the sets.
"""

from __future__ import annotations

from typing import Any


def _label(characteristics: list[str]) -> str:
    return ", ".join(characteristics) or "không có đặc tính"


def conflicts(architecture, clusters: list[list[str]], traits: dict[str, list[str]]) -> list[dict]:
    """SYNC clusters that join components with different characteristic sets, with the links that join them.

    `links` lists first the links whose two ends carry different sets (cutting them is the obvious move), then the
    other links inside the cluster (a component without characteristics can still chain two sets together)."""
    out = []
    for cluster in clusters:
        inside = set(cluster)
        sets: dict[tuple, list[str]] = {}
        for item in cluster:
            sets.setdefault(tuple(traits[item]), []).append(item)
        if len(sets) < 2:
            continue
        direct, other = [], []
        for index, edge in enumerate(architecture.interactions):
            if edge.source in inside and edge.target in inside and (edge.mode == "SYNC" or edge.local_transaction):
                link = f"E{index + 1}" + (" (giao dịch cục bộ)" if edge.local_transaction else "")
                (direct if traits[edge.source] != traits[edge.target] else other).append(link)
        for store in architecture.stores:
            if store.policy == "KEEP_SHARED" and len(store.members) > 1 and set(store.members) <= inside:
                link = f"{store.id} (kho dùng chung)"
                (direct if len({tuple(traits[m]) for m in store.members}) > 1 else other).append(link)
        out.append({"components": cluster, "sets": [{"characteristics": list(key), "components": members} for key, members in sets.items()],
                    "links": direct + other, "direct_links": len(direct)})
    return out


def conflict_messages(facts: dict) -> list[str]:
    """One raised line per conflict: which sets SYNC forces together, through which links, and the two ways out."""
    lines = []
    for row in facts["characteristic_conflicts"]:
        sets = "; ".join(f"{', '.join(item['components'])} ({_label(item['characteristics'])})" for item in row["sets"])
        links = ", ".join(row["links"][:8]) or "ràng buộc giữ chung"
        lines.append(f"Xung đột đặc tính ↔ SYNC: {sets} cần quantum riêng (S69-DIFFERING) nhưng bị gắn qua {links} nên phải chung "
                     f"một quantum (S69-DEFINITION). Muốn tách: đổi các liên kết đó sang ASYNC và tách dữ liệu (S75-ASYNC-SPLIT); "
                     f"nếu không, một quantum phải thỏa hợp các đặc tính.")
    return lines


def count_raises(k: int, guarded: int, facts: dict) -> list[str]:
    """Per proposed count: does it reach the number of characteristic sets, and if not, is SYNC the reason?"""
    needed, reachable = facts["quanta_needed_by_characteristics"], facts["quanta_reachable_by_characteristics"]
    raised = []
    if k < needed:
        raised.append(f"k={k} < {needed} bộ đặc tính cần thỏa (S69-DIFFERING): ít nhất một quantum phải mang hai bộ đặc tính.")
    if guarded < k and guarded < needed:
        raised.append(f"Guard hạ k={k} xuống {guarded} vì SYNC, dưới {needed} bộ đặc tính: SYNC đang chặn việc tách theo đặc tính.")
    elif k >= needed > reachable:
        raised.append(f"k={k} đủ số bộ đặc tính nhưng SYNC chỉ cho tách các bộ đó thành {reachable} nhóm; quantum vẫn trộn đặc tính.")
    return raised


def check_analysis(analysis: Any, facts: dict, known: set[str]) -> tuple[dict | None, list[str]]:
    """Compare the LLM's own characteristics-first reading with the code's facts. Disagreement is raised."""
    if not isinstance(analysis, dict):
        return None, ["LLM không trả characteristic_analysis: không biết nó có xét bộ đặc tính trước SYNC hay không."]
    needed, blocked = facts["quanta_needed_by_characteristics"], bool(facts["characteristic_conflicts"])
    sets = analysis.get("characteristic_sets_needed")
    says = analysis.get("sync_blocks_split")
    kept = {"characteristic_sets_needed": sets if isinstance(sets, int) and not isinstance(sets, bool) else None,
            "sync_blocks_split": says if isinstance(says, bool) else None,
            "explanation": str(analysis.get("explanation", ""))[:400],
            "evidence_ids": [v for v in analysis.get("evidence_ids") or [] if isinstance(v, str) and v in known][:8]}
    raised = []
    if kept["characteristic_sets_needed"] != needed:
        raised.append(f"LLM đếm {kept['characteristic_sets_needed']} bộ đặc tính cần thỏa, code đếm {needed} "
                      "(components_by_characteristic_set).")
    if kept["sync_blocks_split"] is not None and kept["sync_blocks_split"] != blocked:
        raised.append("LLM bỏ sót xung đột: SYNC đang gắn các component khác bộ đặc tính." if blocked
                      else "LLM nói SYNC chặn việc tách theo đặc tính, nhưng không cụm SYNC nào trộn hai bộ đặc tính.")
    return kept, raised
