import asyncio
import os
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.config import FILE_READ_LIMIT, FILE_PREVIEW_LINES, RAG_DB_PATH
from app.file_watcher import FileWatcher
from app.state import state

router = APIRouter()

_reindex_lock = asyncio.Lock()


def resolve_fs_path(relative: str) -> str | None:
    if not state.mounted_path:
        return None
    resolved = (Path(state.mounted_path) / relative).resolve()
    mount_resolved = Path(state.mounted_path).resolve()
    if not str(resolved).startswith(str(mount_resolved)):
        return None
    return str(resolved)


async def _reindex_async(full_rebuild: bool = False):
    async with _reindex_lock:
        if not state.mounted_path or not state.vector_store:
            return
        if full_rebuild:
            state.vector_store.clear()
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, state.vector_store.index_folder, state.mounted_path)


def _schedule_reindex():
    if state.event_loop and not state.event_loop.is_closed():
        asyncio.run_coroutine_threadsafe(_reindex_async(), state.event_loop)


@router.post("/fs/mount")
async def fs_mount(request: Request):
    body = await request.json()
    path = body.get("path", "").strip()
    if not path:
        return JSONResponse({"ok": False, "error": "路径不能为空"}, status_code=400)
    p = Path(path).resolve()
    if not p.exists():
        return JSONResponse({"ok": False, "error": "路径不存在"}, status_code=400)
    if not p.is_dir():
        return JSONResponse({"ok": False, "error": "路径不是文件夹"}, status_code=400)
    state.mounted_path = str(p)
    from rag import VectorStore
    state.vector_store = VectorStore(db_path=RAG_DB_PATH)
    state.vector_store.clear()
    loop = asyncio.get_running_loop()
    indexed_files, total_chunks = await loop.run_in_executor(None, state.vector_store.index_folder, state.mounted_path)
    state.file_watcher = FileWatcher(state.mounted_path, _schedule_reindex)
    state.file_watcher.start()
    return JSONResponse({
        "ok": True, "path": state.mounted_path,
        "indexed_files": indexed_files, "total_chunks": total_chunks,
    })


@router.post("/fs/reindex")
async def fs_reindex():
    if not state.mounted_path or not state.vector_store:
        return JSONResponse({"ok": False, "error": "没有挂载的文件夹"}, status_code=400)
    await _reindex_async(full_rebuild=True)
    stats = state.vector_store.get_stats() if state.vector_store else {}
    return JSONResponse({
        "ok": True,
        "indexed_files": stats.get("files", 0),
        "total_chunks": stats.get("chunks", 0),
    })


@router.post("/fs/unmount")
async def fs_unmount():
    if state.file_watcher:
        state.file_watcher.stop()
        state.file_watcher = None
    state.mounted_path = None
    state.vector_store = None
    return JSONResponse({"ok": True})


@router.get("/fs/status")
async def fs_status():
    stats = state.vector_store.get_stats() if state.vector_store else None
    return JSONResponse({
        "ok": True,
        "mounted": state.mounted_path is not None,
        "path": state.mounted_path,
        "rag": stats,
    })


@router.post("/fs/read")
async def fs_read(request: Request):
    body = await request.json()
    rel_path = body.get("path", "").strip()
    full = resolve_fs_path(rel_path)
    if not full:
        return JSONResponse({"ok": False, "error": "访问被拒绝或路径无效"}, status_code=403)
    try:
        st = os.stat(full)
        is_truncated = False
        if st.st_size > FILE_READ_LIMIT:
            content = "⚠️ 文件过大 (>256KB)，仅返回前200行预览。\n\n"
            with open(full, "r", encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f):
                    if i >= FILE_PREVIEW_LINES:
                        is_truncated = True
                        content += f"\n... (文件共 {st.st_size / 1024:.0f}KB，{i}+ 行，仅显示前 {FILE_PREVIEW_LINES} 行)"
                        break
                    content += line
        else:
            with open(full, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        return JSONResponse({
            "ok": True, "content": content, "size": st.st_size,
            "truncated": is_truncated, "path": rel_path, "full_path": full,
        })
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/fs/write")
async def fs_write(request: Request):
    body = await request.json()
    rel_path = body.get("path", "").strip()
    content = body.get("content", "")
    full = resolve_fs_path(rel_path)
    if not full:
        return JSONResponse({"ok": False, "error": "访问被拒绝或路径无效"}, status_code=403)
    try:
        p = Path(full)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
        return JSONResponse({"ok": True, "path": rel_path, "size": len(content)})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/fs/list")
async def fs_list(request: Request):
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    rel_path = body.get("path", "") if isinstance(body, dict) else ""
    full = resolve_fs_path(rel_path) if rel_path else (state.mounted_path if state.mounted_path else None)
    if not full:
        return JSONResponse({"ok": False, "error": "访问被拒绝或路径无效"}, status_code=403)
    try:
        entries = []
        p = Path(full)
        for child in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            try:
                st = child.stat()
                entries.append({
                    "name": child.name, "is_dir": child.is_dir(),
                    "size": st.st_size if not child.is_dir() else 0,
                    "modified": st.st_mtime,
                })
            except OSError:
                continue
        return JSONResponse({"ok": True, "entries": entries, "path": rel_path or "."})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
