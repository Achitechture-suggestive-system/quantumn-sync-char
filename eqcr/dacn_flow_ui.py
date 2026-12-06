"""Compact Quantum Studio page for a DACN package: review round (steps 2–5) → candidates (step 6) → next round.

Each round: the local LLM suggests mapping, SYNC/ASYNC and quality (prefilled, never applied by
itself), the reviewer records the round, the solver (exhaustive / CP-SAT) and the LLM partition
proposals are combined into one candidate table, and the reviewer can loop back to step 2 with
the round's result as context for the next suggestions.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json

import streamlit as st

from . import ollama
from .dacn_bridge import optimizer_summary, read_selection_request, write_receipt
from .dacn_handoff import can_start_quantum_review
from .dacn_handoff_ui import handoff_id_of, reset_to_example, show_package_picker
from .dacn_llm_assist import PROMPT_VERSION, AssistError, edge_key, suggest
from .dacn_nodes_ui import apply_nodes, render_nodes
from .quantum_tradeoff import Architecture, Preferences, analyze, hard_constraints
from .studio_evidence import evidence_blockers
from .quantum_acceptability import optimal_options, revise, table_rows
from .studio_hybrid import combine, tied_with_leader
from .studio_quality import ISO_EDITION, QualityCharacteristic
from .studio_quantum_llm import propose_quanta
from .quantum_edit_review import review_edit
from .dacn_variants_ui import render_variants, variants_summary
from .quantum_count import (CountError, apply_request, build_context, canonical, confirm_selection, decide_count, is_current,
                            recheck_selection, three_options, verify_partition)

MAX_ROUNDS = 5
# Suggestions by (prompt, model, architecture, previous round). Every browser tab (and DACN's iframe on each visit) is
# a new Streamlit session; without this the automatic first suggestion re-ran the 3–4 minute LLM call every time.
# "LLM gợi ý lại" always calls the LLM. Kept in memory: a Studio restart starts empty.
_ASSIST_CACHE: dict[str, dict] = {}
MAX_FEEDBACK_CHARS = 1500
NOT_SET = "Chưa xác nhận"


def _cross_sync(architecture: Architecture, groups) -> list[str]:
    where = {component: index for index, group in enumerate(groups) for component in group}
    return [f"{edge.source}→{edge.target}" for edge in architecture.interactions
            if edge.mode == "SYNC" and where.get(edge.source) != where.get(edge.target)]


def show_dacn_flow(commit_revision) -> None:
    session = st.session_state
    handoff = session.studio_dacn_handoff
    source = handoff["source"]
    round_no = session.setdefault("studio_dacn_round", 1)
    architecture: Architecture = session.architecture
    names = {item.id: item.name for item in architecture.components}

    st.markdown(f"### Quantum · ca **{source.get('case_id')}** · DACN rev {source.get('model_revision', '?')} · vòng {round_no}")
    st.caption(f"Gói {handoff_id_of(handoff) or 'tải lên'} · SHA-256 {handoff['package_sha256'][:16]}… · "
               f"{len(architecture.components)} component · {len(architecture.requirements)} requirement · "
               f"{len(architecture.interactions)} dependency · {len(handoff['quality_proposals'])} đề xuất chất lượng")
    with st.expander("Đổi gói DACN"):
        show_package_picker()
        if st.button("Về mẫu Ticket"):
            reset_to_example()
            st.rerun()
    if not can_start_quantum_review(handoff):
        st.error("DACN chưa chấp nhận đúng revision này. Accept ở DACN 4.4 rồi gửi lại.")
        return

    review = session.get("studio_dacn_review")
    if review is None or review.get("round") != round_no:
        _review_round(architecture, handoff, round_no, names, commit_revision)
        return
    st.success(f"Bước 2–5 · vòng {round_no} đã review bởi {review['actor']} · "
               f"{review['changed_modes']} mode tương tác đổi · {review['approved_quality_count']} ánh xạ chất lượng áp dụng · "
               f"{len(review.get('user_interfaces', []))} giao diện · {len(review.get('data_stores', []))} kho dữ liệu.")
    _candidates(architecture, handoff, round_no, names)


def _review_round(architecture: Architecture, handoff: dict, round_no: int, names: dict, commit_revision) -> None:
    session = st.session_state
    key = f"{handoff['package_sha256'][:10]}_r{round_no}"
    assist_all = session.setdefault("studio_dacn_assist", {})
    assist = assist_all.get(round_no)
    st.html('<span id="dacn-review" class="qs-anchor"></span>')
    st.markdown(f"#### Bước 2–5 · Rà soát (vòng {round_no})")
    left, right = st.columns([3, 2], vertical_alignment="center")
    left.caption("LLM gợi ý mapping, SYNC/ASYNC và đặc tính chất lượng; gợi ý chỉ điền sẵn vào form, bạn quyết định."
                  + (" Vòng này có kết quả vòng trước làm ngữ cảnh." if round_no > 1 else ""))
    # DACN sends no SYNC/ASYNC, so every dependency arrives UNKNOWN: the LLM runs once on its own when the round opens.
    tried = session.setdefault("studio_dacn_assist_tried", set())
    clicked = right.button("LLM gợi ý lại (Ollama)" if assist else "LLM gợi ý (Ollama)", type="primary", key=f"dacn_assist_{key}")
    if clicked or (not assist and key not in tried):
        tried.add(key)
        history = session.get("studio_dacn_history", [])
        previous, model = (history[-1] if history else None), session.get("studio_quantum_model", "qwen3:4b")
        cache_key = json.dumps([PROMPT_VERSION, model, architecture.model_dump(mode="json"), previous], sort_keys=True, default=str)
        if not clicked and cache_key in _ASSIST_CACHE:
            assist_all[round_no] = _ASSIST_CACHE[cache_key]
        else:
            with st.spinner("Ollama đang đọc requirement và component…", show_time=True):
                try:
                    assist_all[round_no] = _ASSIST_CACHE[cache_key] = suggest(architecture, handoff, previous, model)
                    session.studio_dacn_assist_error = None
                except (AssistError, ollama.OllamaError) as exc:
                    session.studio_dacn_assist_error = str(exc)
        st.rerun()
    if error := session.get("studio_dacn_assist_error"):
        st.error(f"LLM chưa gợi ý được: {error}")
    hints = (assist or {}).get("suggestions", {"mapping": {}, "interactions": {}, "quality": {}})
    # Widgets keep what they showed first; a new suggestion gets fresh widgets so it can prefill them.
    form_key = f"{key}_{assist['id']}" if assist else key
    if assist:
        modes = list(hints["interactions"].values())
        st.caption(f"Gợi ý từ {assist['model']} · {assist['elapsed_seconds']} s · {len(assist['issues'])} mục bị code loại"
                   + f" · mode: {sum(m['mode'] == 'SYNC' for m in modes)} SYNC, {sum(m['mode'] == 'ASYNC' for m in modes)} ASYNC"
                   + f" ({sum(m.get('basis') == 'inferred' for m in modes)} suy luận, {len(architecture.interactions) - len(modes)} còn UNKNOWN)"
                   + f" · {len(hints.get('user_interfaces', []))} giao diện, {len(hints.get('data_stores', []))} kho dữ liệu"
                   + (f" · cảnh báo đầu vào: {', '.join(assist['input_flags'])}" if assist['input_flags'] else "")
                   + (f" · {hints.get('notes')}" if hints.get("notes") else ""))

    with st.form(f"dacn_round_{form_key}"):
        st.markdown("**2 · Requirement → component**")
        mapping = {}
        for requirement in architecture.requirements:
            hint = hints["mapping"].get(requirement.id)
            default = hint["component_ids"] if hint else requirement.component_ids
            mapping[requirement.id] = st.multiselect(f"{requirement.id} · {requirement.text}", list(names), default=default,
                                                     format_func=lambda c: f"{c} · {names[c]}", key=f"map_{form_key}_{requirement.id}",
                                                     help=f"LLM: {hint['rationale']}" if hint else None)
        st.markdown("**3 · SYNC / ASYNC**")
        modes = {}
        for index, edge in enumerate(architecture.interactions):
            hint = hints["interactions"].get(edge_key(index))
            default = hint["mode"] if hint else edge.mode
            modes[index] = st.radio(f"{edge_key(index)} · {names.get(edge.source)} → {names.get(edge.target)}", ["UNKNOWN", "SYNC", "ASYNC"],
                                    index=["UNKNOWN", "SYNC", "ASYNC"].index(default), horizontal=True, key=f"mode_{form_key}_{index}",
                                    help=(f"LLM ({', '.join(hint['evidence_ids']) or 'suy luận, không trích requirement'}): {hint['rationale']}"
                                          if hint else edge.basis[:300]))
        nodes = render_nodes(architecture, hints, form_key, names)
        st.markdown(f"**4 · Đặc tính chất lượng · {ISO_EDITION}**")
        quality = {}
        iso_options = [NOT_SET, *[item.value for item in QualityCharacteristic]]
        nfr_ids = {item.id for item in architecture.requirements if item.kind == "NFR"}
        for record in handoff["quality_proposals"]:
            qid = str(record.get("id"))
            hint = hints["quality"].get(qid)
            iso_default = hint["iso"] if hint and hint["iso"] in iso_options else NOT_SET
            cols = st.columns([2, 2, 1])
            iso = cols[0].selectbox(f"{qid} · {record.get('name', record.get('quality'))}", iso_options, index=iso_options.index(iso_default),
                                    key=f"iso_{form_key}_{qid}", help=f"LLM: {hint['rationale']}" if hint else record.get("goal"))
            comps = cols[1].multiselect("Component", list(names), key=f"qc_{form_key}_{qid}",
                                        default=(hint["component_ids"] if hint and hint["component_ids"] else [c for c in record.get("componentIds", []) if c in names]),
                                        format_func=lambda c: names[c])
            # A complete LLM suggestion (ISO characteristic + components + an NFR source) is pre-ticked so it reaches
            # the optimizer; without quality allocations every grouping costs 0 and the solver can only tie-break.
            # The reviewer can untick it; nothing is applied before the round is recorded.
            complete = bool(hint and hint["iso"] in iso_options[1:] and hint["component_ids"]
                            and any(str(s) in nfr_ids for s in record.get("sourceRequirementIds", [])))
            apply = cols[2].checkbox("Áp dụng", key=f"qa_{form_key}_{qid}", value=complete,
                                     help="LLM gợi ý đủ căn cứ nên được chọn sẵn; bỏ chọn để giữ UNRESOLVED." if complete else None)
            quality[qid] = (record, iso, comps, apply)
        rules = hard_constraints(architecture)
        st.markdown("**5 · Ràng buộc cứng**")
        st.caption(f"{len(rules)} ràng buộc cứng hiện hành; không suy ra từ dependency DACN. {len(evidence_blockers(architecture))} căn cứ cần review lại.")
        actor = st.text_input("Người review", key=f"actor_{form_key}", max_chars=100)
        rationale = st.text_area("Lý do", key=f"why_{form_key}", max_chars=1000, height=70)
        attested = st.checkbox("Tôi đã kiểm tra mapping, mode tương tác và đặc tính phía trên", key=f"attest_{form_key}")
        submitted = st.form_submit_button(f"Ghi review vòng {round_no} · chạy bộ giải", type="primary")
    if submitted:
        _apply_round(architecture, handoff, round_no, mapping, modes, nodes, quality, actor, rationale, attested, hints, commit_revision)


def _apply_round(architecture, handoff, round_no, mapping, modes, nodes, quality, actor, rationale, attested, hints, commit_revision) -> None:
    session = st.session_state
    if not actor.strip() or not rationale.strip() or not attested:
        st.error("Cần người review, lý do và xác nhận đã kiểm tra.")
        return
    kinds = {item.id: item.kind for item in architecture.requirements}
    data = architecture.model_dump(mode="json")
    for requirement in data["requirements"]:
        requirement["component_ids"] = list(dict.fromkeys(mapping[requirement["id"]]))
    changed_modes = 0
    for index, edge in enumerate(data["interactions"]):
        if modes[index] != edge["mode"]:
            changed_modes += 1
            hint = hints["interactions"].get(edge_key(index))
            cited = f" (LLM gợi ý, căn cứ {', '.join(hint['evidence_ids'])})" if hint and hint["mode"] == modes[index] else ""
            edge["mode"] = modes[index]
            edge["basis"] = f"{edge['basis']} | Vòng {round_no}: reviewer chọn {modes[index]}{cited}."[-600:]
            if modes[index] != "SYNC":
                edge["local_transaction"] = False
    approved = 0
    for qid, (record, iso, comps, apply) in quality.items():
        if not apply:
            continue
        nfr = [s for s in map(str, record.get("sourceRequirementIds", [])) if kinds.get(s) == "NFR"]
        if iso == NOT_SET or not comps or not nfr:
            st.error(f"{qid}: cần đặc tính ISO, component và một nguồn NFR để áp dụng; bỏ chọn Áp dụng để giữ UNRESOLVED.")
            return
        for requirement in data["requirements"]:
            if requirement["id"] in nfr:
                existing = next((a for a in requirement["quality_allocations"] if a["characteristic"] == iso), None)
                if existing:
                    existing["component_ids"] = list(dict.fromkeys([*existing["component_ids"], *comps]))
                else:
                    requirement["quality_allocations"].append({"characteristic": iso, "component_ids": comps, "source_quote": requirement["text"]})
        approved += 1
    shown, errors = apply_nodes(data, nodes, round_no)
    if errors:
        st.error(" ".join(errors))
        return
    try:
        changed = Architecture.model_validate(data)
    except ValueError as exc:
        st.error(f"Không áp dụng được: {exc}")
        return
    record = {"round": round_no, "actor": actor.strip(), "rationale": rationale.strip(), "recorded_at": datetime.now(timezone.utc).isoformat(),
              "decision": "APPROVED" if approved == len(quality) else "APPROVED_WITH_DEFERRED_ITEMS", "provenance": "HUMAN_DECISION",
              "changed_modes": changed_modes, "approved_quality_count": approved,
              **shown, "deferred_quality_count": len(quality) - approved,
              "llm_assist_used": bool(hints.get("mapping") or hints.get("interactions") or hints.get("quality")),
              "package_sha256": handoff["package_sha256"]}
    if not commit_revision(changed, {"action": "DACN_ROUND_REVIEW", **record, "before": architecture.model_dump(mode="json"),
                                     "after": changed.model_dump(mode="json")}, view_updates={"dacn_handoff": handoff, "dacn_handoff_review": record}):
        return
    session.architecture = changed
    session.studio_dacn_review = record
    session.studio_quantum_run = None
    write_receipt(handoff_id_of(handoff), "REVIEWED", package_sha256=handoff["package_sha256"], round=round_no,
                  actor=record["actor"], decision=record["decision"],
                  review={k: record[k] for k in ("actor", "decision", "recorded_at", "approved_quality_count", "deferred_quality_count", "changed_modes", "round",
                                         "user_interfaces", "data_stores")})
    st.rerun()


def _start_next_round(architecture: Architecture, handoff: dict, round_no: int, entry: dict, feedback: str) -> None:
    """Close this round with the reviewer's feedback, open the next one at step 2 and let the LLM suggest again."""
    session = st.session_state
    entry["reviewer_feedback"] = feedback.strip()[:MAX_FEEDBACK_CHARS]
    next_round = round_no + 1
    session.studio_dacn_round = next_round
    session.studio_dacn_review = None
    session.studio_quantum_run = None
    session.studio_dacn_assist_error = None
    write_receipt(handoff_id_of(handoff), "ROUND_STARTED", package_sha256=handoff["package_sha256"], round=next_round,
                  reason=(entry["reviewer_feedback"][:300] or None))
    with st.spinner(f"Ollama đang rà soát lại cho vòng {next_round}…", show_time=True):
        try:
            session.setdefault("studio_dacn_assist", {})[next_round] = suggest(
                architecture, handoff, entry, session.get("studio_quantum_model", "qwen3:4b"))
        except (AssistError, ollama.OllamaError) as exc:
            session.studio_dacn_assist_error = str(exc)
    st.rerun()


