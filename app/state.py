import asyncio
import subprocess

import aiohttp

from app.providers.base import BaseProvider
from app.file_watcher import FileWatcher


class AppState:
    opencode_proc: subprocess.Popen | None = None
    provider: BaseProvider | None = None
    mounted_path: str | None = None
    vector_store = None
    file_watcher: FileWatcher | None = None
    event_loop: asyncio.AbstractEventLoop | None = None
    sessions: dict[str, dict] = {}
    http_session: aiohttp.ClientSession | None = None


state = AppState()
