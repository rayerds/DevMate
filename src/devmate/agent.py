"""Main DevMate agent orchestration."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain_mcp_adapters.client import MultiServerMCPClient

from devmate.config import AppConfig, config_to_env
from devmate.models import create_chat_model
from devmate.prompts import HIKING_ROUTE_HINTS, SKILL_PROMPT_HEADER, SYSTEM_PROMPT
from devmate.rag.retriever import KnowledgeBaseSearcher, build_search_knowledge_base_tool
from devmate.skills import SkillStore
from devmate.templates.hiking_site import demo_hiking_site_files
from devmate.tools.file_writer import write_project_files

LOGGER = logging.getLogger(__name__)


class DevMateAgent:
    """Wrapper around the LangChain agent runtime."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.skill_store = SkillStore(config.skills.skills_dir)
        self.workspace = Path(config.workspace.output_dir)
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.kb_searcher = KnowledgeBaseSearcher(config)

    async def _build_tools(self) -> list[Any]:
        mcp_client = MultiServerMCPClient(
            {
                "search": {
                    "transport": "streamable_http",
                    "url": self.config.search.mcp_url,
                }
            }
        )
        tools = await mcp_client.get_tools()
        tools.append(build_search_knowledge_base_tool(self.kb_searcher))
        tools.append(write_project_files)
        return tools

    def _system_prompt(self) -> str:
        skills_block = self.skill_store.render_for_prompt()
        if not skills_block:
            return SYSTEM_PROMPT
        return f"{SYSTEM_PROMPT}\n\n{SKILL_PROMPT_HEADER}\n\n{skills_block}"

    @staticmethod
    def _is_hiking_request(user_message: str) -> bool:
        normalized = user_message.lower()
        keywords = (
            "徒步",
            "路线网站",
            "hiking",
            "trail",
            "trails",
        )
        return any(keyword in normalized for keyword in keywords)

    @staticmethod
    async def _ainvoke_tool(tool: Any, payload: Any) -> Any:
        if hasattr(tool, "ainvoke"):
            return await tool.ainvoke(payload)
        if hasattr(tool, "invoke"):
            return tool.invoke(payload)
        if callable(tool):
            return await tool(payload)
        raise TypeError(f"Unsupported tool type: {type(tool)!r}")

    @staticmethod
    def _tool_name(tool: Any) -> str:
        return getattr(tool, "name", getattr(tool, "__name__", tool.__class__.__name__))

    @staticmethod
    def _summarize_text(text: str, limit: int = 280) -> str:
        compact = " ".join(text.split())
        if len(compact) <= limit:
            return compact
        return f"{compact[: limit - 3]}..."

    async def _run_hiking_flow(self, user_message: str) -> dict[str, Any]:
        tools = await self._build_tools()
        tools_by_name = {self._tool_name(tool): tool for tool in tools}

        web_query = (
            "hiking trails website best practices Leaflet nearby trails geolocation "
            "route cards sorting controls"
        )
        kb_query = "内部前端规范 地图类网站 项目模板 静态前端页面"

        LOGGER.info("[hiking] start specialized hiking flow")
        LOGGER.info("[hiking] calling search_web")
        LOGGER.info("[hiking] web query: %s", web_query)
        web_result = await self._ainvoke_tool(
            tools_by_name["search_web"],
            {"query": web_query, "config_path": "config.toml"},
        )
        LOGGER.info("[hiking] search_web result: %s", self._summarize_text(str(web_result)))

        LOGGER.info("[hiking] calling search_knowledge_base")
        LOGGER.info("[hiking] knowledge query: %s", kb_query)
        kb_result = await self._ainvoke_tool(
            tools_by_name["search_knowledge_base"],
            {"query": kb_query},
        )
        LOGGER.info(
            "[hiking] search_knowledge_base result: %s",
            self._summarize_text(str(kb_result)),
        )

        files = demo_hiking_site_files(
            search_web_summary=self._summarize_text(str(web_result), limit=600),
            knowledge_summary=self._summarize_text(str(kb_result), limit=600),
        )
        LOGGER.info("[hiking] planned files: %s", ", ".join(files.keys()))

        output = await self._ainvoke_tool(
            tools_by_name["write_project_files"],
            {"base_dir": str(self.workspace), "files": files},
        )
        generated_files = sorted(files.keys())
        LOGGER.info("[hiking] final generated files: %s", ", ".join(generated_files))

        return {
            "mode": "hiking_template",
            "request": user_message,
            "search_web_query": web_query,
            "search_web_result": str(web_result),
            "search_knowledge_base_query": kb_query,
            "search_knowledge_base_result": str(kb_result),
            "generated_files": generated_files,
            "output_dir": str(self.workspace),
            "writer_result": str(output),
        }

    async def run(self, user_message: str) -> dict[str, Any]:
        """Run the agent once for a user request."""
        for key, value in config_to_env(self.config).items():
            os.environ[key] = value

        if self._is_hiking_request(user_message):
            return await self._run_hiking_flow(user_message)

        tools = await self._build_tools()
        model = create_chat_model(self.config)
        agent = create_agent(
            model=model,
            tools=tools,
            system_prompt=self._system_prompt(),
        )
        response = await agent.ainvoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": user_message,
                    }
                ]
            }
        )
        LOGGER.info("Agent run completed")
        return response

    def save_skill_from_run(
        self,
        task: str,
        plan: str,
        generated_files: list[str],
    ) -> None:
        """Persist a reusable skill if enabled."""
        if not self.config.skills.auto_save:
            return
        self.skill_store.maybe_save_from_summary(task, plan, generated_files)
