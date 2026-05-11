from __future__ import annotations

import json
from typing import AsyncIterator

import aiohttp

from app.providers.base import BaseProvider, ProviderConfig


class OllamaProvider(BaseProvider):
    def __init__(self, config: ProviderConfig):
        self.base_url = config.base_url or "http://127.0.0.1:11434"
        self.model = config.model or "llama3.2"
        self._http = config.http_session

    async def _http_session(self) -> aiohttp.ClientSession:
        if self._http is None or self._http.closed:
            self._http = aiohttp.ClientSession()
        return self._http

    async def stream(self, messages: list[dict], model: str | None = None, **kwargs) -> AsyncIterator[str]:
        s = await self._http_session()
        effective_model = model or self.model
        body = {
            "model": effective_model,
            "messages": messages,
            "stream": True,
        }
        async with s.post(
            f"{self.base_url}/api/chat",
            json=body,
            timeout=aiohttp.ClientTimeout(total=180),
        ) as resp:
            if resp.status != 200:
                err = await resp.text()
                yield f"\n[Ollama error: HTTP {resp.status} - {err[:200]}]"
                return

            async for line in resp.content:
                text = line.decode("utf-8", errors="replace").strip()
                if not text:
                    continue
                try:
                    data = json.loads(text)
                    content = data.get("message", {}).get("content", "")
                    if content:
                        yield content
                    if data.get("done"):
                        break
                except json.JSONDecodeError:
                    continue

    async def chat(self, messages: list[dict], **kwargs) -> str:
        full = ""
        async for chunk in self.stream(messages, **kwargs):
            full += chunk
        return full

    async def cleanup(self):
        if self._http and not self._http.closed:
            await self._http.close()

    async def list_models(self) -> list[dict]:
        s = await self._http_session()
        try:
            async with s.get(f"{self.base_url}/api/tags", timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return [{"id": m["name"], "name": m["name"]} for m in data.get("models", [])]
        except Exception:
            pass
        return [{"id": "llama3.2", "name": "Llama 3.2"}]
