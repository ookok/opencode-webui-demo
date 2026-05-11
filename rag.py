from __future__ import annotations

import json
import os
import re
import sqlite3
import math
from collections import Counter
from pathlib import Path
from typing import List, Tuple

import numpy as np


STOP_WORDS = set("的了在是我有和就不人都一个上也很到说要去会着没有看好自己这".strip())


def tokenize(text: str) -> list[str]:
    text = re.sub(r'[^\w\s]', ' ', text.lower())
    tokens = re.findall(r'[a-zA-Z]{2,}|\d+|[\u4e00-\u9fff]', text)
    result = []
    for t in tokens:
        if len(t) == 1 and '\u4e00' <= t <= '\u9fff':
            continue
        if t in STOP_WORDS:
            continue
        result.append(t)
    for t in tokens:
        if len(t) >= 2 and '\u4e00' <= t[0] <= '\u9fff':
            for i in range(len(t) - 1):
                bigram = t[i:i+2]
                if bigram not in STOP_WORDS:
                    result.append(bigram)
    return result


class TextChunker:
    def __init__(self, chunk_size: int = 500, overlap: int = 100):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk(self, text: str, file_path: str) -> list[dict]:
        chunks = []
        start = 0
        idx = 0
        text_len = len(text)
        while start < text_len:
            end = min(start + self.chunk_size, text_len)
            if end < text_len:
                newline_pos = text.rfind('\n', start, end)
                if newline_pos > start + self.chunk_size // 2:
                    end = newline_pos + 1
            content = text[start:end].strip()
            if content:
                chunks.append({
                    "id": f"{file_path}#{idx}",
                    "file_path": file_path,
                    "chunk_index": idx,
                    "content": content,
                    "char_count": len(content),
                })
                idx += 1
            start = end - self.overlap if end < text_len else text_len
            if start <= 0:
                break
        return chunks


class TfidfVectorizer:
    def __init__(self, max_features: int = 5000):
        self.max_features = max_features
        self.vocab: dict[str, int] = {}
        self.idf: np.ndarray | None = None
        self._fitted = False

    def fit(self, documents: list[str]):
        doc_freq = Counter()
        all_tokens = set()
        for doc in documents:
            tokens = set(tokenize(doc))
            for t in tokens:
                doc_freq[t] += 1
                all_tokens.add(t)
        sorted_terms = sorted(doc_freq.items(), key=lambda x: -x[1])
        if self.max_features:
            sorted_terms = sorted_terms[:self.max_features]
        self.vocab = {term: i for i, (term, _) in enumerate(sorted_terms)}
        n_docs = len(documents)
        self.idf = np.zeros(len(self.vocab), dtype=np.float64)
        for term, idx in self.vocab.items():
            self.idf[idx] = math.log((n_docs + 1) / (doc_freq[term] + 1)) + 1
        self._fitted = True
        return self

    def _vectorize(self, text: str) -> np.ndarray:
        if not self._fitted:
            raise RuntimeError("not fitted")
        vec = np.zeros(len(self.vocab), dtype=np.float64)
        tokens = tokenize(text)
        tf = Counter(tokens)
        max_tf = max(tf.values()) if tf else 1
        for term, count in tf.items():
            idx = self.vocab.get(term)
            if idx is not None:
                vec[idx] = (count / max_tf) * self.idf[idx]
        return vec

    def transform(self, text: str) -> np.ndarray:
        vec = self._vectorize(text)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec /= norm
        return vec

    def transform_many(self, texts: list[str]) -> np.ndarray:
        mat = np.zeros((len(texts), len(self.vocab)), dtype=np.float64)
        for i, t in enumerate(texts):
            vec = self._vectorize(t)
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec /= norm
            mat[i] = vec
        return mat


