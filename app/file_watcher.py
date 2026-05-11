import os
import threading
import time
from typing import Callable

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

DEBOUNCE_SECONDS = 3
TEXT_EXTENSIONS = {
    '.py', '.js', '.ts', '.jsx', '.tsx', '.html', '.htm', '.css', '.scss',
    '.json', '.xml', '.yaml', '.yml', '.toml', '.ini', '.cfg', '.md', '.rst',
    '.txt', '.csv', '.env', '.sh', '.bat', '.ps1', '.sql', '.rb', '.java',
    '.cpp', '.c', '.h', '.hpp', '.rs', '.go', '.vue', '.svelte', '.astro',
    '.php', '.pl', '.lua', '.dart', '.kt', '.swift', '.m', '.mm',
}


class ReindexHandler(FileSystemEventHandler):
    def __init__(self, callback: Callable[[], None]):
        self.callback = callback
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    def on_any_event(self, event):
        if event.is_directory:
            return
        ext = os.path.splitext(event.src_path)[1].lower()
        if ext not in TEXT_EXTENSIONS:
            return
        with self._lock:
            if self._timer and self._timer.is_alive():
                self._timer.cancel()
            self._timer = threading.Timer(DEBOUNCE_SECONDS, self.callback)
            self._timer.daemon = True
            self._timer.start()


class FileWatcher:
    def __init__(self, path: str, callback: Callable[[], None]):
        self.path = path
        self.callback = callback
        self._observer = Observer()
        self._handler = ReindexHandler(self._on_event)

    def _on_event(self):
        self.callback()

    def start(self):
        self._observer.schedule(self._handler, self.path, recursive=True)
        self._observer.daemon = True
        self._observer.start()

    def stop(self):
        self._observer.stop()
        self._observer.join(timeout=5)
        with self._handler._lock:
            if self._handler._timer and self._handler._timer.is_alive():
                self._handler._timer.cancel()
