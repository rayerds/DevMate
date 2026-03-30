"""Optional Deep Agents runtime integration for DevMate."""

from __future__ import annotations

import asyncio
import logging
import shutil
from pathlib import Path
from typing import Any

from devmate.config import AppConfig
from devmate.prompts import DEEPAGENTS_SYSTEM_PROMPT
from devmate.templates.hiking_site import demo_hiking_site_files
from devmate.tools.file_writer import write_files_to_workspace

LOGGER = logging.getLogger(__name__)

try:  # pragma: no cover - optional dependency in tests
    from deepagents import create_deep_agent
    from deepagents.backends import FilesystemBackend
except ModuleNotFoundError:  # pragma: no cover
    create_deep_agent = None
    FilesystemBackend = None


REQUIRED_SITE_FILES = [
    "index.html",
    "styles.css",
    "app.js",
    "README.md",
    "pyproject.toml",
]

SAFE_ROOT_REPAIR_FILES = [
    "index.html",
    "styles.css",
    "app.js",
    "pyproject.toml",
]


class DeepAgentsUnavailableError(RuntimeError):
    """Raised when Deep Agents support is configured but package is unavailable."""


class DeepAgentsRuntime:
    """Build and run a Deep Agents-powered coding agent."""

    def __init__(self, config: AppConfig, workspace: Path, skills_dir: Path) -> None:
        self.config = config
        self.workspace = workspace.resolve()
        self.skills_dir = skills_dir.resolve()
        self.repo_root = self.workspace.parent.resolve()

    @property
    def enabled(self) -> bool:
        return bool(self.config.deepagents.enabled)

    def create_agent(self, tools: list[Any]):
        if create_deep_agent is None or FilesystemBackend is None:
            raise DeepAgentsUnavailableError(
                "Deep Agents is enabled in config, but the `deepagents` package is not installed. "
                "Run `uv sync` after adding the dependency or disable [deepagents]."
            )

        from devmate.models import create_chat_model

        model = create_chat_model(self.config)
        backend = FilesystemBackend(root_dir=str(self.workspace))
        LOGGER.info("[deepagents] using FilesystemBackend rooted at %s", self.workspace)
        LOGGER.info("[deepagents] loading skills from %s", self.skills_dir)
        return create_deep_agent(
            model=model,
            tools=tools,
            backend=backend,
            skills=[str(self.skills_dir)],
            system_prompt=DEEPAGENTS_SYSTEM_PROMPT,
        )

    def _scoped_user_message(self, user_message: str) -> str:
        extra_rules = (
            "\n\n硬性执行说明：\n"
            "- 当前文件系统工具的根目录就是 /app/workspace。对工具来说，/ 表示 /app/workspace。\n"
            "- 生成文件时请只使用这些路径：/index.html, /styles.css, /app.js, /README.md, /pyproject.toml。\n"
            "- 不要读取、修改或覆盖 /app 仓库根目录下的 README.md、pyproject.toml 等文件。\n"
            "- 不要使用 *.{html,css,js} 这种 brace glob。\n"
            "- 完成后先 ls / 检查，再按需 read_file 核对。\n"
            "- 如果 / 下已经存在 index.html、styles.css、app.js、README.md、pyproject.toml 且内容可读，立即停止并给出最终结果。\n"
            "- 一旦上述文件全部生成成功，不要继续做额外验证、重写、复查或优化。\n"
            "- 如果工具已经显示这些文件存在并可读，就直接结束。\n"
            f"- 最多进行 {self.config.deepagents.max_model_steps} 次模型回合，满足要求后立刻停止，不要反复验证。"
        )
        return f"{user_message.rstrip()}{extra_rules}"

    def _workspace_file(self, name: str) -> Path:
        return self.workspace / name

    def _all_required_readable(self) -> bool:
        for name in REQUIRED_SITE_FILES:
            path = self._workspace_file(name)
            if not path.exists() or not path.is_file():
                return False
            try:
                if not path.read_text(encoding="utf-8").strip():
                    return False
            except Exception:
                return False
        return True

    def _workspace_listing(self) -> list[str]:
        if not self.workspace.exists():
            return []
        return sorted(p.name for p in self.workspace.iterdir() if p.is_file())

    def _repair_stray_root_files(self) -> list[str]:
        moved: list[str] = []
        self.workspace.mkdir(parents=True, exist_ok=True)
        for name in SAFE_ROOT_REPAIR_FILES:
            src = self.repo_root / name
            dst = self._workspace_file(name)
            if src.exists() and src.is_file() and not dst.exists():
                shutil.move(str(src), str(dst))
                moved.append(name)
                LOGGER.warning("[deepagents] moved stray root file %s into workspace", name)
        return moved

    async def _ensure_complete_site(self) -> dict[str, Any]:
        moved = self._repair_stray_root_files()
        missing = [name for name in REQUIRED_SITE_FILES if not self._workspace_file(name).exists()]
        if missing:
            fallback_files = demo_hiking_site_files(
                search_web_summary="Fallback template used after DeepAgents timeout or incomplete run.",
                knowledge_summary="No local knowledge found.",
            )
            fallback_subset = {name: fallback_files[name] for name in missing if name in fallback_files}
            if fallback_subset:
                LOGGER.warning("[deepagents] filling missing files via fallback template: %s", ", ".join(sorted(fallback_subset)))
                await write_files_to_workspace(self.workspace, fallback_subset)
        listing = self._workspace_listing()
        return {
            "required_files": REQUIRED_SITE_FILES,
            "workspace_files": listing,
            "moved_root_files": moved,
            "complete": self._all_required_readable(),
        }

    async def _cancel_task(self, task: asyncio.Task[Any], reason: str) -> None:
        if task.done():
            return
        LOGGER.warning("[deepagents] cancelling agent task: %s", reason)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            LOGGER.info("[deepagents] agent task cancelled cleanly")
        except Exception as exc:  # pragma: no cover - defensive cleanup
            LOGGER.warning("[deepagents] agent task ended with exception after cancellation: %s", exc)

    async def _wait_for_agent_or_completion(
        self,
        agent: Any,
        scoped_message: str,
    ) -> tuple[Any | None, bool, bool]:
        """Wait for the agent and prefer natural completion over task cancellation.

        Returns (response, timed_out, completed_via_workspace).
        """
        task = asyncio.create_task(
            agent.ainvoke({"messages": [{"role": "user", "content": scoped_message}]})
        )
        timeout_seconds = self.config.deepagents.timeout_seconds
        poll_interval = 0.75
        stable_completion_polls = 2
        stable_hits = 0
        workspace_complete = False
        started = asyncio.get_running_loop().time()

        while True:
            if task.done():
                response = await task
                return response, False, workspace_complete

            self._repair_stray_root_files()
            if self._all_required_readable():
                stable_hits += 1
                if stable_hits >= stable_completion_polls and not workspace_complete:
                    workspace_complete = True
                    LOGGER.info(
                        "[deepagents] workspace files are complete; waiting for agent to finish naturally"
                    )
            else:
                stable_hits = 0

            elapsed = asyncio.get_running_loop().time() - started
            if elapsed >= timeout_seconds:
                await self._cancel_task(task, f"timeout after {timeout_seconds} seconds")
                return None, True, workspace_complete

            await asyncio.sleep(poll_interval)

    async def run(self, tools: list[Any], user_message: str) -> dict[str, Any]:
        LOGGER.info("[deepagents] building agent with %s external tools", len(tools))
        self.workspace.mkdir(parents=True, exist_ok=True)

        if self._all_required_readable():
            LOGGER.info("[deepagents] workspace already complete; returning without invoking agent")
            return {
                "mode": "deepagents",
                "output_dir": str(self.workspace),
                "response": {"final": "Workspace already contains a complete hiking site."},
                "workspace_check": await self._ensure_complete_site(),
            }

        agent = self.create_agent(tools)
        scoped_message = self._scoped_user_message(user_message)
        LOGGER.info("[deepagents] invoking agent for request: %s", user_message)

        response: Any | None = None
        timed_out = False
        completed_via_workspace = False
        try:
            response, timed_out, completed_via_workspace = await self._wait_for_agent_or_completion(
                agent,
                scoped_message,
            )
            if completed_via_workspace:
                LOGGER.info("[deepagents] workspace completion detected; agent finished without cancellation")
            elif timed_out:
                LOGGER.warning(
                    "[deepagents] timed out after %s seconds; finalizing from workspace state",
                    self.config.deepagents.timeout_seconds,
                )
            else:
                LOGGER.info("[deepagents] agent invocation completed")
        except Exception as exc:
            LOGGER.exception("[deepagents] agent invocation failed: %s", exc)
            response = {"error": str(exc)}

        workspace_check = await self._ensure_complete_site()
        if workspace_check["complete"] and response is None:
            response = {
                "final": (
                    "Generated the hiking site in /app/workspace and finalized successfully "
                    "once all required files were present and readable."
                )
            }
            completed_via_workspace = True
        return {
            "mode": "deepagents",
            "output_dir": str(self.workspace),
            "response": response,
            "timed_out": timed_out,
            "completed_via_workspace": completed_via_workspace,
            "workspace_check": workspace_check,
        }
