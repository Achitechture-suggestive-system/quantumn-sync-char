"""Step 3b of the DACN review round: the user interfaces and data stores (DBs) the LLM proposed, with SYNC/ASYNC.

A data store becomes an Architecture store, so the solver and the quantum count see it: one that several components
read or write SYNC is KEEP_SHARED (they must share a quantum), otherwise SPLITTABLE (splitting it only costs). A user
interface does not constrain the grouping; it is recorded with the round so the reviewer and the receipt show which
quantum each screen calls, and how. Nothing is applied unless the reviewer ticks it.
"""

from __future__ import annotations

import streamlit as st

MODES = ["SYNC", "ASYNC"]
POLICIES = ["KEEP_SHARED", "SPLITTABLE"]


def default_policy(mode: str, components: list[str]) -> str:
    """Several components reading/writing one DB synchronously are one quantum (shared database coupling)."""
    return "KEEP_SHARED" if mode == "SYNC" and len(components) > 1 else "SPLITTABLE"


def _existing(architecture) -> list[dict]:
    return [{"id": s.id, "name": s.name, "component_ids": list(s.members), "mode": "SYNC" if s.policy == "KEEP_SHARED" else "ASYNC",
             "evidence_ids": [], "basis": "recorded", "rationale": s.basis} for s in architecture.stores]


def render_nodes(architecture, hints: dict, form_key: str, names: dict) -> dict:
    """Widgets inside the round form. Returns {"user_interfaces": [...], "data_stores": [...]} as the reviewer left them."""
    st.markdown("**3b · Giao diện người dùng & kho dữ liệu (LLM đề xuất)**")
    proposals = {"user_interfaces": hints.get("user_interfaces") or [], "data_stores": hints.get("data_stores") or _existing(architecture)}
    if not any(proposals.values()):
        st.caption("LLM chưa đề xuất giao diện hay kho dữ liệu nào.")
    out: dict[str, list] = {"user_interfaces": [], "data_stores": []}
    for field, label in (("user_interfaces", "Giao diện"), ("data_stores", "Kho dữ liệu")):
        for node in proposals[field]:
            key = f"{field}_{form_key}_{node['id']}"
            why = f"{'căn cứ ' + ', '.join(node['evidence_ids']) if node['evidence_ids'] else 'suy luận, không trích requirement'}: {node['rationale']}"
            cols = st.columns([2, 3, 2, 2, 1]) if field == "data_stores" else st.columns([2, 3, 2, 1])
            name = cols[0].text_input(f"{node['id']} · {label}", node["name"], max_chars=60, key=f"name_{key}", help=why)
            comps = cols[1].multiselect("Component gọi" if field == "user_interfaces" else "Component đọc/ghi", list(names),
                                        default=[c for c in node["component_ids"] if c in names], format_func=lambda c: f"{c} · {names[c]}",
                                        key=f"comp_{key}")
            mode = cols[2].radio("Mode", MODES, index=MODES.index(node["mode"]), horizontal=True, key=f"mode_{key}")
            policy = None
            if field == "data_stores":
                policy = cols[3].selectbox("Kho", POLICIES, index=POLICIES.index(default_policy(node["mode"], node["component_ids"])),
                                           key=f"policy_{key}", help="KEEP_SHARED: các component dùng chung kho phải cùng quantum.")
            apply = cols[-1].checkbox("Áp dụng", value=True, key=f"apply_{key}")
            out[field].append({"id": node["id"], "name": name.strip() or node["name"], "component_ids": comps, "mode": mode,
                               "policy": policy, "apply": apply, "llm": node})
    return out


def apply_nodes(data: dict, nodes: dict, round_no: int) -> tuple[dict, list[str]]:
    """Write the ticked data stores into the architecture dump (replacing earlier ones). Returns what the receipt
    carries to DACN for its diagram: the ticked UIs and stores, each with its components and SYNC/ASYNC."""
    errors, stores, summary = [], [], []
    for node in nodes["data_stores"]:
        if not node["apply"]:
            continue
        if not node["component_ids"]:
            errors.append(f"{node['id']}: kho dữ liệu cần ít nhất một component.")
            continue
        source = node["llm"]
        cited = f" căn cứ {', '.join(source['evidence_ids'])}" if source["evidence_ids"] else " suy luận"
        stores.append({"id": node["id"], "name": node["name"], "members": node["component_ids"], "policy": node["policy"],
                       "basis": f"Vòng {round_no}: {node['mode']} ·{cited} · {source['rationale']}"[:240]})
        summary.append({k: node[k] for k in ("id", "name", "component_ids", "mode", "policy")})
    data["stores"] = stores
    interfaces = [{k: node[k] for k in ("id", "name", "component_ids", "mode")}
                  for node in nodes["user_interfaces"] if node["apply"] and node["component_ids"]]
    return {"user_interfaces": interfaces, "data_stores": summary}, errors
