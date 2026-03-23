"""설정 파일 로더."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from app.schemas.config import (
    AgentConfig,
    AppConfig,
    OrchestratorConfig,
    ProviderConfig,
    ResearchConfig,
    ProviderType,
)


def resolve_config_path(config_path: str | None = None) -> Path:
    """사용할 설정 파일 경로를 반환."""
    if config_path:
        return Path(config_path)

    for default_path in ["config/settings.yaml", "settings.yaml"]:
        candidate = Path(default_path)
        if candidate.exists():
            return candidate

    return Path("config/settings.yaml")


def load_config(config_path: str | None = None) -> AppConfig:
    """YAML 설정 파일과 환경변수에서 설정을 로드."""
    load_dotenv()

    resolved_path = resolve_config_path(config_path)

    if config_path and resolved_path.exists():
        raw = yaml.safe_load(resolved_path.read_text(encoding="utf-8"))
        return _parse_config(raw)

    # 기본 경로 탐색
    if resolved_path.exists():
        raw = yaml.safe_load(resolved_path.read_text(encoding="utf-8"))
        return _parse_config(raw)

    # 설정 파일 없으면 기본값 + 환경변수
    return _default_config_with_env()


def _parse_config(raw: dict) -> AppConfig:
    """YAML dict를 AppConfig로 변환."""
    providers: dict[ProviderType, ProviderConfig] = {}
    for name, pcfg in raw.get("providers", {}).items():
        pt = ProviderType(name)
        if pcfg:
            pcfg = _normalize_provider_dict(pcfg)
        cfg = ProviderConfig(**pcfg) if pcfg else ProviderConfig()
        # 환경변수 오버라이드
        cfg = _apply_env_to_provider(pt, cfg)
        providers[pt] = cfg

    agents: dict[str, AgentConfig] = {}
    for name, acfg in raw.get("agents", {}).items():
        if isinstance(acfg.get("provider"), str):
            acfg["provider"] = ProviderType(acfg["provider"])
        agents[name] = AgentConfig(**acfg)

    orch_raw = raw.get("orchestrator", {})
    orchestrator = OrchestratorConfig(**orch_raw) if orch_raw else OrchestratorConfig()
    research_raw = raw.get("research", {})
    research = ResearchConfig(**research_raw) if research_raw else ResearchConfig()

    return AppConfig(
        providers=providers,
        agents=agents,
        orchestrator=orchestrator,
        research=research,
    )


def _apply_env_to_provider(pt: ProviderType, cfg: ProviderConfig) -> ProviderConfig:
    """환경변수에서 API 키와 base_url을 오버라이드."""
    env_map: dict[ProviderType, tuple[str, str]] = {
        ProviderType.OPENAI: ("OPENAI_API_KEY", "OPENAI_BASE_URL"),
        ProviderType.ANTHROPIC: ("ANTHROPIC_API_KEY", ""),
        ProviderType.GEMINI: ("GEMINI_API_KEY", ""),
        ProviderType.OPENROUTER: ("OPENROUTER_API_KEY", "OPENROUTER_BASE_URL"),
        ProviderType.OLLAMA: ("", "OLLAMA_BASE_URL"),
        ProviderType.LMSTUDIO: ("", "LMSTUDIO_BASE_URL"),
        ProviderType.VLLM: ("VLLM_API_KEY", "VLLM_BASE_URL"),
    }
    key_env, url_env = env_map.get(pt, ("", ""))
    if key_env and not cfg.api_key:
        cfg.api_key = _sanitize_env_value(os.getenv(key_env, ""))
    if url_env and not cfg.base_url:
        cfg.base_url = _sanitize_env_value(os.getenv(url_env, ""))
    return cfg


def _default_config_with_env() -> AppConfig:
    """환경변수만으로 기본 설정 생성."""
    config = AppConfig.default()
    for pt in config.providers:
        config.providers[pt] = _apply_env_to_provider(pt, config.providers[pt])
    return config


def apply_overrides(config: AppConfig, overrides: list[str]) -> AppConfig:
    """CLI --set 오버라이드를 적용. 예: agents.critic.provider=ollama"""
    for override in overrides:
        if "=" not in override:
            continue
        key_path, value = override.split("=", 1)
        parts = key_path.split(".")

        if len(parts) == 3 and parts[0] == "agents":
            agent_name = parts[1]
            field = parts[2]
            if agent_name in config.agents:
                agent_cfg = config.agents[agent_name]
                if field == "provider":
                    agent_cfg.provider = ProviderType(value)
                elif field == "model":
                    agent_cfg.model = value
                elif field == "temperature":
                    agent_cfg.temperature = float(value)
                elif field == "max_tokens":
                    agent_cfg.max_tokens = int(value)
                elif field == "enabled":
                    agent_cfg.enabled = value.lower() in ("true", "1", "yes")

        elif len(parts) == 2 and parts[0] == "orchestrator":
            field = parts[1]
            if field == "discussion_rounds":
                config.orchestrator.discussion_rounds = int(value)
            elif field == "critic_rounds":
                config.orchestrator.critic_rounds = int(value)
            elif field == "enable_streaming":
                config.orchestrator.enable_streaming = value.lower() in ("true", "1")

    return config


def apply_runtime_config_text(config: AppConfig, raw_text: str | None) -> AppConfig:
    """UI에서 입력한 YAML 설정을 현재 config에 병합."""
    if not raw_text or not raw_text.strip():
        return config

    loaded = yaml.safe_load(raw_text)
    if not loaded:
        return config
    if not isinstance(loaded, dict):
        raise ValueError("런타임 설정은 YAML 객체 형식이어야 합니다.")

    merged = config.model_dump(mode="python")
    _deep_merge(merged, loaded)
    return _parse_config(merged)


def save_runtime_config_text(raw_text: str, config_path: str | None = None) -> Path:
    """UI에서 편집한 YAML 설정을 설정 파일에 저장."""
    loaded = yaml.safe_load(raw_text) if raw_text.strip() else {}
    if loaded is None:
        loaded = {}
    if not isinstance(loaded, dict):
        raise ValueError("런타임 설정은 YAML 객체 형식이어야 합니다.")

    resolved_path = resolve_config_path(config_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    yaml_text = yaml.safe_dump(loaded, allow_unicode=True, sort_keys=False)
    resolved_path.write_text(yaml_text, encoding="utf-8")
    return resolved_path


def save_provider_api_keys(
    openai_api_key: str,
    anthropic_api_key: str,
    config_path: str | None = None,
) -> Path:
    """OpenAI/Anthropic API 키를 기존 설정 파일에 병합 저장."""
    resolved_path = resolve_config_path(config_path)
    raw: dict[str, Any] = {}
    if resolved_path.exists():
        loaded = yaml.safe_load(resolved_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            raw = loaded

    providers = raw.setdefault("providers", {})
    openai_cfg = providers.setdefault("openai", {})
    anthropic_cfg = providers.setdefault("anthropic", {})
    if not isinstance(openai_cfg, dict):
        openai_cfg = {}
        providers["openai"] = openai_cfg
    if not isinstance(anthropic_cfg, dict):
        anthropic_cfg = {}
        providers["anthropic"] = anthropic_cfg

    openai_cfg["api_key"] = openai_api_key.strip()
    anthropic_cfg["api_key"] = anthropic_api_key.strip()

    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    yaml_text = yaml.safe_dump(raw, allow_unicode=True, sort_keys=False)
    resolved_path.write_text(yaml_text, encoding="utf-8")
    return resolved_path


def _deep_merge(target: dict[str, Any], updates: dict[str, Any]) -> None:
    """중첩 dict를 재귀 병합."""
    for key, value in updates.items():
        if (
            key in target
            and isinstance(target[key], dict)
            and isinstance(value, dict)
        ):
            _deep_merge(target[key], value)
        else:
            target[key] = value


def _normalize_provider_dict(raw: dict[str, Any]) -> dict[str, Any]:
    """Provider 설정에서 null을 기본 문자열 값으로 정규화."""
    normalized = dict(raw)
    for key in ("api_key", "base_url"):
        if normalized.get(key) is None:
            normalized[key] = ""
    return normalized


def _sanitize_env_value(value: str | None) -> str:
    """예시용 placeholder 환경변수 값은 비어있는 값으로 취급."""
    cleaned = (value or "").strip()
    if not cleaned:
        return ""

    placeholders = {
        "sk-your-openai-key",
        "sk-ant-your-anthropic-key",
        "your-openrouter-key",
        "your-gemini-key",
        "your-vllm-key",
    }
    if cleaned in placeholders:
        return ""
    return cleaned
