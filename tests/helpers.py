from polo.schemas import PlanRequest


def valid_plan(request: PlanRequest, characters=None):
    characters = characters or []
    ids = [item["id"] for item in characters]
    scenes = []
    for index in range(request.scene_count):
        scenes.append({
            "scene_number": index + 1,
            "duration_seconds": request.seconds_per_scene,
            "location": "Skyline city plaza",
            "action": f"The characters cross the plaza and solve story beat {index + 1} through movement.",
            "camera_movement": "Smooth tracking camera follows the main action.",
            "visual_prompt": f"Animated cinematic scene {index + 1} with clear character movement, layered environment and consistent visual design.",
            "character_ids": ids[:1],
            "transition": "Match-cut into the next scene.",
            "continuity_notes": "Keep character designs and clothing unchanged.",
            "environment_details": "The same established city architecture, materials and plaza layout continue in this scene.",
            "key_props": [],
            "lighting": "Consistent cinematic daylight with a stable light direction.",
        })
    return {
        "title": "A City Adventure",
        "logline": "A small team works together to overcome a surprising city challenge.",
        "visual_style": request.visual_style,
        "aspect_ratio": request.aspect_ratio,
        "characters": characters,
        "world_bible": {
            "setting": "A coherent animated city with connected plaza and skyline locations.",
            "visual_palette": "Consistent cool blues with warm accent lighting.",
            "lighting": "Stable cinematic daylight and consistent light direction.",
            "atmosphere": "Bright, adventurous animated world with layered depth.",
            "recurring_elements": ["Skyline towers", "Blue plaza signs"],
        },
        "continuity_rules": [
            "Character appearance and outfit remain locked across every scene.",
            "Use stable character IDs and preserve the established world details.",
        ],
        "scenes": scenes,
    }


def sample_character():
    return {
        "id": "aarav",
        "name": "Aarav",
        "appearance": "Stylized Roblox avatar with dark hair and a blue jacket.",
        "outfit": "Blue jacket, dark trousers and white sneakers.",
        "voice": "Clear, energetic young voice.",
        "personality": "Curious, brave and thoughtful.",
    }
