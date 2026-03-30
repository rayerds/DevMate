"""Main DevMate agent orchestration."""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any

try:  # pragma: no cover - optional during lightweight local checks
    from langchain.agents import create_agent
except ModuleNotFoundError:  # pragma: no cover
    create_agent = None

try:  # pragma: no cover - optional during lightweight local checks
    from langchain_mcp_adapters.client import MultiServerMCPClient
except ModuleNotFoundError:  # pragma: no cover
    MultiServerMCPClient = None

from devmate.config import AppConfig, config_to_env
from devmate.deepagents_runtime import DeepAgentsRuntime, DeepAgentsUnavailableError
from devmate.observability import traceable, tracing_context_for

try:  # pragma: no cover - optional during lightweight local checks
    from devmate.models import create_chat_model
except ModuleNotFoundError:  # pragma: no cover
    create_chat_model = None

from devmate.prompts import SKILL_PROMPT_HEADER, SYSTEM_PROMPT

try:  # pragma: no cover - optional during lightweight local checks
    from devmate.rag.retriever import KnowledgeBaseSearcher, build_search_knowledge_base_tool
except ModuleNotFoundError:  # pragma: no cover
    KnowledgeBaseSearcher = None
    build_search_knowledge_base_tool = None

from devmate.skills import SkillStore, build_skill_tools
from devmate.templates.hiking_site import demo_hiking_site_files
from devmate.tools.file_writer import write_files_to_workspace

LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class OperationEvent:
    step: str
    payload: str
    duration_ms: float


@dataclass(slots=True)
class OperationRecorder:
    events: list[OperationEvent] = field(default_factory=list)

    def record(self, step: str, payload: Any, started_at: float) -> None:
        duration_ms = round((perf_counter() - started_at) * 1000, 2)
        compact = " ".join(str(payload).split())
        self.events.append(OperationEvent(step=step, payload=compact, duration_ms=duration_ms))
        LOGGER.info("[trace] %s | %sms | %s", step, duration_ms, compact)

    def as_dict(self) -> list[dict[str, Any]]:
        return [
            {"step": event.step, "payload": event.payload, "duration_ms": event.duration_ms}
            for event in self.events
        ]


