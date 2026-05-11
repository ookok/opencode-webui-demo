from app.providers.base import BaseProvider, ProviderConfig
from app.providers.opencode import OpenCodeProvider
from app.providers.openai import OpenAIProvider
from app.providers.ollama import OllamaProvider

PROVIDER_REGISTRY: dict[str, type[BaseProvider]] = {
    "opencode": OpenCodeProvider,
    "openai": OpenAIProvider,
    "ollama": OllamaProvider,
}

__all__ = ["BaseProvider", "ProviderConfig", "OpenCodeProvider", "OpenAIProvider", "OllamaProvider", "PROVIDER_REGISTRY"]
