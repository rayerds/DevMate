"""MCP server exposing Tavily web search over Streamable HTTP."""

from __future__ import annotations

import argparse
from functools import lru_cache
from typing import Any

import logging
from fastmcp import FastMCP
from tavily import TavilyClient

from devmate.config import load_config
from devmate.logging_config import configure_logging

LOGGER = logging.getLogger(__name__)
MCP = FastMCP("DevMate Tavily Search Server")


@lru_cache(maxsize=1)
def _client_from_config(config_path: str) -> TavilyClient:
    config = load_config(config_path)
    return TavilyClient(api_key=config.search.tavily_api_key)


@MCP.tool
async def search_web(query: str, config_path: str = "config.toml") -> str:
    """Search the web with Tavily and return concise results."""
    LOGGER.info("Executing Tavily search: %s", query)
    client = _client_from_config(config_path)
    result: dict[str, Any] = client.search(query=query, max_results=5)

    items = result.get("results", [])
    if not items:
        return "No web results found."

    lines: list[str] = []
    for item in items:
        title = item.get("title", "Untitled")
        url = item.get("url", "")
        content = item.get("content", "")
        lines.append(f"- {title}\n  {url}\n  {content}")
    return "\n".join(lines)


def main() -> None:
    """Run the MCP server using Streamable HTTP transport."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.toml")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    configure_logging()
    LOGGER.info("Starting MCP server on %s:%s", args.host, args.port)
    _client_from_config(args.config)
    MCP.run(transport="http", host=args.host, port=args.port)
