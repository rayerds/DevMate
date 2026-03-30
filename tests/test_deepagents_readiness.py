from __future__ import annotations

from pathlib import Path

from devmate.config import AppConfig
from devmate.deepagents_runtime import DeepAgentsRuntime


def test_deepagents_runtime_uses_workspace_and_skills(tmp_path: Path):
    config = AppConfig.model_validate(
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
                "langchain_tracing_v2": False,
                "langchain_api_key": "langsmith-key",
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

    runtime = DeepAgentsRuntime(
        config=config,
        workspace=Path(config.workspace.output_dir),
        skills_dir=Path(config.skills.skills_dir),
    )

    assert runtime.enabled is True
    assert runtime.workspace == Path(config.workspace.output_dir).resolve()
    assert runtime.skills_dir == Path(config.skills.skills_dir).resolve()



def test_workspace_paths_are_scoped(tmp_path: Path):
    config = AppConfig.model_validate(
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
                "langchain_tracing_v2": False,
                "langchain_api_key": "langsmith-key",
            },
            "skills": {
                "skills_dir": str(tmp_path / ".skills"),
                "auto_save": False,
            },
            "deepagents": {"enabled": True, "timeout_seconds": 10, "max_model_steps": 5},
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
    runtime = DeepAgentsRuntime(
        config=config,
        workspace=Path(config.workspace.output_dir),
        skills_dir=Path(config.skills.skills_dir),
    )
    message = runtime._scoped_user_message("build hiking site")
    assert "/index.html" in message
    assert "/app/workspace" in message
    assert "*.{html,css,js}" in message
