"""Step 6b of the DACN flow: DB × UI variants of the reviewed model, ranked lowest cost first, with each quantum's
characteristics ranked top-down so the reviewer can decide which database and UI split to take forward.

Code only (no LLM): quantum_variants builds and solves the nine variants; results are cached per input, since
CP-SAT runs once per variant. The summary goes into the receipt for DACN.
"""

from __future__ import annotations

import json
from hashlib import sha256

import streamlit as st

from .quantum_tradeoff import Architecture, Preferences
from .quantum_variants import MAX_CHARACTERISTICS, SIMPLE_CHARACTERISTICS, rank_variants

_CACHE: dict[str, list[dict]] = {}
ROLE = {"driving": "chính", "secondary": "phụ", "too_many": "quá nhiều"}


def _key(architecture: Architecture, interfaces: list[dict], preferences: Preferences, ranking: str) -> str:
    return sha256(json.dumps([architecture.model_dump(mode="json"), interfaces, list(preferences.vector), ranking],
                             sort_keys=True, default=str).encode()).hexdigest()


def variants_for(architecture: Architecture, interfaces: list[dict], preferences: Preferences, ranking: str) -> list[dict]:
    key = _key(architecture, interfaces, preferences, ranking)
    if key not in _CACHE:
        _CACHE[key] = rank_variants(architecture, interfaces, preferences, ranking)
    return _CACHE[key]


def render_variants(architecture: Architecture, interfaces: list[dict], preferences: Preferences, ranking: str,
                    names: dict, round_no: int) -> list[dict]:
    st.markdown(f"#### Bước 6b · Biến thể DB × UI và xếp hạng đặc tính · vòng {round_no}")
    st.caption(f"Từ mô hình đã review: 3 cách chia database × 3 cách đặt UI. Tách UI thì đặc tính Interaction capability đi theo UI. "
               f"Mỗi quantum nên mang {SIMPLE_CHARACTERISTICS} đặc tính chính, tối đa {MAX_CHARACTERISTICS} (S19). Tương thích từng cặp "
               "khi gom từ các component khác nhau: +1 bổ trợ (−1 chi phí), 0 trung tính, −1 xung đột (+1 chi phí). Tổng thấp nhất là tốt nhất.")
    with st.spinner("Bộ giải đang chạy 9 biến thể…", show_time=True):
        rows = variants_for(architecture, interfaces, preferences, ranking)
    feasible = [row for row in rows if row["feasible"]]
    label = lambda c: names.get(c, c.removeprefix("UI_"))  # noqa: E731
    st.dataframe([{"Hạng": row["rank"], "Biến thể": row["label"], "k": row["k"], "Tổng": row["total"], "Bộ giải": row["solver_score"],
                   "Đặc tính": row["characteristic_cost"], "Nhóm quantum": " | ".join(", ".join(label(c) for c in g) for g in row["groups"]),
                   "Raised": " ".join(row["raised"]) or "–"} for row in feasible], hide_index=True, width="stretch")
    for row in rows:
        if not row["feasible"]:
            st.caption(f"✕ {row['id']}: {' '.join(row['notes'])}")
    if not feasible:
        return rows
    chosen = st.selectbox("Xem đặc tính của biến thể", [row["id"] for row in feasible], key=f"variant_pick_r{round_no}",
                          format_func=lambda key: next(f"#{r['rank']} {r['label']}" for r in feasible if r["id"] == key))
    row = next(r for r in feasible if r["id"] == chosen)
    for note in row["notes"]:
        st.caption(f"• {note}")
    for line in row["raised"]:
        st.error(f"RAISED · {line}")
    st.dataframe([{"Quantum": f"Q{i + 1}", "Hạng": rank + 1, "Đặc tính": item["name"], "Vai trò": ROLE[item["role"]],
                   "Requirement": item["requirements"], "Component": item["components"]}
                  for i, quantum in enumerate(row["quanta"]) for rank, item in enumerate(quantum["ranked"])],
                 hide_index=True, width="stretch")
    for i, quantum in enumerate(row["quanta"]):
        parts = [f"bổ trợ: {', '.join(quantum['supports'])}" if quantum["supports"] else "",
                 f"xung đột khi gom: {', '.join(quantum['conflicts'])}" if quantum["conflicts"] else "",
                 f"xung đột sẵn trong một component: {', '.join(quantum['inherent_conflicts'])}" if quantum["inherent_conflicts"] else ""]
        if any(parts):
            st.caption(f"Q{i + 1} · " + " · ".join(part for part in parts if part))
    return rows


def variants_summary(rows: list[dict]) -> list[dict]:
    """What the receipt carries to DACN (bounded)."""
    keep = ("id", "db", "ui", "label", "rank", "k", "groups", "solver_score", "characteristic_cost", "total")
    return [{**{key: row[key] for key in keep}, "raised": [item[:300] for item in row["raised"]][:6], "notes": [item[:200] for item in row["notes"]][:4],
             "quanta": [{"components": q["components"], "ranked": q["ranked"][:8], "conflicts": q["conflicts"][:6], "supports": q["supports"][:6],
                         "inherent_conflicts": q["inherent_conflicts"][:6]} for q in row["quanta"]]}
            for row in rows if row["feasible"]][:9]