class DevMateAgent:
    """Wrapper around the LangChain agent runtime."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.skill_store = SkillStore(config.skills.skills_dir)
        self.workspace = Path(config.workspace.output_dir)
        self.workspace.mkdir(parents=True, exist_ok=True)
        if KnowledgeBaseSearcher is None:
            self.kb_searcher = None
        else:
            self.kb_searcher = KnowledgeBaseSearcher(config)
        self.deepagents_runtime = DeepAgentsRuntime(
            config=config,
            workspace=self.workspace,
            skills_dir=Path(config.skills.skills_dir),
        )

    async def _build_tools(self) -> list[Any]:
        if MultiServerMCPClient is None:
            raise ModuleNotFoundError("langchain_mcp_adapters is required to build tools")
        if build_search_knowledge_base_tool is None:
            raise ModuleNotFoundError("RAG dependencies are required to build tools")

        last_exc: Exception | None = None
        retry_delays = [1, 2, 3, 5, 8, 13]
        for attempt, delay in enumerate(retry_delays, start=1):
            try:
                LOGGER.info(
                    "Connecting to MCP server (attempt %s/%s) at %s",
                    attempt,
                    len(retry_delays),
                    self.config.search.mcp_url,
                )
                mcp_client = MultiServerMCPClient(
                    {
                        "search": {
                            "transport": "streamable_http",
                            "url": self.config.search.mcp_url,
                        }
                    }
                )
                tools = await mcp_client.get_tools()
                LOGGER.info("Connected to MCP server and loaded %s tools", len(tools))
                tools.append(build_search_knowledge_base_tool(self.kb_searcher))
                tools.extend(build_skill_tools(self.skill_store))
                return tools
            except Exception as exc:  # pragma: no cover - network timing dependent
                last_exc = exc
                LOGGER.warning(
                    "MCP connection attempt %s failed: %s",
                    attempt,
                    exc,
                )
                if attempt == len(retry_delays):
                    break
                await asyncio.sleep(delay)

        raise RuntimeError(
            f"Failed to connect to MCP server at {self.config.search.mcp_url} after "
            f"{len(retry_delays)} attempts"
        ) from last_exc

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

    @traceable(name="devmate.tool_call", run_type="tool")
    async def _invoke_named_tool(self, tool: Any, payload: dict[str, Any]) -> Any:
        return await self._ainvoke_tool(tool, payload)

    @traceable(name="devmate.write_workspace", run_type="tool")
    async def _write_workspace(self, files: dict[str, str]) -> list[str]:
        return await write_files_to_workspace(self.workspace, files)

    @traceable(name="devmate.hiking_flow", run_type="chain")
    async def _run_hiking_flow(self, user_message: str) -> dict[str, Any]:
        recorder = OperationRecorder()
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
        started_at = perf_counter()
        web_result = await self._invoke_named_tool(
            tools_by_name["search_web"],
            {"query": web_query, "config_path": "config.toml"},
        )
        LOGGER.info("[hiking] search_web result: %s", self._summarize_text(str(web_result)))
        recorder.record(
            "search_web",
            {"query": web_query, "result": self._summarize_text(str(web_result), limit=600)},
            started_at,
        )

        LOGGER.info("[hiking] calling search_knowledge_base")
        LOGGER.info("[hiking] knowledge query: %s", kb_query)
        started_at = perf_counter()
        kb_result = await self._invoke_named_tool(
            tools_by_name["search_knowledge_base"],
            {"query": kb_query},
        )
        LOGGER.info(
            "[hiking] search_knowledge_base result: %s",
            self._summarize_text(str(kb_result)),
        )
        recorder.record(
            "search_knowledge_base",
            {"query": kb_query, "result": self._summarize_text(str(kb_result), limit=600)},
            started_at,
        )

        files = demo_hiking_site_files(
            search_web_summary=self._summarize_text(str(web_result), limit=600),
            knowledge_summary=self._summarize_text(str(kb_result), limit=600),
        )
        LOGGER.info("[hiking] planned files: %s", ", ".join(files.keys()))
        started_at = perf_counter()
        recorder.record("plan_files", {"files": sorted(files.keys())}, started_at)

        started_at = perf_counter()
        written_paths = await self._write_workspace(files)
        generated_files = sorted(files.keys())
        recorder.record(
            "write_workspace",
            {"output_dir": str(self.workspace), "written_paths": written_paths},
            started_at,
        )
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
            "writer_result": "\n".join(written_paths),
            "trace": recorder.as_dict(),
        }

    @traceable(name="devmate.run", run_type="chain")
    async def run(self, user_message: str) -> dict[str, Any]:
        """Run the agent once for a user request."""
        env_values = config_to_env(self.config)
        for key, value in env_values.items():
            os.environ[key] = value
        LOGGER.info(
            "[observability] tracing enabled=%s project=%s endpoint=%s background_callbacks=%s",
            env_values.get("LANGSMITH_TRACING") or env_values.get("LANGCHAIN_TRACING_V2"),
            env_values.get("LANGSMITH_PROJECT") or env_values.get("LANGCHAIN_PROJECT"),
            env_values.get("LANGSMITH_ENDPOINT") or env_values.get("LANGCHAIN_ENDPOINT"),
            env_values.get("LANGCHAIN_CALLBACKS_BACKGROUND"),
        )

        with tracing_context_for(self.config):
            if self.deepagents_runtime.enabled:
                tools = await self._build_tools()
                try:
                    return await self.deepagents_runtime.run(tools, user_message)
                except DeepAgentsUnavailableError:
                    LOGGER.warning("[deepagents] package unavailable, falling back to local runtime")

            if self._is_hiking_request(user_message):
                LOGGER.info("[agent] deepagents disabled or unavailable; using specialized hiking fallback")
                return await self._run_hiking_flow(user_message)

            if create_agent is None or create_chat_model is None:
                raise ModuleNotFoundError("langchain and model dependencies are required")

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