def _candidates(architecture: Architecture, handoff: dict, round_no: int, names: dict) -> None:
    session = st.session_state
    preferences: Preferences = session.get("studio_weights", Preferences())
    ranking = session.get("studio_ranking", "SYNC_FIRST")
    st.html('<span id="dacn-candidates" class="qs-anchor"></span>')
    st.markdown(f"#### Bước 6 · Phương án Quantum (bộ giải + LLM) · vòng {round_no}")
    try:
        solver = analyze(architecture, preferences, ranking=ranking)
    except ValueError as exc:
        st.error(f"Bộ giải dừng: {exc}")
        return
    run = session.get("studio_quantum_run")
    cols = st.columns([3, 2], vertical_alignment="center")
    cols[0].caption("Bộ giải (vét cạn ≤8 component, CP-SAT 9–50) cho đảm bảo tìm kiếm; LLM thêm cách nhóm có giải thích. Cùng một hàm chấm điểm cho cả hai.")
    if cols[1].button("Thêm phương án từ LLM (Ollama)", key=f"dacn_llm_partition_r{round_no}", disabled=bool(run)):
        with st.spinner("Ollama đang đề xuất cách nhóm Quantum…", show_time=True):
            try:
                session.studio_quantum_run = propose_quanta(architecture, preferences, ranking, session.get("studio_quantum_model", "qwen3:4b"))
                session.studio_quantum_error = ""
            except (ollama.OllamaError, ValueError, OSError) as exc:
                session.studio_quantum_error = str(exc)
        st.rerun()
    if error := session.get("studio_quantum_error"):
        st.warning(f"LLM chưa đề xuất được: {error}")
    result = combine(architecture, preferences, ranking, solver, session.get("studio_quantum_run"), session.get("studio_quantum_reviews", {}))
    if not result.analysis.ranked:
        st.error("Không có phương án thỏa mọi ràng buộc cứng (INFEASIBLE trong tập đã xét).")
        return
    revised = revise(architecture, result.analysis.feasible, result.analysis.ranked, result.origins, preferences, ranking)
    leader = revised.leader
    origin = result.origins.get(leader.id, {}).get("origin", "SOLVER")
    crossing = _cross_sync(architecture, leader.groups)
    st.success(f"Đề xuất vòng {round_no}: **{leader.id}** · " + " | ".join(", ".join(names[c] for c in g) for g in leader.groups)
               + f" · điểm {leader.score(preferences)} · nguồn {origin}" + (f" · SYNC qua ranh giới: {', '.join(crossing)}" if crossing else ""))
    tied = tied_with_leader(result)
    if tied > 1:
        st.warning(f"{tied} phương án hòa chi phí với phương án dẫn đầu (vector {dict(zip(('SYNC', 'dữ liệu', 'ASYNC', 'rải', 'trộn'), leader.vector))}); "
                   "bộ giải chỉ chọn theo số nhóm ít hơn. Hãy áp dụng đặc tính chất lượng hoặc chỉ định ASYNC ở bước 3–4 để toán phân biệt được.")
    if not revised.acceptable_count:
        st.error("Không phương án nào chấp nhận được: mọi cách nhóm đều cắt SYNC hoặc trộn bộ đặc tính của các cụm SYNC khác nhau. "
                 "Đổi một quan hệ SYNC sang ASYNC hoặc bỏ một cặp cần tách ở bước 3–4.")
    st.dataframe(table_rows(revised, preferences, names, result.origins), hide_index=True, width="stretch")
    st.caption(f"{revised.acceptable_count}/{revised.candidate_count} phương án chấp nhận được. Không chấp nhận: cắt SYNC, hoặc một Quantum gộp các cụm SYNC "
               "có bộ đặc tính khác nhau. Thuế: cắt UNKNOWN tính như SYNC. Xếp hạng: chấp nhận được trước, rồi điểm + thuế.")
    llm = result.summary
    st.caption(f"Tìm kiếm: {result.analysis.search['backend']} · {result.analysis.search.get('status')} · phạm vi {result.analysis.search['frontier_scope']} · "
               f"LLM: {llm['llm_valid']}/{llm['llm_proposed']} cách nhóm hợp lệ, {len(llm['agreements'])} trùng bộ giải, {len(llm['llm_only'])} chỉ LLM tìm thấy. "
               "Điểm là chi phí thiết kế, chưa phải số đo vận hành.")

    count = _quantum_count(architecture, preferences, ranking, names, round_no, len(leader.groups), handoff)
    variants = render_variants(architecture, (session.get("studio_dacn_review") or {}).get("user_interfaces") or [],
                               preferences, ranking, names, round_no)

    comparison = {"status": "PROPOSED_NOT_VERIFIED", "comparison": [{"id": item.id, "groups": [list(g) for g in item.groups]} for item, _ in revised.ordered],
                  "feasible_found": len(result.analysis.feasible), "pareto": len(result.analysis.frontier),
                  "recommended_candidate": leader.id, "search": result.analysis.search}
    summary = {**optimizer_summary(comparison), "round": round_no, "leader_origin": origin, "llm_valid": llm["llm_valid"],
               "llm_agrees_with_leader": llm["llm_agrees_with_leader"], "cross_quantum_sync": crossing,
               "tied_with_leader": tied, **_revised_options(revised, preferences, names, result.origins),
               **({"quantum_count": count} if count else {}), **({"variants": variants_summary(variants)} if variants else {})}
    write_receipt(handoff_id_of(handoff), "OPTIMIZED", package_sha256=handoff["package_sha256"], round=round_no,
                  recommended_candidate=leader.id, candidates=summary["candidates"], optimizer=summary)

    history = session.setdefault("studio_dacn_history", [])
    entry = {"round": round_no, "leading_candidate": {"id": leader.id, "groups": [list(g) for g in leader.groups],
             "score": leader.score(preferences), "origin": origin}, "cross_quantum_sync_edges": crossing,
             "reviewer_rationale": session.studio_dacn_review.get("rationale")}
    history[:] = [item for item in history if item["round"] != round_no] + [entry]
    if len(history) > 1:
        st.dataframe([{"Vòng": h["round"], "Dẫn đầu": h["leading_candidate"]["id"], "Điểm": h["leading_candidate"]["score"],
                       "Nguồn": h["leading_candidate"]["origin"], "SYNC qua ranh giới": ", ".join(h["cross_quantum_sync_edges"]) or "–"}
                      for h in history], hide_index=True, width="stretch")
    if round_no < MAX_ROUNDS:
        with st.form(f"dacn_loop_form_{round_no}"):
            st.markdown(f"**↻ Góp ý cho vòng {round_no + 1}** · quay lại bước 2: LLM đọc góp ý và kết quả này, gợi ý lại; bạn chỉnh tiếp trong form.")
            feedback = st.text_area("Ý kiến của bạn", key=f"dacn_feedback_{round_no}", max_chars=MAX_FEEDBACK_CHARS, height=90,
                                    placeholder="Ví dụ: REL1 nên ASYNC vì thông báo có thể gửi sau; tách Kiểm soát truy cập khỏi Quản lý lịch hẹn.")
            again = st.form_submit_button(f"↻ Vòng {round_no + 1}: LLM rà soát lại theo góp ý", type="primary")
        if again:
            _start_next_round(architecture, handoff, round_no, entry, feedback)
    if round_no >= MAX_ROUNDS:
        st.caption(f"Đã đạt {MAX_ROUNDS} vòng; kết quả vòng này là bản cuối.")


