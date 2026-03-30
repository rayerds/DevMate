"""Observability helpers with optional LangSmith support."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from functools import wraps
from typing import Any, TypeVar

from devmate.config import AppConfig

F = TypeVar("F", bound=Callable[..., Any])

try:  # pragma: no cover - optional in lightweight local tests
    import langsmith as ls
    from langsmith import Client
except ModuleNotFoundError:  # pragma: no cover
    ls = None
    Client = None

try:  # pragma: no cover - import path depends on LangChain version
    from langchain_core.tracers.langchain import wait_for_all_tracers as _wait_for_all_tracers
except ModuleNotFoundError:  # pragma: no cover
    try:
        from langchain.callbacks.tracers import wait_for_all_tracers as _wait_for_all_tracers
    except ModuleNotFoundError:  # pragma: no cover
        _wait_for_all_tracers = None


def traceable(*, name: str, run_type: str = "chain"):
    """Return a LangSmith traceable decorator when available.

    Falls back to a no-op decorator so local tests can run without the
    langsmith package being installed.
    """

    if ls is not None:
        return ls.traceable(name=name, run_type=run_type)

    def decorator(func: F) -> F:
        @wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any):
            return await func(*args, **kwargs)

        @wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any):
            return func(*args, **kwargs)

        if callable(func) and getattr(func, "__code__", None) and func.__code__.co_flags & 0x80:
            return async_wrapper  # type: ignore[return-value]
        return sync_wrapper  # type: ignore[return-value]

    return decorator


def create_langsmith_client(config: AppConfig):
    """Create a LangSmith client when the SDK is available and configured."""
    if ls is None or Client is None:
        return None
    if not config.langsmith.tracing_enabled:
        return None
    api_key = config.langsmith.langchain_api_key
    if not api_key:
        return None
    return Client(api_key=api_key, api_url=config.langsmith.endpoint)


def tracing_context_for(config: AppConfig):
    """Return a tracing context manager that does not depend on env var timing."""
    client = create_langsmith_client(config)
    if ls is None or client is None:
        return nullcontext()
    return ls.tracing_context(
        client=client,
        project_name=config.langsmith.project,
        enabled=config.langsmith.tracing_enabled,
    )


def flush_traces() -> None:
    """Best-effort flush for short-lived CLI or container processes."""
    if _wait_for_all_tracers is not None:
        _wait_for_all_tracers()
