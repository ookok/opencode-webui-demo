from __future__ import annotations

import json
from typing import AsyncIterator

import aiohttp

from app.providers.base import BaseProvider, ProviderConfig


class OpenAIProvider(BaseProvider):
    def __init__(self, config: ProviderConfig):
        self.base_url = config.base_url or "https://api.openai.com/v1"
        self.api_key = config.api_key
        self.model = config.model or "gpt-4o-mini"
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
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        async with s.post(
            f"{self.base_url}/chat/completions",
            json=body,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=180),
        ) as resp:
            if resp.status != 200:
                err = await resp.text()
                yield f"\n[OpenAI error: HTTP {resp.status} - {err[:200]}]"
                return

            async for line in resp.content:
                text = line.decode("utf-8", errors="replace").strip()
                if not text or text == "data: [DONE]":
                    continue
                if text.startswith("data: "):
                    try:
                        data = json.loads(text[6:])
                        delta = data.get("choices", [{}])[0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            yield content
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
            async with s.get(
                f"{self.base_url}/models",
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=aiohttp.ClientTimeout(total=5),
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return [{"id": m["id"], "name": m["id"]} for m in data.get("data", [])]
        except Exception:
            pass
        return [{"id": "gpt-4o-mini", "name": "GPT-4o Mini"}]
