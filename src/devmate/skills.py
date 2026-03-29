"""Skill loading and persistence.

This follows the LangChain prompt-driven skills pattern by loading skill files
and injecting them into the agent's system context.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import logging
import re

LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class Skill:
    name: str
    content: str


class SkillStore:
    """Simple filesystem-backed skill registry."""

    def __init__(self, skills_dir: str | Path) -> None:
        self.skills_dir = Path(skills_dir)
        self.skills_dir.mkdir(parents=True, exist_ok=True)

    def load_all(self) -> list[Skill]:
        """Load all markdown skill files."""
        skills: list[Skill] = []
        for path in sorted(self.skills_dir.glob("*.md")):
            skills.append(Skill(name=path.stem, content=path.read_text(encoding="utf-8")))
        return skills

    def render_for_prompt(self) -> str:
        """Render skills into a prompt block."""
        parts: list[str] = []
        for skill in self.load_all():
            parts.append(f"## Skill: {skill.name}\n{skill.content.strip()}")
        return "\n\n".join(parts)

    def save_skill(self, title: str, body: str) -> Path:
        """Persist a skill file."""
        slug = _slugify(title)
        path = self.skills_dir / f"{slug}.md"
        path.write_text(body.strip() + "\n", encoding="utf-8")
        LOGGER.info("Saved skill: %s", path)
        return path

    def maybe_save_from_summary(
        self,
        task: str,
        plan: str,
        generated_files: Iterable[str],
    ) -> Path | None:
        """Create a reusable skill from a successful run."""
        files = list(generated_files)
        if not files:
            return None
        title = f"pattern_{task[:40]}"
        body = (
            f"适用场景: {task}\n\n"
            f"推荐执行步骤:\n{plan}\n\n"
            f"常见输出文件:\n" + "\n".join(f"- {name}" for name in files)
        )
        return self.save_skill(title, body)


_slug_re = re.compile(r"[^a-zA-Z0-9_\-]+")


def _slugify(value: str) -> str:
    slug = value.strip().replace(" ", "_")
    slug = _slug_re.sub("_", slug)
    return slug.strip("_").lower() or "skill"
