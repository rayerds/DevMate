"""Project file generation helpers."""

from __future__ import annotations

from pathlib import Path

import logging

LOGGER = logging.getLogger(__name__)


async def write_files_to_workspace(base_dir: str | Path, files: dict[str, str]) -> list[str]:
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
    return written
