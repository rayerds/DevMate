"""CLI entry point for DevMate."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging

from devmate.agent import DevMateAgent
from devmate.config import load_config
from devmate.logging_config import configure_logging

LOGGER = logging.getLogger(__name__)


async def _run(config_path: str, message: str) -> None:
    config = load_config(config_path)
    agent = DevMateAgent(config)
    response = await agent.run(message)
    LOGGER.info("Agent raw response: %s", json.dumps(response, ensure_ascii=False, default=str))


def main() -> None:
    """CLI launcher."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.toml")
    parser.add_argument("--message", required=True)
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    configure_logging(args.log_level)
    asyncio.run(_run(args.config, args.message))
