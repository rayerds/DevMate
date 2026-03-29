"""End-to-end test for the hiking site scenario."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from devmate.agent import DevMateAgent
from devmate.config import AppConfig


class FakeTool:
    def __init__(self, name: str, handler):
        self.name = name
        self._handler = handler

    async def ainvoke(self, payload):
        return self._handler(payload)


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
                "langchain_tracing_v2": False,
                "langchain_api_key": "langsmith-key",
            },
            "skills": {
                "skills_dir": str(tmp_path / ".skills"),
                "auto_save": False,
            },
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
async def test_hiking_flow_calls_tools_and_generates_files(monkeypatch, app_config, caplog):
    caplog.set_level(logging.INFO)
    tool_calls: list[str] = []

    def fake_search_web(payload):
        tool_calls.append(f"search_web:{payload['query']}")
        return "Leaflet is commonly used for interactive trail maps."

    def fake_search_knowledge_base(payload):
        tool_calls.append(f"search_knowledge_base:{payload['query']}")
        return "Use consistent cards, summary stats, and simple file structure."

    def fake_write_project_files(payload):
        tool_calls.append("write_project_files")
        base_dir = Path(payload["base_dir"])
        base_dir.mkdir(parents=True, exist_ok=True)
        for relative_path, content in payload["files"].items():
            file_path = base_dir / relative_path
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content, encoding="utf-8")
        return "ok"

    monkeypatch.setattr(
        "devmate.agent.KnowledgeBaseSearcher",
        lambda config: object(),
    )
    agent = DevMateAgent(app_config)

    async def fake_build_tools():
        return [
            FakeTool("search_web", fake_search_web),
            FakeTool("search_knowledge_base", fake_search_knowledge_base),
            FakeTool("write_project_files", fake_write_project_files),
        ]

    monkeypatch.setattr(agent, "_build_tools", fake_build_tools)

    response = await agent.run("我想构建一个展示附近徒步路线的网站项目。")

    assert any(call.startswith("search_web:") for call in tool_calls)
    assert any(call.startswith("search_knowledge_base:") for call in tool_calls)
    assert "write_project_files" in tool_calls

    output_dir = Path(response["output_dir"])
    assert output_dir.exists()

    index_html = (output_dir / "index.html").read_text(encoding="utf-8")
    styles_css = (output_dir / "styles.css").read_text(encoding="utf-8")
    app_js = (output_dir / "app.js").read_text(encoding="utf-8")
    readme = (output_dir / "README.md").read_text(encoding="utf-8")

    assert "Leaflet" in index_html
    assert "route-list" in index_html
    assert "Use my location" in index_html
    assert "Trail map" in index_html
    assert "#map" in styles_css
    assert "L.marker" in app_js
    assert "nearby-btn" in app_js
    assert "sort-btn" in app_js
    assert "Web search summary" in readme

    log_text = caplog.text
    assert "calling search_web" in log_text
    assert "search_web result" in log_text
    assert "calling search_knowledge_base" in log_text
    assert "final generated files" in log_text
