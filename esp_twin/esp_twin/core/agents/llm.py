"""LiteLLM üzerinden model çağrısı.

litellm'in içe aktarılması birkaç saniye sürdüğü için yalnızca çağrı anında yüklenir.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from ..secrets import KeyStore
from ..settings import AgentConfig, AppSettings
from .providers import get_provider


def model_string(cfg: AgentConfig) -> str:
    """AgentConfig → LiteLLM model adı ("anthropic/claude-..." gibi)."""
    model = cfg.model.strip()
    if not model:
        raise ValueError("Model adı boş.")
    prefix = f"{cfg.provider}/"
    return model if model.startswith(prefix) else prefix + model


def completion_kwargs(
    cfg: AgentConfig,
    settings: AppSettings,
    keystore: KeyStore | None,
    api_key: str | None = None,
) -> dict[str, Any]:
    """litellm.completion için model / api_key / api_base argümanlarını hazırlar.

    api_key verilmezse keyring'den okunur.
    """
    provider = get_provider(cfg.provider)
    kwargs: dict[str, Any] = {"model": model_string(cfg)}
    if provider.needs_key:
        key = api_key or (keystore.get_key(provider.id) if keystore else None)
        if not key:
            raise ValueError(f"{provider.label} için API anahtarı kayıtlı değil.")
        kwargs["api_key"] = key
    if provider.id == "ollama":
        kwargs["api_base"] = settings.ollama_base_url
    return kwargs


def complete(messages: list[dict], **kwargs: Any) -> str:
    """Tek bir sohbet tamamlaması yapar ve metni döner."""
    import litellm  # yavaş içe aktarma: yalnızca gerektiğinde

    response = litellm.completion(messages=messages, **kwargs)
    return response.choices[0].message.content or ""


def test_connection(
    cfg: AgentConfig,
    settings: AppSettings,
    keystore: KeyStore | None,
    api_key: str | None = None,
    timeout: float = 30.0,
) -> tuple[bool, str]:
    """Modele kısa bir istek atar. (başarılı mı, mesaj) döner; asla hata fırlatmaz."""
    try:
        kwargs = completion_kwargs(cfg, settings, keystore, api_key)
        reply = complete(
            [{"role": "user", "content": "Reply with the single word: OK"}],
            max_tokens=16,
            timeout=timeout,
            **kwargs,
        )
    except Exception as exc:
        text = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
        return False, text[:300]
    return True, f"Bağlantı başarılı ({kwargs['model']}): {reply.strip()[:60]}"


def list_ollama_models(base_url: str, timeout: float = 2.0) -> list[str]:
    """Yerel Ollama sunucusundaki modelleri listeler. Ulaşılamazsa boş liste döner."""
    url = base_url.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 (yerel adres)
            data = json.load(resp)
    except Exception:
        return []
    return sorted(m.get("name", "") for m in data.get("models", []) if m.get("name"))
