import json

import pytest

from esp_twin.core.agents import AgentRole
from esp_twin.core.agents import llm
from esp_twin.core.secrets import KeyStore
from esp_twin.core.settings import AgentConfig, AppSettings, SettingsStore


def test_defaults_when_file_missing(tmp_path):
    settings = SettingsStore(tmp_path / "settings.json").load()
    assert set(settings.agents) == set(AgentRole)


def test_roundtrip(tmp_path):
    store = SettingsStore(tmp_path / "alt" / "settings.json")
    s = AppSettings()
    s.agents[AgentRole.ELECTRONICS] = AgentConfig("ollama", "llama3.2")
    s.ollama_base_url = "http://192.168.1.5:11434"
    store.save(s)
    loaded = store.load()
    assert loaded.agents[AgentRole.ELECTRONICS] == AgentConfig("ollama", "llama3.2")
    assert loaded.ollama_base_url == "http://192.168.1.5:11434"


def test_corrupt_or_invalid_file_falls_back(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{bozuk")
    assert SettingsStore(path).load().agents == AppSettings().agents
    path.write_text(json.dumps({"agents": {"model": {"provider": "yok", "model": "x"}}}))
    assert SettingsStore(path).load().agents[AgentRole.MODEL] == AppSettings().agents[AgentRole.MODEL]


def test_keys_go_to_keyring_not_json(tmp_path, memory_keyring):
    ks = KeyStore()
    ks.set_key("anthropic", "  sk-gizli-123  ")
    store = SettingsStore(tmp_path / "settings.json")
    store.save(AppSettings())
    assert "sk-gizli" not in store.path.read_text()
    assert memory_keyring.store[("esp-twin", "anthropic")] == "sk-gizli-123"
    assert ks.has_key("anthropic") and not ks.has_key("openai")
    ks.delete_key("anthropic")
    ks.delete_key("anthropic")  # ikinci silme hata vermez
    assert not ks.has_key("anthropic")
    with pytest.raises(ValueError):
        ks.set_key("openai", "   ")


def test_model_string():
    assert llm.model_string(AgentConfig("anthropic", "claude-sonnet-5-5")) == "anthropic/claude-sonnet-5-5"
    assert llm.model_string(AgentConfig("gemini", "gemini/gemini-pro-latest")) == "gemini/gemini-pro-latest"
    with pytest.raises(ValueError):
        llm.model_string(AgentConfig("openai", "  "))


def test_completion_kwargs(memory_keyring):
    ks = KeyStore()
    settings = AppSettings(ollama_base_url="http://pc:11434")
    with pytest.raises(ValueError, match="anahtar"):
        llm.completion_kwargs(AgentConfig("openai", "gpt-5.5"), settings, ks)
    ks.set_key("openai", "sk-o")
    kw = llm.completion_kwargs(AgentConfig("openai", "gpt-5.5"), settings, ks)
    assert kw == {"model": "openai/gpt-5.5", "api_key": "sk-o"}
    # Formda yazılmış (henüz kaydedilmemiş) anahtar önceliklidir
    kw = llm.completion_kwargs(AgentConfig("openai", "gpt-5.5"), settings, ks, api_key="sk-yeni")
    assert kw["api_key"] == "sk-yeni"
    kw = llm.completion_kwargs(AgentConfig("ollama", "llama3.2"), settings, ks)
    assert kw == {"model": "ollama/llama3.2", "api_base": "http://pc:11434"}


def test_test_connection_reports_errors_without_raising(memory_keyring, monkeypatch):
    ok, msg = llm.test_connection(AgentConfig("anthropic", "claude-haiku-5-5"), AppSettings(), KeyStore())
    assert not ok and "anahtar" in msg

    monkeypatch.setattr(llm, "complete", lambda messages, **kw: "OK")
    KeyStore().set_key("anthropic", "sk-a")
    ok, msg = llm.test_connection(AgentConfig("anthropic", "claude-haiku-5-5"), AppSettings(), KeyStore())
    assert ok and "anthropic/claude-haiku-5-5" in msg


def test_ollama_unreachable_returns_empty():
    assert llm.list_ollama_models("http://127.0.0.1:9", timeout=0.5) == []


def test_stubs_raise_not_implemented():
    from esp_twin.core.emulator import Esp32Emulator
    from esp_twin.core.sim import PhysicsSimulator, TheorySimulator

    with pytest.raises(NotImplementedError):
        Esp32Emulator("fw.bin").start()
    with pytest.raises(NotImplementedError):
        TheorySimulator().step({})
    with pytest.raises(NotImplementedError):
        PhysicsSimulator().step(0.01)
