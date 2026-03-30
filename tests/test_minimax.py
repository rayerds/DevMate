from __future__ import annotations

import importlib.util

import pytest


@pytest.mark.skipif(
    importlib.util.find_spec("openai") is None,
    reason="openai package is not installed in the local test environment",
)
def test_minimax_placeholder() -> None:
    """Placeholder smoke test kept to avoid bundling live secrets in repo tests."""
    assert True
