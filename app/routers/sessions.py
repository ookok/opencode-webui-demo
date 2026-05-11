from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.database import delete_session as db_delete_session, list_sessions as db_list_sessions
from app.state import state

router = APIRouter()


@router.get("/sessions")
async def list_sessions():
    try:
        sessions = db_list_sessions()
        return JSONResponse({"ok": True, "sessions": sessions})
    except Exception:
        return JSONResponse({"ok": True, "sessions": []})


@router.post("/sessions/{session_id}/delete")
async def delete_session(session_id: str):
    state.sessions.pop(session_id, None)
    try:
        db_delete_session(session_id)
    except Exception:
        pass
    return JSONResponse({"ok": True})
