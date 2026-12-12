"""Uygulama ayarları (JSON). API anahtarları burada TUTULMAZ, bkz. secrets.py."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from platformdirs import user_config_dir

from esp_twin import APP_ID

from .agents.providers import DEFAULT_OLLAMA_URL, PROVIDERS
from .agents.roles import AgentRole

DEFAULT_SMALL_PART_FACES = 50


@dataclass
class AgentConfig:
    provider: str
    model: str

    def to_dict(self) -> dict:
        return {"provider": self.provider, "model": self.model}

    @classmethod
    def from_dict(cls, data: dict, fallback: "AgentConfig") -> "AgentConfig":
        provider = data.get("provider")
        model = data.get("model")
        if provider not in PROVIDERS or not isinstance(model, str) or not model.strip():
            return AgentConfig(fallback.provider, fallback.model)
        return cls(provider, model.strip())


def default_agent_configs() -> dict[AgentRole, AgentConfig]:
    return {
        AgentRole.MODEL: AgentConfig("anthropic", "claude-sonnet-5-5"),
        AgentRole.ELECTRONICS: AgentConfig("anthropic", "claude-sonnet-5-5"),
        AgentRole.AUDITOR: AgentConfig("anthropic", "claude-haiku-5-5"),
    }


@dataclass
class AppSettings:
    agents: dict[AgentRole, AgentConfig] = field(default_factory=default_agent_configs)
    ollama_base_url: str = DEFAULT_OLLAMA_URL
    # Bu sayıdan az üçgenli parçalar listede tek satırda gruplanır (1 = gruplama yok)
    small_part_faces: int = DEFAULT_SMALL_PART_FACES

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "agents": {role.value: cfg.to_dict() for role, cfg in self.agents.items()},
            "ollama_base_url": self.ollama_base_url,
            "small_part_faces": self.small_part_faces,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AppSettings":
        defaults = default_agent_configs()
        raw_agents = data.get("agents") if isinstance(data.get("agents"), dict) else {}
        agents = {
            role: AgentConfig.from_dict(raw_agents.get(role.value) or {}, defaults[role])
            for role in AgentRole
        }
        url = data.get("ollama_base_url")
        if not isinstance(url, str) or not url.strip():
            url = DEFAULT_OLLAMA_URL
        small = data.get("small_part_faces")
        if not isinstance(small, int) or isinstance(small, bool) or small < 1:
            small = DEFAULT_SMALL_PART_FACES
        return cls(agents=agents, ollama_base_url=url.strip(), small_part_faces=small)


def default_settings_path() -> Path:
    return Path(user_config_dir(APP_ID, appauthor=False)) / "settings.json"


class SettingsStore:
    """Ayarları JSON dosyasına yazar/okur. Bozuk dosyada varsayılanlara döner."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_settings_path()

    def load(self) -> AppSettings:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return AppSettings()
        if not isinstance(data, dict):
            return AppSettings()
        return AppSettings.from_dict(data)

    def save(self, settings: AppSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(settings.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)
