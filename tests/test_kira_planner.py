import json

from polo.kira_planner import KiraStoryPlanner
from polo.schemas import StoryPlan


class FakeKira:
    def __init__(self):
        self.calls = []
        self.scene_two_attempts = 0

    def complete(self, system_prompt, user_prompt, max_tokens=400, temperature=0.3):
        self.calls.append((system_prompt, user_prompt, max_tokens))
        payload, _ = json.JSONDecoder().raw_decode(user_prompt)

        if "scene_outlines" in payload.get("required_json_shape", {}):
            result = {
                "title": "The Floating Garden",
                "logline": "A young explorer restores a garden in the sky.",
                "story_summary": "Aarav finds a floating garden, solves its power problem and restores it.",
                "visual_style": "Roblox-inspired 3D animation",
                "aspect_ratio": "9:16",
                "characters": [{
                    "id": "aarav",
                    "name": "Aarav",
                    "appearance": "A young explorer with dark hair and expressive eyes.",
                    "outfit": "Blue jacket, dark trousers and white shoes.",
                    "voice": "Clear youthful voice.",
                    "personality": "Curious and determined.",
                }],
                "world_bible": {
                    "setting": "A floating garden above a cloud city.",
                    "visual_palette": "Sky blue, green and warm gold.",
                    "lighting": "Soft morning sunlight.",
                    "atmosphere": "Hopeful and adventurous.",
                    "recurring_elements": ["floating stone paths"],
                },
                "continuity_rules": ["Keep Aarav's appearance and outfit unchanged."],
                "scene_outlines": [
                    {"scene_number": 1, "title": "Discovery", "location": "Cloud Garden",
                     "beat": "Aarav steps onto a floating path and discovers the garden.", "character_ids": ["aarav"]},
                    {"scene_number": 2, "title": "The Problem", "location": "Power Fountain",
                     "beat": "Aarav finds the fountain has stopped and inspects its control crystal.", "character_ids": ["aarav"]},
                    {"scene_number": 3, "title": "Restoration", "location": "Cloud Garden",
                     "beat": "Aarav restores the crystal and watches the garden lights return.", "character_ids": ["aarav"]},
                ],
            }
        else:
            outline = payload["assigned_outline"]
            number = outline["scene_number"]
            if number == 2:
                self.scene_two_attempts += 1
                if self.scene_two_attempts == 1:
                    return {"content": '{"scene_number": 2,', "finish_reason": "length"}
            result = {
                "scene_number": number,
                "duration_seconds": payload["duration_seconds"],
                "location": outline["location"],
                "action": outline["beat"],
                "camera_movement": "Smooth tracking shot following Aarav.",
                "visual_prompt": f"Roblox-inspired 3D animation. Show Aarav actively completing this beat: {outline['beat']}.",
                "character_ids": ["aarav"],
                "transition": "Continue the action into the next scene.",
                "continuity_notes": "Preserve Aarav's face, hair, outfit and the cloud garden layout.",
                "environment_details": f"Detailed animated environment at {outline['location']}.",
                "key_props": ["control crystal"] if number == 2 else ["floating stone path"],
                "lighting": "Soft morning sunlight with consistent color palette.",
            }
        return {"content": json.dumps(result), "finish_reason": "stop", "model": "test-kira"}


def test_kira_planner_splits_story_into_bible_and_scene_requests():
    client = FakeKira()
    planner = KiraStoryPlanner(client, blueprint_tokens=9999, scene_tokens=700)
    request = {
        "project_id": "storyforge-demo",
        "prompt": "Aarav discovers a floating garden and restores its power.",
        "scene_count": 3,
        "seconds_per_scene": 8,
        "visual_style": "Roblox-inspired 3D animation",
        "aspect_ratio": "9:16",
    }
    context = {
        "request": request,
        "remembered_character_canon": [],
        "project_memory_notes": [],
        "required_continuity_rules": ["Keep the character stable."],
    }

    result = planner.chat_json("system", json.dumps(context), {})

    validated = StoryPlan.model_validate(result)
    assert len(validated.scenes) == 3
    assert [scene.scene_number for scene in validated.scenes] == [1, 2, 3]
    assert all(scene.duration_seconds == 8 for scene in validated.scenes)
    assert len(client.calls) == 5  # one bible, three scenes, one retry for scene 2
    assert client.scene_two_attempts == 2
    assert all(call[2] <= 800 for call in client.calls)


def test_kira_planner_preserves_existing_character_canon(memory):
    # The memory layer is applied by PoloPlanner after this adapter returns its schema-shaped plan.
    client = FakeKira()
    planner = KiraStoryPlanner(client)
    request = {
        "project_id": "storyforge-memory",
        "prompt": "Aarav discovers a floating garden and restores its power.",
        "scene_count": 3,
        "seconds_per_scene": 8,
    }
    saved = [{
        "id": "aarav", "name": "Aarav",
        "appearance": "Canonical saved appearance for Aarav.",
        "outfit": "Canonical saved outfit.",
        "voice": "Saved voice", "personality": "Saved personality",
    }]
    context = {"request": request, "remembered_character_canon": saved, "project_memory_notes": []}
    result = planner.chat_json("system", json.dumps(context), {})
    assert result["characters"][0]["id"] == "aarav"
    assert "remembered_character_canon" in client.calls[0][1]
