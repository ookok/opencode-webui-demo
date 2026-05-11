from typing import AsyncIterator, Protocol

import aiohttp


class ProviderConfig:
    def __init__(self, base_url: str = "", api_key: str = "", model: str = "",
                 http_session: aiohttp.ClientSession | None = None):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.http_session = http_session


class BaseProvider(Protocol):
    async def stream(self, messages: list[dict], model: str | None = None, **kwargs) -> AsyncIterator[str]:
        ...

    async def chat(self, messages: list[dict], **kwargs) -> str:
        ...

    async def cleanup(self):
        ...

    async def list_models(self) -> list[dict]:
        ...