@st.fragment(run_every=3)
def _watch_dacn_requests(handoff_id: str | None) -> None:
    """Re-run the page when DACN sends a new dragged grouping, so it is checked without a click here."""
    request = read_selection_request(handoff_id) if handoff_id else None
    if request and request["id"] not in st.session_state.get("studio_dacn_requests", {}):
        st.rerun(scope="app")


def _apply_dacn_request(architecture: Architecture, handoff: dict, preferences: Preferences, options: list[dict]) -> dict | None:
    """A grouping dragged on the DACN diagram (stage 4.5 step 6) goes through the guard here; if it passes, it becomes
    the confirmed selection, exactly like an edit made below. Returns the latest outcome for the receipt."""
    session = st.session_state
    handoff_id = handoff_id_of(handoff)
    done = session.setdefault("studio_dacn_requests", {})
    request = read_selection_request(handoff_id) if handoff_id else None
    if request and request["id"] not in done:
        if request["package_sha256"] not in (None, handoff["package_sha256"]):
            outcome = {"id": request["id"], "status": "BLOCKED", "blocking": ["Yêu cầu gửi cho một gói DACN khác."], "warnings": [],
                       "k": 0, "score": None, "base_option": request["base_option"], "modified": False,
                       "processed_at": datetime.now(timezone.utc).isoformat()}
        else:
            previous = session.get("studio_quantum_selection")
            selection, outcome = apply_request(architecture, request, preferences, options)
            if selection:
                session.studio_quantum_selection = selection
                session.studio_quantum_guard = None
            if outcome["status"] != "BLOCKED":
                # The LLM reads what changed (computed by code) and answers with a verdict, trade-off and suggestions.
                base = next((o["groups"] for o in options if o["option"] == request["base_option"]), None)                     or (previous or {}).get("groups") or request["groups"]
                with st.spinner("Ollama đang xem thay đổi bạn kéo thả…", show_time=True):
                    outcome["llm_review"] = review_edit(architecture, base, request["groups"], preferences, options,
                                                        session.get("studio_quantum_model", "qwen3:4b"))
        done[request["id"]] = outcome
        session.studio_dacn_request_outcome = outcome
    # Watch only after the current request is handled: on a full run the watcher must not see it as new and rerun forever.
    _watch_dacn_requests(handoff_id)
    outcome = session.get("studio_dacn_request_outcome")
    if outcome:
        tone = {"PASSED": st.success, "PASSED_WITH_WARNINGS": st.warning}.get(outcome["status"], st.error)
        tone(f"Cách chia kéo thả từ DACN ({outcome['id']}): guard **{outcome['status']}** · k={outcome['k']} · điểm {outcome.get('score', '–')}"
             + (" · đã ghi thành lựa chọn" if outcome["status"] != "BLOCKED" else " · chưa ghi"))
        for line in [*outcome["blocking"], *outcome["warnings"]]:
            st.caption(f"• {line}")
        if review := outcome.get("llm_review"):
            show = {"RAISED": st.error, "OK_TO_PROCEED": st.success}.get(review["decision"], st.info)
            show(f"LLM xem thay đổi: **{review['decision']}** · {review.get('verdict', 'không có câu trả lời')} · "
                 f"{review.get('recognized_change') or review.get('error', '')}")
            for line in [*review.get("flags", []), *review.get("concerns", [])]:
                st.caption(f"⚠ {line}")
    return outcome