class VectorStore:
    def __init__(self, db_path: str = "rag_index.db"):
        self.db_path = db_path
        self.tfidf = TfidfVectorizer()
        self._chunks: list[dict] = []
        self._embeddings: np.ndarray | None = None
        self._dirty = True
        self._init_db()

    def _init_db(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chunks (
                id TEXT PRIMARY KEY,
                file_path TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                char_count INTEGER NOT NULL,
                indexed_at REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS files (
                path TEXT PRIMARY KEY,
                mtime REAL NOT NULL,
                char_count INTEGER NOT NULL,
                num_chunks INTEGER NOT NULL,
                indexed_at REAL NOT NULL
            )
        """)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.commit()
        conn.close()

    def clear(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("DELETE FROM chunks")
        conn.execute("DELETE FROM files")
        conn.commit()
        conn.close()
        self._chunks = []
        self._embeddings = None
        self._dirty = True

    def index_document(self, file_path: str, chunks: list[dict]):
        conn = sqlite3.connect(self.db_path)
        now = __import__('time').time()
        total_chars = sum(c["char_count"] for c in chunks)
        st = os.stat(file_path)
        conn.execute(
            "INSERT OR REPLACE INTO files (path, mtime, char_count, num_chunks, indexed_at) VALUES (?, ?, ?, ?, ?)",
            (file_path, st.st_mtime, total_chars, len(chunks), now)
        )
        for c in chunks:
            conn.execute(
                "INSERT OR REPLACE INTO chunks (id, file_path, chunk_index, content, char_count, indexed_at) VALUES (?, ?, ?, ?, ?, ?)",
                (c["id"], c["file_path"], c["chunk_index"], c["content"], c["char_count"], now)
            )
        conn.commit()
        conn.close()
        self._dirty = True

    def index_folder(self, folder_path: str, extensions: set[str] | None = None):
        if extensions is None:
            extensions = {
                '.py', '.js', '.ts', '.jsx', '.tsx', '.html', '.css', '.md', '.json', '.yaml', '.yml',
                '.txt', '.toml', '.ini', '.cfg', '.conf', '.env', '.sh', '.bat', '.ps1', '.sql', '.xml',
                '.csv', '.java', '.go', '.rs', '.cpp', '.c', '.h', '.hpp', '.rb', '.php', '.vue', '.svelte',
                '.kt', '.kts', '.swift', '.scala', '.dart', '.lua', '.r', '.m', '.mm', '.pl', '.pm',
                '.tcl', '.jl', '.zig', '.nim', '.ex', '.exs', '.clj', '.cljs', '.edn',
                '.astro', '.mjs', '.cjs', '.mts', '.cts', '.less', '.scss', '.sass', '.styl',
                '.graphql', '.gql', '.proto', '.gradle', '.cmake', '.makefile', '.dockerfile',
                '.lock', '.properties', '.cfg', '.cnf', '.reg', '.psm1', '.psd1',
            }
        chunker = TextChunker()
        indexed_files = 0
        total_chunks = 0
        for root, dirs, files in os.walk(folder_path):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != 'node_modules' and d != '__pycache__' and d != '.git']
            for fn in files:
                ext = os.path.splitext(fn)[1].lower()
                if ext not in extensions:
                    continue
                fp = os.path.join(root, fn)
                try:
                    st = os.stat(fp)
                    conn = sqlite3.connect(self.db_path)
                    row = conn.execute("SELECT mtime FROM files WHERE path=?", (fp,)).fetchone()
                    conn.close()
                    if row and row[0] >= st.st_mtime:
                        continue
                    with open(fp, 'r', encoding='utf-8', errors='replace') as f:
                        text = f.read()
                    if not text.strip():
                        continue
                    chunks = chunker.chunk(text, fp)
                    self.index_document(fp, chunks)
                    indexed_files += 1
                    total_chunks += len(chunks)
                except Exception:
                    continue
        if indexed_files > 0:
            self._rebuild_index()
        return indexed_files, total_chunks

    def _rebuild_index(self):
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute("SELECT content FROM chunks ORDER BY rowid").fetchall()
        conn.close()
        self._chunks = [{"content": r[0]} for r in rows]
        if self._chunks:
            self.tfidf.fit([c["content"] for c in self._chunks])
            self._embeddings = self.tfidf.transform_many([c["content"] for c in self._chunks])
        else:
            self._embeddings = None

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        if self._dirty or self._embeddings is None:
            self._rebuild_index()
            self._dirty = False
        if self._embeddings is None or len(self._chunks) == 0:
            return []
        qvec = self.tfidf.transform(query)
        scores = self._embeddings @ qvec
        top_indices = np.argsort(scores)[-top_k:][::-1]
        results = []
        seen_contents = set()
        for idx in top_indices:
            if scores[idx] <= 0:
                continue
            chunk = self._chunks[idx]
            if chunk["content"] in seen_contents:
                continue
            seen_contents.add(chunk["content"])
            results.append({
                "content": chunk["content"],
                "score": float(scores[idx]),
            })
        return results

    def get_stats(self) -> dict:
        conn = sqlite3.connect(self.db_path)
        num_files = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        num_chunks = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        total_chars = conn.execute("SELECT COALESCE(SUM(char_count), 0) FROM chunks").fetchone()[0]
        conn.close()
        return {"files": num_files, "chunks": num_chunks, "chars": total_chars}


class ContextCompressor:
    MAX_CHARS = 10000

    @classmethod
    def compress(cls, chunks: list[dict], query: str, max_chars: int = None) -> str:
        if max_chars is None:
            max_chars = cls.MAX_CHARS
        if not chunks:
            return ""
        if sum(len(c["content"]) for c in chunks) <= max_chars:
            return cls._format(chunks)
        selected = []
        total = 0
        for c in chunks:
            add = len(c["content"]) + 50
            if total + add > max_chars:
                remaining = max_chars - total
                if remaining > 200:
                    selected.append(c["content"][:remaining])
                    total += remaining
                break
            selected.append(c["content"])
            total += add
        return cls._format([{"content": s} for s in selected])

    @staticmethod
    def _format(chunks: list[dict]) -> str:
        parts = []
        for i, c in enumerate(chunks):
            parts.append(f"[上下文 {i+1}]\n{c['content']}\n")
        return "\n".join(parts)
