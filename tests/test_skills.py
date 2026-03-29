"""Tests for the skill store."""

from __future__ import annotations

from devmate.skills import SkillStore


def test_skill_store_round_trip(tmp_path):
    """A saved skill should be loadable."""
    store = SkillStore(tmp_path)
    store.save_skill("build hiking app", "step 1\nstep 2")
    skills = store.load_all()
    assert len(skills) == 1
    assert "step 1" in skills[0].content