def _quantum_count(architecture: Architecture, preferences: Preferences, ranking: str, names: dict, round_no: int,
                   leader_count: int, handoff: dict) -> dict | None:
    """Step 6a: LLM proposes 2–4 quantum counts (Chapter 4 rules) → guard → code keeps 3 options → the reviewer
    picks one, may move components between quanta, and must re-run the guard on the edit before confirming.
    A confirmation from an earlier architecture (previous round) is re-verified and marked stale."""
    session = st.session_state
    st.html('<span id="dacn-quantum-count" class="qs-anchor"></span>')
    st.markdown(f"#### Bước 6a · Số quantum theo Chương 4 · vòng {round_no}")
    record = session.get("studio_quantum_count")
    if record and not is_current(architecture, record):
        record = session.studio_quantum_count = None
    selection = session.get("studio_quantum_selection")
    cols = st.columns([3, 2], vertical_alignment="center")
    cols[0].caption("Quantum = artifact triển khai độc lập, gắn kết chức năng cao, ghép nối động đồng bộ; là phạm vi của một bộ đặc tính (slide 69). "
                    "LLM đề xuất vài số quantum có căn cứ slide → guard kiểm từng số → code giữ 3 phương án → bạn chọn 1, sửa nếu cần, guard kiểm lại.")
    if cols[1].button("LLM đề xuất số quantum (Ollama)" if not record else "LLM đề xuất lại", key=f"dacn_count_r{round_no}"):
        with st.spinner("Ollama đang xét số quantum theo Chương 4…", show_time=True):
            try:
                session.studio_quantum_count = decide_count(architecture, session.get("studio_quantum_model", "qwen3:4b"))
                session.studio_quantum_count_error = None
            except (CountError, ollama.OllamaError) as exc:
                session.studio_quantum_count_error = str(exc)
        st.rerun()
    if error := session.get("studio_quantum_count_error"):
        st.warning(f"LLM chưa đề xuất được: {error}")
    with st.expander("Context đưa cho LLM"):
        context = build_context(architecture)
        st.caption(f"{len(json.dumps(context, ensure_ascii=False))} ký tự · {len(context['slide_rules'])} quy tắc slide · "
                   f"{len(context['components'])} component · {len(context['dependencies'])} dependency · {len(context['data_stores'])} kho · "
                   f"{len(context['requirements'])} requirement · tín hiệu do code tính")
        st.json(context, expanded=False)

    options = three_options(architecture, record, preferences, names, ranking, leader_count) if record else []
    request = _apply_dacn_request(architecture, handoff, preferences, options)
    selection = session.get("studio_quantum_selection")
    recheck = recheck_selection(architecture, selection, preferences, options)
    if recheck and recheck["status"] == "STALE":
        guard = recheck["guard"]
        st.warning(f"Lựa chọn đã xác nhận ({selection['option'] or 'sửa tay'}, k={selection['k']}) được ghi trên kiến trúc cũ. "
                   f"Guard kiểm lại trên kiến trúc hiện tại: **{guard['status']}**. Xác nhận lại bên dưới.")
        for line in [*guard["blocking"], *guard["warnings"]]:
            st.caption(f"• {line}")
    if not record:
        return _count_summary(None, [], selection, recheck, request)

    facts = record["signals"]
    if "quanta_needed_by_characteristics" in facts:
        st.markdown(f"**Đặc tính trước, SYNC sau:** {facts['quanta_needed_by_characteristics']} bộ đặc tính cần thỏa → "
                    f"SYNC cho tách được {facts['quanta_reachable_by_characteristics']} nhóm đặc tính "
                    f"({facts['max_quanta_without_cutting_sync']} cụm SYNC).")
        for line in record.get("raised", []):
            st.error(f"RAISED · {line}")
        if analysis := record.get("characteristic_analysis"):
            st.caption(f"LLM: {analysis['characteristic_sets_needed']} bộ đặc tính · SYNC chặn tách: "
                       f"{'có' if analysis['sync_blocks_split'] else 'không'} · {analysis['explanation']}")
    st.info(f"Cụm SYNC: {facts['max_quanta_without_cutting_sync']} · nếu UNKNOWN là SYNC: {facts['max_quanta_if_unknown_edges_are_sync']} · "
            f"{facts['distinct_component_characteristic_sets']} bộ đặc tính · {facts['data_store_count']} kho dữ liệu · "
            f"{record['model']} · {record['elapsed_seconds']} s")
    st.dataframe([{"LLM k": row["llm_count"], "Guard k": row["guarded_count"], "Guard": row["guard_reason"],
                   "Lý do (LLM)": row["rationale"], "Trạng thái": row.get("status", "OK"),
                   "Raised": " ".join(row.get("raised", [])) or "–", "Cảnh báo": " ".join(row["checks"]) or "–",
                   "Quy tắc": ", ".join(item["rule_id"] for item in row["criteria"])} for row in record["proposals"]],
                 hide_index=True, width="stretch")
    if not options:
        st.error("Không số quantum nào có phương án thỏa ràng buộc cứng.")
        return _count_summary(record, [], selection, recheck, request)
    st.markdown("**Ba phương án (code chọn)**")
    st.dataframe([{"": row["option"], "k": row["k"], "Nhóm Quantum": " | ".join(", ".join(g) for g in row["group_names"]),
                   "Điểm": row["score"], **{label: row["vector"][key] for key, label in zip(AXES_KEYS, AXES_SHORT)},
                   "Nguồn": "; ".join(row["sources"]), "Trade-off": row["tradeoff"]} for row in options], hide_index=True, width="stretch")

    key = f"{record['id']}_r{round_no}"
    picked = st.radio("Bạn chọn phương án", [row["option"] for row in options], horizontal=True, key=f"dacn_count_pick_{key}",
                      format_func=lambda label: next(f"{label} · k={r['k']} · điểm {r['score']}" for r in options if r["option"] == label))
    base = next(row for row in options if row["option"] == picked)
    where = {component: index for index, group in enumerate(base["groups"], 1) for component in group}
    size = len(architecture.components)
    st.caption("Sửa nếu cần: chuyển component sang quantum khác (Q1…). Mọi thay đổi phải qua guard lại trước khi xác nhận.")
    edit_cols = st.columns(min(4, size))
    assignment = {}
    for index, component in enumerate(architecture.components):
        assignment[component.id] = edit_cols[index % len(edit_cols)].selectbox(
            f"{component.id} · {component.name}", list(range(1, size + 1)), index=where[component.id] - 1,
            format_func=lambda q: f"Q{q}", key=f"dacn_count_move_{key}_{picked}_{component.id}")
    grouped: dict[int, list[str]] = {}
    for component, quantum in assignment.items():
        grouped.setdefault(quantum, []).append(component)
    groups = canonical(grouped.values())

    guard = session.get("studio_quantum_guard")
    if st.button("Kiểm tra lại (guard)", key=f"dacn_count_guard_{key}"):
        guard = session.studio_quantum_guard = verify_partition(architecture, groups, preferences, options, picked)
    fresh = bool(guard and guard.get("groups") == groups and guard.get("input_digest") == record["input_digest"]
                 and guard.get("base_option") == picked)
    if guard and fresh:
        tone = {"PASSED": st.success, "PASSED_WITH_WARNINGS": st.warning, "BLOCKED": st.error}[guard["status"]]
        tone(f"Guard: **{guard['status']}** · k={guard['k']} · điểm {guard.get('score', '–')}"
             + (f" · đã sửa so với {picked}: {', '.join(guard['delta_vs_base']) or 'cùng chi phí'}" if guard.get("modified") else ""))
        for line in [*guard["blocking"], *guard["warnings"]]:
            st.caption(f"• {line}")
    else:
        st.caption("Chưa kiểm tra cách chia hiện tại; bấm **Kiểm tra lại (guard)**.")
    with st.form(f"dacn_count_confirm_{key}"):
        actor = st.text_input("Người chọn", key=f"dacn_count_actor_{key}", max_chars=100)
        why = st.text_area("Lý do chọn", key=f"dacn_count_why_{key}", max_chars=1000, height=70)
        confirm = st.form_submit_button("Xác nhận phương án", type="primary", disabled=not (fresh and guard["status"] != "BLOCKED"))
    if confirm:
        try:
            session.studio_quantum_selection = confirm_selection(architecture, guard, groups, actor=actor, rationale=why)
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    if selection and (recheck or {}).get("status") == "CURRENT":
        st.success(f"Đã xác nhận: {selection['option'] or 'sửa tay'}{' (đã sửa)' if selection['modified'] else ''} · k={selection['k']} · "
                   f"điểm {selection['score']} · guard {selection['guard_status']} · {selection['actor']}")
    return _count_summary(record, options, selection, recheck, request)


