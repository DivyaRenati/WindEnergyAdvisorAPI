"""Environment configuration for Azure OpenAI, Anthropic, and weather lookup."""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    azure_endpoint: str
    azure_api_key: str
    azure_deployment: str
    azure_api_version: str
    anthropic_api_key: str
    anthropic_model: str
    llm_timeout_s: float
    weather_timeout_s: float

    @property
    def is_llm_configured(self) -> bool:
        if self.llm_provider == "azure_openai":
            return bool(self.azure_endpoint and self.azure_api_key and self.azure_deployment)
        if self.llm_provider == "anthropic":
            return bool(self.anthropic_api_key and self.anthropic_model)
        return False


def get_settings() -> Settings:
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "azure_openai").strip().lower(),
        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", "").strip().rstrip("/"),
        azure_api_key=os.getenv("AZURE_OPENAI_API_KEY", "").strip(),
        azure_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini").strip(),
        azure_api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21").strip(),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
        anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest").strip(),
        llm_timeout_s=float(os.getenv("LLM_TIMEOUT_S", "30")),
        weather_timeout_s=float(os.getenv("WEATHER_TIMEOUT_S", "8")),
    )
