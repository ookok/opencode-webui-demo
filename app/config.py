import os
import socket
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SESSIONS_DIR = os.path.join(BASE_DIR, ".sessions")
os.makedirs(SESSIONS_DIR, exist_ok=True)

FILE_READ_LIMIT = 256 * 1024
FILE_PREVIEW_LINES = 200
RAG_DB_PATH = os.path.join(BASE_DIR, "rag_index.db")
DB_PATH = os.path.join(BASE_DIR, "trae_solo.db")

NPM_DIR = os.path.expanduser(r"~\AppData\Roaming\npm")
OPENCODE_CMD = os.path.join(NPM_DIR, "opencode.cmd")
OPENDIR = BASE_DIR


def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
