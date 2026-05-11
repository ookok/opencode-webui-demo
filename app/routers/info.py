from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.database import load_session as db_load_session
from app.state import state
from app.tokenizer import count_tokens

router = APIRouter()


@router.get("/models")
async def list_models():
    if state.provider is not None:
        try:
            models = await state.provider.list_models()
            if models:
                return JSONResponse({"ok": True, "models": models})
        except Exception:
            pass
    return JSONResponse({"ok": True, "models": [{"id": "minimax-m2.5-free", "name": "MiniMax M2.5 Free"}]})


@router.get("/context/stats")
async def context_stats(session_id: str = ""):
    rag = state.vector_store.get_stats() if state.vector_store else None

    session_input_tokens = 0
    session_output_tokens = 0
    context_chars = 0
    context_tokens = 0
    if session_id:
        s = state.sessions.get(session_id)
        if s is None:
            try:
                s = db_load_session(session_id)
            except Exception:
                pass
        if s:
            session_input_tokens = s.get("total_input_tokens", 0)
            session_output_tokens = s.get("total_output_tokens", 0)
            history = s.get("history", [])
            for m in history:
                c = m.get("content", "")
                context_chars += len(c)
                context_tokens += count_tokens(c)

    return JSONResponse({
        "ok": True,
        "rag_files": rag["files"] if rag else 0,
        "rag_chunks": rag["chunks"] if rag else 0,
        "rag_total_chars": rag["chars"] if rag else 0,
        "rag_total_tokens": count_tokens(" " * (rag["chars"] if rag else 0)) if (rag and rag["chars"]) else 0,
        "context_chars": context_chars,
        "context_tokens": context_tokens,
        "mounted": state.mounted_path is not None,
        "mount_path": state.mounted_path or "",
        "session_input_tokens": session_input_tokens,
        "session_output_tokens": session_output_tokens,
    })
