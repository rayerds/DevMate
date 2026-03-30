"""Tests for the skill store."""

from __future__ import annotations

from devmate.skills import SkillStore


def test_skill_store_round_trip(tmp_path):
    """A saved skill should be loadable from Deep Agents SKILL.md layout."""
    store = SkillStore(tmp_path)
    path = store.save_skill("build hiking app", "# build-hiking-app\n\nstep 1\nstep 2")
    assert path.name == "SKILL.md"
    skills = store.load_all()
    assert len(skills) == 1
    assert "step 1" in skills[0].content


def test_skill_store_prefers_search_and_get(tmp_path):
    store = SkillStore(tmp_path)
    store.save_skill(
        "build hiking app",
        "# build-hiking-app\n\nleaflet map\nroute cards",
        description="Use this skill for hiking sites with a leaflet map.",
    )
    matches = store.search("leaflet hiking")
    assert matches
    skill = store.get("build_hiking_app")
    assert skill is not None
    assert "leaflet" in skill.content
    assert skill.description.startswith("Use this skill")
