from __future__ import annotations

import json
from typing import AsyncIterator

import aiohttp

from app.providers.base import BaseProvider, ProviderConfig

STREAM_CHUNK_SIZE = 64


class OpenCodeProvider(BaseProvider):
    def __init__(self, config: ProviderConfig):
        self.base_url = config.base_url
        self.model = config.model or "minimax-m2.5-free"
        self._http = config.http_session
        self._session_id: str | None = None

    async def _http_session(self) -> aiohttp.ClientSession:
        if self._http is None or self._http.closed:
            self._http = aiohttp.ClientSession()
        return self._http

    async def _ensure_session(self) -> str:
        if self._session_id:
            return self._session_id
        s = await self._http_session()
        async with s.post(
            f"{self.base_url}/session",
            json={},
            timeout=aiohttp.ClientTimeout(total=10),
        ) as resp:
            if resp.status != 200:
                raise RuntimeError(f"Failed to create session: HTTP {resp.status}")
            data = await resp.json()
            self._session_id = data.get("id")
            if not self._session_id:
                raise RuntimeError("No session ID in response")
            return self._session_id

    async def stream(self, messages: list[dict], model: str | None = None, **kwargs) -> AsyncIterator[str]:
        session_id = await self._ensure_session()
        system = (
            "你是一个通用的 AI 助手，请用简洁流畅的中文回答用户问题。\n"
            "你收到消息时，系统会自动通过 RAG（检索增强生成）从本地代码库中检索相关上下文并附在用户问题之前。\n"
            "你可以基于检索到的上下文回答用户关于代码库的问题。\n"
            "如果你需要创建或修改文件，请在回答中使用以下格式：\n"
            "```文件写操作: relative/path/to/file\n"
            "文件内容\n"
            "```\n"
            "用户可以在界面上查看差异并应用你的修改。\n"
            "对于大型代码文件，RAG会检索最相关的片段而非完整文件。"
        )
        parts = [{"type": "text", "text": system}]
        effective_model = model or self.model
        for m in messages:
            if m["role"] == "user":
                parts.append({"type": "text", "text": m["content"]})

        body = {
            "parts": parts,
            "model": {"modelID": effective_model, "providerID": "opencode"},
            "agent": "build",
        }

        s = await self._http_session()
        full_text = ""
        async with s.post(
            f"{self.base_url}/session/{session_id}/message",
            json=body,
            timeout=aiohttp.ClientTimeout(total=180),
        ) as resp:
            if resp.status != 200:
                err = await resp.text()
                yield f"\n[OpenCode error: HTTP {resp.status} - {err[:200]}]"
                return

            buf = b""
            async for chunk in resp.content.iter_any():
                buf += chunk
                try:
                    data = json.loads(buf)
                    for part in data.get("parts", []):
                        if part.get("type") == "text" and part.get("text"):
                            full_text += part["text"]
                            if len(full_text) >= STREAM_CHUNK_SIZE:
                                yield full_text
                                full_text = ""
                    buf = b""
                except (json.JSONDecodeError, ValueError):
                    continue

        if full_text:
            yield full_text

    async def chat(self, messages: list[dict], **kwargs) -> str:
        full = ""
        async for chunk in self.stream(messages, **kwargs):
            full += chunk
        return full

    async def cleanup(self):
        if self._http and not self._http.closed:
            await self._http.close()

    async def list_models(self) -> list[dict]:
        MODELS = [
            {"id": "minimax-m2.5-free", "name": "MiniMax M2.5 Free"},
            {"id": "nemotron-3-super-free", "name": "Nemotron 3 Super Free"},
            {"id": "big-pickle", "name": "Big Pickle"},
        ]
        return MODELS
