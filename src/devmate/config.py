"""Configuration loading for DevMate."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import tomllib
from pydantic import BaseModel, Field, field_validator


class ModelConfig(BaseModel):
    ai_base_url: str
    api_key: str
    model_name: str
    planning_model_name: str
    embedding_endpoint_url: str
    embedding_api_key: str
    embedding_group_id: str
    embedding_model_name: str
    embedding_document_type: str = Field(default="db")
    embedding_query_type: str = Field(default="query")
    temperature: float = Field(default=1.0)
    reasoning_split: bool = Field(default=True)

    @field_validator("temperature")
    @classmethod
    def validate_temperature(cls, value: float) -> float:
        """Validate MiniMax-compatible temperature range."""
        if not 0.0 < value <= 1.0:
            raise ValueError("temperature must be in the range (0.0, 1.0]")
        return value


class SearchConfig(BaseModel):
    tavily_api_key: str
    mcp_url: str
    max_results: int = Field(default=5)


class LangSmithConfig(BaseModel):
    langchain_tracing_v2: bool = Field(default=True)
    langchain_api_key: str
    project: str = Field(default="devmate")
    endpoint: str = Field(default="https://api.smith.langchain.com")

    @property
    def tracing_enabled(self) -> bool:
        return bool(self.langchain_tracing_v2)


class SkillsConfig(BaseModel):
    skills_dir: str = Field(default=".skills")
    auto_save: bool = Field(default=True)


class DeepAgentsConfig(BaseModel):
    enabled: bool = Field(default=True)
    timeout_seconds: int = Field(default=200)
    max_model_steps: int = Field(default=18)


class RagConfig(BaseModel):
    collection_name: str = Field(default="devmate_docs")
    chroma_host: str = Field(default="localhost")
    chroma_port: int = Field(default=8000)
    docs_dir: str = Field(default="docs")
    chunk_size: int = Field(default=800)
    chunk_overlap: int = Field(default=120)


class WorkspaceConfig(BaseModel):
    output_dir: str = Field(default="workspace")


class AppConfig(BaseModel):
    model: ModelConfig
    search: SearchConfig
    langsmith: LangSmithConfig
    skills: SkillsConfig
    deepagents: DeepAgentsConfig = Field(default_factory=DeepAgentsConfig)
    rag: RagConfig
    workspace: WorkspaceConfig


DEFAULT_CONFIG_PATH = Path("config.toml")


def load_config(config_path: str | Path = DEFAULT_CONFIG_PATH) -> AppConfig:
    """Load app config from TOML."""
    path = Path(config_path)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return AppConfig(**data)


def config_to_env(config: AppConfig) -> dict[str, str]:
    """Expose observability values as environment variables.

    Set both the legacy LANGCHAIN_* variables and the current LANGSMITH_*
    variables so tracing works across SDK versions.
    """
    tracing_value = str(config.langsmith.tracing_enabled).lower()
    api_key = config.langsmith.langchain_api_key
    project = config.langsmith.project
    endpoint = config.langsmith.endpoint
    return {
        "LANGCHAIN_TRACING_V2": tracing_value,
        "LANGCHAIN_API_KEY": api_key,
        "LANGCHAIN_PROJECT": project,
        "LANGCHAIN_ENDPOINT": endpoint,
        "LANGSMITH_TRACING": tracing_value,
        "LANGSMITH_API_KEY": api_key,
        "LANGSMITH_PROJECT": project,
        "LANGSMITH_ENDPOINT": endpoint,
        "LANGCHAIN_CALLBACKS_BACKGROUND": "false",
    }


def to_plain_dict(model: BaseModel) -> dict[str, Any]:
    """Convert a Pydantic model to a plain dictionary."""
    return model.model_dump()
