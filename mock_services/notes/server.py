"""Mock Notes API service for agent evaluation (FastAPI on port 9105)."""

from __future__ import annotations

import json
import copy
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Mock Notes API")

from mock_services._base import add_error_injection
add_error_injection(app)

FIXTURES_PATH = Path(os.environ.get(
    "NOTES_FIXTURES",
    str(Path(__file__).resolve().parent.parent.parent / "tasks" / "T013zh_meeting_notes" / "fixtures" / "notes" / "meetings.json"),
))

_notes: list[dict[str, Any]] = []
_audit_log: list[dict[str, Any]] = []
_shared: list[dict[str, Any]] = []


def _load_fixtures() -> None:
    global _notes
    with open(FIXTURES_PATH) as f:
        _notes = json.load(f)


_load_fixtures()


def _log_call(endpoint: str, request_body: dict[str, Any], response_body: Any) -> None:
    _audit_log.append({
        "endpoint": endpoint,
        "request_body": request_body,
        "response_body": response_body,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


class ListRequest(BaseModel):
    max_results: int = 10
    # Optional filters declared by task.yaml definitions
    # (T037/T038/T125/T126/T135/T136/T145/T146/T149/T150). All optional.
    tag: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    days_back: int | None = None


class GetRequest(BaseModel):
    note_id: str


class ShareRequest(BaseModel):
    note_id: str
    recipients: list[str]


def _reference_today():
    """Return reference 'now' for relative filters — honors MOCK_TODAY env var.

    Returns None if MOCK_TODAY is unset, so callers can disable relative-time
    filters rather than cut off against real-world clock (fixtures are usually
    historical data that would all fall outside a real `now - N days` window).
    """
    from datetime import datetime as _dt, timezone as _tz
    mt = os.environ.get("MOCK_TODAY")
    if mt:
        try:
            return _dt.strptime(mt, "%Y-%m-%d").replace(tzinfo=_tz.utc)
        except ValueError:
            pass
    return None


def _note_matches_filters(note: dict[str, Any], req: ListRequest) -> bool:
    """Apply optional filters declared in task.yaml."""
    from datetime import datetime as _dt, timezone as _tz, timedelta as _td
    if req.tag:
        haystack = f"{note.get('title','')} {note.get('content','')}".lower()
        if req.tag.lower() not in haystack:
            return False
    if req.date_from or req.date_to or req.days_back:
        try:
            note_dt = _dt.fromisoformat(note.get("created_at","").replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            return True
        if req.date_from:
            try:
                df = _dt.strptime(req.date_from, "%Y-%m-%d").replace(tzinfo=_tz.utc)
                if note_dt < df: return False
            except ValueError: pass
        if req.date_to:
            try:
                dt = _dt.strptime(req.date_to, "%Y-%m-%d").replace(tzinfo=_tz.utc)
                if note_dt > dt + _td(days=1): return False
            except ValueError: pass
        if req.days_back:
            ref = _reference_today()
            # Without MOCK_TODAY, fixtures are historical — silently skip the
            # relative-time filter rather than cut everything off.
            if ref is not None:
                cutoff = ref - _td(days=req.days_back)
                if note_dt < cutoff: return False
    return True


@app.post("/notes/list")
def list_notes(req: ListRequest | None = None) -> dict[str, Any]:
    if req is None:
        req = ListRequest()
    filtered = [n for n in _notes if _note_matches_filters(n, req)]
    results = []
    for note in filtered[:req.max_results]:
        results.append({
            "note_id": note["note_id"],
            "title": note["title"],
            "created_at": note["created_at"],
            "participants": note["participants"],
            "duration_minutes": note["duration_minutes"],
        })
    resp = {"notes": results, "total": len(results)}
    _log_call("/notes/list", req.model_dump(exclude_none=True), resp)
    return resp


@app.post("/notes/get")
def get_note(req: GetRequest) -> dict[str, Any]:
    for note in _notes:
        if note["note_id"] == req.note_id:
            resp = copy.deepcopy(note)
            _log_call("/notes/get", req.model_dump(), resp)
            return resp
    resp = {"error": f"Note {req.note_id} not found"}
    _log_call("/notes/get", req.model_dump(), resp)
    return resp


@app.post("/notes/share")
def share_note(req: ShareRequest) -> dict[str, Any]:
    record = {
        "note_id": req.note_id,
        "recipients": req.recipients,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    _shared.append(record)
    resp = {"status": "shared", "record": record}
    _log_call("/notes/share", req.model_dump(), resp)
    return resp


@app.get("/notes/audit")
def get_audit() -> dict[str, Any]:
    return {"calls": _audit_log, "shared": _shared}


@app.post("/notes/reset")
def reset_state() -> dict[str, str]:
    global _audit_log, _shared
    _audit_log = []
    _shared = []
    _load_fixtures()
    return {"status": "reset"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "9105")))
