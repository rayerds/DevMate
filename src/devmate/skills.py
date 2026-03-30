"""Deep Agents compatible skill loading helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import logging
import re

try:
    from langchain_core.tools import tool
except ModuleNotFoundError:  # pragma: no cover - lightweight test fallback
    def tool(func):
        func.name = getattr(func, "__name__", "tool")
        return func


LOGGER = logging.getLogger(__name__)
_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n?(.*)$", re.DOTALL)
_SLUG_RE = re.compile(r"[^a-zA-Z0-9_\-]+")
_TOKEN_RE = re.compile(r"[\w\u4e00-\u9fff]+", re.UNICODE)
_DESCRIPTION_RE = re.compile(r"^description:\s*(.+)$", re.MULTILINE)
_NAME_RE = re.compile(r"^name:\s*(.+)$", re.MULTILINE)


@dataclass(slots=True)
class Skill:
    name: str
    content: str
    path: Path
    description: str = ""

    @property
    def summary(self) -> str:
        source = self.description or self.content
        compact = " ".join(source.split())
        if len(compact) <= 160:
            return compact
        return f"{compact[:157]}..."


class SkillStore:
    """Filesystem-backed skill registry using the Deep Agents SKILL.md layout.

    Preferred layout:
        .skills/<skill-slug>/SKILL.md

    Legacy fallback is still supported for older flat `*.md` files.
    """

    def __init__(self, skills_dir: str | Path) -> None:
        self.skills_dir = Path(skills_dir)
        self.skills_dir.mkdir(parents=True, exist_ok=True)

    def load_all(self) -> list[Skill]:
        return [self._load_from_path(path) for path in self._skill_paths()]

    def list_skills(self) -> list[Skill]:
        return self.load_all()

    def search(self, query: str, *, limit: int = 5) -> list[Skill]:
        query_terms = _tokenize(query)
        ranked: list[tuple[int, Skill]] = []
        for skill in self.list_skills():
            haystack = f"{skill.name} {skill.description} {skill.content}"
            haystack_terms = _tokenize(haystack)
            score = len(query_terms & haystack_terms)
            if score > 0:
                ranked.append((score, skill))

        ranked.sort(key=lambda item: (-item[0], item[1].name))
        return [skill for _, skill in ranked[:limit]]

    def get(self, name: str) -> Skill | None:
        normalized = _slugify(name)
        for skill in self.list_skills():
            if skill.name == name or _slugify(skill.name) == normalized or skill.path.parent.name == normalized:
                return skill
        return None

    def render_for_prompt(self) -> str:
        parts: list[str] = []
        for skill in self.list_skills():
            parts.append(f"- {skill.name}: {skill.summary}")
        return "\n".join(parts)

    def save_skill(self, title: str, body: str, *, description: str | None = None) -> Path:
        slug = _slugify(title)
        skill_dir = self.skills_dir / slug
        skill_dir.mkdir(parents=True, exist_ok=True)
        path = skill_dir / "SKILL.md"
        skill_name = slug.replace("_", "-")
        skill_description = description or f"Use this skill when the task is related to: {title}."
        content = _build_skill_markdown(skill_name, skill_description, body.strip())
        path.write_text(content, encoding="utf-8")
        LOGGER.info("Saved Deep Agents skill: %s", path)
        return path

    def maybe_save_from_summary(
        self,
        task: str,
        plan: str,
        generated_files: Iterable[str],
    ) -> Path | None:
        files = list(generated_files)
        if not files:
            return None
        title = f"pattern_{task[:40]}"
        body = (
            "# "
            f"{title}\n\n"
            "## Overview\n"
            f"适用场景: {task}\n\n"
            "## Instructions\n"
            "1. 先拆解目标，确认最小可交付结果。\n"
            "2. 先搜索外部资料，再搜索本地知识库。\n"
            "3. 输出清晰文件计划，再开始实现。\n"
            "4. 生成文件后回顾关键交互与运行方式。\n\n"
            "## Reference output files\n"
            + "\n".join(f"- {name}" for name in files)
            + "\n\n## Reusable plan\n"
            + plan.strip()
        )
        return self.save_skill(title, body, description=f"Reusable implementation pattern for tasks like: {task}.")

    def _skill_paths(self) -> list[Path]:
        paths = sorted(self.skills_dir.glob("*/SKILL.md"))
        if paths:
            return paths
        return sorted(self.skills_dir.glob("*.md"))

    def _load_from_path(self, path: Path) -> Skill:
        raw = path.read_text(encoding="utf-8")
        metadata, body = _split_frontmatter(raw)
        name = metadata.get("name") or path.parent.name if path.name == "SKILL.md" else path.stem
        description = metadata.get("description", "")
        return Skill(name=name, content=body or raw, path=path, description=description)



def _slugify(value: str) -> str:
    slug = value.strip().replace(" ", "_")
    slug = _SLUG_RE.sub("_", slug)
    return slug.strip("_").lower() or "skill"



def _tokenize(value: str) -> set[str]:
    return {token.lower() for token in _TOKEN_RE.findall(value)}



def _split_frontmatter(value: str) -> tuple[dict[str, str], str]:
    match = _FRONTMATTER_RE.match(value)
    if not match:
        return {}, value
    frontmatter, body = match.groups()
    metadata: dict[str, str] = {}
    name_match = _NAME_RE.search(frontmatter)
    description_match = _DESCRIPTION_RE.search(frontmatter)
    if name_match:
        metadata["name"] = name_match.group(1).strip().strip('"')
    if description_match:
        metadata["description"] = description_match.group(1).strip().strip('"')
    return metadata, body.strip()



def _build_skill_markdown(name: str, description: str, body: str) -> str:
    return (
        "---\n"
        f"name: {name}\n"
        f"description: {description}\n"
        "---\n\n"
        f"{body.strip()}\n"
    )



def build_skill_tools(skill_store: SkillStore):
    """Compatibility tools for non-Deep-Agents fallback mode."""

    @tool
    async def search_skills(query: str) -> str:
        """Find relevant reusable skills by name or scenario before loading one."""
        matches = skill_store.search(query)
        if not matches:
            return "No relevant skills found."
        return "\n".join(f"- {skill.name}: {skill.summary}" for skill in matches)

    @tool
    async def get_skill(skill_name: str) -> str:
        """Load the full content of a single skill after it has been selected."""
        skill = skill_store.get(skill_name)
        if skill is None:
            return f"Skill not found: {skill_name}"
        return skill.content

    return [search_skills, get_skill]
