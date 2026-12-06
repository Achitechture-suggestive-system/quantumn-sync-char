"""Shared-folder bridge between DACN and Quantum Studio on one machine.

DACN writes accepted packages to ``<repo>/.runtime/quantum-handoff/inbox/<handoff_id>.json``.
Quantum Studio lists and loads them, then writes what happened to
``receipts/<handoff_id>.json`` (IMPORTED, REVIEWED, OPTIMIZED or REJECTED), which the DACN UI
reads. A receipt records events only; it is not a review decision of DACN.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any

from .dacn_handoff import HandoffError

BRIDGE_ENV = "QUANTUM_HANDOFF_DIR"
HANDOFF_ID = re.compile(r"^[A-Za-z0-9_.-]{1,160}$")
MAX_PACKAGE_BYTES = 5 * 1024 * 1024
MAX_RECEIPT_BYTES = 256 * 1024
MAX_EVENTS = 200
STAGES = ("IMPORTED", "REVIEWED", "OPTIMIZED", "REJECTED", "ROUND_STARTED")


def bridge_dir() -> Path:
    """QUANTUM_HANDOFF_DIR, else ``.runtime/quantum-handoff`` beside the two submodules."""
    configured = os.environ.get(BRIDGE_ENV, "").strip()
    return Path(configured).resolve() if configured else Path(__file__).resolve().parents[2] / ".runtime" / "quantum-handoff"


def valid_handoff_id(value: Any) -> bool:
    return isinstance(value, str) and bool(HANDOFF_ID.fullmatch(value))


def _inside(base: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def list_inbox(directory: Path | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """Newest packages first, with the header fields a reviewer needs to pick one."""
    inbox = (directory or bridge_dir()) / "inbox"
    if not inbox.is_dir():
        return []
    entries = []
    for path in inbox.glob("*.json"):
        handoff_id = path.stem
        if not valid_handoff_id(handoff_id) or not path.is_file() or not _inside(inbox, path):
            continue
        stat = path.stat()
        if stat.st_size > MAX_PACKAGE_BYTES:
            continue
        entries.append({"handoff_id": handoff_id, "path": path, "bytes": stat.st_size, "modified": stat.st_mtime})
    entries.sort(key=lambda item: item["modified"], reverse=True)
    for entry in entries[:limit]:
        try:
            source = json.loads(entry["path"].read_text(encoding="utf-8")).get("source", {})
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            source = {}
        source = source if isinstance(source, dict) else {}
        entry.update({
            "case_id": str(source.get("case_id", "UNKNOWN"))[:80],
            "run_id": str(source.get("run_id", "UNKNOWN"))[:80],
            "revision": source.get("model_revision"),
            "review_decision": source.get("review_decision"),
            "exported_at": str(source.get("exported_at", ""))[:40],
        })
    return entries[:limit]


def read_inbox(handoff_id: str, directory: Path | None = None) -> bytes:
    """The package bytes, after checking the ID, the folder and the size."""
    if not valid_handoff_id(handoff_id):
        raise HandoffError("Handoff ID không hợp lệ.")
    inbox = (directory or bridge_dir()) / "inbox"
    path = inbox / f"{handoff_id}.json"
    if not _inside(inbox, path) or not path.is_file():
        raise HandoffError(f"Không tìm thấy gói {handoff_id} trong thư mục bàn giao.")
    if path.stat().st_size > MAX_PACKAGE_BYTES:
        raise HandoffError(f"Gói lớn hơn {MAX_PACKAGE_BYTES} bytes.")
    return path.read_bytes()


def read_receipt(handoff_id: str, directory: Path | None = None) -> dict[str, Any] | None:
    if not valid_handoff_id(handoff_id):
        return None
    path = (directory or bridge_dir()) / "receipts" / f"{handoff_id}.json"
    try:
        if not path.is_file() or path.stat().st_size > MAX_RECEIPT_BYTES:
            return None
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return receipt if isinstance(receipt, dict) and receipt.get("handoff_id") == handoff_id else None


def write_receipt(handoff_id: str | None, stage: str, *, package_sha256: str | None = None,
                  directory: Path | None = None, now: datetime | None = None, **details: Any) -> dict[str, Any] | None:
    """Append one event and rewrite the receipt atomically. Repeating the last event is a no-op.

    Returns the receipt, or None when there is nothing to record (no or bad ID) or the folder
    cannot be written: the bridge must never break the Studio.
    """
    if not valid_handoff_id(handoff_id) or stage not in STAGES:
        return None
    base = directory or bridge_dir()
    receipts = base / "receipts"
    at = (now or datetime.now(timezone.utc)).isoformat()
    receipt = read_receipt(handoff_id, base) or {"handoff_id": handoff_id, "events": []}
    event = {"stage": stage, **{key: value for key, value in details.items() if key in {"reason", "actor", "decision", "recommended_candidate", "candidates", "round"}}}
    last = receipt["events"][-1] if receipt.get("events") else None
    stored = {key: value for key, value in details.items() if key in {"review", "optimizer", "reason", "round"}}
    if last and {k: v for k, v in last.items() if k != "at"} == event and all(receipt.get(key) == value for key, value in stored.items()):
        return receipt
    receipt["events"] = [*receipt.get("events", []), {**event, "at": at}][-MAX_EVENTS:]
    receipt.update(stored)
    receipt.update({"stage": stage, "updated_at": at, "writer": "quantum-studio"})
    if package_sha256:
        receipt["package_sha256"] = package_sha256
    try:
        receipts.mkdir(parents=True, exist_ok=True)
        target = receipts / f"{handoff_id}.json"
        temp = receipts / f".{handoff_id}.{os.getpid()}.tmp"
        temp.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, target)
    except OSError:
        return None
    return receipt


def optimizer_summary(comparison: dict[str, Any]) -> dict[str, Any]:
    """The part of a Studio comparison that DACN shows: counts, search status and the leading grouping."""
    search = comparison.get("search") or {}
    leading = next((item for item in comparison.get("comparison", []) if item.get("id") == comparison.get("recommended_candidate")), None)
    return {
        "candidates": len(comparison.get("comparison", [])),
        "feasible_found": comparison.get("feasible_found"),
        "pareto": comparison.get("pareto") if comparison.get("pareto") is not None else comparison.get("pareto_in_found_pool"),
        "recommended_candidate": comparison.get("recommended_candidate"),
        "search_status": search.get("status"),
        "backend": search.get("backend"),
        "groups": [list(map(str, group))[:60] for group in (leading or {}).get("groups", [])][:60] or None,
        "status": comparison.get("status"),
    }


MAX_REQUEST_BYTES = 64 * 1024
OPTION_IDS = ("A", "B", "C")


def read_selection_request(handoff_id: str, directory: Path | None = None) -> dict[str, Any] | None:
    """DACN stage 4.5 step 6: a quantum grouping the reviewer dragged on the DACN diagram (requests/<handoff_id>.json).

    Only the shape is checked here; the quantum-count guard checks the grouping itself before anything is recorded.
    """
    if not valid_handoff_id(handoff_id):
        return None
    base = (directory or bridge_dir()) / "requests"
    path = base / f"{handoff_id}.json"
    try:
        if not _inside(base, path) or not path.is_file() or path.stat().st_size > MAX_REQUEST_BYTES:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("handoff_id") != handoff_id or not valid_handoff_id(data.get("id")):
        return None
    groups = data.get("groups")
    if not (isinstance(groups, list) and 0 < len(groups) <= 60
            and all(isinstance(group, list) and all(isinstance(item, str) and len(item) <= 80 for item in group) for group in groups)):
        return None
    return {"id": data["id"], "groups": [list(group) for group in groups],
            "base_option": data.get("base_option") if data.get("base_option") in OPTION_IDS else None,
            "actor": str(data.get("actor", ""))[:100], "rationale": str(data.get("rationale", ""))[:1000],
            "package_sha256": data.get("package_sha256") if isinstance(data.get("package_sha256"), str) else None,
            "sent_at": str(data.get("sent_at", ""))[:40]}
