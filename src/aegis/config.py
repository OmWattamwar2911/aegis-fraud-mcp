"""Application configuration loaded from environment variables."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AegisSettings(BaseSettings):
    """Runtime settings for aegis-fraud-mcp."""

    model_config = SettingsConfigDict(
        env_prefix="AEGIS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    sql_backend: Literal["sqlite", "postgres"] = "sqlite"
    db_path: Path = Path("data/aegis_fraud.db")
    postgres_dsn: str = ""

    graph_backend: Literal["networkx", "neo4j"] = "networkx"
    neo4j_uri: str = ""

    llm_mode: Literal["mock", "ollama", "openai_compat", "anthropic"] = "mock"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"
    frontier_provider: Literal["openai_compat", "anthropic"] = "openai_compat"
    frontier_base_url: str = "https://api.openai.com/v1"
    frontier_model: str = "gpt-4o-mini"
    frontier_api_key: str = Field(default="", repr=False)

    tier0_low_threshold: float = 0.15
    tier0_high_threshold: float = 0.95
    high_dollar_usd: float = 10_000.0

    traces_dir: Path = Path("traces")
    dpo_output_path: Path = Path("data/dpo_feedback/preferences.jsonl")


def get_settings() -> AegisSettings:
    """Return a fresh AegisSettings instance."""
    return AegisSettings()
