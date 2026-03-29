"""Project file generation tools."""

from __future__ import annotations

from pathlib import Path

import logging
from langchain_core.tools import tool

LOGGER = logging.getLogger(__name__)


@tool
async def write_project_files(base_dir: str, files: dict[str, str]) -> str:
    """Write a batch of text files into a workspace directory."""
    output_dir = Path(base_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    written: list[str] = []
    for relative_path, content in files.items():
        file_path = output_dir / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        written.append(str(file_path))

    LOGGER.info("Generated %s files under %s", len(written), output_dir)
    return "\n".join(written)
