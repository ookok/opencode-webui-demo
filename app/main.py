import asyncio
import os
import subprocess
import sys
from contextlib import asynccontextmanager

import aiohttp
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import DB_PATH, OPENCODE_CMD, find_free_port
from app.database import init_db as init_sqlite_db
from app.state import state
from app.providers import OpenCodeProvider, ProviderConfig

OPCODE_PORT = find_free_port()
OPCODE_BASE = f"http://127.0.0.1:{OPCODE_PORT}"


def start_opencode():
    proc = subprocess.Popen(
        [OPENCODE_CMD, "serve", "--port", str(OPCODE_PORT), "--hostname", "127.0.0.1"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0,
    )
    return proc


async def wait_for_opencode(timeout: int = 30):
    if state.http_session is None or state.http_session.closed:
        state.http_session = aiohttp.ClientSession()
    for i in range(timeout * 2):
        try:
            async with state.http_session.get(f"{OPCODE_BASE}/session", timeout=aiohttp.ClientTimeout(total=2)):
                return True
        except Exception:
            await asyncio.sleep(0.5)
    raise RuntimeError(f"opencode serve did not start within {timeout}s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(init_sqlite_db, DB_PATH)
    state.event_loop = asyncio.get_running_loop()
    state.http_session = aiohttp.ClientSession()
    state.opencode_proc = await asyncio.to_thread(start_opencode)
    await wait_for_opencode()
    state.provider = OpenCodeProvider(ProviderConfig(
        base_url=OPCODE_BASE, model="minimax-m2.5-free", http_session=state.http_session,
    ))
    print(f"opencode serve ready on {OPCODE_BASE}")
    yield
    if state.opencode_proc and state.opencode_proc.poll() is None:
        state.opencode_proc.kill()
        state.opencode_proc.wait()
    if state.http_session and not state.http_session.closed:
        await state.http_session.close()


def create_app() -> FastAPI:
    app = FastAPI(lifespan=lifespan)

    from app.routers import chat, fs, sessions, info, voice
    app.include_router(chat.router)
    app.include_router(fs.router)
    app.include_router(sessions.router)
    app.include_router(info.router)
    app.include_router(voice.router)

    static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")

    return app
