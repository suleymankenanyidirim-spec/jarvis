"""LiteLLM sağlayıcıları ve önerilen modeller.

Öneri listeleri yalnızca başlangıç içindir; ayarlar ekranında her model adı elle
yazılabilir. LiteLLM biçimi: "<sağlayıcı>/<model>".
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    needs_key: bool
    env_var: str | None = None
    suggested_models: tuple[str, ...] = field(default_factory=tuple)


PROVIDERS: dict[str, Provider] = {
    p.id: p
    for p in (
        Provider(
            "anthropic",
            "Claude (Anthropic)",
            True,
            "ANTHROPIC_API_KEY",
            ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"),
        ),
        Provider(
            "openai",
            "OpenAI",
            True,
            "OPENAI_API_KEY",
            ("gpt-5.5", "gpt-5.4", "gpt-5.4-mini"),
        ),
        Provider(
            "gemini",
            "Google Gemini",
            True,
            "GEMINI_API_KEY",
            ("gemini-pro-latest", "gemini-flash-latest", "gemini-flash-lite-latest"),
        ),
        Provider(
            "ollama",
            "Ollama (yerel)",
            False,
            None,
            ("llama3.2", "qwen2.5vl", "llava"),
        ),
    )
}

DEFAULT_OLLAMA_URL = "http://localhost:11434"


def get_provider(provider_id: str) -> Provider:
    try:
        return PROVIDERS[provider_id]
    except KeyError:
        raise ValueError(f"Bilinmeyen sağlayıcı: {provider_id}") from None