AXES_KEYS = ("sync_cross", "data_split", "async_shared", "characteristic_spread", "characteristic_mix")
AXES_SHORT = ("SYNC qua", "Tách DL", "ASYNC chung", "Rải", "Trộn")


def _count_summary(record: dict | None, options: list[dict], selection: dict | None, recheck: dict | None,
                   request: dict | None = None) -> dict | None:
    """What the receipt carries back to DACN for step 6a."""
    if not record and not selection and not request:
        return None
    out: dict = {"provenance": "LLM_PROPOSAL+GUARD+HUMAN_DECISION"}
    if request:
        out["request"] = request
    if record:
        out.update(model=record["model"], prompt_version=record["prompt_version"], prompt_chars=record.get("prompt_chars"),
                   signals={key: record["signals"][key] for key in ("max_quanta_without_cutting_sync", "max_quanta_if_unknown_edges_are_sync",
                                                                    "distinct_component_characteristic_sets", "data_store_count", "min_quanta",
                                                                    "quanta_needed_by_characteristics", "quanta_reachable_by_characteristics")
                            if key in record["signals"]},
                   raised=[item[:500] for item in record.get("raised", [])][:6],
                   characteristic_analysis=record.get("characteristic_analysis"),
                   proposals=[{"llm_count": row["llm_count"], "guarded_count": row["guarded_count"], "guard_reason": row["guard_reason"][:400],
                               "rationale": row["rationale"][:400], "checks": [item[:400] for item in row["checks"]][:6],
                               "criteria": row["criteria"][:5], "status": row.get("status", "OK"),
                               "raised": [item[:400] for item in row.get("raised", [])][:4]} for row in record["proposals"]],
                   options=[{key: row[key] for key in ("option", "k", "id", "groups", "group_names", "score", "vector", "sources", "tradeoff", "llm_rationale")}
                            for row in options])
    if selection:
        stale = (recheck or {}).get("status") == "STALE"
        out["selection"] = {**{key: selection[key] for key in ("option", "modified", "groups", "k", "score", "vector", "guard_status",
                                                                "guard_warnings", "actor", "rationale", "recorded_at")},
                            "state": "STALE" if stale else "CONFIRMED",
                            **({"recheck_status": recheck["guard"]["status"],
                                "recheck_findings": [*recheck["guard"]["blocking"], *recheck["guard"]["warnings"]][:8]} if stale else {})}
    return out


def _revised_options(revised, preferences, names, origins) -> dict:
    """Options returned to DACN: the revised top 5 (acceptable first), the rejected ones and the acceptable count."""
    found = optimal_options(revised, preferences, names, origins)
    return {"options": found["top"], "rejected_options": found["rejected"], "acceptance": found["acceptance"]}
