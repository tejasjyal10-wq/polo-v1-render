from polo.agents import run_agent_contracts
from polo.story_state import build_story_state


def test_agent_contracts_cover_all_specialists():
    plan = {
        "title": "Test",
        "characters": [{"id": "hero"}],
        "world_bible": {},
        "scenes": [{"scene_number": 1, "location": "forest", "action": "Hero walks forward", "character_ids": ["hero"], "key_props": []}],
    }
    report = run_agent_contracts(plan, "Hero walks through a forest")
    assert report["completed"] is True
    assert len(report["agents"]) == 12
    assert {x["agent"] for x in report["agents"]} >= {"motion_action_planner", "video_generation_director", "audio_director"}


def test_story_state_tracks_scene_timeline():
    state = build_story_state({
        "title": "Journey", "logline": "A hero travels.",
        "characters": [{"id": "hero"}], "continuity_rules": ["keep outfit"],
        "world_bible": {"setting": "forest"},
        "scenes": [
            {"scene_number": 1, "location": "forest", "action": "Hero walks", "character_ids": ["hero"], "key_props": ["map"], "transition": ""},
            {"scene_number": 2, "location": "bridge", "action": "Hero crosses", "character_ids": ["hero"], "key_props": ["map"], "transition": "match cut"},
        ],
    })
    assert state["current_scene"] == 2
    assert state["locations"] == ["forest", "bridge"]
    assert state["timeline"][1]["props"] == ["map"]
