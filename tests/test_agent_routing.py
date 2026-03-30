from __future__ import annotations

from pathlib import Path

import pytest

from devmate.agent import DevMateAgent
from devmate.config import AppConfig, config_to_env


@pytest.fixture
def app_config(tmp_path: Path) -> AppConfig:
    return AppConfig.model_validate(
        {
            "model": {
                "ai_base_url": "https://example.com/v1",
                "api_key": "test-key",
                "model_name": "test-model",
                "planning_model_name": "test-model",
                "embedding_endpoint_url": "https://example.com/embeddings",
                "embedding_api_key": "embed-key",
                "embedding_group_id": "group-id",
                "embedding_model_name": "embed-model",
                "temperature": 1.0,
                "reasoning_split": False,
            },
            "search": {
                "tavily_api_key": "tavily-key",
                "mcp_url": "http://example.com/mcp",
                "max_results": 5,
            },
            "langsmith": {
                "langchain_tracing_v2": True,
                "langchain_api_key": "langsmith-key",
                "project": "devmate-test",
                "endpoint": "https://api.smith.langchain.com",
            },
            "skills": {
                "skills_dir": str(tmp_path / ".skills"),
                "auto_save": False,
            },
            "deepagents": {"enabled": True},
            "rag": {
                "collection_name": "test-collection",
                "chroma_host": "localhost",
                "chroma_port": 9999,
                "docs_dir": str(tmp_path / "docs"),
            },
            "workspace": {
                "output_dir": str(tmp_path / "workspace"),
            },
        }
    )


@pytest.mark.asyncio
async def test_deepagents_is_preferred_for_hiking_requests(monkeypatch, app_config):
    agent = DevMateAgent(app_config)

    async def fake_build_tools():
        return []

    async def fake_deepagents_run(tools, user_message):
        return {"mode": "deepagents", "output_dir": str(agent.workspace), "response": {"ok": True, "message": user_message}}

    async def fail_hiking(_):
        raise AssertionError("hiking fallback should not run when deepagents is enabled")

    monkeypatch.setattr(agent, "_build_tools", fake_build_tools)
    monkeypatch.setattr(agent.deepagents_runtime, "run", fake_deepagents_run)
    monkeypatch.setattr(agent, "_run_hiking_flow", fail_hiking)

    result = await agent.run("我想构建一个展示附近徒步路线的网站项目。")

    assert result["mode"] == "deepagents"


def test_config_to_env_sets_langsmith_and_langchain_aliases(app_config):
    env = config_to_env(app_config)
    assert env["LANGSMITH_TRACING"] == "true"
    assert env["LANGSMITH_API_KEY"] == "langsmith-key"
    assert env["LANGSMITH_PROJECT"] == "devmate-test"
    assert env["LANGSMITH_ENDPOINT"] == "https://api.smith.langchain.com"
    assert env["LANGCHAIN_TRACING_V2"] == "true"
    assert env["LANGCHAIN_API_KEY"] == "langsmith-key"
